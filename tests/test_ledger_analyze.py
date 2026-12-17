"""기사 장부 분석(급상승·지난 오늘·사건 이력) 검사."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts', 'news_ledger'))
import analyze as an


def _items(day, titles, p='연합뉴스'):
    return [{'t': t, 'p': p, 'd': day, 'n': 2} for t in titles]


def test_지난오늘은_주요언론_기사만_연도당_2건():
    sh = [('2024-12', _items('2024-12-16', ['삼성전자 반도체 투자 확대 발표 이어져', '사진 포토 모음 오늘의 사진 보기', '현대차 신형 전기차 공개 행사 개최']))]
    out = an.onthisday(sh)['12-16']
    assert len(out) == 2 and all('포토' not in r[1] for r in out)


def test_추적이력은_사건_시작_전_보도가_충분할때만():
    sh = [('2022-01', _items('2022-01-05', ['조희대 후보 지명 소식 전해']*1 + ['조희대 대법관 퇴임 인터뷰 공개', '조희대 판결 다시 주목받아', '조희대 강연 내용 공개돼', '조희대 관련 보도 이어져'])),
          ('2023-03', _items('2023-03-02', ['조희대 새 근황 알려져 눈길']))] + [('2024-%02d' % m, _items('2024-%02d-01' % m, ['다른 기사 %d번째 소식' % m])) for m in range(1, 4)]
    sh.append(('2024-06', [{'t': '채움 기사 %d번 소식입니다' % i, 'p': 'A', 'd': '2024-06-01'} for i in range(4000)]))   # 흔한 말 비율 계산용
    tracks = {'threads': [{'id': 't1', 'ent': ['조희대'], 'start': '2026-11-10'}, {'id': 't2', 'ent': ['없는말'], 'start': '2026-11-10'}]}
    h = an.track_history(sh, tracks)
    assert 't1' in h and h['t1']['first'] == '2022-01' and 't2' not in h


def test_일반어_이력_제외와_수집_시작점_표시():
    sh = [('2005-01', _items('2005-01-05', ['조희대 판사 임명 소식 전해져', '조희대 판결문 공개돼 주목', '조희대 법원 출근 모습 포착', '조희대 인사 발표 이어져', '조희대 관련 보도 계속돼', '조희대 새 역할 맡아'])),
          ('2006-01', _items('2006-01-05', ['조희대 대법원장 회견 열려', '조희대 사법개혁안 발표', '조희대 국회 출석 예정']))]
    sh.append(('2024-06', [{'t': '채움 기사 %d번 소식입니다' % i, 'p': 'A', 'd': '2024-06-01'} for i in range(4000)]))
    tracks = {'threads': [{'id': 't1', 'ent': ['조희대'], 'start': '2026-11-10'}, {'id': 't2', 'ent': ['코스피'], 'start': '2026-11-10'}]}
    h = an.track_history(sh, tracks)
    assert 't2' not in h
    assert h['t1'].get('first_censored') and h['t1'].get('ledger_from') == '2005-01'
    assert '2026' not in h['t1']['years']
