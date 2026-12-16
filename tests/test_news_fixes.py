"""뉴스보드 화면 결함 수정 회귀 검사(2026-12-17).

추적 카드 사진 잘림(CSS) · 날짜 00:00:00 · 추적 이력 href="#" · 썸네일 불일치(og:url)
· 무관 기사 혼입(흔한 말·인물 이름만 겹침)을 고정한다.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "v4"))

import sanitize_today as ST  # noqa: E402
import build_home as BH  # noqa: E402
import image_hires as IH  # noqa: E402
import related_filter as RF  # noqa: E402
import event_quality as EQ  # noqa: E402


def test_track_photo_fits_container():
    css = open(os.path.join(ROOT, "assets", "v6", "news6.css"), encoding="utf-8").read()
    assert ".t-ph,.t-up-ph{display:grid;place-items:center;grid-template-rows:100%}" in css


def test_fd_hides_midnight_time():
    js = open(os.path.join(ROOT, "assets", "v5", "news.js"), encoding="utf-8").read()
    assert "dateOnly" in js
    assert "[T ]00:00:00" in js


def test_trail_link_never_empty_hash():
    js = open(os.path.join(ROOT, "assets", "v5", "news.js"), encoding="utf-8").read()
    assert "function trailHref" in js
    assert "trailHref(t)" in js
    # 추적 이력의 <a>가 url(t.url)를 그대로 쓰면 빈 주소가 '#'이 된다
    assert '<time class="num">\' + esc(trailDate(t)) + \'</time><a href="\' + trailHref(t)' in js


def test_trail_url_filled_from_archive(tmp_path):
    rec = {"issues": [{"title": "최태원 서울대 특강 2100조 투자 발언", "url": "https://news.example/a", "rank": 1}]}
    (tmp_path / "2026-11-05.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    cases = [{"id": "choi", "trail": [{"date": "11. 05.", "iso": "2026-11-05",
                                        "title": "서울대 특강 “2100조 투자, 발표해도 되나 싶었다”", "url": ""}]}]
    BH.fill_trail_urls(cases, [], str(tmp_path))
    assert cases[0]["trail"][0]["url"] == "https://news.example/a"


def test_article_image_rejects_og_url_mismatch_and_related_img():
    wrong = ('<meta property="og:url" content="https://news.example/b/2">'
             '<meta property="og:image" content="https://img.example/wrong.jpg">'
             '<img src="https://img.example/related-big.jpg">')
    assert IH.article_image_candidates(wrong, "https://news.example/b/1") == []
    ok = ('<meta property="og:url" content="https://n.news.naver.com/article/001/1">'
          '<meta property="og:image" content="https://img.example/right.jpg">'
          '<img src="https://img.example/related-big.jpg">')
    cands = IH.article_image_candidates(ok, "https://n.news.naver.com/mnews/article/001/1?sid=100")
    assert cands == ["https://img.example/right.jpg"]


def test_sanitize_removes_shared_and_denied_images():
    d = {"date": "2026-12-17", "issues": [
        {"id": "a", "image": "https://x/shared.webp",
         "gallery": [{"img": "https://x/shared.webp"}, {"img": "https://x/a.webp"}],
         "sources": [{"img": "https://x/shared.webp"}, {"img": "https://x/a.webp"}]},
        {"id": "b", "image": "https://x/b.webp",
         "gallery": [{"img": "https://x/shared.webp"}],
         "sources": [{"img": "https://x/shared.webp"}, {"img": "https://x/b.webp"}]},
    ]}
    ST.clean_images(d, deny=["deniedhash"])
    for iss in d["issues"]:
        assert "shared" not in (iss.get("image") or "")
        assert all("shared" not in g["img"] for g in iss["gallery"])
        assert all("shared" not in s["img"] for s in iss["sources"])
    assert d["issues"][0]["image"] == "" and d["issues"][0]["sources"][1]["img"] == "https://x/a.webp"
    assert d["issues"][1]["image"] == "https://x/b.webp"


def test_sanitize_past_and_old_flow_filter():
    d = {"date": "2026-12-17", "issues": [{
        "id": "x", "title": "한동훈 에코백 폭행",
        "entities": ["한동훈", "민주당", "국힘", "영남대", "조희대"],
        "keywords": ["한동훈", "에코백", "여성", "입건", "봉변", "얼굴"],
        "past": [
            {"date": "2026-03-09", "title": "리한나 총격", "entities": [],
             "keywords": ["사건", "리한나", "총격", "여성", "30대", "LA"], "url": "https://x/1"},
            {"date": "2026-11-20", "title": "한덕수 탄핵 후폭풍", "entities": ["조희대", "민주당", "한동훈"],
             "keywords": ["탄핵", "조희대", "민주당", "한동훈", "대법원장"], "url": "https://x/2"},
        ],
        "flow": [
            {"date": "2026-12-15", "items": [{"title": "경찰, 한동훈 에코백 폭행 70대 여성 입건"}]},
            {"date": "2022-05-10", "items": [{"title": "[6·1 지방선거] 민주당 여성 광역단체장 후보 임미애 출마 선언"}]},
        ],
    }]}
    np, nf = ST.clean_past_flow(d)
    iss = d["issues"][0]
    assert np == 2 and nf >= 1
    assert iss["past"] == []
    assert [f["date"] for f in iss["flow"]] == ["2026-12-15"]


def test_related_filter_rejects_name_only_and_generic_overlap():
    ie = {"한동훈", "민주당", "국힘", "영남대", "조희대"}
    ik = {"한동훈", "에코백", "여성", "입건", "봉변", "얼굴"}
    assert not RF.past_relevant(ie, ik, set(), {"사건", "리한나", "총격", "여성", "30대", "LA"})
    assert not RF.past_relevant(ie, ik, {"한동훈", "민주당"}, {"탄핵", "조희대", "민주당", "한동훈", "대법원장"})
    assert RF.past_relevant({"조희대", "민주당"}, {"탄핵", "조희대", "대법원장"},
                            {"조희대", "민주당"}, {"탄핵", "조희대", "대법원장", "당론"})


def test_event_quality_rejects_unrelated_generic_overlap():
    issue = {"title": "에코백 맞고 쓰러진 한동훈에…민주당 수석대변인 발언",
             "entities": ["한동훈", "민주당", "국힘", "영남대", "조희대"],
             "keywords": ["한동훈", "에코백", "여성", "입건", "봉변", "얼굴"]}
    ts = EQ.terms(issue)
    assert not EQ.relevant(
        "[6·1 지방선거]“경북을 살리는 마지막 기회”···‘전국 유일’ 민주당 여성 광역단체장 후보 임미애 출마 선언",
        ts, issue["entities"])
    assert EQ.relevant("한동훈 의원에게 에코백 휘두른 70대 여성 입건", ts, issue["entities"])


def test_event_quality_rejects_other_weddings_and_month_matches():
    issue = {"title": "MC몽, 내년 1월 연인과 결혼…소중한 사람과 예쁘게 살겠다",
             "entities": ["MC몽"], "keywords": ["MC몽", "결혼", "연인", "연예인", "시기"]}
    ts = EQ.terms(issue)
    assert not EQ.relevant("'순풍산부인과 정배' 이태리, 오늘 비연예인 연인과 결혼", ts, issue["entities"])
    assert not EQ.relevant("루시 최상엽, 이달 결혼…\"비연예인 연인과 새로운 출발\"", ts, issue["entities"])
    assert not EQ.relevant("'12·3 계엄 지지글' 황교안에 징역 10년 구형…내년 1월28일 1심 선고", ts, issue["entities"])
    assert EQ.relevant("MC몽 내년 1월 결혼…비연예인 연인과 백년가약", ts, issue["entities"])
