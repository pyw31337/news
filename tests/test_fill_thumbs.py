"""흐름·타임라인 썸네일 보강 규칙 검사(네트워크 없음)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts', 'v4'))
import fill_thumbs as F


def _doc():
    return {'issues': [{
        'title': '삼성전자 임원 연봉 동결', 'image': '',
        'sources': [{'title': '삼성전자 DX부문 임원 전원 연봉 동결', 'press': '경향신문', 'img': 'https://r2/a.webp'},
                    {'title': '삼성 임원 성과급 대박', 'press': '머니투데이', 'img': 'https://r2/b.webp'}],
        'flow': [{'date': '2026-12-16', 'items': [
            {'title': '[속보] 삼성전자 DX부문 임원 전원 연봉 동결', 'press': '인더뉴스'},      # 같은 제목(태그만 다름)
            {'title': '전혀 다른 소식입니다 오늘', 'press': '뉴시안'}]}],
        'timeline': [{'title': '삼성전자 DX부문 임원 전원 내년 연봉 동결', 'press': '머니투데이'}],     # 비슷한 제목 → near
    }]}


def test_같은제목과_비슷한제목_보강하고_무관한_기사는_비운다():
    d = _doc()
    F.fill(d)
    f = d['issues'][0]['flow'][0]['items']
    assert f[0]['img'] == 'https://r2/a.webp' and f[0]['img_via'] == 'title'
    assert 'img' not in f[1]                                   # 이슈 대표 사진을 아무 기사에나 붙이지 않는다
    t = d['issues'][0]['timeline'][0]
    assert t['img'] and t['img_via'] in ('near', 'press')


def test_기존_이미지는_덮어쓰지_않는다():
    d = _doc()
    d['issues'][0]['timeline'][0]['img'] = 'https://keep/x.webp'
    F.fill(d)
    assert d['issues'][0]['timeline'][0]['img'] == 'https://keep/x.webp'


def test_캐시와_아카이브_이미지를_쓴다():
    d = {'issues': [{'title': 't', 'flow': [{'items': [{'title': '대법원장 탄핵 소추안 가결', 'press': 'A'}]}], 'timeline': []}]}
    F.fill(d, extra={F.key('대법원장 탄핵 소추안 가결'): 'https://arch/z.webp'})
    assert d['issues'][0]['flow'][0]['items'][0]['img'] == 'https://arch/z.webp'


def test_언론사만_같은_무관한_기사의_사진은_붙이지_않는다():
    d = {'issues': [{
        'sources': [{'title': '삼성전자 임원 연봉 동결', 'press': '한빛신문', 'img': 'https://r2/unrelated.webp'}],
        'flow': [{'items': [{'title': '한빛신문, 지방선거 후보 공천 발표', 'press': '한빛신문'}]}],
        'timeline': [],
    }]}
    F.fill(d)
    article = d['issues'][0]['flow'][0]['items'][0]
    assert 'img' not in article
    assert article in d['_thumb_todo']
