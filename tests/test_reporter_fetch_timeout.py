"""기자 프로필 수집이 GitHub 러너에서 느린 네이버 기사 페이지를 6초에서 끊지 않도록 한 회귀 검사.

26회 collect-news 실행(12-28~12-30)의 collect 실패 372건 중 236건이
n.news.naver.com / m.news.naver.com 기사 페이지의 'read operation timed out'(회차당 약 9건)였다.
"""
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import reporters  # noqa: E402


def test_reporter_article_page_timeout_is_at_least_ten_seconds(tmp_path):
    seen = []

    def fetch(url, enc="utf-8", timeout=0):
        seen.append(timeout)
        return ""

    issue = {"id": "i1", "sources": [{"url": "https://n.news.naver.com/article/001/0000000001",
                                      "title": "제목", "press": "언론사"}]}
    reporters.collect([issue], str(tmp_path), datetime.now(timezone.utc), fetch, limit=1)
    # n.news 가 시간 초과여도 모바일 호스트(m.news)로 한 번 더 같은 여유 시간으로 읽는다.
    assert seen and min(seen) >= 10
