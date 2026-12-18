from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "assets/v5/news.js").read_text(encoding="utf-8")
CSS = (ROOT / "assets/v5/news.css").read_text(encoding="utf-8")
INDEX = (ROOT / "index.html").read_text(encoding="utf-8")


def test_removed_sections_are_gone():
    for text in ("제목 비교", "이슈별 신문 제목", "말이 바뀐 기록", "sectionCompare"):
        assert text not in JS


def test_every_article_has_thumbnail_with_fallback():
    assert "function thumb(" in JS
    assert "function thumbFallback(" in JS
    assert "function artRow(" in JS
    assert "data-thumb" in JS
    assert "window.addEventListener('error'" in JS
    assert "el.hasAttribute('data-thumb-fb')" in JS
    assert "thumbFallback(el.getAttribute('data-press') || '뉴스')" in JS
    assert ".art-thumb" in CSS


def test_every_press_has_left_logo_or_symbol():
    assert "function pressMark(" in JS
    assert "assets/press/index.json" in JS
    assert "press-logo" in JS
    assert "press-init" in JS
    assert ".press-mark" in CSS
    assert "esc(x.press)" not in JS
    assert "esc(it.press)" not in JS


def test_home_assets_are_versioned():
    assert "assets/v6/news6.css?v=20261217h" in INDEX
    assert "assets/v5/news.js?v=20261217-v6h" in INDEX
    assert "function sgHomeOk(" in JS
