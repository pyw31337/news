#!/usr/bin/env python3
"""elite_network.json의 비공개 등급을 공개본에서 떼어 낸다.

렛츠피플과 같은 등급 규칙(렛츠피플 policy/tiers.json)을 따른다.
- 공개본: 의원 이름·직위·정당·지역구, 기업인·법조인·공직자·기자 이름과 직함, 학연·지연 묶음.
  생년월일은 연도만 남긴다.
- 비공개(렛츠피플 비공개 API로만): 의원 가족별 재산 내역과 고지거부 사유(assembly_families.*.families),
  사건·조직 서술(crime_underworld), 큐레이션 가족 원장(curated_families).

사용법
  python scripts/people/elite_split.py public IN.json OUT.json
      사이트 묶기용 공개본을 만든다(원본은 그대로).
  python scripts/people/elite_split.py split data/elite_network.json
      비공개 등급을 렛츠피플 비공개 API(PEOPLE_PRIVATE_API)에 올리고, 저장이 확인되면
      원본 파일을 공개본으로 바꾼다. API가 설정돼 있지 않으면 아무것도 바꾸지 않는다.
      인증은 GitHub Actions OIDC(audience lets-people-private) 또는 PEOPLE_INGEST_KEY.
"""
from __future__ import annotations

import json
import os
import re
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PRIVATE_SECTIONS = ("crime_underworld", "curated_families")
AUDIENCE = "lets-people-private"
CHUNK = 40
DATE = re.compile(r"^(\d{4})-\d{2}-\d{2}")


def year_only(value):
    """생년월일 같은 제한 등급 값은 연도만 남긴다(중첩 구조 전체)."""
    if isinstance(value, dict):
        return {k: (DATE.sub(r"\1", v) if k in ("birth", "birth_date", "birthday") and isinstance(v, str) else year_only(v))
                for k, v in value.items()}
    if isinstance(value, list):
        return [year_only(v) for v in value]
    return value


def public_copy(elite: dict) -> dict:
    out = {k: v for k, v in elite.items() if k not in PRIVATE_SECTIONS}
    out["assembly_families"] = {
        name: {k: v for k, v in info.items() if k != "families"} if isinstance(info, dict) else info
        for name, info in (elite.get("assembly_families") or {}).items()
    }
    counts = dict(out.get("counts") or {})
    for key in ("assembly_families", "curated_families"):
        counts.pop(key, None)
    out["counts"] = counts
    out["tier"] = "public"
    out["private_moved_to"] = "Let's People private API (login only)"
    return year_only(out)


def private_records(elite: dict) -> list[dict]:
    """렛츠피플 scripts/sync_private_store.py와 같은 키·종류로 만든다(같은 사람은 덮어쓰기)."""
    out = []
    for name, info in (elite.get("assembly_families") or {}).items():
        if not isinstance(info, dict):
            continue
        items = []
        for rel, fam in (info.get("families") or {}).items():
            if isinstance(fam, dict):
                items.append({"rel": fam.get("rel") or rel,
                              "assets": [str(x) for x in (fam.get("assets_summary") or [])][:40],
                              "refused": bool(fam.get("refused")), "refuse_reason": fam.get("refuse_reason") or "",
                              "year": str(fam.get("gongbo_year") or "")})
        if items:
            out.append({"key": "name:" + name.strip(), "kind": "asset",
                        "src": "공직자 재산공개 관보 · 국회의원 " + str(info.get("id") or ""), "items": items})
    for name, members in (elite.get("curated_families") or {}).items():
        if isinstance(members, list) and members:
            out.append({"key": "name:" + name.strip(), "kind": "family", "src": "큐레이션 가족 원장",
                        "items": [{k: m.get(k) for k in ("name", "sub", "role", "birth", "summary", "id") if m.get(k)}
                                  for m in members if isinstance(m, dict)]})
    for row in elite.get("crime_underworld") or []:
        if isinstance(row, dict) and row.get("name"):
            out.append({"key": "name:" + str(row["name"]).strip(), "kind": "crime", "src": "사건·조직 원장 (검증 필요)",
                        "items": [{k: row.get(k) for k in ("category", "faction", "role", "summary", "birth", "death") if row.get(k)}]})
    merged: dict = {}
    for r in out:
        merged.setdefault((r["key"], r["kind"]), {**r, "items": []})["items"].extend(r["items"])
    return list(merged.values())


def has_private(elite: dict) -> bool:
    return any(elite.get(k) for k in PRIVATE_SECTIONS) or any(
        isinstance(v, dict) and v.get("families") for v in (elite.get("assembly_families") or {}).values())


def bearer() -> str:
    if os.environ.get("PEOPLE_INGEST_KEY"):
        return os.environ["PEOPLE_INGEST_KEY"]
    url, tok = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL"), os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not url or not tok:
        sys.exit("인증 없음: PEOPLE_INGEST_KEY를 넣거나 id-token: write 권한의 GitHub Actions에서 실행하세요")
    req = Request(url + ("&" if "?" in url else "?") + urlencode({"audience": AUDIENCE}), headers={"Authorization": "Bearer " + tok})
    with urlopen(req, timeout=30) as r:
        return json.loads(r.read())["value"]


def call(api: str, path: str, token: str, body=None) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = Request(api + path, data=data, method="POST" if data else "GET",
                  headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "User-Agent": "NewsBoard-EliteSplit/1.0"})
    with urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def write(path: str, data: dict) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def main() -> None:
    if len(sys.argv) < 3 or sys.argv[1] not in ("public", "split"):
        sys.exit(__doc__)
    src = sys.argv[2]
    if not os.path.exists(src):
        print(f"{src} 없음 — 건너뜀")
        return
    with open(src, encoding="utf-8") as f:
        elite = json.load(f)

    if sys.argv[1] == "public":
        dst = sys.argv[3]
        os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
        with open(dst, "w", encoding="utf-8") as f:
            json.dump(public_copy(elite), f, ensure_ascii=False, separators=(",", ":"))
        print(f"elite_network 공개본 → {dst}")
        return

    if not has_private(elite):
        print("비공개 등급 없음 — 이미 공개본입니다")
        return
    rows = private_records(elite)
    facts = sum(len(r["items"]) for r in rows)
    api = os.environ.get("PEOPLE_PRIVATE_API", "").rstrip("/")
    if not api.startswith("https://"):
        print(f"::notice::PEOPLE_PRIVATE_API가 없어 원본을 그대로 둡니다(비공개 {len(rows)}건·{facts}개 대기). 사이트에는 공개본만 나갑니다.")
        return
    token = bearer()
    sent = 0
    for i in range(0, len(rows), CHUNK):
        sent += call(api, "/ingest", token, {"records": rows[i:i + CHUNK], "note": "newsboard elite_network"}).get("facts", 0)
    if sent != facts:
        sys.exit(f"업로드 건수 불일치({sent}/{facts}) — 원본을 그대로 둡니다")
    stored = {k["kind"]: k["facts"] for k in call(api, "/ingest/status", token).get("kinds", [])}
    need = {}
    for r in rows:
        need[r["kind"]] = need.get(r["kind"], 0) + len(r["items"])
    if any(stored.get(kind, 0) < n for kind, n in need.items()):
        sys.exit(f"저장 확인 실패(필요 {need}, 저장 {stored}) — 원본을 그대로 둡니다")
    write(src, public_copy(elite))
    print(f"비공개 {len(rows)}건·{facts}개를 렛츠피플 비공개 API로 옮기고 {src}를 공개본으로 바꿨습니다")


if __name__ == "__main__":
    main()
