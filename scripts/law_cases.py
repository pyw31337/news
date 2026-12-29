#!/usr/bin/env python3
"""법 위반 처벌 사례·관련 사건 수집 → data/law_cases.json (렛츠뉴스 · 렛츠로 · 렛츠에셋이 함께 읽는 원장)

무엇을 하나
  렛츠로가 만든 법안별 색인(law_case_keywords.json)을 읽어, 법 이름이 실제로 등장하는
  '처벌·판결·수사·단속' 기사를 모아 법별로 묶는다. 화면용 파일 하나(data/law_cases.json)와
  다음 회차가 이어 쓰는 상태(data/db/law/state.json)를 남긴다.

어디서 모으나 (전부 실제 기사, 추정·생성 금지)
  1) 이미 수집한 기사 풀 — data/db/articles/<날짜>/*.json.gz, data/today.json, data/archive/*.json
  2) 공개 뉴스 검색 — NAVER 검색 API(키가 있을 때, 원문 주소·요약 제공), 없으면 Google 뉴스 RSS
  3) 요약이 비어 있는 기사만 원문 og:description (robots.txt 준수·사이트별 1.5초 간격·회차 상한)

회차 상한
  검색은 법을 돌아가며 회당 LAW_CASES_BUDGET 건만 부른다(기본 10, 심층 90).
  한 법은 7일 안에 다시 부르지 않는다 — 하루면 색인 전체를 한 바퀴 돈다.

실행
  python scripts/law_cases.py [data] [--budget N] [--pool-days N] [--og N] [--rebuild] [--law 이름]
"""
import argparse, datetime as dt, email.utils, glob, gzip, hashlib, html, json, os, re, sys
import time, urllib.error, urllib.parse, urllib.request, urllib.robotparser
from collections import Counter, defaultdict

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST)
UA = 'NewsBoardLawCases/1.0 (+https://github.com/pyw31337/news)'

LAW_KEYWORDS_URL = 'https://pyw31337.github.io/law/data/law_case_keywords.json'
LAW_ALERTS_URL = 'https://pyw31337.github.io/law/data/new_laws_alerts.json'
LAW_STATUTES_URL = 'https://pyw31337.github.io/law/data/archive/statutes.json'
LAW_SITE = 'https://pyw31337.github.io/law/'
LAW_GO_KR_SEARCH = 'https://www.law.go.kr/LSW/lsSc.do?query='   # 렛츠로 조문 목록에 없는 법(폐지·구법 등)의 원문 검색
PUBLISHED_LEDGER = 'https://pyw31337.github.io/news/data/law_cases.json'   # data 브랜치 사본이 지워져도 이어 쓰는 공개 원장

SCHEMA = 'letsnews.law_cases.v1'

# 법 이름(정규화) → 렛츠로 법령 id(6자리). main()에서 렛츠로 공개 법령 목록으로 채운다.
STATUTE_BY_NAME = {}
MAX_CASES_PER_LAW = 20          # 한 법에 보관하는 최근 사례 상한(화면은 접어서 보여준다)
REQUERY_DAYS = 7                # 같은 법을 다시 검색하기까지
DROP_AFTER_DAYS = 400           # 오래된 사례는 원장에서 덜어 낸다(화면은 최근 것 위주)

# 기사인데 사례가 아닌 글(사설·광고성 칼럼·법률상담 홍보)과, 사례로 보기 어려운 매체
NOT_CASE_TITLE = re.compile(r'사설|논설|칼럼|기고|오피니언|팩트체크|인터뷰|\[Q&A\]|Q&A|상담사례|성공사례|로톡|브런치|법령해석|유권해석|질의응답|해설|가이드|매뉴얼|체크리스트|판례평석|일까요|될까요|인가요|일까|될까|여백|시론|만평|카툰')
NOT_CASE_HOST = re.compile(r'(^|\.)(brunch\.co\.kr|blog\.naver\.com|blog\.daum\.net|tistory\.com|lawtalk\.co\.kr|modu\.com)$')
# 같은 성격의 매체(법률상담 광고·개인 블로그) — 사례 기사가 아니다
NOT_CASE_PRESS = re.compile(r'로톡|브런치|네이버 프리미엄|티스토리|블로그|카페|lawtalk')

try:                      # 도메인 → 언론사 이름(예: imnews.imbc.com → MBC). 없으면 도메인을 그대로 쓴다.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v4'))
    from stance import press_name as _press_name
    sys.path.pop(0)
    def press_label(raw):
        return _press_name(raw) or (raw or '')
except Exception:        # noqa: BLE001 — 이름 표는 보탬일 뿐, 없어도 수집은 돈다.
    def press_label(raw):
        return raw or ''

# 처벌·판결이 확인된 표현 — 이게 있어야 '사례'로 센다('처벌 강화' 같은 정책 기사는 제외)
COURT = re.compile(r'징역|벌금|유죄|무죄|선고|집행유예|판결|법원|재판')
PROSEC = re.compile(r'기소|송치|구속|입건|고발|압수수색|체포|영장|수사')
ADMIN = re.compile(r'과태료|과징금|이행강제금|영업정지|자격정지|면허취소|등록취소|시정명령|철거명령')
VERDICT = re.compile(r'징역|벌금|유죄|무죄|선고|집행유예|판결|법원|재판|기소|송치|구속|과태료|과징금')
# 사건으로 볼 수 있는 집행·단속 표현
ENFORCE = re.compile(r'적발|단속|수사|압류|철거명령|이행강제금|영업정지|자격정지|면허취소|등록취소')
# 위반 사실 자체(‘~위반’ 기사)
VIOLATION = re.compile(r'위반')
# 법을 만들거나 고치는 이야기 — 사례가 아니다
LEGISLATION = re.compile(r'법안|발의|개정안|개정|공포|시행령|시행규칙|입법예고|본회의|상임위|법사위|국회|통과|제정|의결|가결|상정|표결|소위|심사')
# 제도·정책 이야기 — 사건이 아니다(수치가 나온 '적발'·'선고'가 함께 있으면 사건)
POLICY = re.compile(r'추진|방침|계획|대책|강화|검토|논의|개선|양성화|지원|점검|캠페인|홍보|집중|예고')

# 색인(렛츠로 법안 원장)에는 오래 전에 제정돼 법안 기록이 없는 기본 법령이 빠져 있다.
# 뉴스에서 '위반·차벌' 사건으로 자주 등장하는 기본 법령만 보충한다(색인이 정본, 이건 보탬).
SUPPLEMENT_LAWS = [
    ('도로교통법', '교통·도로'), ('산업안전보건법', '노동·산업안전'),
    ('중대재해 처벌 등에 관한 법률', '노동·산업안전'), ('근로기준법', '노동·산업안전'),
    ('근로자퇴직급여 보장법', '노동·산업안전'), ('최저임금법', '노동·산업안전'),
    ('파견근로자 보호 등에 관한 법률', '노동·산업안전'),
    ('노동조합 및 노동관계조정법', '노동·산업안전'),
    ('개인정보 보호법', 'IT·지식재산'),
    ('정보통신망 이용촉진 및 정보보호 등에 관한 법률', 'IT·지식재산'),
    ('자본시장과 금융투자업에 관한 법률', '금융·자본시장'), ('여신전문금융업법', '금융·자본시장'),
    ('공직선거법', '정치·선거'), ('정치자금법', '정치·선거'),
    ('마약류 관리에 관한 법률', '보건·의료'), ('식품위생법', '보건·의료'), ('약사법', '보건·의료'),
    ('의료법', '보건·의료'), ('화학물질관리법', '환경'), ('폐기물관리법', '환경'),
    ('대기환경보전법', '환경'), ('물환경보전법', '환경'), ('소음·진동관리법', '환경'),
    ('건설산업기본법', '건축·시설'), ('소방시설 설치 및 관리에 관한 법률', '건축·시설'),
    ('부동산 실권리자명의 등기에 관한 법률', '부동산·거래'),
    ('부정경쟁방지 및 영업비밀보호에 관한 법률', 'IT·지식재산'),
    ('특정경제범죄 가중처벌 등에 관한 법률', '형사·경제'),
    ('도로법', '교통·도로'), ('자동차관리법', '교통·도로'),
    ('아동복지법', '아동·청소년'), ('청소년 보호법', '아동·청소년'),
    ('사립학교법', '교육'), ('출입국관리법', '행정·출입국'),
    ('집회 및 시위에 관한 법률', '행정·공공'), ('국세기본법', '세제'), ('관세법', '세제'),
]

PENALTY = re.compile(
    r'(?:징역\s?\d+\s?년(?:\s?[·,]\s?\d+\s?개월)?|징역\s?\d+\s?개월|징역\s?[무기]?기|'
    r'벌금\s?[\d,]+(?:억|만|천)?\s?원|집행유예\s?\d+\s?년|집행유예|과태료\s?[\d,]+(?:억|만|천)?\s?원|'
    r'과징금\s?[\d,]+(?:억|만|천)?\s?원|무죄|유죄|이행강제금\s?[\d,]+(?:억|만|천)?\s?원)')

GENERIC_ALIAS = {'법', '법률', '법안', '특별법', '특례법', '조례', '규칙', '시행령', '시행규칙',
                 '대통령령', '부령', '고시', '기준', '사업', '지원', '조치', '처분'}
TWO_CHAR_LAWS = {'형법', '민법', '상법', '헌법'}

# 뉴스에서 긴 법 이름은 줄여 부른다. 줄임말을 모르면 검색도 안 되고 기사 매칭도 안 된다.
ABBREV = {
    '자본시장과 금융투자업에 관한 법률': ['자본시장법'],
    '정보통신망 이용촉진 및 정보보호 등에 관한 법률': ['정보통신망법'],
    '부정경쟁방지 및 영업비밀보호에 관한 법률': ['부정경쟁방지법'],
    '특정경제범죄 가중처벌 등에 관한 법률': ['특정경제범죄법', '특경법'],
    '중대재해 처벌 등에 관한 법률': ['중대재해처벌법', '중처법'],
    '산업안전보건법': ['산안법'],
    '화학물질의 등록 및 평가 등에 관한 법률': ['화평법'],
    '화학물질관리법': ['화관법'],
    '부동산 실권리자명의 등기에 관한 법률': ['부동산실명법', '실명법'],
    '민간임대주택에 관한 특별법': ['민간임대주택법'],
    '공공주택 특별법': ['공공주택법'],
    '도시 및 주거환경정비법': ['도시정비법', '도정법'],
    '주택임대차보호법': ['주임법'],
    '집합건물의 소유 및 관리에 관한 법률': ['집합건물법'],
    '전세사기피해자 지원 및 주거안정에 관한 특별법': ['전세사기피해자법'],
    '보험사기방지 특별법': ['보험사기방지법'],
    '성폭력범죄의 처벌 등에 관한 특례법': ['성폭력처벌법'],
    '아동학대범죄의 처벌 등에 관한 특례법': ['아동학대처벌법'],
    '가정폭력범죄의 처벌 등에 관한 특례법': ['가정폭력처벌법'],
    '아동·청소년의 성보호에 관한 법률': ['아청법'],
    '교통사고처리 특례법': ['교특법'],
    '국토의 계획 및 이용에 관한 법률': ['국토계획법'],
    '공익사업을 위한 토지 등의 취득 및 보상에 관한 법률': ['공익사업법', '토지보상법'],
    '개발제한구역의 지정 및 관리에 관한 특별조치법': ['개발제한구역법', '그린벨트법'],
    '주택도시기금법': ['주택도시기금법'],
    '도시재생 활성화 및 지원에 관한 특별법': ['도시재생법'],
    '빈집 및 소규모주택 정비에 관한 특례법': ['빈집정비법', '소규모주택정비법'],
    '부동산 거래신고 등에 관한 법률': ['부동산거래신고법'],
    '학교용지 확보 등에 관한 특례법': ['학교용지법'],
}

BILL_SUFFIX = re.compile(r'(일부개정법률안|전부개정법률안|개정법률안|법률안)$')
LAW_NAME_RE = re.compile(r'(법|법률|특례|헌법|조례|규칙|규정)$')
LAW_JUNK_TAIL = re.compile(r'\s*(중|폐지|개정|전문|신구조문대비표)$')


def clean_law_name(name):
    """색인에 섞인 조각('주택법중', '…법 폐지')을 법 이름으로 되돌린다. 법 이름이 아니면 None."""
    n = LAW_JUNK_TAIL.sub('', (name or '').strip()).strip()
    n = re.sub(r'\s+', ' ', n)
    if not n or not LAW_NAME_RE.search(n) or len(norm(n)) < 2:
        return None
    return n


def log(*a):
    print(*a, file=sys.stderr)


def norm(s):
    """비교용 정규화 — 띄어쓰기·가운뎃점·따옴표를 지운다. 「주택법」 위반 == 주택법위반."""
    return re.sub(r'[^0-9A-Za-z가-힣]', '', s or '')


def host_of(url):
    try:
        return re.sub(r'^(www|m|news|n)\.', '', urllib.parse.urlsplit(url or '').netloc.lower())
    except Exception:
        return ''


def iso_from_pubdate(s):
    try:
        return email.utils.parsedate_to_datetime(s).astimezone(KST).isoformat(timespec='seconds')
    except Exception:
        return ''


def day_of(iso):
    return (iso or '')[:10]


def http_get(url, timeout=20, tries=2, encoding=None):
    for n in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA,
                                       'Accept-Language': 'ko-KR,ko;q=0.9'}), timeout=timeout)
            b = r.read()
            if encoding:
                return b.decode(encoding, 'replace')
            m = re.search(rb'charset=["\']?([\w-]+)', b[:2000])
            return b.decode(m.group(1).decode() if m else 'utf-8', 'replace')
        except Exception as e:
            if getattr(e, 'code', 0) in (400, 401, 403, 404):
                return ''
            if n + 1 < tries:
                time.sleep(1.5 * (n + 1))
    return ''


# ── 법 색인 ────────────────────────────────────────────────────────────────
def load_source(url, cache_path, data_dir):
    """법 원장은 렛츠로의 공개 데이터를 그대로 쓴다. 못 받으면 지난 회차 캐시를 쓴다."""
    text = http_get(url, timeout=25)
    if text and text.lstrip().startswith('{'):
        try:
            doc = json.loads(text)
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
            return doc, 'live'
        except Exception as e:
            log('  law data parse failed', url, e)
    for p in (cache_path, os.path.join(data_dir, '..', 'law', 'data', os.path.basename(url))):
        try:
            with open(p, encoding='utf-8') as f:
                return json.load(f), 'cache:' + os.path.basename(p)
        except Exception:
            continue
    raise SystemExit('법 색인을 불러오지 못했습니다: ' + url)


def build_alias_index(laws):
    """alias(정규화 이름) → (법 이름, 우선순위). 가장 긴 이름이 이긴다."""
    alias = {}
    by_norm = {norm(l.get('_name') or l['law']): l.get('_name') or l['law'] for l in laws}
    for law in laws:
        name = law.get('_name') or law['law']
        cands = [name] + list(law.get('keywords') or []) + list(ABBREV.get(name, []))
        for c in cands:
            n = norm(c)
            if not n or n in GENERIC_ALIAS:
                continue
            if len(n) < 3 and n not in TWO_CHAR_LAWS:
                continue
            prev = alias.get(n)
            if prev is None or law.get('bills', 0) > prev[1]:
                alias[n] = (name, law.get('bills', 0))
    # 색인 정리 전 이름으로 적힌 줄임말도 이어 준다(예: 띄어쓰기가 다른 정식 명칭).
    for long_name, shorts in ABBREV.items():
        target = by_norm.get(norm(long_name))
        if not target:
            continue
        for s in shorts:
            n = norm(s)
            if len(n) >= 2 and n not in alias:
                alias[n] = (target, 10 ** 6)
    return alias


def match_laws(text, alias, maxlen):
    """정규화된 제목·요약에서 색인에 있는 법 이름 중 가장 긴 것 하나를 고른다(한 기사 = 한 법)."""
    t = norm(text)
    if not t:
        return []
    best = None
    L = len(t)
    for i in range(L):
        for ln in range(maxlen, 1, -1):
            if i + ln > L:
                continue
            sub = t[i:i + ln]
            if sub in alias:
                # '관세법인'(법인)처럼 다른 낱말의 앞부분이면 법 이름이 아니다.
                if t[i + ln:i + ln + 1] == '인':
                    continue
                if best is None or ln > len(best):
                    best = sub
                break
    return [alias[best][0]] if best else []


# ── 사례 판정 ──────────────────────────────────────────────────────────────
def classify(text):
    """제목·요약 → (사례인가, 종류). 정책·입법 기사는 사례로 세지 않는다."""
    if not text:
        return None, ''
    if NOT_CASE_TITLE.search(text):
        return None, ''
    verdict = VERDICT.search(text)
    court = COURT.search(text)
    prosec = PROSEC.search(text)
    admin = ADMIN.search(text)
    enforce = ENFORCE.search(text)
    violation = VIOLATION.search(text)
    if court:
        kind = '판결·처벌'
    elif admin and not LEGISLATION.search(text):
        kind = '행정처분'
    elif prosec:
        kind = '수사·단속'
    elif enforce and not (POLICY.search(text) and not re.search(r'적발|입건|고발|압수수색|체포|영장|압류', text)):
        kind = '수사·단속'
    elif violation and not LEGISLATION.search(text) and not POLICY.search(text):
        kind = '위반 사건'
    else:
        return None, ''
    # '건축법 개정, 설계자 처벌 가능한가' 같은 입법·해설 기사
    if LEGISLATION.search(text) and not court and not enforce:
        return None, ''
    return True, kind


def penalty_of(text):
    m = PENALTY.search(text or '')
    return m.group(0).strip() if m else ''


def split_snippet(text, law):
    """기사 요약에서 법 이름과 판결 표현이 함께 있는 문장을 고른다(없으면 앞 두 문장)."""
    text = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', text or ''))).strip()
    if not text:
        return ''
    sents = [s.strip() for s in re.split(r'(?<=[.!?。])\s+', text) if s.strip()]
    key = norm(law)
    for s in sents:
        if key and key in norm(s) and (VERDICT.search(s) or ENFORCE.search(s) or VIOLATION.search(s)):
            return s[:220]
    return ' '.join(sents[:2])[:220]


def make_case(title, press, url, date, snippet, law, source):
    title = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', title or ''))).strip()
    snippet = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', snippet or ''))).strip()
    ok, kind = classify(title + ' ' + snippet)
    if not ok or not title:
        return None
    if NOT_CASE_HOST.search(host_of(url)) or NOT_CASE_PRESS.search(press or ''):
        return None
    return {
        'id': hashlib.sha1((url or title).encode('utf-8')).hexdigest()[:16],
        'law': law,
        'title': title[:200],
        'press': press_label(press or host_of(url)),
        'date': day_of(date),
        'url': url,
        'kind': kind,
        'penalty': penalty_of(title + ' ' + snippet),
        'snippet': snippet[:240],
        'src': source,
        'first_seen': NOW.date().isoformat(),
    }


# ── 기사 풀 ────────────────────────────────────────────────────────────────
def pool_articles(data_dir, days):
    """이미 모아 둔 기사 — 원본 스냅샷(제목) · 오늘/아카이브(제목+요약)."""
    out, seen = [], set()

    def add(title, url, press, date, snippet=''):
        u = url or ''
        if not title or u in seen:
            return
        seen.add(u)
        out.append(dict(title=title, url=u, press=press or '', date=date, snippet=snippet))

    today = os.path.join(data_dir, 'today.json')
    if os.path.exists(today):
        try:
            d = json.load(open(today, encoding='utf-8'))
            for it in d.get('issues') or []:
                snip = it.get('lead') or ' '.join(it.get('summary') or [])
                add(it.get('title'), it.get('url'), it.get('press'), d.get('date') or '', snip)
                for s in it.get('sources') or []:
                    add(s.get('title'), s.get('url'), s.get('press'), d.get('date') or '', s.get('desc') or '')
        except Exception as e:
            log('  today.json 읽기 실패', e)

    arc = os.path.join(data_dir, 'archive')
    for p in sorted(glob.glob(os.path.join(arc, '2*.json')))[-days * 2:][::-1]:
        date = os.path.basename(p)[:10]
        try:
            d = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        for it in d.get('issues') or []:
            add(it.get('title'), it.get('url'), it.get('press'), date, it.get('lead') or '')
            for s in it.get('sources') or []:
                add(s.get('title'), s.get('url'), s.get('press'), date, s.get('desc') or '')

    arts = os.path.join(data_dir, 'db', 'articles')
    for d in sorted(os.listdir(arts))[-days:] if os.path.isdir(arts) else []:
        for p in sorted(glob.glob(os.path.join(arts, d, '*.json.gz')))[-24:]:
            try:
                rows = json.load(gzip.open(p, 'rt', encoding='utf-8'))
            except Exception:
                continue
            for a in rows:
                add(a.get('title'), a.get('url'), a.get('press'), d + 'T' + os.path.basename(p)[:2] + ':00')
    return out


# ── 공개 뉴스 검색 ────────────────────────────────────────────────────────
def naver_news(query, n, keys, budget):
    k1, k2 = keys
    if not (k1 and k2) or budget['left'] <= 0:
        return []
    url = 'https://naverapihub.apigw.ntruss.com/search/v1/news?' + urllib.parse.urlencode(
        {'query': query, 'display': n, 'sort': 'date'})
    budget['left'] -= 1
    budget['calls'] += 1
    try:
        r = urllib.request.Request(url, headers={'X-NCP-APIGW-API-KEY-ID': k1, 'X-NCP-APIGW-API-KEY': k2})
        items = json.load(urllib.request.urlopen(r, timeout=15)).get('items') or []
    except Exception as e:
        budget['fail'] += 1
        if getattr(e, 'code', 0) in (401, 403, 429):
            budget['left'] = 0
            budget['stop'] = f'naver http {e.code}'
        return []
    out = []
    for it in items:
        out.append(dict(title=it.get('title'), url=it.get('originallink') or it.get('link'),
                        press=host_of(it.get('originallink') or it.get('link')),
                        date=iso_from_pubdate(it.get('pubDate')), snippet=it.get('description')))
    return out


def google_news(query, n, budget):
    if budget['left'] <= 0:
        return []
    url = 'https://news.google.com/rss/search?' + urllib.parse.urlencode(
        {'q': query, 'hl': 'ko', 'gl': 'KR', 'ceid': 'KR:ko'})
    budget['left'] -= 1
    budget['calls'] += 1
    t = http_get(url, timeout=20)
    if not t:
        budget['fail'] += 1
        return []
    out = []
    for it in re.findall(r'<item>(.*?)</item>', t, re.S):
        title = html.unescape((re.search(r'<title>(.*?)</title>', it, re.S) or [0, ''])[1])
        press = html.unescape((re.search(r'<source[^>]*>(.*?)</source>', it) or [0, ''])[1])
        if press and title.endswith(' - ' + press):
            title = title[: -len(press) - 3]
        link = html.unescape((re.search(r'<link>(.*?)</link>', it) or [0, ''])[1])
        pd = (re.search(r'<pubDate>(.*?)</pubDate>', it) or [0, ''])[1]
        out.append(dict(title=title, url=link, press=press, date=iso_from_pubdate(pd), snippet=''))
        if len(out) >= n:
            break
    return out


# ── 원문 요약(og:description) ─────────────────────────────────────────────
ROBOTS, LAST_HIT = {}, defaultdict(float)
OG_RE = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:description|description|twitter:description)["\'][^>]+content=["\']([^"\']*)', re.I)
OG_RE2 = re.compile(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:property|name)=["\'](?:og:description|description|twitter:description)["\']', re.I)


def robots_ok(url):
    base = '{0.scheme}://{0.netloc}'.format(urllib.parse.urlsplit(url))
    rp = ROBOTS.get(base)
    if rp is None:
        rp = urllib.robotparser.RobotFileParser()
        try:
            rp.parse(http_get(base + '/robots.txt', timeout=10).splitlines())
        except Exception:
            rp.parse([])
        ROBOTS[base] = rp
    try:
        return rp.can_fetch(UA, url)
    except Exception:
        return True


def og_description(url, budget):
    if budget['left'] <= 0 or not url or host_of(url) == 'google.com' or 'news.google.com' in url:
        return ''
    if not robots_ok(url):
        return ''
    host = urllib.parse.urlsplit(url).netloc
    wait = LAST_HIT[host] + 1.5 - time.time()
    if wait > 0:
        time.sleep(min(wait, 3))
    LAST_HIT[host] = time.time()
    budget['left'] -= 1
    t = http_get(url, timeout=12, tries=1)
    if not t:
        return ''
    m = OG_RE.search(t) or OG_RE2.search(t)
    return html.unescape(m.group(1)).strip() if m else ''


# ── 원장 ──────────────────────────────────────────────────────────────────
def load_ledger(path):
    try:
        d = json.load(open(path, encoding='utf-8'))
        if isinstance(d, dict) and d.get('laws'):
            return d
    except Exception:
        pass
    # data 브랜치 사본이 다른 기기의 '로컬 데이터' 커밋으로 빠졌을 수 있다.
    # 그때는 지금 공개된 원장에서 이어 간다(쌓아 둔 사례를 처음부터 다시 모으지 않는다).
    t = http_get(PUBLISHED_LEDGER, timeout=25)
    if t:
        try:
            d = json.loads(t)
            if isinstance(d, dict) and d.get('laws'):
                log(f'  공개 원장에서 이어서 시작(법 {len(d["laws"])}건)')
                return d
        except Exception as e:
            log('  공개 원장 읽기 실패', e)
    return dict(schema=SCHEMA, generated_at='', laws=[])


def load_statute_ids(data_dir):
    """렛츠로 법령 목록(data/archive/statutes.json, 5,632건)에서 법 이름 → 6자리 id 표를 만든다.
    렛츠로 statutes.html?law=<id>는 이 목록의 법령마다 현행 조문을 보여 준다.
    못 받으면 지난 회차 캐시를 쓰고, 그것도 없으면 빈 표로 두어 법령 링크를 원문 검색으로 보낸다."""
    cache_path = os.path.join(data_dir, 'db', 'law', 'statutes.json')
    rows, src = None, 'none'
    text = http_get(LAW_STATUTES_URL, timeout=25)
    if text and text.lstrip().startswith('['):
        try:
            rows = json.loads(text)
            old = None
            try:
                with open(cache_path, encoding='utf-8') as f:
                    old = json.load(f)
            except Exception:
                old = None
            if old != rows:   # 같으면 다시 쓰지 않는다(data 브랜치 쓸데없는 변경 방지)
                os.makedirs(os.path.dirname(cache_path), exist_ok=True)
                with open(cache_path, 'w', encoding='utf-8') as f:
                    json.dump(rows, f, ensure_ascii=False, separators=(',', ':'))
            src = 'live'
        except Exception as e:
            log('  law statutes parse failed', e)
            rows = None
    if rows is None:
        try:
            with open(cache_path, encoding='utf-8') as f:
                rows = json.load(f)
            src = 'cache:' + os.path.basename(cache_path)
        except Exception:
            rows = []
    STATUTE_BY_NAME.clear()
    for r in rows if isinstance(rows, list) else []:
        if not (isinstance(r, (list, tuple)) and len(r) >= 2):
            continue
        k, sid = norm(str(r[1])), str(r[0] or '')
        if not k or not sid:
            continue
        prev = STATUTE_BY_NAME.get(k)
        if prev and prev != sid:   # 같은 이름이 둘이면 어느 쪽인지 고르지 않는다
            STATUTE_BY_NAME[k] = ''
        elif k not in STATUTE_BY_NAME:
            STATUTE_BY_NAME[k] = sid
    return rows, src


def law_links(law):
    q = urllib.parse.quote(law)
    sid = STATUTE_BY_NAME.get(norm(law))
    return {
        'bills': LAW_SITE + 'bills.html?q=' + q,
        'cases': LAW_SITE + 'cases.html?t=prec&q=' + q,
        # statutes.html은 ?law=<id>만 읽는다(?q=는 무시하고 첫 법령이 열림).
        # 조문이 있는 법은 정식 id로 보내고, 목록에 없는 법은 국가법령정보센터 검색으로 보낸다.
        'statutes': (LAW_SITE + 'statutes.html?law=' + sid) if sid else (LAW_GO_KR_SEARCH + q),
    }


def law_name_of_bill(name):
    """'주택법 일부개정법률안' → '주택법' (색인에 있는 이름일 때만)."""
    n = (name or '').strip()
    for _ in range(2):
        n2 = BILL_SUFFIX.sub('', n).strip()
        n2 = re.sub(r'\s*등에\s*관한\s*법률안$', ' 등에 관한 법률', n2) if n2.endswith('법률안') else n2
        if n2 == n:
            break
        n = n2
    return n


def _bigrams(title):
    t = re.sub(r'[^가-힣0-9]', '', title or '')
    return {t[i:i + 2] for i in range(len(t) - 1)}


def _similar(a, b):
    x, y = _bigrams(a), _bigrams(b)
    return len(x & y) / len(x | y) if x and y else 0.0


def consolidate(cases):
    """같은 사건을 여러 언론사가 보도한 경우 하나로 묶고, 다른 보도 링크를 more에 남긴다."""
    out = []
    for c in cases:
        target = None
        for o in out:
            if _similar(o['title'], c['title']) >= 0.62:
                d1, d2 = o.get('date') or '', c.get('date') or ''
                if not d1 or not d2 or abs((dt.date.fromisoformat(min(d1, d2)) - dt.date.fromisoformat(max(d1, d2))).days) <= 14:
                    target = o
                    break
        if target is None:
            out.append(dict(c))
            continue
        if c.get('url') and c['url'] != target.get('url'):
            more = target.setdefault('more', [])
            if len(more) < 4 and all(m['url'] != c['url'] for m in more):
                more.append({'press': c.get('press') or '', 'url': c['url'],
                             'date': c.get('date') or '', 'title': c.get('title') or ''})
        if not target.get('snippet') and c.get('snippet'):
            target['snippet'] = c['snippet']
        if not target.get('penalty') and c.get('penalty'):
            target['penalty'] = c['penalty']
    return out


def reassign_ledger(ledger, alias, maxlen, laws_meta, alerts_by_law):
    """예전 회차가 여러 법에 동시에 넣어 둔 사례를 가장 긴 법 이름 하나로 옮긴다."""
    by_law = {l['law']: l for l in ledger.get('laws', [])}
    moved = 0
    for rec in list(ledger.get('laws', [])):
        for c in list(rec['cases']):
            best = match_laws((c.get('title') or '') + ' ' + (c.get('snippet') or ''), alias, maxlen)
            if not best or best[0] == rec['law'] or best[0] not in laws_meta:
                continue
            target = by_law.get(best[0])
            if target is None:
                meta = laws_meta[best[0]]
                target = {'law': best[0], 're_category': meta.get('re_category', ''),
                          'bills': meta.get('bills', 0), 'source': meta.get('_idx', 'index'),
                          'links': law_links(best[0]),
                          'recent_bills': alerts_by_law.get(best[0], [])[:2], 'cases': []}
                by_law[best[0]] = target
                ledger['laws'].append(target)
            if any(x['id'] == c['id'] for x in target['cases']):
                rec['cases'].remove(c)
                continue
            rec['cases'].remove(c)
            c['law'] = best[0]
            target['cases'].append(c)
            moved += 1
    return moved


def merge_cases(ledger, new_cases, laws_meta, alerts_by_law, today, alias=None, maxlen=0):
    by_law = {l['law']: l for l in ledger.get('laws', [])}
    added = 0
    for case in new_cases:
        law = case['law']
        rec = by_law.get(law)
        meta = laws_meta.get(law, {})
        if rec is None:
            rec = {'law': law, 're_category': meta.get('re_category', ''),
                   'bills': meta.get('bills', 0), 'source': meta.get('_idx', 'index'),
                   'links': law_links(law),
                   'recent_bills': alerts_by_law.get(law, [])[:2], 'cases': []}
            by_law[law] = rec
        else:   # 색인 쪽 법안 수·분류가 갱신되면 원장도 맞춘다
            rec['bills'] = meta.get('bills', rec.get('bills') or 0)
            rec['re_category'] = meta.get('re_category') or rec.get('re_category', '')
            rec['source'] = meta.get('_idx', rec.get('source') or 'index')
        # 같은 사건을 여러 언론사·다른 주소로 중복 저장하지 않는다(제목 기준).
        key = norm(case['title'])[:90]
        twin = next((c for c in rec['cases'] if c['id'] == case['id'] or norm(c['title'])[:90] == key), None)
        if twin is not None:
            twin['last_seen'] = case['first_seen']
            if case.get('snippet') and not twin.get('snippet'):
                twin['snippet'] = case['snippet']
            if case.get('penalty') and not twin.get('penalty'):
                twin['penalty'] = case['penalty']
            continue
        rec['cases'].append(case)
        added += 1

    cutoff = (NOW - dt.timedelta(days=DROP_AFTER_DAYS)).date().isoformat()
    out = []
    for rec in by_law.values():
        meta = laws_meta.get(rec['law'], {})
        rec['bills'] = meta.get('bills', rec.get('bills') or 0)
        rec['re_category'] = meta.get('re_category') or rec.get('re_category', '')
        rec['source'] = meta.get('_idx', rec.get('source') or 'index')
        rec['links'] = law_links(rec['law'])
        rec['recent_bills'] = alerts_by_law.get(rec['law'], rec.get('recent_bills') or [])[:2]
        cases = [c for c in rec['cases'] if not c.get('date') or c['date'] >= cutoff]
        # 지난 회차에 들어간 줄 중 지금 기준으로 사례가 아닌 것(상담·해설·정책 기사)을 덜어 낸다.
        clean_cases = []
        for c in cases:
            ok, kind = classify((c.get('title') or '') + ' ' + (c.get('snippet') or ''))
            if not ok or NOT_CASE_PRESS.search(c.get('press') or ''):
                continue
            # 제목·요약에 그 법 이름이 실제로 있는지 다시 본다(‘관세법인’ 같은 오탐·색인 변경 반영).
            if alias and match_laws((c.get('title') or '') + ' ' + (c.get('snippet') or ''), alias, maxlen) != [rec['law']]:
                continue
            c['kind'] = kind
            c['press'] = press_label(c.get('press') or '')
            clean_cases.append(c)
        clean_cases.sort(key=lambda c: (c.get('date') or '', c.get('first_seen') or ''), reverse=True)
        rec['cases'] = consolidate(clean_cases)[:MAX_CASES_PER_LAW]
        if rec['cases']:
            rec['latest'] = rec['cases'][0].get('date') or ''
            out.append(rec)
    out.sort(key=lambda r: (-len(r['cases']), -(int(r.get('bills') or 0)), r['law']))
    ledger['laws'] = out
    ledger['schema'] = SCHEMA
    ledger['generated_at'] = NOW.isoformat(timespec='seconds')
    ledger['note'] = ('렛츠로 law_case_keywords.json의 법 이름으로 실제 처벌·판결·수사·단속 기사를 묶은 원장. '
                      '렛츠뉴스·렛츠로·렛츠에셋이 https://pyw31337.github.io/news/data/law_cases.json 으로 읽는다.')
    ledger['source'] = {'keywords': LAW_KEYWORDS_URL, 'alerts': LAW_ALERTS_URL, 'statutes': LAW_STATUTES_URL}
    ledger['counts'] = {'laws': len(out), 'cases': sum(len(r['cases']) for r in out)}
    return added


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('data', nargs='?', default='data')
    ap.add_argument('--budget', type=int, default=int(os.environ.get('LAW_CASES_BUDGET') or 10))
    ap.add_argument('--pool-days', type=int, default=3)
    ap.add_argument('--og', type=int, default=int(os.environ.get('LAW_CASES_OG') or 12))
    ap.add_argument('--rebuild', action='store_true', help='상태(회전 위치)를 무시하고 처음부터 훑는다')
    ap.add_argument('--law', default='', help='이 법 하나만 검색한다(수동 확인용)')
    ap.add_argument('--reassign', action='store_true', help='원장의 사례를 제목 기준으로 가장 맞는 법 하나로 다시 배정한다')
    args = ap.parse_args()

    data = args.data
    os.makedirs(os.path.join(data, 'db', 'law'), exist_ok=True)
    out_path = os.path.join(data, 'law_cases.json')
    state_path = os.path.join(data, 'db', 'law', 'state.json')
    diag_path = os.path.join(data, 'diag_law_cases.json')

    kw, kw_src = load_source(LAW_KEYWORDS_URL, os.path.join(data, 'db', 'law', 'law_case_keywords.json'), data)
    st_rows, st_src = load_statute_ids(data)
    log(f'렛츠로 법령 목록 {len(STATUTE_BY_NAME)}건 {st_src}')
    alerts, al_src = ({}, 'none')
    try:
        alerts, al_src = load_source(LAW_ALERTS_URL, os.path.join(data, 'db', 'law', 'new_laws_alerts.json'), data)
    except SystemExit:
        alerts = {'items': []}
    laws, by_name, dropped = [], {}, 0
    for l in kw.get('laws') or []:
        name = clean_law_name(l.get('law'))
        if not name:
            dropped += 1
            continue
        # '주택법'·'주택법중'처럼 같은 법으로 정리되는 항목은 하나로 합친다(법안 수는 큰 쪽).
        prev = by_name.get(name)
        if prev is None:
            prev = dict(l, _name=name, _idx='index')
            by_name[name] = prev
            laws.append(prev)
        else:
            prev['bills'] = max(int(prev.get('bills') or 0), int(l.get('bills') or 0))
            prev['keywords'] = list(dict.fromkeys((prev.get('keywords') or []) + (l.get('keywords') or [])))
            if not prev.get('re_category') and l.get('re_category'):
                prev['re_category'] = l['re_category']
    laws_meta = dict(by_name)
    # 색인에 없는 기본 법령 보탬(법안 기록은 없지만 위반 사건이 잦은 법)
    for name, cat in SUPPLEMENT_LAWS:
        if name in laws_meta:
            continue
        l = dict(law=name, bills=0, re_category=cat, keywords=[], penalty_terms=[],
                 case_count=0, _name=name, _idx='supplement')
        laws.append(l)
        laws_meta[name] = l
    log(f'법 이름 정리: {len(laws)}건 사용(보탬 {len(SUPPLEMENT_LAWS)}건 포함), 조각 {dropped}건 제외')
    alias = build_alias_index(laws)
    maxlen = max((len(a) for a in alias), default=20)
    log(f'법 색인 {len(laws)}건 · 이름 {len(alias)}개 · 출처 {kw_src} · 법안 {len(alerts.get("items") or [])}건 {al_src}')

    # 최근 법안 → 법 이름 (화면에서 '최근 발의·처리'로 보여준다)
    alerts_by_law = defaultdict(list)
    for it in alerts.get('items') or []:
        name = law_name_of_bill(it.get('name') or it.get('prom_law') or '')
        if name in laws_meta and name != '*' and len(alerts_by_law[name]) < 4:
            alerts_by_law[name].append({
                'no': it.get('no'), 'name': it.get('name'), 'propose_dt': it.get('propose_dt') or '',
                'proc_result': it.get('proc_result') or '', 'proc_dt': it.get('proc_dt') or '',
                'prom_dt': it.get('prom_dt') or '', 'effective_dt': it.get('effective_dt') or '',
                'link': it.get('link') or '',
            })

    # ── 1. 이미 모아 둔 기사 풀에서 찾기 (네트워크 없음)
    pool = pool_articles(data, args.pool_days)
    found, scanned = [], 0
    for a in pool:
        text = (a['title'] or '') + ' ' + (a.get('snippet') or '')
        ok, _ = classify(text)
        if not ok:
            continue
        scanned += 1
        for law in match_laws(text, alias, maxlen):
            case = make_case(a['title'], a['press'], a['url'], a['date'], a.get('snippet') or '', law, 'pool')
            if case:
                found.append(case)
    log(f'기사 풀 {len(pool)}건 중 사례 표현 {scanned}건 → {len(found)}건')

    # ── 2. 공개 뉴스 검색 (법을 돌아가며)
    try:
        state = json.load(open(state_path, encoding='utf-8'))
    except Exception:
        state = {}
    state.setdefault('queried', {})
    state.setdefault('round', {})
    state.setdefault('cursor', 0)
    if args.rebuild:
        state = {'queried': {}, 'round': {}, 'cursor': 0}

    keys = (os.environ.get('NAVER_CLIENT_ID', ''), os.environ.get('NAVER_CLIENT_SECRET', ''))
    # --budget 은 '이번 회차에 볼 법의 수'. 법마다 검색어 2~3개를 부를 수 있어 호출 상한을 따로 둔다.
    budget = {'left': min(args.budget * 3, 120), 'calls': 0, 'fail': 0, 'stop': ''}
    today = NOW.date().isoformat()
    fresh = (NOW - dt.timedelta(days=REQUERY_DAYS)).date().isoformat()

    # 우선순위: 최근 법안이 있는 법 → 법안 수 많은 법 → 나머지. '…법안'(발의만 된 안)은 뒤로.
    def prio(l):
        return (0 if l['_name'] in alerts_by_law else (1 if l.get('_idx') == 'supplement' else 2),
                1 if l['_name'].endswith('법안') else 0,
                -int(l.get('bills') or 0), l['_name'])

    queue = sorted(laws, key=prio)
    if args.law:
        queue = [l for l in queue if l['_name'] == args.law] or []
        budget['left'] = max(args.budget, 4)
    picked = []
    for l in queue:
        if len(picked) >= (1 if args.law else args.budget):
            break
        if state['queried'].get(l['_name'], '') >= fresh and not args.law:
            continue
        picked.append(l)

    net_found = []
    TEMPLATES = ('위반', '처벌', '판결', '기소', '벌금', '송치')
    for l in picked:
        if budget['left'] <= 0:
            break
        law = l['_name']
        got = 0
        r = int(state['round'].get(law, 0))
        # 긴 법 이름은 뉴스에서 줄여 부르므로 줄임말이 있으면 그걸로 검색한다.
        terms = [law] + list(ABBREV.get(law, []))
        base = law if len(norm(law)) <= 16 else (terms[1] if len(terms) > 1 else law)
        for k in range(2):          # 회차마다 다른 검색어 두 개 — 한 번에 다 부르지 않는다
            if budget['left'] <= 0:
                break
            q = f'"{base}" {TEMPLATES[(r + k) % len(TEMPLATES)]}'
            items = naver_news(q, 20, keys, budget)
            if not items:           # 네이버 키가 없거나 결과가 비면 구글 뉴스 RSS로
                items = google_news(q, 40, budget)
            for it in items:
                text = (it['title'] or '') + ' ' + (it.get('snippet') or '')
                ok, _ = classify(text)
                if not ok:
                    continue
                for m in match_laws(text, alias, maxlen):
                    case = make_case(it['title'], it['press'], it['url'], it['date'], it.get('snippet') or '', m, 'search')
                    if case:
                        net_found.append(case)
                        got += 1
            if got:
                break          # 첫 검색어로 사례가 나왔으면 두 번째는 부르지 않는다
            time.sleep(0.4)
        if not got and keys[0] and budget['left'] > 0:
            # 네이버(최신순 20건)에 없던 사건은 구글 뉴스 RSS(최대 100건)에서 한 번 더 찾는다.
            for it in google_news(f'"{base}" ' + TEMPLATES[r % len(TEMPLATES)], 40, budget):
                text = (it['title'] or '') + ' ' + (it.get('snippet') or '')
                ok, _ = classify(text)
                if not ok:
                    continue
                for m in match_laws(text, alias, maxlen):
                    case = make_case(it['title'], it['press'], it['url'], it['date'], '', m, 'search')
                    if case:
                        net_found.append(case)
                        got += 1
        state['round'][law] = r + 1 if got else r + 2
        state['queried'][law] = today
    log(f'검색 {budget["calls"]}회 · 법 {len(picked)}개 → {len(net_found)}건' + (f' · 중단 {budget["stop"]}' if budget['stop'] else ''))

    ledger = load_ledger(out_path)
    if args.reassign and ledger.get('laws'):
        log(f'사례 재배정 {reassign_ledger(ledger, alias, maxlen, laws_meta, alerts_by_law)}건')
    known = {c['url'] for r in ledger.get('laws', []) for c in r['cases']}
    new = {}
    for c in net_found + found:      # 검색(요약·원문주소 있음)을 먼저, 풀을 뒤에
        if c['url'] in known:
            continue
        key = (c['law'], norm(c['title'])[:90])
        if key in new:
            if c.get('snippet') and not new[key].get('snippet'):
                new[key]['snippet'] = c['snippet']
            continue
        new[key] = c
    new = {c['url']: c for c in new.values()}
    log(f'새 사례 {len(new)}건')

    # ── 3. 요약이 빈 새 기사는 원문 og:description (robots 준수·회차 상한)
    og_budget = {'left': args.og, 'calls': 0}
    empty = [c for c in new.values() if not c.get('snippet')]
    empty.sort(key=lambda c: (c.get('date') or ''), reverse=True)
    for c in empty:
        if og_budget['left'] <= 0:
            break
        d = og_description(c['url'], og_budget)
        if d:
            c['snippet'] = split_snippet(d, c['law'])

    added = merge_cases(ledger, list(new.values()), laws_meta, alerts_by_law, today, alias, maxlen)
    for r in ledger['laws']:
        for c in r['cases']:
            if c.get('snippet') and len(c['snippet']) > 240:
                c['snippet'] = c['snippet'][:240]
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(ledger, f, ensure_ascii=False, separators=(',', ':'))
    state['cursor'] = (state.get('cursor', 0) + len(picked)) % max(len(queue), 1)
    state['updated'] = NOW.isoformat(timespec='seconds')
    json.dump(state, open(state_path, 'w', encoding='utf-8'), ensure_ascii=False)

    diag = dict(at=NOW.isoformat(timespec='seconds'), index=laws_meta and len(laws), index_src=kw_src,
                pool=len(pool), pool_matched=len(found), search=budget, laws_searched=len(picked),
                found=len(net_found), new=len(new), added=added, og=og_budget['calls'],
                total_laws=ledger['counts']['laws'], total_cases=ledger['counts']['cases'],
                by_kind=dict(Counter(c['kind'] for r in ledger['laws'] for c in r['cases'])),
                size=os.path.getsize(out_path))
    json.dump(diag, open(diag_path, 'w', encoding='utf-8'), ensure_ascii=False)
    print('law_cases', json.dumps(diag, ensure_ascii=False))


if __name__ == '__main__':
    main()
