#!/usr/bin/env python3
"""인물사전에서 이름만 같은 사람의 전기가 위키데이터 ID 항목에 붙지 않는지 검사한다(2026-12-22 김기덕 사고).
  python3 -m pytest tests/test_bio_identity.py -q"""
import gzip, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "people"))
import collect_bio as C  # noqa: E402

def check(cond, msg):
    assert cond, msg


def test_bio_identity(tmp_path, monkeypatch):
    win = {"d": "2018", "typ": "election", "title": "제7회 지방선거 시·도의원 당선", "src": "중앙선거관리위원회", "url": "https://info.nec.go.kr/"}
    own = {"d": "", "typ": "career", "title": "대한민국의 영화 감독", "url": "https://www.wikidata.org/wiki/Q1"}
    data = {"김기덕": {"org": "더불어민주당", "events": [win]}, "wd:Q212990": {"org": "더불어민주당", "role_title": "시·도의원", "birth_desc": "1954-12-26", "events": [win]},
        "wd:Q1": {"org": "", "role_title": "감독", "events": [own]}, "wd:Q2": {"org": "", "events": [own]}}
    check(C.drop_name_copies(data) == 2, "복사된 항목만 고친다")
    check(data["wd:Q212990"]["events"] == [] and not data["wd:Q212990"]["org"] and not data["wd:Q212990"]["birth_desc"], "감독 김기덕 항목에서 당선 이력·정당·생년을 모두 걷어낸다")
    check(data["wd:Q1"]["events"] == [own] and data["wd:Q2"]["events"] == [], "출처가 그 ID 인 사건만 남긴다")
    check(data["김기덕"]["events"] == [win], "이름 항목(실제 당선인)은 그대로 둔다")

    root = tmp_path; (root / "gov").mkdir()
    rows = [["김기덕", "가당", "시·도의원", "서울특별시", "가선거구", "", b, "남", "50", "경력", ""] for b in ("19541226", "19700101")]
    (root / "gov" / "winners_20180613.json").write_text(json.dumps({"name": "제7회 지방선거", "sgId": "20180613", "rows": rows[:1]}))
    (root / "gov" / "winners_20220601.json").write_text(json.dumps({"name": "제8회 지방선거", "sgId": "20220601", "rows": rows}))
    monkeypatch.setattr(C, "DATA_DIR", str(root))
    result = {}
    C.load_gov_winners(result)
    check([e["title"][:3] for e in result["김기덕"]["events"] if e["typ"] == "election"] == ["제7회", "제8회"], "생년월일이 같은 당선만 합치고 동명이인 당선은 섞지 않는다")

    # 증분 수집은 비압축 옛 판본이 아니라 .gz 를 이어 쓴다.
    monkeypatch.setattr(C, "OUT_FILE", str(root / "people_bio.json"))
    monkeypatch.setattr(C, "OUT_GZ", str(root / "people_bio.json.gz"))
    (root / "people_bio.json").write_text(json.dumps({"옛판본": {"kind": "public", "events": []}}))
    with gzip.open(C.OUT_GZ, "wt", encoding="utf-8") as f:
        json.dump({"새판본": {"kind": "public", "events": []}, "wd:Q212990": {"kind": "official", "org": "가당", "events": [win]}}, f)
    monkeypatch.setattr(sys, "argv", ["collect_bio.py", "--incremental"])
    C.main()
    saved = json.loads(gzip.open(C.OUT_GZ, "rt", encoding="utf-8").read())
    check("새판본" in saved and "옛판본" not in saved, "오염된 옛 비압축 파일이 되살아나지 않는다")
    check(saved["wd:Q212990"]["events"] == [], "증분 수집 때마다 이름 복사본을 걷어낸다")
