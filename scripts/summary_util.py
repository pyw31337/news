"""뉴스 수집 파이프라인 공용 텍스트 유틸 — 순수 함수만, 부수효과 없음.

collect.py(요약 폴백)와 enrich.py(ai.deep 중복 제거), summary_gate.py(최종 점검)가
함께 쓴다. 어느 파이프라인 모듈도 import 하지 않으므로 단위 테스트가 네트워크·
Actions 환경 없이 돈다: tests/test_summary_util.py
"""
import re

_SENT_END = re.compile(r'(?<=[다요.!?])\s+')
_WS = re.compile(r'\s+')


def split_sentences(text):
    """한국어 문장 나누기. '다.'/'요.'/'!''?'/'.' 뒤 공백에서 자른다."""
    return [p.strip() for p in _SENT_END.split((text or '').strip()) if p and p.strip()]


def dedup_sentences(text):
    """문장 단위 완전 중복 제거. 첫 등장 순서 유지, 나머지는 버린다.

    2026-12-12 이슈 #1 사례: 오버레이 ai.deep에
    '이번 협약을 통해 보령시는 … 추진할 예정입니다.'가 4회 반복됐다.
    의미가 가까운 문장(표현만 다른)은 건드리지 않는다 — 완전 일치만 제거한다.
    """
    seen, out = set(), []
    for s in split_sentences(text):
        k = _WS.sub('', s).lower()
        if k in seen:
            continue
        seen.add(k)
        out.append(s)
    deduped = ' '.join(out)
    return deduped if deduped else (text or '').strip()


def og_fallback_urls(rep, arts):
    """OG 설명을 가져올 URL 후보를 최대 3건, 우선순위 순으로.

    1) 대표 기사가 네이버면 대표 URL
    2) 클러스터 안의 다른 네이버 기사 URL (최대 2건)
    3) 대표 URL 자체 (구글 뉴스 리다이렉트는 제외 — OG를 못 뽑고 느리다)
    기존 og_of()는 1건만 시도해 실패하면 요약을 비워 뒀다.
    """
    urls, seen = [], set()

    def add(u):
        if not u or u in seen:
            return
        if u.startswith('https://news.google.com'):
            return
        seen.add(u)
        urls.append(u)

    rep_url = (rep or {}).get('url') or ''
    if 'naver' in rep_url:
        add(rep_url)
    alts = 0
    for a in (arts or []):
        u = a.get('url') or ''
        if 'naver' in u and u not in seen:
            add(u)
            alts += 1
        if alts >= 2:
            break
    add(rep_url)
    return urls[:3]


def timeline_summary(issue, max_items=3, max_chars=400):
    """타임라인 최신 제목으로 만든 추출식 요약 1건.

    OG 설명을 끝내 못 얻은 이슈의 마지막 폴백이다. 제목은 기사 원문에 있는
    사실 그대로이며, 새로 지어낸 문장이 아니다. summary 리스트 형태로 반환한다.
    """
    tl = (issue or {}).get('timeline') or []
    titles = []
    for x in reversed(tl[-max_items:]):
        t = _WS.sub(' ', (x.get('title') or '').strip())
        if t and t not in titles:
            titles.append(t)
    text = ' '.join(titles)[:max_chars].strip()
    return [text] if text else []
