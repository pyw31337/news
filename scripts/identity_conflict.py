#!/usr/bin/env python3
"""동명이인(이름만 같은 다른 사람) 오탐 가드.

위키백과 요약 API는 이름을 그대로 조회하면 리다이렉트를 따라가 **다른 이름으로
활동하는 같은 실명의 사람** 문서를 돌려줄 수 있다(예: 김건학 → 이도 (가수)).
또 이름이 같고 나이·출생연도가 다른 사람의 문서를 돌려줄 수 있다
(예: 35세 살인 피의자 김건학 → 1997년생 가수).

이 모듈은 그런 요약을 인물 카드에 붙이기 전에 걸러내는 순수 함수만 둔다.
네트워크·파일 접근이 없어 단위 테스트로 고정할 수 있다.

판단 규칙 — 아래 중 하나라도 해당하면 그 위키 문서는 이 이름의 다른 사람이다.

1. 본명·예명: 문서 제목의 인물 이름이 엔티티 이름과 다른데, 요약문이 그 이름을
   `본명: <엔티티 이름>` 형태로 소개한다.
2. 출생연도 직접 표기: 기사 제목이 이름에 붙여 밝힌 4자리 출생연도
   (`1991년생 김건학`, `김건학(1991)`)가 문서의 출생연도와 2년 넘게 어긋난다.
3. 나이 표기 + 명예 관련 보도: 이름에 바로 붙은 나이(`35세 김건학`, `김건학(35)`)가
   문서의 출생연도와 2년 넘게 어긋나고, **그 기사가 살인·피의자·체포·기소·신상공개처럼
   명예에 직접 닿는 보도**일 때. 나이 표기는 과거 사건 회고나 주변 인물(딸·사위 등)의
   나이일 수 있어, 그런 보도에서만 신원을 끊는다.

 나이 표기가 없는 기사만 있으면 규칙 3은 아무것도 막지 않는다.
"""
import datetime
import re

_PAREN = re.compile(r'\s*[\(（][^\)）]*[\)）]\s*')
_BIRTH_FULL = re.compile(r'(19\d{2}|20\d{2})\s*년\s*\d{1,2}\s*월\s*\d{1,2}\s*일\s*[~～]')
_BIRTH_YEAR = re.compile(r'(19\d{2}|20\d{2})\s*년생')
_BIRTH_LABEL = re.compile(r'출생\s*[:：]?\s*(19\d{2}|20\d{2})')
_REAL_NAME = re.compile(r'본명\s*(?:은|는|[:：])?\s*[\'“”"]?([가-힣]{2,5})')
_MAX_YEAR_GAP = 2

# 명예에 직접 닿는 보도 — 여기서 남의 사진·설명을 붙이면 오해가 남는다.
_HONOR = re.compile(
    r'살인|살해|피의자|피고인|공범|체포|구속|기소|송치|수배|성폭력|성범죄|성착취|마약|'
    r'횡령|배임|사기|폭행|협박|스토킹|신상\s*공개|얼굴\s*공개|음주운전|뺑소니|방화|강간|추행|'
    r'아동학대|데이트폭력|흉기|칼부림'
)
# 나이 표기가 이 이름이 아니라 뒤따르는 가족·직책을 꾸미는 경우
_KIN_AFTER = r'\s*(?:의\s*)?(?:딸|아들|아내|남편|부인|아버지|어머니|누나|형|오빠|동생|사위|며느리)'


def _norm(value):
    return re.sub(r'[\s·ㆍ.\'"“”‘’()（）\-]', '', value or '').lower()


def base_title(title):
    """'이도 (가수)' → '이도'처럼 문서 제목에서 괄호 설명을 뺀다."""
    return _PAREN.sub('', title or '').strip()


def wiki_birth_year(wiki):
    """위키 요약문에서 출생연도를 찾는다. 없으면 None."""
    text = ' '.join(str((wiki or {}).get(k) or '') for k in ('desc', 'extract'))
    for rx in (_BIRTH_FULL, _BIRTH_YEAR, _BIRTH_LABEL):
        m = rx.search(text)
        if m:
            year = int(m.group(1))
            if 1900 <= year <= datetime.date.today().year:
                return year
    return None


def _ages_near_name(name, title):
    """`35세 김건학`, `35살男 김건학`, `김건학(35)`처럼 이름에 바로 붙은 나이."""
    if not title or name not in title:
        return set()
    esc = re.escape(name)
    patterns = (
        re.compile(r'(\d{2})\s*(?:세|살)\s*(?:男|女|남|여|남성|여성)?\s*[\'"“”‘’]?\s*' + esc),
        re.compile(esc + r'\s*[\'"“”‘’]?\s*[\(（]\s*(\d{2})\s*[\)）]'),
    )
    ages = set()
    for rx in patterns:
        for a in rx.finditer(str(title)):
            age = int(a.group(1))
            if 10 <= age <= 99:
                ages.add(age)
    return ages


def _explicit_birth_years(name, title):
    """`1991년생 김건학`, `김건학(1991)`처럼 이름에 바로 붙은 4자리 출생연도."""
    if not title or name not in title:
        return set()
    esc = re.escape(name)
    years = set()
    for rx in (
        re.compile(r'(\d{4})\s*년생\s*[\'"“”‘’]?\s*' + esc),
        re.compile(esc + r'\s*[\'"“”‘’]?\s*[\(（]\s*(\d{4})\s*[\)）]'),
    ):
        for m in rx.finditer(str(title)):
            year = int(m.group(1))
            if 1900 <= year <= datetime.date.today().year:
                years.add(year)
    return years


def _items(titles, ref_year):
    """(제목, 기사연도) 쌍으로 정규화한다. 나이는 기사가 쓰인 해로 환산해야 한다."""
    for item in titles or ():
        if isinstance(item, (tuple, list)) and item:
            title, year = item[0], item[1] if len(item) > 1 else ref_year
        else:
            title, year = item, ref_year
        try:
            year = int(year)
        except (TypeError, ValueError):
            year = ref_year
        yield str(title or ''), year


def identity_conflict(name, wiki, titles=(), ref_year=None):
    """이 위키 문서가 `name`의 다른 사람(동명이인)이면 True.

    name     : 기사에서 뽑은 엔티티 이름 (예: '김건학')
    wiki     : 위키 요약 dict(title, desc, extract …) 또는 None
    titles   : 이 이름이 들어간 기사 제목들(문자열 또는 (제목, 기사연도))
    ref_year : 연도를 밝히지 않은 제목의 기준 연도(보통 수집 연도)
    """
    if not name or not isinstance(wiki, dict):
        return False
    title = (wiki.get('title') or '').strip()
    text = ' '.join(str(wiki.get(k) or '') for k in ('desc', 'extract'))

    # 1) 본명·예명이 갈리는 사람: 문서 제목은 다른 활동명, 본명이 엔티티 이름
    base = base_title(title)
    if base and _norm(base) != _norm(name):
        m = _REAL_NAME.search(text)
        if m and m.group(1) == name:
            return True

    born = wiki_birth_year(wiki)
    if not born:
        return False
    ref_year = ref_year or datetime.date.today().year

    for headline, year in _items(titles, ref_year):
        if name not in headline:
            continue
        # 2) 4자리 출생연도를 직접 밝힌 기사
        explicit = _explicit_birth_years(name, headline)
        if explicit and all(abs(born - y) > _MAX_YEAR_GAP for y in explicit):
            return True
        # 3) 나이 표기 — 명예 관련 보도에서만, 가족·직책 수식이 아닐 때만
        ages = _ages_near_name(name, headline)
        if not ages or not _HONOR.search(headline):
            continue
        if re.search(re.escape(name) + _KIN_AFTER, headline):
            continue
        derived = {year - a for a in ages} | {year - a + 1 for a in ages}
        if derived and all(abs(born - y) > _MAX_YEAR_GAP for y in derived):
            return True
    return False
