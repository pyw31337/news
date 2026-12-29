#!/usr/bin/env python3
"""NewsBoard 수집·분석 파이프라인 (GitHub Actions에서 1시간마다 실행)
소스: 네이버 뉴스 언론사별 랭킹(많이 본/댓글 많은), Google 뉴스 RSS(주요·섹션), Google 트렌드 KR RSS,
엔티티 타임라인: Google 뉴스 검색 RSS + 누적 아카이브, 프로필: 한국어 위키백과 REST 요약"""
import re, json, html, os, datetime as dt, urllib.request, urllib.parse, email.utils, collections, math, time
from concurrent.futures import ThreadPoolExecutor
from kiwipiepy import Kiwi
from entity_media import enrich as enrich_entity_media
from identity_conflict import identity_conflict
from reporters import collect as collect_reporters
from section_rows import build_section_rows, cluster_image_maps
from image_hires import article_image_candidates

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST)
ROOT = os.path.join(os.path.dirname(__file__), '..', 'data')

UA = {'User-Agent': 'Mozilla/5.0 (NewsBoard; +https://pyw31337.github.io/news/)', 'Accept-Language': 'ko-KR,ko;q=0.9,en;q=0.7'}
kiwi = Kiwi()


import atexit as _ax, collections as _co, urllib.parse as _up
DIAG = {'ok': _co.Counter(), 'fail': _co.Counter(), 'expected_missing': _co.Counter(), 'errors': []}
def _dhost(u): return _up.urlsplit(u).netloc
_DDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data')
def _dsave():
    try:
        os.makedirs(_DDIR, exist_ok=True)
        json.dump(dict(step='collect', at=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(), ok=DIAG['ok'], fail=DIAG['fail'], expected_missing=DIAG['expected_missing'], errors=DIAG['errors'][-40:]),
                  open(os.path.join(_DDIR, 'diag_collect.json'), 'w'), ensure_ascii=False)
    except Exception as e: print('diag', e)
_ax.register(_dsave)

def get(url, enc=None, timeout=20, tries=3):
    for i in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout)
            b = r.read()
            if not enc:
                m = re.search(rb'charset=["\']?([\w-]+)', b[:3000]); enc = m.group(1).decode() if m else 'utf-8'
            DIAG['ok'][_dhost(url)] += 1; return b.decode(enc, 'replace')
        except Exception as e:
            err = e
            # A missing Wikipedia page is normal for an entity candidate, not a
            # collection outage. Keep it visible as a separate metric without
            # degrading the entire news run.
            if (_dhost(url) == 'ko.wikipedia.org'
                    and _up.urlsplit(url).path.startswith('/api/rest_v1/page/summary/')
                    and getattr(e, 'code', 0) == 404):
                DIAG['expected_missing'][_dhost(url)] += 1
                return ''
            if getattr(e, 'code', 0) == 404: break
            time.sleep(4 * (i + 1) if getattr(e, 'code', 0) == 429 else 1)
    DIAG['fail'][_dhost(url)] += 1; DIAG['errors'].append(dict(t=time.strftime('%H:%M:%S', time.gmtime(time.time() + 32400)), host=_dhost(url), path=_up.urlsplit(url).path[:60], err=str(err)[:120])); print('fail', url[:120], err); return ''

# 기자 프로필은 보조 정보다. 포털 응답이 늦어도 메인 뉴스 수집을 기다리게 하지 않는다.
def reporter_get(url, enc='utf-8', timeout=8):
    # 프로필은 보조 정보지만, 5초 단발 요청은 GitHub 러너에서 네이버 기사 카드가
    # 전부 비는 원인이 됐다. 짧은 재시도 한 번만 허용해 메인 수집을 지연시키지 않는다.
    err = None
    for attempt in range(2):
        try:
            headers = dict(UA, Referer='https://news.naver.com/')
            r = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)
            b = r.read()
            DIAG['ok'][_dhost(url)] += 1
            return b.decode(enc or 'utf-8', 'replace')
        except Exception as e:
            err = e
            if attempt == 0:
                time.sleep(.6)
    DIAG['fail'][_dhost(url)] += 1
    DIAG['errors'].append(dict(t=time.strftime('%H:%M:%S', time.gmtime(time.time() + 32400)), host=_dhost(url), path=_up.urlsplit(url).path[:60], err=('reporter: ' + str(err))[:120]))
    print('reporter fail', url[:100], str(err)[:80])
    return ''

def un(s):
    s = re.sub(r'<!\[CDATA\[(.*?)\]\]>', r'\1', s or '', flags=re.S)
    return html.unescape(re.sub(r'<[^>]+>', '', html.unescape(s))).strip()

STOP = set('속보 단독 종합 영상 사진 포토 오늘 내일 어제 이번 지난 올해 내년 관련 논란 가능 정부 기자 뉴스 대한 위해 이후 결과 상황 공개 발표 확인 사실 문제 우리 국내 최근 전망 이유 계획 진행 예정 경우 모습 시간 직접 첫 가운데 뒤 전 후 중 등 것 수 명 개 년 월 일 원 억 조 만 위 씨 측 곳 말 때 번 건 날 분 회 차 앞 속 간 내 외 대 이 그 저 더 또 왜 다 한 두 세 글 화 독자 종목 인터뷰 칼럼 사설 시론 기고'.split())

def nouns(text):
    toks = kiwi.tokenize(text)
    out, i = [], 0
    while i < len(toks):
        t = toks[i]
        if t.tag in ('NNP', 'NNG', 'SL', 'SH'):
            form, end, tags = t.form, t.start + t.len, {t.tag}
            j = i + 1
            while j < len(toks) and toks[j].start == end and toks[j].tag in ('NNP', 'NNG', 'SL', 'SN', 'XSN'):
                form += toks[j].form; end += toks[j].len; tags.add(toks[j].tag); j += 1
            if len(form) >= 2 and form not in STOP and not form.isdigit():
                out.append((form, 'NNP' in tags or 'SL' in tags))
            i = j
        else:
            i += 1
    return out

# ---------- 1. 수집 ----------
def naver_ranking(kind):
    url = 'https://news.naver.com/main/ranking/%s.naver' % kind
    t = get(url, 'euc-kr')
    arts = []
    for box in re.findall(r'<div class="rankingnews_box">(.*?)</ul>', t, re.S):
        press = un((re.search(r'rankingnews_name">(.*?)<', box) or [None, ''])[1])
        for li in re.findall(r'<li>(.*?)</li>', box, re.S):
            m = re.search(r'href="(https://n\.news\.naver\.com/article/[^"?]+)[^"]*" class="list_title[^>]*>(.*?)</a>', li, re.S)
            if not m: continue
            rk = int((re.search(r'list_ranking_num">(\d+)', li) or [0, 5])[1])
            img = re.search(r'<img src="([^"]+)"', li)
            arts.append(dict(src='naver_' + kind, title=un(m.group(2)), url=m.group(1), press=press, rank=rk,
                             img=img.group(1) if img else ''))
    return arts

NAVER_SECTIONS = [('100', '정치'), ('101', '경제'), ('102', '사회'), ('103', '문화'), ('104', '세계'), ('105', 'IT·과학')]

def naver_section(sid, label):
    """네이버 뉴스 섹션 헤드라인(분야별 최신 주요 기사). 제목·링크·언론사·썸네일만 읽는다."""
    t = get('https://news.naver.com/section/%s' % sid, 'utf-8', 15)
    arts, seen = [], set()
    for li in (t or '').split('<li class="sa_item')[1:]:   # 항목 안에 중첩 li가 있어 구분자로 나눈다
        m = re.search(r'href="https://n\.news\.naver\.com/mnews/article/(\d+/\d+)[^"]*" class="sa_text_title[^>]*>.*?<strong class="sa_text_strong">(.*?)</strong>', li, re.S)
        if not m or m.group(1) in seen: continue
        seen.add(m.group(1))
        press = un((re.search(r'class="sa_text_press">(.*?)<', li, re.S) or [0, ''])[1])
        img = (re.search(r'<img[^>]+data-src="([^"]+)"', li) or [0, ''])[1]
        arts.append(dict(src='naver_section', section=label, title=un(m.group(2)), url='https://n.news.naver.com/article/' + m.group(1),
                         press=press, img=html.unescape(img).split('?')[0] if img else '', related=1))
    return arts

def gnews(url, label):
    t = get(url, 'utf-8'); arts = []
    for it in re.findall(r'<item>(.*?)</item>', t, re.S):
        title = un((re.search(r'<title>(.*?)</title>', it, re.S) or [0, ''])[1])
        press = un((re.search(r'<source[^>]*>(.*?)</source>', it) or [0, ''])[1])
        if press and title.endswith(' - ' + press): title = title[: -len(press) - 3]
        link = un((re.search(r'<link>(.*?)</link>', it) or [0, ''])[1])
        pd = (re.search(r'<pubDate>(.*?)</pubDate>', it) or [0, ''])[1]
        desc = html.unescape((re.search(r'<description>(.*?)</description>', it, re.S) or [0, ''])[1])
        # RSS 기사에 포함된 대표 이미지가 있으면 라이브 섹션 카드에도 보존한다.
        media = re.search(r'<(?:media:content|media:thumbnail|enclosure)[^>]+(?:url|href)=["\']([^"\']+)', it, re.I)
        img = html.unescape(media.group(1)) if media else ''
        related = len(re.findall(r'<li>', desc)) or 1
        try: ts = email.utils.parsedate_to_datetime(pd).astimezone(KST).isoformat()
        except Exception: ts = ''
        arts.append(dict(src='google', section=label, title=title, url=link, press=press, time=ts, related=related, img=img))
    return arts

GN = 'https://news.google.com/rss%s?hl=ko&gl=KR&ceid=KR:ko'
def gquery(q): return 'https://news.google.com/rss/search?q=' + urllib.parse.quote(q) + '&hl=ko&gl=KR&ceid=KR:ko'
def section_url(path): return path if path.startswith('http') else GN % path
SECTIONS = {'주요': '', '정치': '/headlines/section/topic/NATION', '경제': '/headlines/section/topic/BUSINESS',
            '세계': '/headlines/section/topic/WORLD', 'IT·과학': '/headlines/section/topic/TECHNOLOGY',
            '과학': gquery('과학 연구 OR 우주 OR 연구개발'), '건강': gquery('건강 OR 의료 OR 질병'),
            '환경': gquery('기후 OR 환경 OR 탄소'), '문화': gquery('문화 OR 전시 OR 공연 OR 출판'),
            '연예': '/headlines/section/topic/ENTERTAINMENT', '스포츠': '/headlines/section/topic/SPORTS'}

def trends():
    t = get('https://trends.google.com/trending/rss?geo=KR', 'utf-8'); out = []
    for it in re.findall(r'<item>(.*?)</item>', t, re.S):
        kw = un(re.search(r'<title>(.*?)</title>', it).group(1))
        tr = un((re.search(r'approx_traffic>(.*?)<', it) or [0, ''])[1])
        news = [dict(title=un(a), url=un(b)) for a, b in re.findall(r'news_item_title>(.*?)</ht:news_item_title>.*?news_item_url>(.*?)</ht:news_item_url>', it, re.S)]
        pic = un((re.search(r'<ht:picture>(.*?)</ht:picture>', it) or [0, ''])[1])
        out.append(dict(keyword=kw, traffic=tr, traffic_n=int(re.sub(r'\D', '', tr) or 0), news=news, img=pic))
    return out

def daum_section(path, label):
    url = 'https://news.daum.net%s' % path
    t = ''
    for _try in range(3):   # 러너에서 간헐적으로 빈 응답이 와 한 회차가 통째로 0건이 되던 문제 — 빈 응답은 쉬었다 다시 받는다
        # 재시도는 이 바깥 3회 루프가 맡는다. get()의 기본 재시도(3회)까지 겹치면 9번×15초를 기다려
        # 사이트가 통째로 막힌 회차에 약 2분 30초를 쓴다(26회 중 4회).
        t = get(url, 'utf-8', 15, tries=1)
        if t and 'v.daum.net/v/' in t: break
        time.sleep(2 * (_try + 1))
    if not t: return []
    arts, seen = [], set()
    matches = re.findall(r'<a[^>]+href="(https://v\.daum\.net/v/\d+)"[^>]*>(.*?)</a>', t, re.S)
    for link, inner in matches:
        if link in seen: continue
        m_tit = re.search(r'class="tit_txt">([^<]+)</strong>', inner) or re.search(r'>([^<]{10,})<', inner)
        if not m_tit: continue
        title = un(m_tit.group(1))
        m_press = re.search(r'class="txt_info">([^<]+)</span>', inner)
        press = un(m_press.group(1)) if m_press else '다음뉴스'
        m_img = re.search(r'src="([^"]+)"|fname=([^&"]+)', inner)
        img = ''
        if m_img:
            img = m_img.group(2) or m_img.group(1)
            img = urllib.parse.unquote(img)
            if img.startswith('//'): img = 'https:' + img
        seen.add(link)
        arts.append(dict(src='daum', section=label, title=title, url=link, press=press, img=img, related=1))
    return arts

DAUM_SECTIONS = [
    ('', '주요'),
    ('/news/politics', '정치'),
    ('/news/economy', '경제'),
    ('/news/society', '사회'),
    ('/news/culture', '문화'),
    ('/news/tech', 'IT·과학'),
    ('/news/climate', '환경'),
    ('/news/world', '세계')
]

MEDIA_RSS = [
    # (언론사, 공식 RSS 주소, 분야) — 제목·링크·시각·대표 사진만 읽고 본문은 가져오지 않는다
    ('연합뉴스', 'https://www.yna.co.kr/rss/news.xml', '주요'),
    ('연합뉴스', 'https://www.yna.co.kr/rss/politics.xml', '정치'),
    ('연합뉴스', 'https://www.yna.co.kr/rss/economy.xml', '경제'),
    ('연합뉴스', 'https://www.yna.co.kr/rss/society.xml', '사회'),
    ('연합뉴스', 'https://www.yna.co.kr/rss/international.xml', '세계'),
    ('연합뉴스', 'https://www.yna.co.kr/rss/culture.xml', '문화'),
    ('연합뉴스', 'https://www.yna.co.kr/rss/entertainment.xml', '연예'),
    ('연합뉴스', 'https://www.yna.co.kr/rss/sports.xml', '스포츠'),
    ('연합뉴스', 'https://www.yna.co.kr/rss/industry.xml', '경제'),
    ('연합뉴스TV', 'https://www.yonhapnewstv.co.kr/browse/feed/', '주요'),
    ('뉴시스', 'https://www.newsis.com/RSS/sokbo.xml', '주요'),
    ('SBS뉴스', 'https://news.sbs.co.kr/news/SectionRssFeed.do?sectionId=01&plink=RSSREADER', '정치'),
    ('SBS뉴스', 'https://news.sbs.co.kr/news/SectionRssFeed.do?sectionId=02&plink=RSSREADER', '경제'),
    ('JTBC', 'https://fs.jtbc.co.kr/RSS/newsflash.xml', '주요'),
    ('JTBC', 'https://fs.jtbc.co.kr/RSS/politics.xml', '정치'),
    ('조선일보', 'https://www.chosun.com/arc/outboundfeeds/rss/?outputType=xml', '주요'),
    ('동아일보', 'https://rss.donga.com/total.xml', '주요'),
    ('한겨레', 'https://www.hani.co.kr/rss/', '주요'),
    ('한겨레', 'https://www.hani.co.kr/rss/politics/', '정치'),
    ('경향신문', 'https://www.khan.co.kr/rss/rssdata/total_news.xml', '주요'),
    ('경향신문', 'https://www.khan.co.kr/rss/rssdata/politic_news.xml', '정치'),
    ('세계일보', 'https://www.segye.com/Articles/RSSList/segye_recent.xml', '주요'),
    ('국민일보', 'https://www.kmib.co.kr/rss/data/kmibRssAll.xml', '주요'),
    ('오마이뉴스', 'http://rss.ohmynews.com/rss/ohmynews.xml', '주요'),
    ('프레시안', 'https://www.pressian.com/api/v3/site/rss/news', '주요'),
    ('매일경제', 'https://www.mk.co.kr/rss/40300001/', '경제'),
    ('매일경제', 'https://www.mk.co.kr/rss/30200030/', '정치'),
    ('매일경제', 'https://www.mk.co.kr/rss/50400012/', '사회'),
    ('한국경제', 'https://www.hankyung.com/feed/all-news', '경제'),
    ('한국경제', 'https://www.hankyung.com/feed/economy', '경제'),
    ('머니투데이', 'https://rss.mt.co.kr/mt_news.xml', '경제'),
    ('아시아경제', 'https://www.asiae.co.kr/rss/all.htm', '경제'),
    ('전자신문', 'https://rss.etnews.com/Section901.xml', 'IT·과학'),
]

def media_rss(press_name, url, label):
    t = get(url, 'utf-8', 12)
    if not t: return []
    arts = []
    for it in re.findall(r'<item>(.*?)</item>', t, re.S):
        title = un((re.search(r'<title>(.*?)</title>', it, re.S) or [0, ''])[1])
        link = un((re.search(r'<link>(.*?)</link>', it) or [0, ''])[1])
        if not title or not link: continue
        img = ''
        m_enc = re.search(r'url=["\']([^"\']+\.(?:jpg|png|webp|jpeg)[^"\']*)', it, re.I)
        if m_enc: img = un(m_enc.group(1))
        pd = (re.search(r'<pubDate>(.*?)</pubDate>', it) or [0, ''])[1]
        try: ts = email.utils.parsedate_to_datetime(pd).astimezone(KST).isoformat()
        except Exception: ts = ''
        arts.append(dict(src='rss', section=label, title=title, url=link, press=press_name, img=img, time=ts, related=1))
    return arts

def portal_name(src):
    if src.startswith('naver'): return '네이버'
    if src.startswith('daum'): return '다음'
    if src.startswith('rss'): return '언론사RSS'
    return '구글뉴스'

with ThreadPoolExecutor(12) as ex:
    fr_nv = [ex.submit(naver_ranking, 'popularDay'), ex.submit(naver_ranking, 'popularMemo')]
    fr_tr = ex.submit(trends)
    fr_gn = [ex.submit(gnews, section_url(p), k) for k, p in SECTIONS.items()]
    # 다음은 26회 중 4회꼴로 사이트 전체가 시간 초과다 — 그 회차엔 8개 섹션이 모두 0건이다.
    # 주요 페이지 하나를 먼저 보고, 그 응답이 비면 이번 회차의 다른 섹션은 부르지 않는다
    # (실패 기록 24건·대기 150여 초 → 3건·약 50초).
    dm = daum_section(*DAUM_SECTIONS[0])
    fr_dm = [ex.submit(daum_section, p, k) for p, k in DAUM_SECTIONS[1:]] if dm else []
    fr_rss = [ex.submit(media_rss, name, u, k) for name, u, k in MEDIA_RSS]
    fr_nvs = [ex.submit(naver_section, sid, k) for sid, k in NAVER_SECTIONS]

    nv_pop, nv_memo = fr_nv[0].result(), fr_nv[1].result()
    tr = fr_tr.result()
    gn = [a for f in fr_gn for a in f.result()]
    dm += [a for f in fr_dm for a in f.result()]
    _mr_seen, mr = set(), []
    for f in fr_rss:   # 분야 피드끼리 겹치는 같은 기사(같은 링크)는 한 번만 센다
        for a in f.result():
            if a['url'] in _mr_seen: continue
            _mr_seen.add(a['url']); mr.append(a)
    nvs = [a for f in fr_nvs for a in f.result()]

print('naver', len(nv_pop), len(nv_memo), 'naver_section', len(nvs), 'daum', len(dm), 'rss', len(mr), 'google', len(gn), 'trends', len(tr))

# ---------- 2. 분석: 명사/개체 추출 + 이슈 클러스터링 ----------
arts = nv_pop + nv_memo + nvs + dm + mr + gn
for a in arts:
    ns = nouns(a['title']); a['nouns'] = list(dict.fromkeys(n for n, _ in ns)); a['proper'] = list(dict.fromkeys(n for n, p in ns if p))
    if a['src'] == 'naver_popularDay': a['w'] = 6 - min(a.get('rank', 5), 5) + 1
    elif a['src'] == 'naver_popularMemo': a['w'] = (6 - min(a.get('rank', 5), 5)) * 0.8 + 1
    elif a['src'] == 'naver_section': a['w'] = 2.4
    elif a['src'] == 'daum': a['w'] = 3.0
    elif a['src'] == 'rss': a['w'] = 2.2
    else: a['w'] = 1.5 + math.log1p(a.get('related', 1)) * 1.5

df = collections.Counter(n for a in arts for n in set(a['nouns']))
N = len(arts)
def vec(a): return {n: math.log(N / df[n]) * (1.6 if n in a['proper'] else 1) for n in a['nouns'] if df[n] < N * 0.2}
for a in arts: a['v'] = vec(a)
def sim(u, v):
    k = set(u) & set(v)
    if not k: return 0
    return sum(u[x] * v[x] for x in k) / (math.sqrt(sum(x * x for x in u.values())) * math.sqrt(sum(x * x for x in v.values())) + 1e-9)

clusters = []
_cl_idx = collections.defaultdict(set)   # 명사 → 그 명사가 들어간 군집 번호 (공통 명사가 없으면 유사도 0이라 비교 생략)
for a in sorted(arts, key=lambda a: -a['w']):
    best, bs = None, 0
    cand = set()
    for n in a['v']: cand |= _cl_idx[n]
    for ci in sorted(cand):
        c = clusters[ci]
        s = max(sim(a['v'], b['v']) for b in c['arts'][:8])
        if s > bs: best, bs, bi = c, s, ci
    if best and bs >= 0.34:
        best['arts'].append(a)
        if len(best['arts']) <= 8:
            for n in a['v']: _cl_idx[n].add(bi)
    else:
        clusters.append({'arts': [a]})
        for n in a['v']: _cl_idx[n].add(len(clusters) - 1)

# 원출처·정정·전재: 통신사 기사를 받아쓴 전재는 독립 보도가 아니다. 제목에 통신사명이
# 있거나 언론사가 통신사면 원출처를 통신사로 보고, 같은 원출처·같은 제목은 한 건으로 센다.
WIRE = ('연합뉴스', '뉴시스', '뉴스1')
def origin_press(a):
    return next((w for w in WIRE if w in (a.get('title') or '') or a.get('press') == w), a.get('press') or '')
def is_correction(a):
    return bool(re.search(r'\[(정정|바로잡습니다|수정)\]|정정합니다|바로잡습니다', a.get('title') or ''))
def norm_title(t):
    t = re.sub(r'연합뉴스|뉴시스|뉴스1', '', t or '')
    return re.sub(r'[^0-9a-z가-힣]', '', t.lower())
for a in arts:
    a['origin'] = origin_press(a); a['correction'] = is_correction(a)
trend_kw = {t['keyword']: t for t in tr}
for c in clusters:
    A = c['arts']
    best = {}
    for a in A:
        k = (a.get('origin') or a.get('press') or '', norm_title(a.get('title')))
        if k not in best or a['w'] > best[k]['w']: best[k] = a
    c['deduped'] = list(best.values())
    presses = set(a.get('origin') or a.get('press') for a in c['deduped'])
    c['origins'] = sorted(p for p in presses if p)
    c['syndicated'] = len(A) - len(c['deduped'])
    c['corrections'] = sum(1 for a in A if a.get('correction'))
    c['score'] = sum(a['w'] for a in c['deduped']) * (1 + 0.15 * max(0, len(presses) - 1))
    kc = collections.Counter(n for a in A for n in a['nouns'])
    c['keywords'] = [k for k, _ in kc.most_common(8) if df[k] < N * 0.2][:6]
    raw_proper = [k for k, _ in collections.Counter(n for a in A for n in a['proper']).most_common(10)]
    seen_prop = {}
    for n in raw_proper:
        k = re.sub(r'[\s\-_.]+', '', n).lower()
        if not k: continue
        if k not in seen_prop or (' ' in n and ' ' not in seen_prop[k]) or len(n) > len(seen_prop[k]):
            seen_prop[k] = n
    c['proper'] = list(seen_prop.values())[:5]
    c['trend'] = [k for k in trend_kw if any(k.replace(' ', '') in a['title'].replace(' ', '') for a in A)]
    if c['trend']: c['score'] *= 1.25
    srcs = set(portal_name(a['src']) for a in c.get('deduped') or A)
    c['portals'] = sorted(srcs)
    if len(srcs) >= 2: c['score'] *= (1.0 + 0.12 * (len(srcs) - 1))
clusters.sort(key=lambda c: -c['score'])


def og(url):
    t = get(url, 'utf-8', 12)
    d = re.search(r'<meta property="og:description" content="([^"]*)"', t) or re.search(r'<meta[^>]+content="([^"]*)"[^>]+(?:property|name)="(?:og:description|description)"', t) or re.search(r"<meta[^>]+(?:property|name)='(?:og:description|description)'[^>]+content='([^']*)'", t)
    cands = article_image_candidates(t, url)  # og:url 일치 + og:image:width가 큰 후보 우선
    return (html.unescape(d.group(1)) if d else ''), (cands[0] if cands else '')

CAT_WORDS = {'정치': '대통령 국회 의원 여당 야당 민주당 국민의힘 장관 특검 총리 정당 선거 탄핵 검찰 대법원 정치 개혁 보수 진보 혁신당 개혁신당',
 '경제': '코스피 코스닥 주가 증시 매출 영업이익 증권 반도체 금리 환율 부동산 아파트 주주 배당 투자 기업 실적 수출 은행 HBM 메모리 코인 비트코인',
 '사회': '경찰 사건 사고 시신 피의자 법원 재판 병원 교수 의대 학교 화재 사망 체포 구속 응급',
 '세계': '미국 중국 일본 트럼프 이스라엘 러시아 우크라이나 유럽 총선 정상회담',
 'IT': 'AI 인공지능 해킹 앱 플랫폼 반도체 스마트폰 애플 구글 네이버 카카오 오픈AI 보안',
 '연예': '배우 가수 아이돌 드라마 영화 방송 예능 결혼 열애 임신 컴백 앨범',
 '스포츠': '야구 축구 농구 배구 골프 감독 선수 리그 월드컵 올림픽 KBO 손흥민 대표팀'}
import sys as _sys; _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from classify import categorize as _cat2
from summary_util import og_fallback_urls, timeline_summary

def categorize(A, sect):
    c, conf, why = _cat2([a['title'] for a in A], sect)
    categorize.last = (conf, why)
    return c
CAT_HINT = {'정치': '정치', '경제': '경제', '세계': '세계', 'IT·과학': 'IT', '연예': '연예', '스포츠': '스포츠'}
choices = []
for c in clusters[:60]:
    A = c['arts']
    # 대표 기사: 썸네일 이미지가 있는 기사를 최우선으로 선정
    pool = [a for a in A if not a.get('correction')] or A  # 정정 공지는 대표 기사로 세우지 않는다
    with_img = [a for a in pool if a.get('img')]
    nv_img = [a for a in with_img if a['src'].startswith('naver')]
    if nv_img:
        rep = min(nv_img, key=lambda a: a.get('rank', 99))
    elif with_img:
        rep = with_img[0]
    else:
        nv_all = [a for a in pool if a['src'].startswith('naver')]
        rep = min(nv_all, key=lambda a: a.get('rank', 99)) if nv_all else pool[0]
    sect = collections.Counter(a.get('section') for a in A if a.get('section') not in (None, '주요'))
    c.update(rep=rep, category=categorize(A, sect), cat_conf=categorize.last[0], cat_why=categorize.last[1])
    choices.append(c)

# 첫 화면은 한 카테고리가 독점하지 않도록 2개→3개 상한으로 채우되 썸네일 검증된 이슈 우선
top = []; picked = set(); bycat = collections.Counter()
for cap in (2, 3, 10):
    for c in choices:
        if id(c) in picked or bycat[c['category']] >= cap: continue
        # 썸네일 확보 가능 여부 엄격 검증: 대표기사 이미지, 클러스터 내 타 기사 이미지, 또는 네이버 기사
        has_img = bool(c['rep'].get('img') or any(a.get('img') for a in c['arts']) or 'naver.com' in c['rep'].get('url', ''))
        if not has_img: continue
        top.append(c); picked.add(id(c)); bycat[c['category']] += 1
        if len(top) >= 10: break
    if len(top) >= 10: break
if len(top) < 10:
    for c in choices:
        if id(c) not in picked:
            top.append(c); picked.add(id(c))
            if len(top) >= 10: break

with ThreadPoolExecutor(10) as ex:
    reps = [c['rep'] for c in top]
    # 요약(og 설명) 및 썸네일 보강: 네이버/다음/RSS/구글 기사 연계
    def og_of(c):
        r = c['rep']
        alt_img = next((a.get('img') for a in c['arts'] if a.get('img')), '')
        # 요약 폴백 1단계: 대표 기사 1건만 보지 않고 OG 설명 후보를 최대 3건까지 순회한다.
            # (기존: 네이버 대표 1건 또는 클러스터 내 네이버 1건만 시도해, 둘 다 실패하면 요약이 비었다.)
        img = r.get('img') or alt_img
        for u in og_fallback_urls(r, c['arts']):
            d, _im = og(u); img = img or _im  # 설명이 없어도 OG 이미지는 버리지 않는다
            if d:
                return (d, _im or img, 'og' if u == r['url'] else 'og_alt')
        return ('', img, '')
    ogs = list(ex.map(og_of, top))
def summarize(text):
    s = [x.strip() for x in re.split(r'(?<=다\.)\s+', text.strip()) if x.strip()]
    full = [x for x in s if x.endswith('다.')]
    return full[:3] if full else ([text.strip() + '…'] if text.strip() else [])

issues = []
for i, (c, (d, im, src)) in enumerate(zip(top, ogs)):
    rep = c['rep']; seen = set(); sources = []
    for a in sorted(c['arts'], key=lambda a: -a['w']):
        if a['url'] in seen: continue
        seen.add(a['url']); sources.append(dict(title=a['title'], url=a['url'], press=a['press'], origin=a.get('origin') or a['press'], correction=bool(a.get('correction')),
                                                portal=portal_name(a['src']), img=a.get('img') or '',
                                                kind={'naver_popularDay': '많이 본', 'naver_popularMemo': '댓글 많은', 'naver_section': '섹션 헤드라인', 'daum': '포털 주요', 'rss': '언론사 헤드라인'}.get(a['src'], a.get('section', ''))))
    alt_img = next((a.get('img') for a in c['arts'] if a.get('img')), '')
    final_img = im or rep.get('img', '') or alt_img
    if not final_img and rep.get('url') and not rep['url'].startswith('https://news.google.com'):
        _, scr_img = og(rep['url'])
        if scr_img: final_img = scr_img
    issues.append(dict(rank=i + 1, id='i' + __import__('hashlib').md5(rep['url'].encode()).hexdigest()[:8], title=rep['title'], url=rep['url'], press=rep['press'],
                       image=final_img, summary=summarize(d) if d else [], lead=d, summary_src=src,
                       keywords=c['keywords'], entities=c['proper'], category=c['category'], cat_conf=c['cat_conf'], cat_why=c['cat_why'], trend=c['trend'],
                       score=round(c['score'], 1), mentions=len(c['arts']), presses=len(c.get('origins') or []), origins=c.get('origins') or [], origin=rep.get('origin') or rep['press'], syndicated=c.get('syndicated', 0), corrections=c.get('corrections', 0), correction=bool(c.get('corrections')),
                       sources=sources[:12]))

# 기자는 기사 본문에 공개된 네이버 기자 카드와 기자 프로필을 기준으로만 수집한다.
# 같은 이름이라는 이유만으로 이직·소속 이력을 합치지 않으며, 한 회차 최대 20명으로 제한한다.
try:
    reporters = collect_reporters(issues, ROOT, NOW, reporter_get, limit=20)
except Exception as ex:
    reporters = []
    print('reporters', ex)

# Mac mini(한국 IP)가 올린 기자 데이터가 더 새로우면 그것을 쓴다(러너는 네이버 기자 영역을 못 받음).
try:
    _loc = json.load(open(os.path.join(ROOT, 'reporters_local.json'), encoding='utf-8'))
    _age = (NOW - dt.datetime.fromisoformat(_loc['updated'])).total_seconds()
    _fresh = sum(1 for r in reporters if r.get('today'))
    if _loc.get('reporters') and _age < 6 * 3600 and len(_loc['reporters']) >= _fresh:
        reporters = _loc['reporters'][:20]
        print('reporters: mac data', len(reporters), int(_age // 60), 'min old')
except Exception as ex:
    print('reporters local', ex)

# ---------- 3. 엔티티(인물·장소·사건) + 관계망 ----------
ent_score = collections.Counter(); ent_issue = collections.defaultdict(set)
for c in clusters[:60]:
    for e in c['proper'][:4]:
        ent_score[e] += c['score']
for iss in issues:
    for e in iss['entities']: ent_issue[e].add(iss['id'])
for t in tr: ent_score[t['keyword']] += t['traffic_n'] / 200
cand = [e for e, _ in ent_score.most_common(70) if len(e) >= 2 and e not in ('한국', '대한민국', '서울', '정부') and not re.fullmatch(r'[a-z]{1,3}', e)]
cand = [e for e in cand if not any(e != o and e in o and ent_score[o] >= ent_score[e] * 0.6 for o in cand)]

def wiki(name):
    t = get('https://ko.wikipedia.org/api/rest_v1/page/summary/' + urllib.parse.quote(name.replace(' ', '_')), 'utf-8', 10)
    try: j = json.loads(t)
    except Exception: return None
    if j.get('type') != 'standard': return None
    desc = j.get('description', '')
    ext = j.get('extract', '')
    if not desc and ext:
        s = re.split(r'(?<=[.!?다요])\s+', ext)[0].strip()
        if s and len(s) < 80: desc = s
    return dict(title=j.get('title'), desc=desc, extract=ext,
                thumb=(j.get('thumbnail') or {}).get('source', ''), url=(j.get('content_urls') or {}).get('desktop', {}).get('page', ''))

def etype(w):
    s = ((w or {}).get('desc', '') + ' ' + (w or {}).get('extract', '')[:60])
    d = (w or {}).get('desc', '')
    # 법인·서비스를 사람/장소보다 먼저 판별한다. 회사명이 사람 이름과 겹치거나
    # 위키 설명이 짧아도 광고대행사·플랫폼 같은 표현으로 빠지는 일을 줄인다.
    if re.search(r'(회사|기업|업체|법인|대행사|플랫폼|서비스|브랜드|제조사|통신사|기관|정당|단체|위원회|부처|대학|은행|협회|거래소|방송사|구단|그룹$)', d): return 'org'
    if re.search(r'(증권|운용|은행|조사소|연구소)', (w or {}).get('title', '')): return 'org'
    # 주가지수·거래소가 '사람'으로 잘못 분류되던 문제(예: 나스닥) — 지수·시장 이름은 기관으로
    if re.search(r'(지수|거래소|증시|주식시장|나스닥|코스피|코스닥|다우|S&P|NASDAQ)', (w or {}).get('title', '') + ' ' + d): return 'org'
    if re.search(r'(정치인|장관|청장|대법원장|시장|국회의원|배우|가수|선수|기업인|감독|대통령|총리|의원|방송인|작가|학자|아이돌|태어|출생|판사|검사|변호사|기자|앵커|교수|의사|연구원|지사|위원장)', s): return 'person'
    if re.search(r'(자치구|도시|국가|나라|섬|지역|광역시|특별시|공화국|마을)', d): return 'place'
    if re.search(r'(정치인|배우|가수|선수|기업인|감독|대통령|총리|의원|인물|방송인|작가|학자|그룹|아이돌|태어|출생|판사|검사|변호사|기자|앵커|교수|의사|연구원|지사|위원장|\(\d{4}년)', s): return 'person'
    if re.search(r'(도시|국가|나라|섬|지역|광역시|특별시|도\b|군\b|구\b|시\b|공화국|주\b|산\b|강\b)', s): return 'place'
    if re.search(r'(회사|기업|기관|정당|단체|위원회|부처|법원|대학|은행|협회)', s): return 'org'
    return 'event'

def entity_kind(name, w, typ):
    """화면 분류용 세부 타입. 실제 위키 설명·이름으로만 고르고 추측은 하지 않는다."""
    if typ == 'person': return 'person'
    if typ == 'place': return 'place'
    text = ' '.join([name, (w or {}).get('title', ''), (w or {}).get('desc', ''), (w or {}).get('extract', '')[:180]])
    companies = r'(회사|기업|업체|법인|대행사|플랫폼|서비스|브랜드|제조|통신|게임|그룹|은행|증권|자동차|전자|애플|카카오|쿠팡|이노션)'
    return 'company' if re.search(companies, text, re.I) else 'inst'

def timeline(name):
    q = urllib.parse.quote('"%s"' % name)
    items = gnews('https://news.google.com/rss/search?q=%s&hl=ko&gl=KR&ceid=KR:ko' % q, 'search')
    items += gnews('https://news.google.com/rss/search?q=%s+before:%s&hl=ko&gl=KR&ceid=KR:ko' % (q, (NOW - dt.timedelta(days=60)).strftime('%Y-%m-%d')), 'search')
    for yrs in (1, 3):
        items += gnews('https://news.google.com/rss/search?q=%s+before:%s&hl=ko&gl=KR&ceid=KR:ko' % (q, (NOW - dt.timedelta(days=365 * yrs)).strftime('%Y-%m-%d')), 'search')
    seen, out = set(), []
    for a in items:
        k = re.sub(r'\W', '', a['title'])[:24]
        if k in seen or not a['time']: continue
        if name and name not in a['title']: continue
        seen.add(k); out.append(dict(t=a['time'], title=a['title'], url=a['url'], press=a['press'], related=a['related']))
    return sorted(out, key=lambda x: x['t'], reverse=True)

with ThreadPoolExecutor(8) as ex:
    W = dict(zip(cand, ex.map(wiki, cand)))

# 동명이인 가드: 이름만 같은 다른 사람의 위키 문서(예: 김건학 → 이도(가수))를
# 인물 카드에 붙이면 사진·설명이 엉뚱한 사건에 붙는다. 오늘 기사 제목이 이름에
# 붙여 밝힌 나이·출생연도를 위키 출생연도와 대조하고, 본명이 다른 활동명이면
# 신원(wiki)만 떼어 낸다. 이름·분류(kind)는 남겨 기사 기록은 그대로 둔다.
def _identity_titles(name):
    return [(a.get('title') or '', (a.get('time') or '')[:4] or NOW.year)
            for a in arts if name and name in (a.get('title') or '')]

TYP = {e: etype(w) for e, w in W.items()}
IDENTITY_BLOCK = set()
for e in cand:
    if W[e] and identity_conflict(e, W[e], _identity_titles(e), NOW.year):
        IDENTITY_BLOCK.add(e)
        print('identity guard: drop wiki identity for', e, '→', W[e].get('title'))
        W[e] = None
tkw = set(trend_kw)
# 실시간 22개만 보면 기업·기관이 하루만에 사라지므로, 후보 폭은 조금 더 넓혀
# 최근 화제 풀의 씨앗을 만든다. 타임라인 수집은 아래 동시성 제한을 그대로 쓴다.
ents = [e for e in cand if ((W[e] or e in IDENTITY_BLOCK) and TYP[e] != 'event') or e in tkw][:36]
with ThreadPoolExecutor(8) as ex:
    TL = dict(zip(ents, ex.map(timeline, ents)))

def issue_tl(iss):
    kw = [k for k in iss['keywords'] if len(k) >= 2][:2]
    if not kw: return []
    q = urllib.parse.quote(' '.join(kw))
    items = gnews('https://news.google.com/rss/search?q=%s+when:30d&hl=ko&gl=KR&ceid=KR:ko' % q, 'search')
    seen, out = set(), []
    for a in sorted(items, key=lambda a: a['time']):
        k = re.sub(r'\W', '', a['title'])[:20]
        if k in seen or not a['time']: continue
        seen.add(k); out.append(dict(t=a['time'], title=a['title'], url=a['url'], press=a['press'], related=a['related']))
    return out[-40:]
with ThreadPoolExecutor(8) as ex:
    for iss, tl in zip(issues, ex.map(issue_tl, issues)): iss['timeline'] = tl
    # 요약 폴백 2단계: OG 설명을 끝내 못 얻은 이슈는 타임라인 최신 제목으로 요약을 채운다.
# enrich.py의 leads는 이 파일이 쓰인 뒤에 만들어지므로 collect.py 안에서는 타임라인이 유일한 후순위 근거다.
# (leads를 쓰려면 enrich.py 뒤의 별도 수리 단계가 필요하지만, 타임라인이면 충분해 그 단계는 두지 않는다.)
for iss in issues:
    if not iss.get('summary'):
        fb = timeline_summary(iss)
        if fb:
            iss['summary'] = fb
            if not iss.get('lead'): iss['lead'] = fb[0]
            iss['summary_src'] = 'timeline'
# 관계: 같은 기사 제목에 함께 등장한 횟수
co = collections.Counter()
for a in arts:
    p = [e for e in ents if e in a['title']]
    for x in range(len(p)):
        for y in range(x + 1, len(p)): co[tuple(sorted((p[x], p[y])))] += 1
for c in clusters[:60]:
    p = [e for e in ents if any(e in a['title'] for a in c['arts'])]
    for x in range(len(p)):
        for y in range(x + 1, len(p)): co[tuple(sorted((p[x], p[y])))] += 1

# 누적 아카이브 기반 언급 추이
os.makedirs(os.path.join(ROOT, 'archive'), exist_ok=True)
hist_path = os.path.join(ROOT, 'entity_history.json')
hist = json.load(open(hist_path)) if os.path.exists(hist_path) else {}
today = NOW.strftime('%Y-%m-%d')
for e in ents:
    h = hist.setdefault(e, {}); h[today] = round(ent_score[e], 1)
json.dump(hist, open(hist_path, 'w'), ensure_ascii=False)

entities = []
for e in ents:
    w = W[e]; tl = TL[e]
    days = collections.Counter(x['t'][:10] for x in tl)
    h = hist.get(e, {}); prev = [v for d, v in sorted(h.items()) if d < today]
    typ = TYP[e] if e in IDENTITY_BLOCK else etype(w)
    entities.append(dict(name=e, type=typ, kind=entity_kind(e, w, typ), score=round(ent_score[e], 1), wiki=w, issues=sorted(ent_issue[e]),
                         timeline=tl[:400], daily=sorted(days.items()), history=sorted(h.items())[-30:],
                         delta=(round(ent_score[e] - prev[-1], 1) if prev else None),
                         related=[dict(name=(b if a == e else a), n=n) for (a, b), n in co.most_common() if e in (a, b)][:8]))

# 최근 화제 보관함: 오늘 상위권에 없더라도 기자·기업·장소·기관·단체가 사라지지
# 않게 한다. 과거 항목은 마지막 관측일을 함께 표시할 수 있으며, 새 원본 기사나
# 위키 정보를 만들어 내지 않는다.
pool_path = os.path.join(ROOT, 'entity_pool.json')
try:
    pool = json.load(open(pool_path, encoding='utf-8'))
    pool = pool if isinstance(pool, dict) else {}
except Exception:
    pool = {}
# 이전 회차 풀에 남은 잘못된 신원(오염된 캐시)도 다음 화면에 다시 나가지 않게 정정한다.
# 위키 신원에서 만든 초상 사진(위키미디어)만 지우고, 기사 보도사진은 남긴다.
for _name, _ent in list(pool.items()):
    if not isinstance(_ent, dict) or not isinstance(_ent.get('wiki'), dict):
        continue
    _titles = [((_x or {}).get('title') or '', ((_x or {}).get('t') or '')[:4] or NOW.year)
               for _x in (_ent.get('timeline') or [])]
    if identity_conflict(_ent.get('name') or _name, _ent['wiki'], _titles, NOW.year):
        print('identity guard: clean pool wiki for', _name, '→', _ent['wiki'].get('title'))
        _ent['wiki'] = None
        _vis = _ent.get('visual') or {}
        if re.search(r'wikipedia\.org|wikimedia\.org', _vis.get('url') or ''):
            _ent['visual'] = {}
for entity in entities:
    entity['last_seen'] = today
    pool[entity['name']] = entity
cutoff = (NOW.date() - dt.timedelta(days=30)).isoformat()
pool = {name: entity for name, entity in pool.items() if str(entity.get('last_seen', today)) >= cutoff and entity.get('name')}
def rank_pool(entity):
    return (entity.get('last_seen', ''), float(entity.get('score') or 0), len(entity.get('timeline') or []))
ordered_pool = sorted(pool.values(), key=rank_pool, reverse=True)
picked, picked_names = [], set()
for kind in ('person', 'company', 'place', 'inst'):
    # 각 분류는 최근 화제에서 최대 여섯 개까지 우선 확보한다. 데이터가 아직 여섯
    # 개 미만이면 있는 원본만 표시하고 빈 자리를 가짜 카드로 채우지 않는다.
    for entity in (x for x in ordered_pool if x.get('kind') == kind):
        if sum(1 for x in picked if x.get('kind') == kind) >= 6:
            break
        if entity['name'] not in picked_names:
            picked.append(entity); picked_names.add(entity['name'])
for entity in ordered_pool:
    if len(picked) >= 36: break
    if entity['name'] not in picked_names:
        picked.append(entity); picked_names.add(entity['name'])
entities = picked
json.dump(pool, open(pool_path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

# 인물은 사진, 기업·기관은 로고, 나라·장소는 국기·대표 사진을 우선한다.
# 실패해도 기존 위키 미리보기로 렌더링할 수 있으므로 수집 전체를 멈추지 않는다.
try:
    enrich_entity_media(entities)
except Exception as ex:
    print('entity media', ex)

# 대표 이슈에서 확보한 사진을 같은 제목·URL의 라이브 기사에도 전달한다.
# 라이브 섹션은 원래 RSS 행만 사용해 이미지가 비는 문제가 있었다.
issue_images_by_url = {i.get('url'): i.get('image') for i in issues if i.get('url') and i.get('image')}
issue_images_by_title = {i.get('title'): i.get('image') for i in issues if i.get('title') and i.get('image')}
_cluster_by_url, _cluster_by_title = cluster_image_maps(clusters)  # 같은 사건 묶음의 보도사진까지 넓힌다
issue_images_by_url = {**_cluster_by_url, **issue_images_by_url}
issue_images_by_title = {**_cluster_by_title, **issue_images_by_title}

data = dict(updated=NOW.isoformat(), date=today,
            stats=dict(naver=len(nv_pop) + len(nv_memo) + len(nvs), daum=len(dm), rss=len(mr), google=len(gn), trends=len(tr), clusters=len(clusters), reporters=len(reporters),
                       presses=len(set(a['press'] for a in arts))),
            issues=issues, entities=entities, reporters=reporters, trends=tr[:20],
            links=[dict(a=a, b=b, n=n) for (a, b), n in co.most_common(60)],
            sections={k: build_section_rows([gn, dm, mr], k, 12, issue_images_by_url, issue_images_by_title) for k in SECTIONS})
# TOP 10 밖 상위 이슈(11~40위)도 아카이브용으로 가볍게 남김
top_ids = {id(c) for c in top}; more = []
for c in clusters[:220]:
    if id(c) in top_ids or len(more) >= 120: continue
    A = c['arts']
    nv = [a for a in A if a.get('img') and a['src'].startswith('naver')]
    if not nv: nv = [a for a in A if a['src'].startswith('naver')]
    rep = min(nv, key=lambda a: a.get('rank', 99)) if nv else (next((a for a in A if a.get('img')), A[0]))
    more.append(dict(id='i' + __import__('hashlib').md5(rep['url'].encode()).hexdigest()[:8], title=rep['title'], url=rep['url'], press=rep['press'],
                     presses=len({a['press'] for a in A}), mentions=len(A), score=round(c.get('score', 0), 1), keywords=c.get('keywords', [])[:5], img=rep.get('img') or next((a.get('img') for a in A if a.get('img')), '') or issue_images_by_url.get(rep.get('url')) or issue_images_by_title.get(rep.get('title')) or ''))
data['more'] = more
_sec_rows = [r for rows in data['sections'].values() for r in rows]
print('photo coverage', 'issues', sum(1 for i in issues if i.get('image')), '/', len(issues), 'sections', sum(1 for r in _sec_rows if r.get('img')), '/', len(_sec_rows), 'more', sum(1 for m in more if m.get('img')), '/', len(more))
json.dump([dict(title=a['title'], url=a['url'], press=a['press'], t=a.get('time') or '', src=a['src'], sec=a.get('section') or '') for a in arts],
          open(os.path.join(ROOT, '_arts.json'), 'w'), ensure_ascii=False)
json.dump(data, open(os.path.join(ROOT, 'today.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump(dict(updated=data['updated'], date=today, issues=issues, trends=tr[:20]),
          open(os.path.join(ROOT, 'archive', today + '.json'), 'w'), ensure_ascii=False)
idx = sorted({f[:-5] for f in os.listdir(os.path.join(ROOT, 'archive')) if f.endswith('.json') and f != 'index.json'}, reverse=True)
json.dump(idx, open(os.path.join(ROOT, 'archive', 'index.json'), 'w'))
print('issues', len(issues), 'entities', len(entities))
