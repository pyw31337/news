#!/usr/bin/env python3
"""외장하드 볼트 → 집 아이맥 복원 (RULE #78, 2단계)

sync_to_external_vault.py가 만든 볼트/machines/<이름>/ 사본으로 아이맥 작업 환경을 되살린다.
아이맥에 이미 있는 것은 덮어쓰지 않는다(건너뛰고 목록으로 알려 준다).

하는 일
  1. 확인       최신 매니페스트(LATEST)와 사본, 아이맥 여유 공간
  2. 작업 폴더   볼트 Developer → ~/Developer (최상위 폴더 단위, 이미 있으면 건너뜀)
  3. 비밀값     암호화 DMG를 열어 ~/.ssh·~/.lets-people-*·~/.config/gh 복원
                (없는 파일만 추가, ~/.ssh/config는 빠진 Host 블록만 덧붙임, 권한 600/700)
  4. 개발 환경   Homebrew 목록 설치(--brew), venv 재생성 후 패키지 설치, Apple nbai 다시 빌드,
                Ollama 모델 받기(--ollama)
  5. 예약 작업   LaunchAgents 복사 후 등록 (--no-agents로 미룰 수 있음)
  6. 점검       저장소마다 git fetch·상태, GitHub 접근(배포 키) 확인, 결과를 볼트/manifests에 기록

사용 (아이맥 터미널, 외장하드 연결 후)
  V="/Volumes/LETS-Developer/LETS_DATA_VAULT"
  python3 "$V/import_ecosystem_backup.py" --dry-run
  python3 "$V/import_ecosystem_backup.py" --brew
  여러 번 실행해도 된다(이미 복원된 것은 건너뛴다).
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HOME = Path.home()
def default_vault() -> Path:
    """집 외장하드(UX550A 안의 LETS-Developer 볼륨)를 먼저, 없으면 연결된 외장하드에서 찾는다.
    회사 외장하드(My Passport)는 2026-12 에 반납했다."""
    home = Path("/Volumes/LETS-Developer/LETS_DATA_VAULT")
    if home.exists() or not Path("/Volumes").exists():
        return home
    return next((v / "LETS_DATA_VAULT" for v in sorted(Path("/Volumes").iterdir()) if (v / "LETS_DATA_VAULT").is_dir()), home)


DEFAULT_VAULT = default_vault()


def run(cmd, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def have(tool: str) -> bool:
    return shutil.which(tool) is not None


class Log:
    def __init__(self, path: Path | None):
        self.path = path

    def __call__(self, *parts):
        line = f"[{datetime.now():%H:%M:%S}] " + " ".join(str(p) for p in parts)
        print(line, flush=True)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")


def tree_bytes(p: Path) -> int:
    total = 0
    for dirpath, _, files in os.walk(p):
        for name in files:
            try:
                total += os.lstat(os.path.join(dirpath, name)).st_size
            except OSError:
                pass
    return total


def restore_developer(src: Path, log: Log, dry: bool, replace: set[str], stamp: str) -> dict:
    dst = HOME / "Developer"
    done, skipped, moved = [], [], []
    if not dry:
        dst.mkdir(exist_ok=True)
    for top in sorted(src.iterdir()):
        target = dst / top.name
        if target.exists() and top.name in replace:
            aside = dst / f"{top.name}.before-import-{stamp}"
            log("기존 폴더 보관:", top.name, "→", aside.name)
            if not dry:
                target.rename(aside)
            moved.append(aside.name)
        if target.exists() and not dry:
            skipped.append(top.name)
            continue
        if target.exists() and dry and top.name not in replace:
            skipped.append(top.name)
            continue
        log("복원:", top.name)
        if not dry:
            cmd = ["rsync", "-a", str(top) + ("/" if top.is_dir() else ""), str(target) + ("/" if top.is_dir() else "")]
            proc = run(cmd)
            if proc.returncode != 0:
                sys.exit(f"{top.name} 복원 실패: {proc.stderr.strip()[-300:]}")
        done.append(top.name)
    if skipped:
        log("이미 있어 건너뜀(덮어쓰지 않음):", ", ".join(skipped), "— 맥미니 사본으로 바꾸려면 --replace", skipped[0])
    return {"restored": done, "skipped_existing": skipped, "moved_aside": moved}


def merge_ssh_config(src: Path, dst: Path, log: Log) -> None:
    """대상에 없는 Host 블록만 덧붙인다."""
    if not src.exists():
        return
    have_hosts = set()
    if dst.exists():
        for line in dst.read_text(errors="ignore").splitlines():
            if line.strip().lower().startswith("host "):
                have_hosts.add(line.split(None, 1)[1].strip())
    blocks, cur = [], []
    for line in src.read_text(errors="ignore").splitlines():
        if line.strip().lower().startswith("host ") and cur:
            blocks.append(cur)
            cur = []
        cur.append(line)
    if cur:
        blocks.append(cur)
    added = []
    with open(dst, "a", encoding="utf-8") as f:
        for b in blocks:
            head = b[0].strip()
            if head.lower().startswith("host ") and head.split(None, 1)[1].strip() not in have_hosts:
                f.write("\n" + "\n".join(b) + "\n")
                added.append(head.split(None, 1)[1].strip())
    if added:
        log("~/.ssh/config에 Host 추가:", ", ".join(added))


def restore_secrets(machine: Path, manifest: dict, log: Log, dry: bool) -> list[str]:
    name = manifest.get("secrets_dmg")
    if not name:
        log("비밀값 DMG 없음 — 건너뜀")
        return []
    dmg = machine / name
    if dry:
        log("비밀값 DMG 열기:", dmg.name)
        return []
    if not have("hdiutil"):
        log("경고: hdiutil이 없어 비밀값을 복원하지 못했습니다(맥에서 실행하세요)")
        return []
    mount = Path(tempfile.mkdtemp(prefix="lets-secrets-"))
    pw = os.environ.get("VAULT_DMG_PASSWORD") or getpass.getpass("비밀값 DMG 암호: ")
    att = subprocess.run(["hdiutil", "attach", "-stdinpass", "-nobrowse", "-readonly", "-mountpoint", str(mount), str(dmg)],
                         input=pw, text=True, capture_output=True)
    if att.returncode != 0:
        sys.exit("비밀값 DMG를 열지 못했습니다(암호 확인): " + att.stderr.strip()[-200:])
    added = []
    try:
        for dirpath, _, files in os.walk(mount):
            for fname in files:
                src = Path(dirpath) / fname
                rel = src.relative_to(mount)
                dst = HOME / rel
                if rel == Path(".ssh/config"):
                    dst.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    merge_ssh_config(src, dst, log)
                    continue
                if dst.exists():
                    continue
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst, follow_symlinks=False)
                added.append(str(rel))
        ssh = HOME / ".ssh"
        if ssh.exists():
            ssh.chmod(0o700)
            for p in ssh.iterdir():
                if p.is_file() and not p.name.endswith(".pub") and p.name not in ("known_hosts", "config"):
                    p.chmod(0o600)
        for p in HOME.glob(".lets-people-*"):
            p.chmod(0o600)
    finally:
        run(["hdiutil", "detach", str(mount)])
        shutil.rmtree(mount, ignore_errors=True)
    log(f"비밀값 {len(added)}개 복원(이미 있던 파일은 그대로 둠)")
    return added


def rebuild_tools(machine: Path, manifest: dict, log: Log, dry: bool, brew: bool, ollama: bool, skipped: set[str]) -> dict:
    env = machine / "environment"
    out = {"venvs": [], "venv_failed": []}
    if brew and (env / "Brewfile").exists():
        if have("brew"):
            log("Homebrew 패키지 설치(시간이 걸립니다)")
            if not dry:
                proc = run(["brew", "bundle", "install", "--file", str(env / "Brewfile")])
                log("brew bundle:", "완료" if proc.returncode == 0 else "일부 실패 — " + proc.stdout.strip()[-300:])
        else:
            log("Homebrew가 없습니다 — https://brew.sh 설치 후 --brew로 다시 실행")
    py = shutil.which("python3") or sys.executable
    for rel in manifest.get("inventory", {}).get("venvs", []):
        venv = HOME / "Developer" / rel
        req = env / ("pip-" + rel.replace("/", "__") + ".txt")
        if (venv / "bin" / "python").exists() or rel.split("/")[0] in skipped:
            continue
        log("venv 다시 만들기:", rel)
        if dry:
            continue
        ok = run([py, "-m", "venv", str(venv)]).returncode == 0
        if ok and req.exists() and req.read_text().strip():
            # 로컬 경로(-e file://…)는 빼고 설치한다.
            lines = [l for l in req.read_text().splitlines() if l.strip() and not l.startswith(("-e ", "file:")) and " @ file:" not in l]
            tmp = Path(tempfile.mkstemp(suffix=".txt")[1])
            tmp.write_text("\n".join(lines) + "\n")
            ok = run([str(venv / "bin" / "pip"), "install", "-q", "-r", str(tmp)]).returncode == 0
            tmp.unlink(missing_ok=True)
        (out["venvs"] if ok else out["venv_failed"]).append(rel)
    if out["venv_failed"]:
        log("venv 패키지 설치 실패(수동 확인):", ", ".join(out["venv_failed"]))
    swift = HOME / "Developer/newsboard-local/news/local/nbai.swift"
    nbai = HOME / "Developer/newsboard-local/bin/nbai"
    if swift.exists() and have("swiftc") and not nbai.exists():
        log("Apple 온디바이스 AI(nbai) 빌드")
        if not dry:
            nbai.parent.mkdir(parents=True, exist_ok=True)
            res = run(["swiftc", "-O", str(swift), "-o", str(nbai)])
            log("nbai:", "완료" if res.returncode == 0 else "실패 → Ollama/API로 대체")
    models = env / "ollama-models.txt"
    if ollama and models.exists() and have("ollama"):
        for line in models.read_text().splitlines()[1:]:
            model = line.split()[0] if line.strip() else ""
            if model:
                log("Ollama 모델 받기:", model)
                if not dry:
                    run(["ollama", "pull", model])
    return out


def restore_agents(machine: Path, log: Log, dry: bool, load: bool) -> dict:
    src = machine / "environment" / "LaunchAgents"
    dst = HOME / "Library/LaunchAgents"
    res = {"installed": [], "loaded": [], "missing_program": [], "kept_existing": []}
    if not src.exists():
        return res
    if not dry:
        dst.mkdir(parents=True, exist_ok=True)
    for plist in sorted(src.glob("*.plist")):
        text = plist.read_text(errors="ignore")
        # 프로그램 경로가 이 컴퓨터에 있는지 확인(경로는 같은 사용자·같은 ~/Developer 기준).
        paths = [s for s in text.replace("<string>", "\n").replace("</string>", "\n").splitlines() if s.startswith("/Users/")]
        missing = [p for p in paths if p.endswith((".sh", ".py")) and not Path(p).exists()]
        target = dst / plist.name
        if target.exists():
            res["kept_existing"].append(plist.name)
        elif not dry:
            shutil.copy2(plist, target)
            res["installed"].append(plist.name)
        if missing:
            res["missing_program"].append({plist.name: missing})
            log("등록 보류(실행 파일 없음):", plist.name, missing[:2])
            continue
        if load and not dry and have("launchctl"):
            run(["launchctl", "unload", str(target)])
            if run(["launchctl", "load", str(target)]).returncode == 0:
                res["loaded"].append(plist.name)
    log("예약 작업 등록:", ", ".join(res["loaded"]) or "없음")
    return res


def check_repos(manifest: dict, log: Log, dry: bool) -> list[dict]:
    report = []
    for repo in manifest.get("inventory", {}).get("repos", []):
        p = HOME / "Developer" / repo["path"]
        if not (p / ".git").exists():
            report.append({"path": repo["path"], "status": "missing"})
            continue
        fetch = "skipped" if dry else ("ok" if run(["git", "-C", str(p), "fetch", "-q", "--all"], timeout=120).returncode == 0 else "failed")
        head = run(["git", "-C", str(p), "rev-parse", "HEAD"]).stdout.strip()
        report.append({"path": repo["path"], "fetch": fetch, "head_matches_export": head == repo["head"],
                       "unpushed_at_export": repo.get("unpushed"), "dirty_at_export": repo.get("dirty_files")})
    bad = [r["path"] for r in report if r.get("fetch") == "failed" or r.get("status") == "missing"]
    log(f"저장소 {len(report)}개 점검 · 문제 {len(bad)}개", (": " + ", ".join(bad[:10])) if bad else "")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", type=Path, default=Path(os.environ.get("LETS_VAULT", DEFAULT_VAULT)))
    ap.add_argument("--name", default=os.environ.get("LETS_MACHINE", "macmini-m2"), help="볼트 안 원래 컴퓨터 폴더 이름")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--brew", action="store_true", help="Brewfile의 Homebrew 패키지 설치")
    ap.add_argument("--ollama", action="store_true", help="Ollama 모델 다시 받기")
    ap.add_argument("--no-secrets", action="store_true")
    ap.add_argument("--no-agents", action="store_true", help="예약 작업을 복사만 하고 등록하지 않음")
    ap.add_argument("--replace", action="append", default=[], metavar="NAME",
                    help="~/Developer/NAME이 이미 있어도 맥미니 사본으로 바꿈(기존 폴더는 NAME.before-import-시각으로 보관)")
    args = ap.parse_args()

    machine = args.vault / "machines" / args.name
    latest = machine / "LATEST"
    if not latest.exists():
        sys.exit(f"내보내기 사본이 없습니다: {machine}\n맥미니에서 sync_to_external_vault.py를 먼저 실행하세요.")
    manifest = json.loads((args.vault / "manifests" / latest.read_text().strip()).read_text())
    if manifest.get("verify_problems"):
        sys.exit("내보내기 검증에 차이가 남아 있습니다. 맥미니에서 sync_to_external_vault.py를 다시 실행해 '이상 없음'을 확인하세요.")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log = Log(None if args.dry_run else machine / f"import-{stamp}.log")
    log("사본:", manifest["stamp"], "·", manifest["inventory"].get("host"), "→", os.uname().nodename)

    need = tree_bytes(machine / "Developer")
    free = shutil.disk_usage(HOME).free
    log(f"복원할 크기 {need / 2**30:.1f}GB · 이 컴퓨터 여유 {free / 2**30:.1f}GB")
    if need > free * 0.9:
        sys.exit("이 컴퓨터의 여유 공간이 부족합니다.")
    if manifest["inventory"].get("user") and manifest["inventory"]["user"] != getpass.getuser():
        log("참고: 사용자 이름이 다릅니다", manifest["inventory"]["user"], "→", getpass.getuser(),
            "— 예약 작업의 /Users/ 경로를 확인하세요")

    result = {"schema": "lets-vault-import/1", "stamp": stamp, "from": manifest["stamp"], "dry_run": args.dry_run}
    result["developer"] = restore_developer(machine / "Developer", log, args.dry_run, set(args.replace), stamp)
    result["secrets"] = [] if args.no_secrets else restore_secrets(machine, manifest, log, args.dry_run)
    result["tools"] = rebuild_tools(machine, manifest, log, args.dry_run, args.brew, args.ollama,
                                    set(result["developer"]["skipped_existing"]))
    result["agents"] = restore_agents(machine, log, args.dry_run, load=not args.no_agents)
    result["repos"] = check_repos(manifest, log, args.dry_run)
    if not args.dry_run and have("ssh"):
        probe = run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-T", "git@github-newsboard"], timeout=30)
        result["deploy_key"] = "ok" if "successfully authenticated" in (probe.stderr + probe.stdout) else "check"
        log("뉴스보드 배포 키:", result["deploy_key"])
    if not args.dry_run:
        out = args.vault / "manifests" / f"import-{args.name}-{stamp}.json"
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2))
        log("결과:", out)
    log("확인: NB_HOME=~/Developer/newsboard-local bash ~/Developer/newsboard-local/run.sh 후 logs/ 확인. "
        "맥미니 정리는 아이맥이 하루 정상 동작한 뒤에.")


if __name__ == "__main__":
    main()
