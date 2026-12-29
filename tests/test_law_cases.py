#!/usr/bin/env python3
"""법 위반 처벌 사례 원장(scripts/law_cases.py) 규칙 검사.

실제 수집 데이터 없이, 판정 규칙이 기사 제목에서 사례와 아닌 것을 가르는지 본다.
  · '징역·벌금·송치·적발'이 있는 기사만 사례로 센다.
  · 법안·정책·상담·해설 기사는 사례로 세지 않는다.
  · 법 이름은 가장 긴 이름 하나로 배정한다(임대주택법 ≠ 주택법).
  · 같은 사건을 여러 언론사가 쓴 기사는 하나로 묶고 다른 보도 링크를 남긴다.

실행: python3 tests/test_law_cases.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import law_cases as L  # noqa: E402

fails = []


def check(name, got, want):
    if got != want:
        fails.append(f'{name}: got {got!r} want {want!r}')


def ok(name, cond):
    if not cond:
        fails.append(name)


# ── 이름 정리
check('clean 주택법', L.clean_law_name('주택법'), '주택법')
check('clean 주택법중', L.clean_law_name('주택법중'), '주택법')
check('clean 폐지', L.clean_law_name('건축법 폐지'), '건축법')
check('clean 조각', L.clean_law_name('2023'), None)
check('clean 법률안', L.clean_law_name('주택법 일부개정법률안'), None)

# ── 색인·매칭
laws = [dict(law='주택법', bills=555, keywords=['주택법'], _name='주택법', _idx='index'),
        dict(law='임대주택법', bills=98, keywords=['임대주택법'], _name='임대주택법', _idx='index'),
        dict(law='부동산 실권리자명의 등기에 관한 법률', bills=16, keywords=[], _name='부동산 실권리자명의 등기에 관한 법률', _idx='index')]
alias = L.build_alias_index(laws)
maxlen = max(len(a) for a in alias)
check('longest law', L.match_laws('영등포구, 임대주택법 위반 과태료 137건 부과', alias, maxlen), ['임대주택법'])
check('abbrev law', L.match_laws('김포시, 부동산실명법 위반 적발', alias, maxlen), ['부동산 실권리자명의 등기에 관한 법률'])
check('spacing law', L.match_laws('「주택 법」 위반', alias, maxlen), ['주택법'])
check('no law', L.match_laws('오늘 서울 날씨 맑음', alias, maxlen), [])

# ── 사례 판정
ok('판결', L.classify('최은순, 농지법 위반 혐의로 벌금 700만 원')[1] == '판결·처벌')
ok('송치', L.classify('경찰, 주택법 위반 2명 검찰 송치')[1] == '수사·단속')
ok('적발', L.classify('고용부, 산안법 위반 798건 적발')[1] == '수사·단속')
ok('위반', L.classify('태영건설, 건축법 위반 내화채움구조 누락')[1] == '위반 사건')
check('법안 제외', L.classify('국회, 건축법 개정안 통과')[0], None)
check('정책 제외', L.classify('서귀포시, 건축법 위반 건축물 양성화 추진')[0], None)
check('단속계획 제외', L.classify('강원도, 청소년보호법 위반 집중단속 실시')[0], None)
check('상담 제외', L.classify('편의점 CCTV 열람은 개인정보보호법 위반일까요?')[0], None)
check('사설 제외', L.classify('[사설] 개정 건축법의 본질')[0], None)

# ── 처벌 표현
check('penalty 벌금', L.penalty_of('벌금 700만 원을 선고받았다'), '벌금 700만 원')
check('penalty 징역', L.penalty_of('징역 6개월에 집행유예 1년'), '징역 6개월')
check('penalty 없음', L.penalty_of('위반 혐의로 조사 중'), '')

# ── 같은 사건 묶기
cases = [
    dict(id='a', law='주택법', title='영등포구, 임대주택법 위반 과태료 137건 부과', press='매일일보',
         url='https://a.test/1', date='2026-11-25', kind='행정처분', penalty='', snippet='', more=[]),
    dict(id='b', law='주택법', title='영등포구, 임대주택법 위반 과태료 137건 6억 부과', press='문화일보',
         url='https://b.test/2', date='2026-11-25', kind='행정처분', penalty='', snippet='설명', more=[]),
    dict(id='c', law='주택법', title='파주 분양권 불법 전매 2명 송치', press='인천일보',
         url='https://c.test/3', date='2026-08-11', kind='수사·단속', penalty='', snippet='', more=[]),
]
merged = L.consolidate(cases)
check('묶음 수', len(merged), 2)
ok('다른 보도 링크', any(m['url'] == 'https://b.test/2' for m in merged[0].get('more') or []))

# ── 원장 병합(중복·상한)
ledger = dict(schema=L.SCHEMA, generated_at='', laws=[])
meta = {'주택법': dict(bills=555, re_category='주택·주거', _idx='index')}
base = dict(law='주택법', title='주택법 위반 송치', press='뉴시스', url='https://x.test/1',
            date='2026-12-01', kind='수사·단속', penalty='', snippet='', src='search', first_seen='2026-12-17')
L.merge_cases(ledger, [dict(base, id='1'), dict(base, id='2')], meta, {}, '2026-12-17')
check('중복 병합', ledger['counts']['cases'] if ledger.get('counts') else len(ledger['laws'][0]['cases']), 1)
check('법안 수 반영', ledger['laws'][0]['bills'], 555)
check('링크', ledger['laws'][0]['links']['bills'].endswith('bills.html?q=%EC%A3%BC%ED%83%9D%EB%B2%95'), True)

# ── 법령 링크: 렛츠로 조문이 있는 법은 법령 id로, 없으면 국가법령정보센터 검색으로
L.STATUTE_BY_NAME.clear()
L.STATUTE_BY_NAME[L.norm('주택법')] = '001809'
check('법령 링크 id', L.law_links('주택법')['statutes'], 'https://pyw31337.github.io/law/statutes.html?law=001809')
check('법령 링크 띄어쓰기', L.law_links('주택 법')['statutes'], 'https://pyw31337.github.io/law/statutes.html?law=001809')
ok('법령 링크 폴백', L.law_links('폐지된법')['statutes'].startswith('https://www.law.go.kr/LSW/lsSc.do?query='))
ok('법령 링크 q 없음', 'statutes.html?q=' not in L.law_links('폐지된법')['statutes'])
L.STATUTE_BY_NAME.clear()

if fails:
    print('FAIL')
    for f in fails:
        print(' -', f)
    sys.exit(1)
print('ok - law_cases 규칙', len(fails), '실패')
