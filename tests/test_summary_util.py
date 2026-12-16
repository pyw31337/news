"""summary_util + summary_gate 단위 테스트 (네트워크 불필요).

실행: python3 tests/test_summary_util.py
증거 파일: ~/workspace/news-content-rebuild/evidence/today-20261212.json (2026-12-12 라이브 today.json)
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
from summary_util import dedup_sentences, og_fallback_urls, timeline_summary  # noqa: E402

EVIDENCE = os.path.expanduser('~/workspace/news-content-rebuild/evidence/today-20261212.json')
PASS, FAIL = [], []


def check(name, cond, extra=''):
    (PASS if cond else FAIL).append(name)
    print(('PASS ' if cond else 'FAIL ') + name + ((' — ' + str(extra)) if extra else ''))


import pytest


@pytest.mark.skipif(not os.path.exists(EVIDENCE), reason='증거 파일 없음: ' + EVIDENCE)
def test_summary_util():
    assert main() == 0


def main():
    PASS.clear(); FAIL.clear()
    # --- (b) ai.deep 중복 제거: 2026-12-12 이슈 #1 원문 ---
    D = json.load(open(EVIDENCE, encoding='utf-8'))
    i1 = next(i for i in D['issues'] if i['rank'] == 1)
    deep = (i1.get('ai') or {}).get('deep') or ''
    check('b1 #1 deep 원문에 동일 절 4회(동일 문장은 3회)', deep.count('보령시는 우주 생명과학 분야 연구개발을 지원하고, 건국대는 우주 생명과학 분야 연구개발을 추진할 예정입니다.') == 4
          and deep.count('이번 협약을 통해 보령시는 우주 생명과학 분야 연구개발을 지원하고, 건국대는 우주 생명과학 분야 연구개발을 추진할 예정입니다.') == 3)
    dd = dedup_sentences(deep)
    check('b2 dedup 후 동일 문장 1회', dd.count('이번 협약을 통해 보령시는 우주 생명과학 분야 연구개발을 지원하고, 건국대는 우주 생명과학 분야 연구개발을 추진할 예정입니다.') == 1)
    check('b3 dedup 후 첫 문장 보존', dd.startswith('보령시는 2024년 11월 19일 건국대와 우주 생명과학 분야 연구 협력을 위한 업무협약을 체결했습니다.'))
    check('b4 dedup 후 3문장', len(dd.split('다.')) == 4 and dd.count('다.') == 3, repr(dd[:80]))
    check('b5 의미만 다른 문장은 그대로 둠', dedup_sentences('비가 온다. 비가 많이 온다. 비가 온다.') == '비가 온다. 비가 많이 온다.')
    check('b6 빈 입력 안전', dedup_sentences('') == '' and dedup_sentences(None) == '')

    # --- (a) 요약 폴백: 2026-12-12 빈 요약 3건 (#1, #8, #9)이 타임라인으로 채워지는지 ---
    empty = [i for i in D['issues'] if not i.get('summary')]
    check('a1 증거 파일 빈 요약 3건', len(empty) == 3, [i['rank'] for i in empty])
    for i in empty:
        fb = timeline_summary(i)
        check('a2 #%d 타임라인 폴백 비지 않음' % i['rank'], bool(fb), fb)
        check('a3 #%d 폴백이 타임라인 제목 기반' % i['rank'],
              any((t.get('title') or '')[:20] in fb[0] for t in (i.get('timeline') or [])[-3:]))
    check('a4 타임라인 없는 이슈는 빈 리스트', timeline_summary({'timeline': []}) == [])
    check('a5 타임라인 최대 3건', len(timeline_summary({'timeline': [{'title': '제목%d' % k} for k in range(10)]})[0].split('제목')) - 1 == 3)

    # --- (a) OG 후보 순서 ---
    rep = {'url': 'https://news.naver.com/main/read.naver?oid=001&aid=1'}
    arts = [{'url': 'https://news.naver.com/main/read.naver?oid=002&aid=2'},
            {'url': 'https://example.com/a'},
            {'url': 'https://news.naver.com/main/read.naver?oid=003&aid=3'}]
    check('a6 OG 후보: 대표 네이버 → 다른 네이버 → 대표', og_fallback_urls(rep, arts) == [
        'https://news.naver.com/main/read.naver?oid=001&aid=1',
        'https://news.naver.com/main/read.naver?oid=002&aid=2',
        'https://news.naver.com/main/read.naver?oid=003&aid=3'])
    check('a7 OG 후보: 구글 리다이렉트 제외', og_fallback_urls(
        {'url': 'https://news.google.com/rss/articles/xyz'},
        [{'url': 'https://news.naver.com/main/read.naver?oid=002&aid=2'}]) == [
        'https://news.naver.com/main/read.naver?oid=002&aid=2'])
    check('a8 OG 후보 최대 3건', len(og_fallback_urls(
        {'url': 'https://news.naver.com/r'},
        [{'url': 'https://news.naver.com/a%d' % k} for k in range(5)])) == 3)

    # --- (d) 게이트: 증거 파일 복사본에 적용해 0건 빈 요약 확인 ---
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'summary_gate', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts', 'summary_gate.py'))
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    tmp = '/tmp/news-p2-gate-test.json'
    json.dump(D, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    old_argv = sys.argv
    sys.argv = ['summary_gate.py', tmp]
    try:
        rc = gate.main()
    finally:
        sys.argv = old_argv
    after = json.load(open(tmp, encoding='utf-8'))
    rep_gate = json.load(open('/tmp/summary_gate.json', encoding='utf-8'))
    check('d1 게이트 exit 0', rc == 0, rc)
    check('d2 게이트 후 빈 요약 0건', all(i.get('summary') for i in after['issues']))
    check('d3 게이트가 3건 채움', rep_gate['filled'] == rep_gate['empty_before'] and len(rep_gate['filled']) == 3, rep_gate)
    check('d4 게이트가 #1 deep 중복 제거', 'i' + __import__('hashlib').md5(
        next(i for i in D['issues'] if i['rank'] == 1)['url'].encode()).hexdigest()[:8] in rep_gate['deep_deduped'], rep_gate['deep_deduped'])
    check('d5 게이트가 summary_src 기록', all(
        i.get('summary_src') == 'timeline-gate' for i in after['issues'] if i['id'] in rep_gate['filled']))
    print('\n%d passed, %d failed' % (len(PASS), len(FAIL)))
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
