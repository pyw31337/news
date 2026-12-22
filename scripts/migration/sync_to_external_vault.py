#!/usr/bin/env python3
"""맥미니 → 외장하드 볼트 내보내기 (RULE #78, 1단계)

회사 맥미니의 작업 환경을 외장하드 볼트로 통째로 옮긴다. 맥미니 디스크가 꽉 찬 상황을
전제로, 로컬 디스크에는 아무것도 쓰지 않고 모든 산출물·로그를 볼트에 바로 쓴다.
맥미니의 파일은 지우지 않는다(정리는 아이맥 복원이 확인된 뒤 따로).

하는 일
  1. 예약 작업 정지  ~/Library/LaunchAgents/com.pyw31337.*.plist 를 내리고, 돌고 있는
                     작업(newsboard-local/.lock 등)이 끝날 때까지 기다린다.
                     두 컴퓨터가 동시에 data 브랜치에 올리는 일을 막기 위해서다.
  2. 목록 기록       ~/Developer 아래 git 저장소(원격·브랜치·HEAD·미푸시 커밋·변경 파일 수),
                     LaunchAgents, crontab, Homebrew 목록, Ollama 모델, 파이썬 venv 패키지 목록
  3. 작업 폴더 복사  ~/Developer → 볼트/machines/<이름>/Developer (rsync, .git 포함,
                     venv·node_modules·캐시처럼 다시 만들 수 있는 것은 제외)
  4. 비밀값 보관     ~/.ssh, ~/.lets-people-*, ~/.config/gh 를 암호화 DMG(AES-256)로
  5. 검증·매니페스트  원본과 사본의 파일 수·용량을 폴더별로 비교하고
                     볼트/manifests/<이름>-<시각>.json 에 기록

사용 (맥미니 터미널)
  cd ~/Developer/newsboard-local/news && git pull --ff-only
  python3 scripts/migration/sync_to_external_vault.py            # 전체 실행
  python3 scripts/migration/sync_to_external_vault.py --dry-run  # 무엇을 할지만 보기
  여러 번 실행해도 된다(rsync가 바뀐 것만 다시 복사한다).
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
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
EXCLUDES = ["venv/", ".venv/", "node_modules/", "__pycache__/", ".pytest_cache/", ".mypy_cache/",
            ".ruff_cache/", ".cache/", ".wrangler/tmp/", "_site/", "_site-preview/", ".DS_Store", "*.pyc", ".Trash/"]
SKIP_DIRS = {e.rstrip("/") for e in EXCLUDES if e.endswith("/")}
SECRET_PATHS = [".ssh", ".config/gh"]
SECRET_GLOBS = [".lets-people-*"]
LOCKS = ["Developer/newsboard-local/.lock"]


class Log:
    def __init__(self, path: Path | None):
        self.path = path
        self.lines: list[str] = []

    def __call__(self, *parts):
        line = f"[{datetime.now():%H:%M:%S}] " + " ".join(str(p) for p in parts)
        print(line, flush=True)
        self.lines.append(line)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")


def run(cmd, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def have(tool: str) -> bool:
    return shutil.which(tool) is not None


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}PB"


def tree_stats(root: Path) -> dict[str, dict]:
    """최상위 폴더별 파일 수·용량(제외 규칙 적용). 심볼릭 링크는 따라가지 않는다."""
    out: dict[str, dict] = {}
    if not root.exists():
        return out
    for top in sorted(root.iterdir()):
        files = size = 0
        if top.is_symlink() or top.is_file():
            if not top.name.endswith(".pyc") and top.name != ".DS_Store":
                out[top.name] = {"files": 1, "bytes": top.lstat().st_size}
            continue
        for dirpath, dirnames, filenames in os.walk(top):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not (d == "tmp" and dirpath.endswith(".wrangler"))]
            for name in filenames:
                if name.endswith(".pyc") or name == ".DS_Store":
                    continue
                try:
                    size += os.lstat(os.path.join(dirpath, name)).st_size
                    files += 1
                except OSError:
                    pass
        out[top.name] = {"files": files, "bytes": size}
    return out


def git_repos(root: Path) -> list[dict]:
    repos = []
    for dirpath, dirnames, _ in os.walk(root):
        depth = Path(dirpath).relative_to(root).parts
        if ".git" in dirnames:
            p = Path(dirpath)
            g = lambda *a: run(["git", "-C", str(p), *a]).stdout.strip()
            upstream = run(["git", "-C", str(p), "rev-parse", "--abbrev-ref", "@{u}"])
            repos.append({
                "path": str(p.relative_to(root)),
                "remotes": g("remote", "-v").splitlines()[:4],
                "branch": g("rev-parse", "--abbrev-ref", "HEAD"),
                "head": g("rev-parse", "HEAD"),
                "upstream": upstream.stdout.strip() if upstream.returncode == 0 else None,
                "unpushed": int(g("rev-list", "--count", "@{u}..HEAD") or 0) if upstream.returncode == 0 else None,
                "dirty_files": len([l for l in g("status", "--porcelain").splitlines() if l]),
                "stashes": len(g("stash", "list").splitlines()),
            })
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and d != ".git" and len(depth) < 3]
    return repos


def stop_agents(log: Log, dry: bool, wait_s: int) -> list[str]:
    agents_dir = HOME / "Library/LaunchAgents"
    plists = sorted(agents_dir.glob("com.pyw31337.*.plist")) if agents_dir.exists() else []
    for p in plists:
        log("예약 작업 정지:", p.name)
        if not dry and have("launchctl"):
            run(["launchctl", "unload", str(p)])
    deadline = time.time() + wait_s
    for lock in LOCKS:
        lp = HOME / lock
        while lp.exists() and time.time() < deadline and not dry:
            log("실행 중인 작업 대기:", lock)
            time.sleep(15)
        if lp.exists():
            log("경고: 아직 실행 중일 수 있음 →", lock, "(복사는 계속, 끝나면 이 스크립트를 한 번 더 실행)")
    return [p.name for p in plists]


def inventory(dest: Path, log: Log, dry: bool) -> dict:
    inv: dict = {"host": socket.gethostname(), "user": getpass.getuser(), "home": str(HOME),
                 "macos": platform.mac_ver()[0], "machine": platform.machine(), "at": datetime.now().isoformat()}
    inv["repos"] = git_repos(HOME / "Developer")
    risky = [r for r in inv["repos"] if r["unpushed"] or r["dirty_files"] or r["stashes"] or r["upstream"] is None]
    log(f"git 저장소 {len(inv['repos'])}개 · 미푸시/미커밋/스태시/추적 없음 {len(risky)}개 (사본에 .git째로 보존)")
    extra = dest / "environment"
    if not dry:
        extra.mkdir(parents=True, exist_ok=True)
        agents_dir = HOME / "Library/LaunchAgents"
        if agents_dir.exists():
            (extra / "LaunchAgents").mkdir(exist_ok=True)
            for p in agents_dir.glob("*.plist"):
                if p.name.startswith("com.pyw31337.") or "Developer" in p.read_text(errors="ignore"):
                    shutil.copy2(p, extra / "LaunchAgents" / p.name)
        ct = run(["crontab", "-l"]) if have("crontab") else None
        (extra / "crontab.txt").write_text(ct.stdout if ct and ct.returncode == 0 else "")
        if have("brew"):
            run(["brew", "bundle", "dump", "--force", "--file", str(extra / "Brewfile")])
        if have("ollama"):
            (extra / "ollama-models.txt").write_text(run(["ollama", "list"]).stdout)
        venvs = []
        for py in (HOME / "Developer").glob("**/venv/bin/python"):
            if len(py.relative_to(HOME / "Developer").parts) <= 5:
                freeze = run([str(py), "-m", "pip", "freeze"]).stdout
                name = str(py.parent.parent.relative_to(HOME / "Developer")).replace("/", "__")
                (extra / f"pip-{name}.txt").write_text(freeze)
                venvs.append(str(py.parent.parent.relative_to(HOME / "Developer")))
        inv["venvs"] = venvs
        df = run(["df", "-k", str(HOME)]).stdout.splitlines()[-1:]
        inv["home_disk"] = df[0] if df else ""
    return inv


def copy_developer(dest: Path, log: Log, dry: bool) -> None:
    src = HOME / "Developer"
    target = dest / "Developer"
    cmd = ["rsync", "-a", "--delete"] + [f"--exclude={e}" for e in EXCLUDES]
    if dry:
        cmd.append("-n")
    cmd += [str(src) + "/", str(target) + "/"]
    log("작업 폴더 복사:", src, "→", target)
    if not dry:
        target.mkdir(parents=True, exist_ok=True)
    started = time.time()
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if proc.returncode not in (0, 24):  # 24 = 복사 중 사라진 파일(로그 등), 치명적이지 않음
        log("rsync 오류:", proc.returncode, proc.stderr.strip()[-500:])
        sys.exit("작업 폴더 복사 실패 — 외장하드 연결·여유 공간을 확인하고 다시 실행하세요")
    log(f"복사 완료 ({time.time() - started:.0f}초)")


def secrets(dest: Path, log: Log, dry: bool, ask: bool) -> str | None:
    items = [p for p in SECRET_PATHS if (HOME / p).exists()]
    items += sorted(str(p.relative_to(HOME)) for g in SECRET_GLOBS for p in HOME.glob(g))
    log("비밀값 항목:", ", ".join(items) or "없음")
    if not items or dry:
        return None
    if not have("hdiutil"):
        log("경고: hdiutil이 없어 비밀값 DMG를 만들지 못했습니다(맥에서 실행하세요)")
        return None
    dmg = dest / f"secrets-{datetime.now():%Y%m%d-%H%M}.dmg"
    staging = dest / ".secrets-staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir()
    try:
        for item in items:
            src = HOME / item
            dst = staging / item
            dst.parent.mkdir(parents=True, exist_ok=True)
            (shutil.copytree(src, dst, symlinks=True) if src.is_dir() else shutil.copy2(src, dst))
        if ask:
            while True:
                pw = getpass.getpass("비밀값 DMG 암호(아이맥에서 열 때 필요, 비밀번호 관리자에 보관): ")
                if pw and pw == getpass.getpass("한 번 더: "):
                    break
                print("암호가 비었거나 서로 다릅니다.")
        else:
            pw = os.environ["VAULT_DMG_PASSWORD"]
        proc = subprocess.run(["hdiutil", "create", "-encryption", "AES-256", "-stdinpass", "-srcfolder", str(staging),
                               "-volname", "lets-secrets", "-fs", "HFS+", "-format", "UDZO", str(dmg)],
                              input=pw, text=True, capture_output=True)
        if proc.returncode != 0:
            log("비밀값 DMG 실패:", proc.stderr.strip()[-300:])
            return None
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    log("비밀값 DMG:", dmg.name)
    return dmg.name


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", type=Path, default=Path(os.environ.get("LETS_VAULT", DEFAULT_VAULT)))
    ap.add_argument("--name", default=os.environ.get("LETS_MACHINE", "macmini-m2"), help="볼트 안 이 컴퓨터 폴더 이름")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--keep-agents", action="store_true", help="예약 작업을 멈추지 않음(시험용)")
    ap.add_argument("--no-secrets", action="store_true")
    ap.add_argument("--wait", type=int, default=900, help="실행 중인 작업을 기다릴 최대 초")
    args = ap.parse_args()

    if not args.vault.exists():
        sys.exit(f"외장하드 볼트가 없습니다: {args.vault}\n외장하드를 연결하고 LETS_DATA_VAULT 폴더를 확인하세요.")
    dest = args.vault / "machines" / args.name
    (args.vault / "manifests").mkdir(parents=True, exist_ok=True)
    if not args.dry_run:
        dest.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log = Log(None if args.dry_run else dest / f"export-{stamp}.log")

    src_stats = tree_stats(HOME / "Developer")
    need = sum(v["bytes"] for v in src_stats.values())
    free = shutil.disk_usage(args.vault).free
    log(f"복사할 작업 폴더 {human(need)} · 외장하드 여유 {human(free)}")
    if need > free * 0.95:
        sys.exit("외장하드 여유 공간이 부족합니다. 공간을 비우거나 다른 볼트를 지정하세요(--vault).")

    stopped = [] if args.keep_agents else stop_agents(log, args.dry_run, args.wait)
    inv = inventory(dest, log, args.dry_run)
    copy_developer(dest, log, args.dry_run)
    dmg = None if args.no_secrets else secrets(dest, log, args.dry_run, ask=not os.environ.get("VAULT_DMG_PASSWORD"))

    problems = []
    if not args.dry_run:
        dst_stats = tree_stats(dest / "Developer")
        for name, s in src_stats.items():
            d = dst_stats.get(name, {"files": 0, "bytes": 0})
            if d["files"] < s["files"] or d["bytes"] < s["bytes"] * 0.99:
                problems.append({"dir": name, "source": s, "copy": d})
        log("검증:", "이상 없음" if not problems else f"차이 {len(problems)}곳 → 다시 실행하면 이어서 복사합니다")

    manifest = {"schema": "lets-vault-export/1", "name": args.name, "stamp": stamp, "dry_run": args.dry_run,
                "stopped_agents": stopped, "secrets_dmg": dmg, "source_stats": src_stats,
                "verify_problems": problems, "excludes": EXCLUDES, "inventory": inv}
    out = args.vault / "manifests" / f"{args.name}-{stamp}.json"
    if not args.dry_run:
        out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
        (dest / "LATEST").write_text(out.name + "\n")
    log("매니페스트:", out if not args.dry_run else "(dry-run, 기록 안 함)")
    unsafe = [r["path"] for r in inv.get("repos", []) if r.get("unpushed") or r.get("dirty_files")]
    if unsafe:
        log("참고: 아직 GitHub에 없는 작업이 있는 저장소(사본에는 보존됨):", ", ".join(unsafe[:15]))
    log("다음 단계: 집 아이맥에 외장하드를 연결하고 scripts/migration/import_ecosystem_backup.py 실행")
    if problems:
        sys.exit(2)


if __name__ == "__main__":
    main()
