#!/usr/bin/env python3
"""마켓 상세 화면 데이터(30분마다, collect): data/market_detail.json
오늘 화면의 증시·환율 카드(enrich.py market())를 누르면 보는 상세 정보. 네이버 증권·토스증권 구성을 참고:
  - 차트: 최근 60거래일(날짜·시가·고가·저가·종가) + 장기 2년(일별 종가, 야후 파이낸스)
  - 시세: 전일·시가·고가·저가·거래량·거래대금·52주 최고/최저 (지수)
  - 투자자별 매매(개인·외국인·기관), 상승·하락 종목 수, 시가총액 상위 구성 종목 (국내 지수)
  - 환율: 현찰 살 때·팔 때, 송금 보낼 때·받을 때 (하나은행 고시)
실패한 항목은 지난 값을 그대로 둠(화면이 비지 않게).
등락률(rate) 해석 규칙 — 0.00% 전원 표시의 원인별 대응:
  1) enrollStocks의 fluctuationsRatio가 있으면 그대로 쓴다(0.0 포함 — 진짜 보합일 수 있음).
  2) 없으면(None) 네이버 실시간 일괄 조회(polling …/realtime/domestic/stock/<코드,코드>)의
     fluctuationsRatio로 채운다. 3) 그것도 없으면 같은 data 디렉터리의 gov/stocks.json
     (stocks_naver.py: 최근 2거래일 종가)에서 직접 계산한다. 4) 그래도 모르면 rate=None으로
     남긴다 — 0으로 채우지 않는다(화면은 '-'로 표시). rate_src에 출처를 남긴다.
환율 장기 차트: 야후 2년치가 없거나 90거래일 미만이면 같은 data 디렉터리의
ecos_series.json(한국은행, ECOS_API_KEY로 수집 — 이 스크립트는 키를 쓰지 않고 이미
모아둔 파일만 읽는다)에서 해당 통화 시계열로 채운다(long_src='ecos')."""
import os, json, urllib.request, urllib.parse, datetime as dt
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data'); P = os.path.join(ROOT, 'market_detail.json')
KST = dt.timezone(dt.timedelta(hours=9)); UA = {'User-Agent': 'Mozilla/5.0 (NewsBoard)'}
def get(u):
    for _ in range(2):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=15).read())
        except Exception: pass
    return None
num = lambda s: float(str(s).replace(',', '')) if s not in (None, '', 'N/A') else None
_GOV = None
def realtime_rates(codes):
    """네이버 실시간 일괄 조회 → {종목코드: 등락률(%)}. 실패 시 {}."""
    if not codes: return {}
    j = get('https://polling.finance.naver.com/api/realtime/domestic/stock/%s' % ','.join(codes))
    out = {}
    try:
        for d in (j or {}).get('datas') or []:
            r = num(d.get('fluctuationsRatio'))
            if r is not None: out[d.get('itemCode')] = r
    except Exception: pass
    return out
def history_rate(code, price):
    """data/gov/stocks.json 최근 2거래일 종가로 등락률 계산. 없으면 None.
    days[YYYYMMDD][code] = [종가, 등락률(%), 시가총액(억원)] (stocks_naver.py 형식)."""
    global _GOV
    if _GOV is None:
        try: _GOV = json.load(open(os.path.join(ROOT, 'gov', 'stocks.json')))
        except Exception: _GOV = {}
    try:
        days = sorted((_GOV.get('days') or {}).items())
        closes = [v[code][0] for _, v in days if isinstance(v.get(code), list) and v[code][0]]
        if len(closes) >= 2 and closes[-2]:
            return round((closes[-1] / closes[-2] - 1) * 100, 2)
    except Exception: pass
    return None
def resolve_members(raw_members):
    """enrollStocks 10개에 등락률을 채운다. 위 docstring의 1)~4) 순서."""
    mem = list(raw_members or [])[:10]
    need = [s.get('itemCode') for s in mem if num(s.get('fluctuationsRatio')) is None or num(s.get('fluctuationsRatio')) == 0]
    rt = realtime_rates([c for c in need if c]) if need else {}
    out = []
    for s in mem:
        raw = num(s.get('fluctuationsRatio')); code = s.get('itemCode'); price = s.get('closePrice')
        if raw is not None and raw != 0:
            rate, src = raw, 'naver-integration'
        elif raw == 0 and rt.get(code) not in (None, 0):
            rate, src = rt[code], 'naver-realtime'  # integration이 0인데 실시간은 움직임 — 0은 빈 값으로 본다
        elif raw is None and rt.get(code) is not None:
            rate, src = rt[code], 'naver-realtime'
        elif raw is None:
            h = history_rate(code, price)
            rate, src = (h, 'stocks-history') if h is not None else (None, None)
        else:
            rate, src = 0.0, 'naver-integration'  # 두 소스 모두 0 — 진짜 보합
        out.append(dict(name=s['stockName'], code=code, price=price, rate=rate, rate_src=src,
                        cap=num(s.get('marketValue')), url=s.get('endUrl')))
    return out
_ECOS = None
def ecos_long(sid):
    """data/ecos_series.json의 일별 시계열 → {d:[...], c:[...]}. 없으면 None.
    FX_ECOS의 통화별 ECOS 시계열은 야후 장기 차트와 같은 단위다(USD/EUR/CNY: 원/1단위,
    JPY: 원/100엔 — 야후 JPYKRW=X에 배율 100을 곱한 값과 같은 단위)."""
    global _ECOS
    if _ECOS is None:
        try: _ECOS = json.load(open(os.path.join(ROOT, 'ecos_series.json'))).get('series', {})
        except Exception: _ECOS = {}
    try:
        data = (_ECOS.get(sid) or {}).get('data') or []
        pts = [[d, v] for d, v in data if v is not None]
        return dict(d=[p[0] for p in pts], c=[p[1] for p in pts]) if len(pts) >= 90 else None
    except Exception: return None
FX_ECOS = {'미국 USD': 'usd', '일본 JPY(100)': 'jpy', '유럽 EUR': 'eur', '중국 CNY': 'cny'}
def yahoo(sym, scale=1):
    j = get('https://query1.finance.yahoo.com/v8/finance/chart/%s?range=2y&interval=1d' % urllib.parse.quote(sym))
    try:
        r = j['chart']['result'][0]; c = r['indicators']['quote'][0]['close']
        pts = [(dt.datetime.fromtimestamp(t, KST).strftime('%Y-%m-%d'), round(v * scale, 4)) for t, v in zip(r['timestamp'], c) if v is not None]
        return dict(d=[p[0] for p in pts], c=[p[1] for p in pts])
    except Exception: return None
def kr_index(code):
    o = {}
    pr = get('https://m.stock.naver.com/api/index/%s/price?pageSize=60&page=1' % code)
    if isinstance(pr, list) and pr:
        pr = list(reversed(pr)); o['day'] = dict(d=[x['localTradedAt'][:10] for x in pr], o=[num(x.get('openPrice')) for x in pr], h=[num(x.get('highPrice')) for x in pr],
                                                 l=[num(x.get('lowPrice')) for x in pr], c=[num(x['closePrice']) for x in pr])
    it = get('https://m.stock.naver.com/api/index/%s/integration' % code) or {}
    o['info'] = [[i['key'], i['value']] for i in it.get('totalInfos', [])]
    if it.get('description'): o['desc'] = it['description']
    d = it.get('dealTrendInfo') or {}
    if d: o['deal'] = dict(date=d.get('bizdate'), 개인=num(d.get('personalValue')), 외국인=num(d.get('foreignValue')), 기관=num(d.get('institutionalValue')))
    u = it.get('upDownStockInfo') or {}
    if u: o['updown'] = {k: int(num(u.get(f)) or 0) for k, f in (('상한', 'upperCount'), ('상승', 'riseCount'), ('보합', 'steadyCount'), ('하락', 'fallCount'), ('하한', 'lowerCount'))}
    o['members'] = resolve_members(it.get('enrollStocks'))
    return o
def world_index(code):
    o = {}
    pr = get('https://api.stock.naver.com/index/%s/price?pageSize=60&page=1' % urllib.parse.quote(code))
    if isinstance(pr, list) and pr:
        pr = list(reversed(pr)); o['day'] = dict(d=[x['localTradedAt'][:10] for x in pr], o=[num(x.get('openPrice')) for x in pr], h=[num(x.get('highPrice')) for x in pr],
                                                 l=[num(x.get('lowPrice')) for x in pr], c=[num(x['closePrice']) for x in pr])
        x = pr[-1]; y = pr[-2] if len(pr) > 1 else {}
        o['info'] = [['전일', y.get('closePrice', '')], ['시가', x.get('openPrice', '')], ['고가', x.get('highPrice', '')], ['저가', x.get('lowPrice', '')]]
    return o
def fx(code):
    o = {}
    pr = get('https://m.stock.naver.com/front-api/marketIndex/prices?category=exchange&reutersCode=%s&page=1&pageSize=60' % code)
    L = (pr or {}).get('result') if isinstance(pr, dict) else None
    if isinstance(L, list) and L:
        L = list(reversed(L)); o['day'] = dict(d=[x['localTradedAt'][:10] for x in L], c=[num(x['closePrice']) for x in L])
        x = L[-1]; o['cash'] = dict(buy=x.get('cashBuyValue'), sell=x.get('cashSellValue'), send=x.get('sendValue'), receive=x.get('receiveValue'))
    return o
JOBS = {  # 이름(enrich.py market()과 같게): (상세 수집, 장기 차트 야후 기호, 배율)
    'KOSPI': (lambda: kr_index('KOSPI'), '^KS11', 1), 'KOSDAQ': (lambda: kr_index('KOSDAQ'), '^KQ11', 1),
    'S&P 500': (lambda: world_index('.INX'), '^GSPC', 1), 'NASDAQ': (lambda: world_index('.IXIC'), '^IXIC', 1),
    '미국 USD': (lambda: fx('FX_USDKRW'), 'KRW=X', 1), '일본 JPY(100)': (lambda: fx('FX_JPYKRW'), 'JPYKRW=X', 100),
    '유럽 EUR': (lambda: fx('FX_EURKRW'), 'EURKRW=X', 1), '중국 CNY': (lambda: fx('FX_CNYKRW'), 'CNYKRW=X', 1),
    '금': (dict, 'GC=F', 1), '은': (dict, 'SI=F', 1), '구리': (dict, 'HG=F', 1), 'WTI 원유': (dict, 'CL=F', 1), '미국 10년물 금리': (dict, '^TNX', 1), '비트코인': (dict, 'BTC-USD', 1)}
try: OLD = json.load(open(P)).get('items', {})
except Exception: OLD = {}
def one(name):
    f, sym, sc = JOBS[name]
    try: o = f() or {}
    except Exception: o = {}
    lg = yahoo(sym, sc)
    if lg and len(lg['c']) > 20: o['long'] = lg; o['long_src'] = 'yahoo'
    if name in FX_ECOS and (not o.get('long') or len(o['long'].get('c') or []) < 90):
        # 90일 차트·수익률에 야후 장기치가 모자라면 한국은행 시계열로 채운다.
        # (예: 중국 CNY — 야후 CNYKRW=X가 비는 날에는 long 자체가 없어 90일 구간이 비었다.)
        el = ecos_long(FX_ECOS[name])
        if el: o['long'] = el; o['long_src'] = 'ecos'
    old = OLD.get(name, {})
    for k, v in old.items():   # 이번에 못 받은 항목은 지난 값 유지
        if not o.get(k): o[k] = v
    return name, o
with ThreadPoolExecutor(6) as ex: items = dict(ex.map(one, JOBS))
json.dump(dict(updated=dt.datetime.now(KST).isoformat(timespec='minutes'), items=items), open(P, 'w'), ensure_ascii=False, separators=(',', ':'))
print('market_detail:', {k: [x for x in v if v.get(x)] for k, v in items.items()})
