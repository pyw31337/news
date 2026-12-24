import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "v4"))

import enrich_section_images as enrich
import section_rows
import image_hires
import og_backfill
import story_photos


def art(title, url, press="언론사", section="정치", img="", nouns=None, w=1):
    return dict(title=title, url=url, press=press, section=section, img=img,
                nouns=nouns or [], w=w, time="", related=1)


def test_section_rows_interleaves_photo_sources():
    google = [art(f"구글 기사 {i}", f"https://news.google.com/{i}") for i in range(12)]
    daum = [art("다음 사진 기사", "https://v.daum.net/v/1", img="https://img.example/1.jpg"),
            art("다음 일반 기사", "https://v.daum.net/v/2")]
    rows = section_rows.build_section_rows([google, daum, []], "정치", limit=6)
    assert [r["title"] for r in rows[:4]] == ["구글 기사 0", "다음 사진 기사", "구글 기사 1", "다음 일반 기사"]
    assert rows[1]["img"] == "https://img.example/1.jpg"


def test_cluster_image_only_for_similar_titles():
    clusters = [{"arts": [
        art("국회 예산안 처리", "https://example.com/a", img="https://img.example/a.jpg",
            nouns=["국회", "예산안", "처리"], w=3),
        art("국회 예산안 가결", "https://example.com/b", nouns=["국회", "예산안", "가결"]),
        art("야구 경기 결과", "https://example.com/c", nouns=["야구", "경기", "결과"]),
    ]}]
    by_url, _ = section_rows.cluster_image_maps(clusters)
    assert by_url["https://example.com/b"] == "https://img.example/a.jpg"
    assert "https://example.com/c" not in by_url  # 다른 사건 사진은 붙이지 않는다


def test_enrich_uses_exact_matches_only():
    data = {
        "issues": [{"title": "대표 기사", "url": "https://example.com/1",
                    "image": "https://img.example/1.jpg",
                    "sources": [{"title": "소스 기사", "url": "https://example.com/2",
                                 "img": "https://img.example/2.jpg"}]}],
        "sections": {"정치": [{"title": "소스 기사", "url": "https://example.com/9", "img": ""},
                              {"title": "없는 기사", "url": "https://example.com/x", "img": ""}]},
        "more": [{"title": "대표 기사", "url": "https://example.com/1", "img": ""}],
    }
    filled = enrich.fill(data, *enrich.image_pool(data, {"ok": {"g": {
        "title": "캐시 기사", "link": "https://example.com/3", "url": "https://img.example/3.jpg"}}}))
    assert filled == 2
    assert data["sections"]["정치"][0]["img"] == "https://img.example/2.jpg"
    assert data["sections"]["정치"][1]["img"] == ""  # 없는 이미지는 만들지 않는다
    assert data["more"][0]["img"] == "https://img.example/1.jpg"


def test_story_photo_order_most_reported_first_and_all_groups():
    groups = [
        {"id": "home-single", "article_count": 1, "press_count": 1, "score": 5, "items": [{}]},
        {"id": "most", "article_count": 30, "press_count": 20, "score": 100, "items": [{}] * 8},
        {"id": "outside", "article_count": 4, "press_count": 3, "score": 20, "items": [{}] * 4},
    ]
    home = {"hero": "", "lanes": [{"groups": ["home-single"]}]}
    assert story_photos.target_order(groups, home) == ["most", "home-single", "outside"]
    assert story_photos.SKIP_DAYS == 1
    assert story_photos.SEARCH_DISPLAY >= 30


def test_story_photo_cache_clears_old_skip(tmp_path):
    path = tmp_path / "story_photos.json"
    path.write_text(json.dumps({"v": 2, "ok": {}, "skip": {"g": "2026-12-16"}}), encoding="utf-8")
    cache = story_photos.load_cache(str(path))
    assert cache["v"] == 3
    assert cache["skip"] == {}


def test_upgrade_naver_thumbnail_to_hires():
    url = "https://imgnews.pstatic.net/image/001/2026/12/16/photo.jpg?type=w800"
    cands = image_hires.upgrade_candidates(url)
    assert cands[0].endswith("type=w1600")
    assert cands[-1] == url  # 원래 주소는 마지막 후보로 남긴다
    small = "https://mimgnews.pstatic.net/image/origin/469/2026/12/15/971499.jpg?type=nf70_70"
    assert image_hires.upgrade_candidates(small)[0].endswith("type=w1600")


def test_upgrade_unwraps_daum_thumb_and_wordpress_size():
    thumb = "https://img1.daumcdn.net/thumb/R658x0.q70/?fname=https%3A%2F%2Ft1.daumcdn.net%2Fnews%2Fphoto.jpg"
    assert image_hires.upgrade_candidates(thumb)[0] == "https://t1.daumcdn.net/news/photo.jpg"
    wp = "https://example.com/wp-content/photo-300x200.jpg"
    assert image_hires.upgrade_candidates(wp)[0] == "https://example.com/wp-content/photo.jpg"
    wiki = "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Photo.jpg/320px-Photo.jpg"
    assert "1920px-Photo.jpg" in image_hires.upgrade_candidates(wiki)[0]


def test_page_candidates_prefers_large_meta_and_srcset():
    html = ('<meta property="og:image" content="https://img.example/small.jpg">'
            '<meta property="og:image:width" content="800">'
            '<meta property="og:image" content="https://img.example/big.jpg">'
            '<meta property="og:image:width" content="1600">'
            '<img srcset="/a-400.jpg 400w, /a-1600.jpg 1600w">'
            '<img src="https://img.example/logo.png">')
    cands = image_hires.page_image_candidates(html, "https://example.com/news/1")
    assert cands[0] == "https://img.example/big.jpg"
    assert "https://example.com/a-1600.jpg" in cands
    assert not any("logo" in c for c in cands)


def test_og_webp_caps_720_thumb_spec():
    import io
    import pytest
    Image = pytest.importorskip("PIL.Image")
    buf = io.BytesIO()
    Image.new("RGB", (2000, 1000), (10, 20, 30)).save(buf, "JPEG")
    _, size = og_backfill.webp(buf.getvalue())
    assert size == (720, 360)  # 뉴스 썸네일 서빙본 예외: 긴 변 720


def test_story_store_tries_hires_candidate_first():
    saved = {}
    got = story_photos.store(
        "https://imgnews.pstatic.net/image/001/photo.jpg?type=w800",
        fetch=lambda u: u.encode(),
        encode=lambda raw: (raw, (1600, 900) if b"w1600" in raw else (800, 450)),
        put=lambda k, b: saved.update(body=b) or True)
    assert got[2] is True
    assert b"w1600" in saved["body"]

