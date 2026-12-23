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


def test_assembly_years(tmp_path, monkeypatch):
    src = "열린국회정보(국회 공개 API)"
    check([C.general_election(n) for n in (1, 2, 5, 9, 12, 13, 21, 22, 23, None)]
          == ["1948", "1950", "1960", "1973", "1985", "1988", "2020", "2024", "", ""], "대수별 총선 연도")
    win = lambda year, term: {"d": year, "typ": "election", "stage": "정치 활동", "title": f"제{term}대 국회의원 당선 · 가당 · 서울 (지역구)", "desc": "", "src": src}
    birth = lambda day: {"d": day, "typ": "birth", "stage": "출생·성장", "title": f"출생 ({day})", "desc": f"{day} 출생", "src": src}
    other = {"d": "1987", "typ": "career", "stage": "사회 경력", "title": "1987년 입사", "src": "언론 보도"}
    data = {
        "조소앙": {"birth_desc": "1987-00-00", "events": [win("1952", 2), birth("1987-00-00"), other]},
        "현역": {"birth_desc": "1990-05-01", "events": [birth("1990-05-01"), win("2032", 22)]},
        "대수모름": {"birth_desc": "1935", "events": [birth("1935")]},
        "불명": {"birth_desc": "1967", "events": [win("1948", 1), birth("1967")]},
        "미래": {"birth_desc": "2037", "events": [win("1992", 12), birth("2037")]},
        "사건없음": {"events": None},
    }
    check(C.fix_assembly_events(data) == (3, 2), "틀린 당선 연도 3건과 생년 2건을 고친다")
    check([e["d"] for e in data["조소앙"]["events"]] == ["1887-00-00", "1950", "1987"] and data["조소앙"]["birth_desc"] == "1887-00-00"
          and "1987" not in data["조소앙"]["events"][0]["title"], "1887년생·1950년 당선이 되고 다른 출처의 1987년은 그대로다")
    check(data["현역"]["events"][1]["d"] == "2024" and data["현역"]["birth_desc"] == "1990-05-01", "젊은 현역 의원의 생년은 건드리지 않는다")
    check(data["대수모름"]["birth_desc"] == "1935" and data["불명"]["birth_desc"] == "1967"
          and data["미래"]["birth_desc"] == "1937", "확인할 수 없는 생년은 추측하지 않는다")
    check(C.fix_assembly_events(data) == (0, 0), "다시 불러도 바뀌지 않는다")

    # 새로 만들 때도 처음부터 바르다
    (tmp_path / "people").mkdir()
    (tmp_path / "people" / "a.json").write_text(json.dumps({"name": "김의원", "id": "X1", "birth": "1970-01-01", "terms": [{"age": 22, "party": "가당", "district": "서울"}]}), encoding="utf-8")
    monkeypatch.setenv("POLITICIANS_DIR", str(tmp_path))
    fresh = {}
    C.load_politicians_archive(fresh)
    check([e["d"] for e in fresh["김의원"]["events"]] == ["1970-01-01", "2024"], "22대 당선은 2024년으로 만든다")


def test_assembly_birth_and_future_year():
    from assembly_terms import with_century
    cases = [("1991-00-00", [2], "1891-00-00"), ("1996-03-09", [5], "1896-03-09"), ("1996    ", [2], "1896    "), ("1990-05-01", [22], "1990-05-01"),
             ("1923-01-01", [6, 7], "1923-01-01"), ("1991-00-00", [], "1991-00-00"), (None, [2], None), ("", [2], ""), ("1987", None, "1987")]
    for birth, terms, want in cases:
        check(with_century(birth, terms) == want, f"{birth} {terms}")
        check(with_century(want, terms) == want, "다시 불러도 바뀌지 않는다")
    check(C.parse_history_line("전) 국회 2030 부산세계박람회 유치지원 특위 위원")["d"] == "", "행사 이름의 미래 연도를 활동 연도로 읽지 않는다")
    check(C.parse_history_line("2018 평창동계올림픽 특위 위원")["d"] == "2018", "지난 연도는 그대로 읽는다")
