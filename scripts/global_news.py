"""해외 뉴스 수집: 여러 권역 Google News·BBC·Guardian·Al Jazeera·NPR·DW RSS + 권역별 Google 트렌드
→ 한국 관련 보도를 제외한 영어 제목 군집화 → TOP 이슈 → 선택적 한국어 번역 → data/global.json"""
import re, json, os, html, time, math, collections, urllib.request, urllib.parse, urllib.error, datetime as dt
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.join(os.path.dirname(__file__), '..', 'data')
KST = dt.timezone(dt.timedelta(hours=9)); NOW = dt.datetime.now(KST)
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36'}
PAPAGO_ID = os.environ.get('NAVER_CLIENT_ID', '')
PAPAGO_SECRET = os.environ.get('NAVER_CLIENT_SECRET', '')

import atexit as _ax, collections as _co, urllib.parse as _up
DIAG = {'ok': _co.Counter(), 'retry': _co.Counter(), 'fail': _co.Counter(), 'errors': []}
def _dhost(u): return _up.urlsplit(u).netloc
_DDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data')
def _dsave():
    try:
        os.makedirs(_DDIR, exist_ok=True)
        json.dump(dict(step='global', at=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(), ok=DIAG['ok'], retry=DIAG['retry'], fail=DIAG['fail'], errors=DIAG['errors'][-40:]),
                  open(os.path.join(_DDIR, 'diag_global.json'), 'w'), ensure_ascii=False)
    except Exception as e: print('diag', e)
_ax.register(_dsave)

def get(u, timeout=20):
    # RSS/원문 서버는 짧은 시간에 429를 반환한다. 즉시 재호출하면
    # 제한 시간을 늘리므로 Retry-After를 존중하고 지수 백오프한다.
    for n in range(3):
        try:
            _r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=timeout).read().decode('utf-8', 'replace'); DIAG['ok'][_dhost(u)] += 1; return _r
        except urllib.error.HTTPError as e:
            err = e
            if e.code not in (408, 425, 429, 500, 502, 503, 504): break
            try: delay = min(12, max(2, int(e.headers.get('Retry-After', '2'))))
            except Exception: delay = 2 * (n + 1)
            DIAG['retry'][_dhost(u)] += 1; time.sleep(delay)
        except Exception as e:
            err = e; time.sleep(2 * (n + 1))
    DIAG['fail'][_dhost(u)] += 1; DIAG['errors'].append(dict(t=time.strftime('%H:%M:%S', time.gmtime(time.time() + 32400)), host=_dhost(u), path=_up.urlsplit(u).path[:60], err=str(err)[:120])); print('fail', u[:120], err); return ''
def un(s): return html.unescape(re.sub(r'<[^>]+>', '', html.unescape(s or ''))).strip()
GN = 'https://news.google.com/rss%s?hl=en-%s&gl=%s&ceid=%s:en'
GSEARCH = lambda q: 'https://news.google.com/rss/search?q=' + urllib.parse.quote(q) + '&hl=en-US&gl=US&ceid=US:en'
FEEDS = {
 # 지역판을 섞어 북미·유럽·아시아·오세아니아·아프리카의 지역 이슈도 받는다.
 'Google News US': GN % ('', 'US', 'US', 'US'), 'Google News UK': GN % ('', 'GB', 'GB', 'GB'),
 'Google News Canada': GN % ('', 'CA', 'CA', 'CA'), 'Google News Australia': GN % ('', 'AU', 'AU', 'AU'),
 'Google News India': GN % ('', 'IN', 'IN', 'IN'), 'Google News Singapore': GN % ('', 'SG', 'SG', 'SG'),
 'Google News South Africa': GN % ('', 'ZA', 'ZA', 'ZA'),
 'Google News World': GN % ('/headlines/section/topic/WORLD', 'US', 'US', 'US'),
 'Google News Business': GN % ('/headlines/section/topic/BUSINESS', 'US', 'US', 'US'),
 'Google News Tech': GN % ('/headlines/section/topic/TECHNOLOGY', 'US', 'US', 'US'),
 'Google News Science': GSEARCH('science OR research'), 'Google News Health': GSEARCH('health OR medicine'),
 'Google News Climate': GSEARCH('climate OR environment'), 'Google News Culture': GSEARCH('culture OR arts'),
 'Google News Entertainment': GN % ('/headlines/section/topic/ENTERTAINMENT', 'US', 'US', 'US'), 'Google News Sports': GN % ('/headlines/section/topic/SPORTS', 'US', 'US', 'US'),
 'BBC World': 'https://feeds.bbci.co.uk/news/world/rss.xml', 'BBC Business': 'https://feeds.bbci.co.uk/news/business/rss.xml',
 'BBC Science': 'https://feeds.bbci.co.uk/news/science_and_environment/rss.xml', 'BBC Health': 'https://feeds.bbci.co.uk/news/health/rss.xml', 'BBC Culture': 'https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml',
 'Guardian World': 'https://www.theguardian.com/world/rss', 'Guardian Environment': 'https://www.theguardian.com/environment/rss', 'Guardian Culture': 'https://www.theguardian.com/culture/rss',
 'Al Jazeera World': 'https://www.aljazeera.com/xml/rss/all.xml', 'NPR World': 'https://feeds.npr.org/1004/rss.xml', 'DW World': 'https://rss.dw.com/rdf/rss-en-world',
}
CAT = {'Business': '경제', 'Tech': 'IT', 'Science': '과학', 'Health': '건강', 'Climate': '환경', 'Environment': '환경', 'Culture': '문화', 'Entertainment': '연예', 'Sports': '스포츠', 'World': '세계'}
KOREA_RX = re.compile(r'\b(?:south\s+korea|korean|seoul|busan|incheon|jeju|대한민국|한국)\b', re.I)
def feed(name, u):
    t = get(u); out = []
    for it in re.findall(r'<item>(.*?)</item>', t, re.S):
        g = lambda tag: (re.search(r'<%s[^>]*>(.*?)</%s>' % (tag, tag), it, re.S) or [None, ''])[1]
        title = un(g('title')); src = un(g('source')) or name
        if ' - ' in title and name.startswith('Google'): title, src = title.rsplit(' - ', 1)[0], title.rsplit(' - ', 1)[1]
        img = re.search(r'<media:(?:thumbnail|content)[^>]*url="([^"]+)"', it)
        try: ts = dt.datetime.strptime(re.sub(r' (GMT|UTC|\+0000|-0000)$', '', g('pubDate').strip()), '%a, %d %b %Y %H:%M:%S').replace(tzinfo=dt.timezone.utc).astimezone(KST)
        except Exception: ts = NOW
        if (NOW - ts).days > 2: continue
        out.append(dict(title=title, url=un(g('link')), press=src, img=html.unescape(img.group(1)) if img else '', t=ts.isoformat(),
                        desc=un(g('description'))[:300] if not name.startswith('Google') else '', feed=name))
    return out
STOP = set('the a an of to in on for and or with by from at as is are was were be been after over into about amid says said new us uk vs its it this that his her their more than up out who what how why will can could would may not no live latest news report reports video watch'.split())
def tok(t): return [w for w in re.findall(r"[a-z][a-z'\-]+", t.lower()) if w not in STOP and len(w) > 2]
# ---- 번역(캐시) ----
TC_P = os.path.join(ROOT, 'tr_cache.json')
try: TC = json.load(open(TC_P))
except Exception: TC = {}
TR_STAT = collections.Counter()
def tr_batch(texts):
    """무료 번역을 작은 묶음으로 처리한다.

    비공식 Translate 엔드포인트는 큰 묶음이 한 번 429가 되면 묶음 전체가
    보류되는 문제가 있어, 1.8KB 묶음·재시도·대체 호스트를 사용한다.
    실패한 항목은 빈 번역으로 남겨 원문 화면을 유지하고 다음 회차 캐시에서
    재시도한다.
    """
    values = list(dict.fromkeys((x or '').strip() for x in texts if (x or '').strip()))
    out = {x: TC[x] for x in values if x in TC}; missing = [x for x in values if x not in out]
    TR_STAT['cache'] += len(out); groups, current, size = [], [], 0
    for text in missing:
        add = len(text) + 28
        if current and size + add > 1800: groups.append(current); current, size = [], 0
        current.append(text[:1800]); size += add
    if current: groups.append(current)
    for group in groups:
        marked = '\n\n'.join((f'<<<NBSEP{n:04d}>>>\n{text}' if n else text) for n, text in enumerate(group))
        ok = False
        for host in ('translate.googleapis.com', 'translate.google.com'):
            for attempt in range(3):
                try:
                    u = 'https://' + host + '/translate_a/single?client=gtx&sl=en&tl=ko&dt=t&q=' + urllib.parse.quote(marked)
                    raw = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=12).read().decode('utf-8', 'replace')
                    translated = ''.join(x[0] for x in json.loads(raw)[0] if x[0]); parts = re.split(r'<<<NBSEP\d{4}>>>\s*', translated)
                    if len(parts) != len(group): raise ValueError('separator mismatch')
                    for text, value in zip(group, parts): TC[text] = value.strip(); out[text] = value.strip()
                    TR_STAT['google_batches'] += 1; TR_STAT['google_items'] += len(group)
                    if host != 'translate.googleapis.com': TR_STAT['fallback_batches'] += 1
                    ok = True; break
                except urllib.error.HTTPError as e:
                    DIAG['fail'][host] += 1
                    if e.code not in (408, 425, 429, 500, 502, 503, 504): break
                    TR_STAT['retries'] += 1
                    try: delay = min(10, max(2, int(e.headers.get('Retry-After', '2'))))
                    except Exception: delay = 2 * (attempt + 1)
                    time.sleep(delay)
                except Exception as e:
                    DIAG['fail'][host] += 1
                    if attempt == 2: DIAG['errors'].append(dict(t=time.strftime('%H:%M:%S', time.gmtime(time.time() + 32400)), host=host, path='/translate_a/single', err=str(e)[:120]))
                    time.sleep(1.5 * (attempt + 1))
                if ok: break
            if ok: break
        # Google Translate가 무료 호출 제한(429)에 걸리면, 이미 등록된
        # 네이버 API 자격증명의 Papago NMT를 짧은 보조 경로로 사용한다.
        # 자격증명이 없거나 quota가 거부되면 원문을 유지하고 다음 회차에 재시도한다.
        if not ok and PAPAGO_ID and PAPAGO_SECRET:
            try:
                body = urllib.parse.urlencode({'source': 'en', 'target': 'ko', 'text': marked[:5000]}).encode()
                req = urllib.request.Request('https://naveropenapi.apigw.ntruss.com/nmt/v1/translation', body,
                    {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Naver-Client-Id': PAPAGO_ID, 'X-Naver-Client-Secret': PAPAGO_SECRET})
                raw = urllib.request.urlopen(req, timeout=15).read().decode('utf-8', 'replace')
                translated = (json.loads(raw).get('message') or {}).get('result', {}).get('translatedText', '')
                parts = re.split(r'<<<NBSEP\d{4}>>>\s*', translated)
                if len(parts) == len(group):
                    for text, value in zip(group, parts): TC[text] = value.strip(); out[text] = value.strip()
                    TR_STAT['papago_batches'] += 1; TR_STAT['papago_items'] += len(group); ok = True
            except Exception as e:
                DIAG['fail']['papago'] += 1
                DIAG['errors'].append(dict(t=time.strftime('%H:%M:%S', time.gmtime(time.time() + 32400)), host='papago', path='/nmt/v1/translation', err=str(e)[:120]))
        if ok: continue
        TR_STAT['deferred'] += len(group)
    return out
# ---- 원문 주소·대표 사진(캐시): 구글 뉴스 중계 주소를 실제 기사 주소로 풀고, 기사 페이지의 큰 대표 사진(og:image)을 씀 ----
GC_P = os.path.join(ROOT, 'gn_cache.json')
try: GC = json.load(open(GC_P))
except Exception: GC = {}
IMG_STAT = collections.Counter()
def gn_decode(u):
    """news.google.com/rss/articles/<id> → 원문 주소. 실패하면 원래 주소."""
    m = re.search(r'news\.google\.com/(?:rss/)?articles/([^?/]+)', u or '')
    if not m: return u
    aid = m.group(1)
    if aid in GC: return GC[aid] or u
    try:
        h = urllib.request.urlopen(urllib.request.Request('https://news.google.com/rss/articles/' + aid, headers=UA), timeout=12).read().decode('utf-8', 'replace')
        sg, ts = re.search(r'data-n-a-sg="([^"]+)"', h), re.search(r'data-n-a-ts="([^"]+)"', h)
        p = ['Fbv4je', '["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],"X","X",1,[1,1,1],1,1,null,0,0,null,0],"%s",%s,"%s"]' % (aid, ts.group(1), sg.group(1))]
        r = urllib.request.urlopen(urllib.request.Request('https://news.google.com/_/DotsSplashUi/data/batchexecute', ('f.req=' + urllib.parse.quote(json.dumps([[p]]))).encode(),
                                   {**UA, 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8'}), timeout=12).read().decode('utf-8', 'replace')
        real = json.loads(json.loads(r.split('\n\n')[1])[:-2][0][2])[1]
        if not str(real).startswith('http'): raise ValueError('no url')
        GC[aid] = real; IMG_STAT['gn_decoded'] += 1; return real
    except Exception as e:
        IMG_STAT['gn_fail'] += 1; GC[aid] = ''; return u
def big(img):
    """피드가 주는 작은 썸네일을 큰 크기로(가능한 곳만). 바꿀 수 없는 작은 사진은 '' → 원문 대표 사진으로 대체"""
    if not img: return ''
    img = re.sub(r'(ichef\.bbci\.co\.uk/(?:ace|news)/(?:standard|ws|branded_news))/\d+/', r'\1/976/', img)          # BBC 240 → 976
    if 'i.guim.co.uk' in img and re.search(r'width=(\d+)', img) and int(re.search(r'width=(\d+)', img).group(1)) < 600: return ''  # Guardian 서명 주소라 크기 변경 불가
    if 'aljazeera.com' in img: img = img.split('?')[0]
    w = re.search(r'[?&](?:w|width)=(\d+)', img)
    if w and int(w.group(1)) < 400: return ''
    return img
BOIL = re.compile(r'cookie|subscribe|sign up|newsletter|advertis|all rights reserved|javascript|your browser|copyright|©|click here|read more|follow us', re.I)
PAYWALLED_HOSTS = re.compile(r'(^|\.)((nytimes|bloomberg|wsj|ft|economist|usatoday|inc)\.com|reuters\.com)$', re.I)
def page(u):
    """원문 기사 페이지 한 번 읽어 대표 사진·설명·첫 문단들을 캐시(pg:주소). 막힌 사이트는 빈 값"""
    if not u or 'news.google.com' in u: return {}
    # These publishers require a subscription or actively block automated
    # article reads. Their RSS metadata remains usable, so skip futile page
    # fetches and keep the feed item instead.
    if PAYWALLED_HOSTS.search(urllib.parse.urlsplit(u).netloc): return {}
    k = 'pg:' + u
    if k in GC: return GC[k]
    t = get(u, 10)
    md = lambda *names: next((html.unescape(m.group(1)) for n in names for m in [re.search(r'<meta[^>]+(?:property|name)="%s"[^>]+content="([^"]*)"' % n, t) or re.search(r'<meta[^>]+content="([^"]*)"[^>]+(?:property|name)="%s"' % n, t)] if m), '')
    img = md('og:image', 'twitter:image', 'twitter:image:src')
    if img.startswith('//'): img = 'https:' + img
    paras = []
    for m in re.finditer(r'<p[^>]*>(.*?)</p>', t, re.S):
        x = re.sub(r'\s+', ' ', un(re.sub(r'<(svg|script|style|button|figure|figcaption)[^>]*>.*?</\1>', ' ', m.group(1), flags=re.S))).strip()
        x = re.sub(r'^(?:Prefer the Guardian on Google|Advertisement|Listen to this article[^.]*\.)\s*', '', x)
        x = re.sub(r'^By [^.]{0,120}?Published On \d{1,2} \w+ \d{4}(?:\d{1,2} \w+ \d{4})?', '', x).strip()
        if not x: continue
        w = re.findall(r"[A-Za-z']+", x)
        if w and sum(1 for t in w if t[0].isupper()) / len(w) > .45: continue   # 메뉴·목록(대문자 단어 나열)
        # 문장다운 문단만: 단어 15개 이상, 마침표, 붙어 버린 버튼 글자(camelCase 덩어리) 없음
        if 90 <= len(x) <= 700 and len(w) >= 15 and '.' in x and not BOIL.search(x) and not re.search(r'[a-z]{3,}[A-Z][a-z]+[A-Z]', x) \
           and sum(len(t) for t in w) / len(w) < 8 and x[0].isupper() and x not in paras: paras.append(x)
        if len(paras) >= 3: break
    v = dict(img=img, desc=md('og:description', 'description', 'twitter:description')[:400], paras=paras)
    GC[k] = v; GC['og:' + u] = img; IMG_STAT['page_text' if paras else 'page_notext'] += 1; return v
def og_img(u):
    if not u or 'news.google.com' in u: return ''
    k = 'og:' + u
    if k in GC: return GC[k]
    t = get(u, 10)
    m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', t) or re.search(r'<meta[^>]+content="([^"]+)"[^>]+property="og:image"', t) \
        or re.search(r'<meta[^>]+name="twitter:image(?::src)?"[^>]+content="([^"]+)"', t)
    v = html.unescape(m.group(1)) if m else ''
    if v.startswith('//'): v = 'https:' + v
    GC[k] = v; IMG_STAT['og_hit' if v else 'og_miss'] += 1; return v
def gdelt(q):
    t = get('https://api.gdeltproject.org/api/v2/doc/doc?format=json&mode=artlist&maxrecords=15&sort=hybridrel&timespan=2d&query=' + urllib.parse.quote(q + ' sourcelang:english'), 25)
    try: return json.loads(t).get('articles', [])
    except Exception: return []

with ThreadPoolExecutor(12) as ex: arts = [a for f in ex.map(lambda kv: feed(*kv), FEEDS.items()) for a in f]
seen = set(); A = []
for a in arts:
    if KOREA_RX.search(a['title'] + ' ' + a['desc']): continue
    k = re.sub(r'\W', '', a['title'].lower())[:40]
    if k and k not in seen: seen.add(k); A.append(a)
# TF-IDF 군집
docs = [collections.Counter(tok(a['title'] + ' ' + a['desc'][:120])) for a in A]
df = collections.Counter(w for d in docs for w in d)
N = len(docs)
vec = [{w: c * math.log(N / (1 + df[w])) for w, c in d.items()} for d in docs]
nrm = [math.sqrt(sum(v * v for v in x.values())) or 1 for x in vec]
def cos(i, j): return sum(v * vec[j].get(w, 0) for w, v in vec[i].items()) / nrm[i] / nrm[j]
# 같은 사건인지: 유사도 0.28 초과 + 흔하지 않은 낱말 2개 이상 공유(‘spooky science’처럼 한두 낱말만 겹치는 지역 뉴스 묶음 방지, 2026-10-31)
def same(i, j):
    if cos(i, j) <= 0.28: return False
    common = [w for w in docs[i] if w in docs[j] and df[w] < N * .05]
    return len(common) >= 2
cl = []
for i in range(N):
    for c in cl:
        if same(i, c[0]): c.append(i); break
    else: cl.append([i])
# 화제도: 주요 언론사·주요 헤드라인 피드에 실릴수록 높게. 주제 검색 피드(과학·건강·기후·문화 검색)·지역 매체만 있는 묶음은 낮게
MAJOR = re.compile(r'reuters|associated press|^ap\b|ap news|bbc|guardian|new york times|nytimes|wall street|wsj|bloomberg|financial times|cnn|nbc|cbs|abc news|al jazeera|npr|\bdw\b|washington post|politico|axios|afp|sky news|cnbc|economist|usa today|los angeles times|fox news|the times|telegraph|independent|time\b|forbes|the hill|le monde|nikkei|south china morning|straits times|times of india', re.I)
SEARCHF = {'Google News Science', 'Google News Health', 'Google News Climate', 'Google News Culture'}
def score(c):
    ps = {A[i]['press'] for i in c}; fs = {A[i]['feed'] for i in c}
    top = [f for f in fs if f not in SEARCHF]
    return sum(2.2 if MAJOR.search(p or '') else .8 for p in ps) + len(top) * 1.5 + (len(fs) - len(top)) * .4 + len(c) * .3
cl.sort(key=score, reverse=True)
issues = []
for c in cl[:12]:
    items = [A[i] for i in c]
    lead = max(items, key=lambda a: (bool(a['img']), bool(a['desc']), -len(a['title'])))
    words = collections.Counter(w for i in c for w in tok(A[i]['title']))
    issues.append(dict(title=lead['title'], url=lead['url'], press=lead['press'], image=lead['img'], summary=next((a['desc'] for a in items if a['desc']), ''),
                       keywords=[w for w, _ in words.most_common(5)], category=next((CAT[k] for a in items for k in CAT if k in a['feed']), '세계'),
                       presses=len({a['press'] for a in items}), mentions=len(items), score=round(score(c), 1),
                       sources=[dict(title=a['title'], url=a['url'], press=a['press'], t=a['t'], img=a['img']) for a in sorted(items, key=lambda a: a['t'], reverse=True)[:12]]))
# GDELT는 무료 공개 API가 쉽게 429를 내므로 기본 수집 경로에서는 끈다.
# 필요할 때만 GLOBAL_GDELT=1로 상위 일부 이슈에 부가 보도·이미지를 더한다.
if os.environ.get('GLOBAL_GDELT') == '1':
    for k, i in enumerate(issues[:4]):
        if k: time.sleep(6)
        g = gdelt(' '.join(i['keywords'][:3]))
        i['gdelt'] = len(g)
        if not i['image']: i['image'] = next((a.get('socialimage') for a in g if a.get('socialimage')), '')
        for a in g[:6]:
            if a.get('url') and all(a['url'] != s['url'] for s in i['sources']):
                try: ts = dt.datetime.strptime(a['seendate'], '%Y%m%dT%H%M%SZ').replace(tzinfo=dt.timezone.utc).astimezone(KST).isoformat()
                except Exception: ts = NOW.isoformat()
                i['sources'].append(dict(title=a.get('title', ''), url=a.get('url'), press=a.get('domain', ''), t=ts, img=a.get('socialimage', '')))
for i in issues: i.setdefault('gdelt', 0)
# 구글 뉴스 중계 주소 → 원문 주소(이슈당 앞 6건). 원문 링크도 정확해지고 대표 사진을 찾을 수 있게 됨
with ThreadPoolExecutor(6) as ex:
    todo = [s for i in issues for s in i['sources'][:6] if 'news.google.com' in s['url']]
    for s, real in zip(todo, ex.map(lambda s: gn_decode(s['url']), todo)): s['url'] = real
for i in issues:
    if 'news.google.com' in i['url']: i['url'] = next((s['url'] for s in i['sources'] if s['title'] == i['title'] and 'news.google.com' not in s['url']), i['url'])
# 대표 사진: 원문 기사 페이지의 큰 사진(og:image) 우선, 없으면 크기를 키운 피드 사진
def pick(i):
    """원문 앞 5건을 읽어 대표 사진·사진 모음·기사 첫 문단(기사 내용)을 채움"""
    first = ''; gal = []; leads = []
    for s in [x for x in i['sources'] if 'news.google.com' not in x['url']][:5]:
        pg = page(s['url']) or {}
        if pg.get('img'):
            s['img'] = pg['img']; first = first or pg['img']
            if pg['img'] not in [g['img'] for g in gal]: gal.append(dict(img=pg['img'], press=s['press'], url=s['url'], title=s['title']))
        text = (pg.get('paras') or [])[:2] or ([pg['desc']] if pg.get('desc') and len(pg['desc']) > 60 else [])
        if text: leads.append(dict(press=s['press'], url=s['url'], title=s['title'], text=' '.join(text)[:900]))
    i['gallery'] = gal[:8]; i['leads'] = leads[:4]
    return first or big(i['image']) or next((big(s['img']) for s in i['sources'] if big(s['img'])), '')
with ThreadPoolExecutor(6) as ex: imgs = list(ex.map(pick, issues))
for i, im in zip(issues, imgs): i['image'] = im; IMG_STAT['issue_img' if im else 'issue_noimg'] += 1
for i in issues:
    for s in i['sources']: s['img'] = big(s.get('img'))
    fl = {}
    for s in i['sources']: fl.setdefault((s.get('t') or '')[:10], []).append(dict(title=s['title'], url=s['url'], press=s['press'], t=s.get('t'), img=s.get('img', '')))
    i['flow'] = [dict(date=d, items=v) for d, v in sorted(fl.items()) if d]
def trend_feed(geo):
    out=[]; tt=get('https://trends.google.com/trending/rss?geo='+geo)
    for it in re.findall(r'<item>(.*?)</item>', tt, re.S)[:12]:
        m=re.search(r'<title>(.*?)</title>',it)
        if not m: continue
        kw=un(m.group(1));
        if KOREA_RX.search(kw): continue
        trf=un((re.search(r'approx_traffic>(.*?)<',it) or [0,''])[1])
        news=[dict(title=un(a),url=un(b)) for a,b in re.findall(r'news_item_title>(.*?)</ht:news_item_title>.*?news_item_url>(.*?)</ht:news_item_url>',it,re.S)][:3]
        pic=un((re.search(r'<ht:picture>(.*?)</ht:picture>',it) or [0,''])[1])
        out.append(dict(keyword=kw,traffic=trf,traffic_n=int(re.sub(r'\D','',trf) or 0),news=news,image=pic,geo=geo))
    return out
with ThreadPoolExecutor(7) as ex: raw_trends=[t for ts in ex.map(trend_feed,['US','GB','CA','AU','IN','SG','ZA']) for t in ts]
seen_t=set(); trends=[]
for t in sorted(raw_trends,key=lambda t:-t['traffic_n']):
    k=re.sub(r'\W','',t['keyword'].lower())
    if k and k not in seen_t: seen_t.add(k);trends.append(t)
trends=trends[:20]
# 검색어 사진: 구글 트렌드 사진은 작아서, 첫 관련 기사의 대표 사진을 우선
def tpick(t):
    for n in t['news'][:2]:
        og = og_img(n['url'])
        if og: return og
    return t['image']
with ThreadPoolExecutor(6) as ex:
    for t, im in zip(trends, ex.map(tpick, trends)): t['image'] = im
# ---- 미국·세계 증시(야후 일봉 3개월) ----
def yq(sym):
    try:
        j = json.loads(get('https://query1.finance.yahoo.com/v8/finance/chart/%s?range=3mo&interval=1d' % urllib.parse.quote(sym), 15))['chart']['result'][0]
        c = [x for x in j['indicators']['quote'][0]['close'] if x is not None]
        if len(c) < 2: return None
        p, q = c[-1], c[-2]
        return dict(price=p, prev=q, rate=round((p - q) / q * 100, 2), dir='RISING' if p > q else 'FALLING' if p < q else 'EVEN',
                    at=dt.datetime.fromtimestamp(j['meta'].get('regularMarketTime') or 0, KST).isoformat(), series=[round(x, 4) for x in c[-60:]],
                    hi52=j['meta'].get('fiftyTwoWeekHigh'), lo52=j['meta'].get('fiftyTwoWeekLow'))
    except Exception as e: print('yahoo', sym, e); return None
WM = [('^GSPC', 'S&P 500', 'S&P 500', 'us'), ('^IXIC', 'Nasdaq', '나스닥', 'us'), ('^DJI', 'Dow Jones', '다우존스', 'us'), ('^RUT', 'Russell 2000', '러셀 2000', 'us'),
      ('^VIX', 'VIX (fear index)', 'VIX 공포지수', 'us'), ('^TNX', 'US 10Y yield', '미국 10년물 금리', 'rate'), ('DX-Y.NYB', 'Dollar index', '달러 인덱스', 'fx'), ('EURUSD=X', 'EUR/USD', '유로/달러', 'fx'),
      ('USDJPY=X', 'USD/JPY', '달러/엔', 'fx'), ('^N225', 'Nikkei 225', '닛케이 225', 'world'), ('^FTSE', 'FTSE 100', '영국 FTSE 100', 'world'), ('^GDAXI', 'DAX', '독일 DAX', 'world'),
      ('^HSI', 'Hang Seng', '항셍', 'world'), ('000001.SS', 'Shanghai', '상하이 종합', 'world'), ('CL=F', 'WTI crude', 'WTI 원유', 'cmd'), ('GC=F', 'Gold', '금', 'cmd'), ('BTC-USD', 'Bitcoin', '비트코인', 'cmd')]
WS = [('NVDA', 'Nvidia'), ('AAPL', 'Apple'), ('MSFT', 'Microsoft'), ('GOOGL', 'Alphabet'), ('AMZN', 'Amazon'), ('META', 'Meta'), ('TSLA', 'Tesla'), ('AVGO', 'Broadcom'),
      ('TSM', 'TSMC'), ('BRK-B', 'Berkshire'), ('JPM', 'JPMorgan'), ('LLY', 'Eli Lilly'), ('NFLX', 'Netflix'), ('AMD', 'AMD'), ('PLTR', 'Palantir'), ('COST', 'Costco')]
with ThreadPoolExecutor(8) as ex:
    wm = list(ex.map(lambda a: yq(a[0]), WM)); ws = list(ex.map(lambda a: yq(a[0]), WS))
fmt = lambda v, sym: ('{:,.3f}' if sym.endswith('=X') else '{:,.2f}').format(v)
markets = [dict(sym=a[0], name=a[1], name_ko=a[2], group=a[3], price=fmt(q['price'], a[0]), diff=fmt(abs(q['price'] - q['prev']), a[0]), **{k: q[k] for k in ('rate', 'dir', 'at', 'series', 'hi52', 'lo52')})
           for a, q in zip(WM, wm) if q]
stocks = [dict(sym=a[0], name=a[1], price=fmt(q['price'], a[0]), **{k: q[k] for k in ('rate', 'dir', 'series', 'hi52', 'lo52')}) for a, q in zip(WS, ws) if q]
# ---- 분야별 최신 헤드라인(이슈에 안 들어간 기사, 분야마다 6건) ----
used = {s['url'] for i in issues for s in i['sources']} | {i['url'] for i in issues}
sections = {}
for a in sorted(A, key=lambda a: a['t'], reverse=True):
    c = next((CAT[k] for k in CAT if k in a['feed']), None)
    if not c or a['url'] in used or len(sections.setdefault(c, [])) >= 6: continue
    sections[c].append(dict(title=a['title'], url=a['url'], press=a['press'], t=a['t'], img=big(a['img'])))
with ThreadPoolExecutor(6) as ex:
    todo = [x for L in sections.values() for x in L if 'news.google.com' in x['url']]
    for x, real in zip(todo, ex.map(lambda x: gn_decode(x['url']), todo)): x['url'] = real
    todo = [x for L in sections.values() for x in L if not x['img']]   # 분야별 헤드라인은 모두 썸네일
    for x, im in zip(todo, ex.map(lambda x: og_img(x['url']), todo)): x['img'] = im
# 번역은 한 큐에서 배치 처리한다. 제한 중에는 빈 번역값으로 저장되어 화면이 영어 원문으로 자연스럽게 대체된다.
jobs = []
for i in issues:
    jobs.extend([(i, 'title_ko', i['title']), (i, 'summary_ko', i['summary'])]); jobs.extend([(s, 'title_ko', s['title']) for s in i['sources']])
    jobs.extend([(l, 'text_ko', l['text']) for l in i.get('leads') or []])
for L in sections.values(): jobs.extend([(x, 'title_ko', x['title']) for x in L])
for t in trends:
    jobs.append((t, 'keyword_ko', t['keyword'])); jobs.extend([(n, 'title_ko', n['title']) for n in t['news']])
translated = tr_batch([text for _, _, text in jobs])
for target, key, source in jobs: target[key] = translated.get(source, '')
for r, i in enumerate(issues, 1): i['rank'] = r; i['id'] = 'g' + __import__('hashlib').md5((i['sources'][0]['url'] if i.get('sources') else i['title']).encode()).hexdigest()[:8]
json.dump(dict(list(TC.items())[-4000:]), open(TC_P, 'w'), ensure_ascii=False)
json.dump(dict(list(GC.items())[-6000:]), open(GC_P, 'w'), ensure_ascii=False)
json.dump(dict(updated=NOW.isoformat(), issues=issues, trends=trends, markets=markets, stocks=stocks, sections=sections, stats=dict(articles=len(A), feeds=len(FEEDS), presses=len({a['press'] for a in A})),
               translate=dict(TR_STAT), images=dict(IMG_STAT)), open(os.path.join(ROOT, 'global.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('global', len(A), 'articles', len(issues), 'issues', dict(TR_STAT), dict(IMG_STAT))
