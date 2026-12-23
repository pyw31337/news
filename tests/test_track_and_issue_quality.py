"""1순위 품질 결함 회귀 검사(2026-12-22): 무관 사건 묶임 · 화면별 수치 불일치 · 정당이 인물로 연결 · 일반어 키워드 · 공유 카드.

표본 제목은 모두 실제로 잘못 묶이거나 잘못 표시된 기사다. 외부 호출 없음.
"""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "v4"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import archive_store as AS  # noqa: E402
import build_home as BH  # noqa: E402
import track_threads as TT  # noqa: E402

JS = open(os.path.join(ROOT, "assets", "v5", "news.js"), encoding="utf-8").read()


def _row(day, i, title, ents, kws):
    return (day, {"id": i, "title": title, "entities": ents, "keywords": kws, "mentions": 5, "presses": 3, "url": "https://x/" + i}, False)


def _noise(k=400):
    return [_row("2026-12-%02d" % (1 + d % 20), "z%d" % d, "잡다한소식%d" % d, ["누구%d" % d], ["주제%d" % d]) for d in range(k)]


# ── ① 추적 묶기(빌드) ─────────────────────────────────────────
def test_한_단어만_겹치면_인물_키워드_제목에_모두_나와도_잇지_않는다():
    rows = _noise() + [
        _row("2026-12-10", "a", "박지원 신천지 의혹 공개 비판", ["박지원"], ["박지원", "신천지"]),
        _row("2026-12-12", "b", "박지원 호남 예산 확보 간담회", ["박지원"], ["박지원", "예산"])]
    th = [t for t in TT.build(rows)["threads"] if "박지원" in t["title"]]
    assert all(t["days"] == 1 for t in th), th


def test_어미만_다른_같은_말은_근거_하나로_센다():
    rows = _noise() + [
        _row("2026-12-09", "a", "구자욱 308억 계약에 참담한 박탈감", [], ["스타벅스", "참담", "구자욱"]),
        _row("2026-12-19", "b", "이정재 피부 왜 저래 참담한 심정 고백", [], ["이정재", "참담", "피부"])]
    assert not [t for t in TT.build(rows)["threads"] if t["days"] > 1]


def test_서로_다른_말이_셋_이상_겹치면_이어진다():
    rows = _noise() + [
        _row("2026-12-10", "a", "산업용 전기료 지역별 차등 추진", ["한전"], ["전기료", "차등"]),
        _row("2026-12-14", "b", "지역별 차등 산업용 전기료 인하", ["한전"], ["전기료", "인하"])]
    th = [t for t in TT.build(rows)["threads"] if "전기료" in t["title"]]
    assert len(th) == 1 and th[0]["days"] == 2


# ── ① 추적 단계·지난 보도(빌드) ───────────────────────────────
def test_자동_사건은_근거가_있을_때만_단계를_붙이고_종결은_붙이지_않는다():
    assert BH.auto_lane(["경찰이 중재한 찬반 몸싸움", "김민석, 대학생 행진 앞두고 긴급회견"]) == ""
    assert BH.auto_lane(["정청래 사과", "한준호 사퇴 요구"]) == ""
    assert BH.auto_lane(["보완수사권 폐지 논란"]) == ""
    assert BH.auto_lane(["경찰 압수수색", "피의자 2명 기소"]) == "court"


def test_무관한_지난_보도는_사건_이력에서_빠진다():
    it = {"title": "‘함정 문항’ 넣은 교수…고려대생 120명 딱 걸렸다", "entities": ["고려대생", "AI"], "keywords": ["고려대생", "AI", "교수", "커닝"]}
    assert BH.same_story(it, "고려대생 120명 '함정 문제'에 덜미…대학가 AI 커닝")
    assert not BH.same_story(it, "학회 여직원 손바닥 핥은 前연세대 교수…첫 재판서 추행 인정")


def test_단계_없는_자동_사건도_목록과_아카이브에_남는다():
    from datetime import date
    today = date(2026, 12, 22)
    iss = [{"title": "산업용 전기료 차등", "url": "https://x/1", "rank": 1, "category": "경제", "cont_len": 3,
            "cont": [{"date": "2026-12-%02d" % d, "title": "산업용 전기료 %d" % d, "url": "https://x/%d" % d} for d in (18, 19, 20)]}]
    cases = BH.build_cases([], [], today, iss)
    assert len(cases) == 1 and cases[0]["lane"] == ""
    rec = AS.track_from_built(cases[0], "")
    assert rec["lane"] == "" and rec["lane_name"] == ""


# ── ①~④ 화면 코드(실제 함수를 node로 실행) ────────────────────
def _fn(name):
    """한 줄 함수는 그 줄만, 여러 줄 함수는 같은 들여쓰기의 닫는 괄호까지."""
    m = re.search(r"^( *)function %s\(.*$" % name, JS, re.M)
    assert m, name
    if m.group(0).rstrip().endswith("}"):
        return m.group(0)
    return JS[m.start():JS.index("\n" + m.group(1) + "}\n", m.start()) + len(m.group(1)) + 2]


def _var(name):
    m = re.search(r"^ *var %s = .*$" % name, JS, re.M)
    assert m, name
    return m.group(0)


def _node(expr, extra=""):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    kw = JS[JS.index("var KW_STOP"):JS.index("function kwStem(")]
    src = "\n".join(["var V={},D={};function arr(x){return Array.isArray(x)?x:[]}",
                     _var("LANE_PROC"), _var("ORG_NAME"), _var("SGX"), kw] +
                    [_fn(f) for f in ("coreToks", "laneOf", "inferLane", "sameEvent", "personType", "isPersonName", "personFits",
                                      "sgIndex", "issueStat", "hotScore", "kwStem", "kwTokens")] + [extra, "console.log(JSON.stringify(%s))" % expr])
    r = subprocess.run(["node", "-e", src], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_화면에서_조희대_탄핵_사건에_전기료_기사가_붙지_않는다():
    a = "{title:'조희대 대법원장 탄핵 추진',trail:[{title:'여당 탄핵 추진키로',url:'https://x/1'}]}"
    b = "{title:'지방 산업용 전기료 인하 추진',ent:['조희대','대법원장'],ev:[['2026-12-22','정부 전기료 인하 추진','https://x/2']]}"
    c = "{title:'조희대 대법원장 탄핵안 추진 표결',ev:[['2026-12-22','표결','https://x/3']]}"
    d = "{title:'다른 제목',ev:[['2026-12-22','같은 원문','https://x/1']]}"
    assert _node("[sameEvent(%s,%s),sameEvent(%s,%s),sameEvent(%s,%s)]" % (a, b, a, c, a, d)) == [False, True, True]


def test_화면의_자동_단계는_자기_사건의_절차_낱말만_본다():
    unrelated = "{title:'배우 고경표 새 드라마 출연',ev:[['1','전 연세대 교수 첫 재판','']]}"
    own = "{title:'김창민 감독 사망 사건',ev:[['1','김창민 감독 사건 피의자 2명 기소','']]}"
    quit_ = "{title:'한준호 의원 사퇴 요구',ev:[]}"
    assert _node("[inferLane(%s),inferLane(%s),inferLane(%s)]" % (unrelated, own, quit_)) == ["", "court", ""]


def test_이슈_수치는_홈_묶음과_같은_값을_쓴다():
    extra = "V={story_groups:{groups:[{id:'i1',seed:true,article_count:63,press_count:52}]}};var it={id:'i1',mentions:41,presses:26,syndicated:12,origins:[]};var no={id:'i2',mentions:9,presses:4};"
    got = _node("[issueStat(it).mentions,issueStat(it).presses,hotScore(issueStat(it).src),issueStat(no).mentions]", extra)
    assert got == [63, 52, 115, 9]


def test_상세_기사줄에_이슈_화제도를_반복하지_않는다():
    assert "hotMark(it, 'hot-sm')" not in JS
    assert "artRow(x, '', hotMark(g" not in JS


def test_관련_인물에_정당과_기관은_빠지고_사람은_남는다():
    extra = "D={entities:[{name:'정청래',type:'org'},{name:'거제',type:'place'}]};"
    got = _node("['김민석','조희대','총학','민주당','국힘','정청래','거제','에일리','중수청','샘 올트먼'].filter(isPersonName)", extra)
    assert got == ["김민석", "조희대", "정청래", "에일리", "샘 올트먼"]


def test_분야가_어긋나는_동명이인은_잇지_않는다():
    row = lambda k: "['id','김민석','%s']" % k
    assert _node("[personFits(%s,'정치'),personFits(%s,'정치'),personFits(%s,'연예'),personFits(%s,'정치')]" % (row("sports"), row("politics"), row("culture"), row("academic"))) == [False, True, True, False]


def test_핵심_키워드에서_일반어를_뺀다():
    got = _node("kwTokens('에일리 결혼 확정 전기료 이혼 스페이스X 철회')")
    assert "에일리" in got and "전기료" in got
    assert not {"결혼", "확정", "이혼", "철회"} & set(got)


# ── ⑤ 이슈별 공유 카드 ────────────────────────────────────────
def test_이슈_페이지마다_제목과_사진이_다른_공유_카드를_만든다(tmp_path):
    site = tmp_path / "_site"
    (site / "data").mkdir(parents=True)
    shutil.copy(os.path.join(ROOT, "index.html"), site / "index.html")
    doc = {"date": "2026-12-22", "issues": [
        {"id": "i1", "title": "전기료 \"최대\" 16.4원 인하", "summary": ["요약 문장 \\1 입니다."], "image": "https://img.example/a.jpg", "url": "https://x/1"},
        {"id": "i2", "title": "사진 없는 이슈", "summary": "둘째", "url": "https://x/2"}]}
    (site / "data" / "today.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    # 배포 때처럼 법률 원장을 미리 둔다 — 없으면 빌드가 뉴스 검색을 부르며 기다리다 시간 초과로 실패한다(2026-12-23)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "law_cases.json").write_text('{"laws": [], "cases": []}', encoding="utf-8")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build_pages.py"), str(site)], cwd=tmp_path, capture_output=True, text=True, timeout=120)
    page = site / "issue" / "i1" / "index.html"
    assert page.exists(), r.stderr[-1500:]

    def meta(h, k):
        return re.findall(r'<meta (?:property|name)="%s" content="([^"]*)"' % re.escape(k), h)

    h = page.read_text(encoding="utf-8")
    for k in ("og:title", "twitter:title"):
        assert meta(h, k) == ["전기료 &quot;최대&quot; 16.4원 인하"]
    for k in ("og:image", "twitter:image"):
        assert meta(h, k) == ["https://img.example/a.jpg"]
    assert meta(h, "og:url") == ["https://pyw31337.github.io/news/issue/i1/"]
    assert meta(h, "og:description") == ["요약 문장 \\1 입니다."]
    assert meta(h, "og:image:width") == []      # 기본 그림의 크기를 다른 사진에 붙이지 않는다
    assert h.count('rel="canonical"') == 1
    h2 = (site / "issue" / "i2" / "index.html").read_text(encoding="utf-8")
    assert "og-image.png" in meta(h2, "og:image")[0] and meta(h2, "og:image:width") == ["1200"]
