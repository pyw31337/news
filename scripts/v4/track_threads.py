#!/usr/bin/env python3
"""누적 추적 — 날짜별 아카이브(data/archive/*.json)의 이슈·기사를 이어 붙여 '며칠째 이어지는 사건'을 만든다.

같은 사건이 날마다 새 이슈 id로 잡히므로, 날짜를 가로질러 같은 인물·핵심어를 나눠 가진 이슈를 한 줄로 잇는다.
  - 흔한 말(대통령·이재명·코스피 …)은 연결 근거에서 뺀다(전체 이슈의 1%를 넘게 나오는 말).
  - 서로 다른 말이 3개 이상(아주 드문 말이면 2개) 겹쳐야 잇는다. 한 단어만 겹치면 잇지 않는다.
  - 각 이슈는 앞선 60일 안에서 가장 많이 겹치는 이슈 하나에만 잇는다(사슬이 한 덩어리로 커지는 것 방지).
  - 보도일이 2일 이상인 묶음 = 추적 사건. 최근 일주일 안에 새로 시작한 사건(아직 하루치)도 '새로 시작'으로 올려 앞으로 이어지는지 지켜본다.
외부 호출·LLM 없음, 같은 입력이면 같은 출력(RULE #75·§7). 결과: <out>/v4_tracks.json
사용: python scripts/v4/track_threads.py --data data --out _site/data
"""
import argparse, collections, hashlib, json, math, os, re, sys
from datetime import date, datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))
DAY = re.compile(r'^(\d{4}-\d{2}-\d{2})\.json$')
JOSA = re.compile(r'(은|는|이|가|을|를|의|에|에서|로|으로|과|와|도|만)$')
INFLECT = re.compile(r'(?<=..)(한|하다|하는|했다|해|할|된|되는|됐다|될|인|적|안|서|며)$')
TAG = re.compile(r'^\s*(\[[^\]]*\]|【[^】]*】|\([^)]*\))\s*')
MAX_EV = 6
LINK3, LINK2 = 1.73, 1.7
# 매일 반복되는 지수·기관·일반어는 같은 사건을 잇는 근거로 쓰지 않는다(뉴욕증시·AI 같은 말이 수백 건을 한 사건으로 뭉치던 문제)
GENERIC_LINK = set("AI 뉴욕증시 코스피 코스닥 환율 유가 금리 물가 수출 수입 정부 대통령 국회 검찰 경찰 법원 장관 의원 시장 기업 투자 주가 실적 매출 영업이익 삼성전자 삼성 현대차".split())


def _stem(w):
    return JOSA.sub('', w) if len(w) > 2 else w


def _ord(d):
    y, m, dd = map(int, d.split('-'))
    return date(y, m, dd).toordinal()


def load_rows(src):
    rows = []
    for fn in sorted(os.listdir(src)):
        m = DAY.match(fn)
        if not m:
            continue
        try:
            with open(os.path.join(src, fn), encoding='utf-8') as f:
                x = json.load(f)
        except Exception:
            continue
        if not isinstance(x, dict):
            continue
        day = m.group(1)
        for it in x.get('issues') or []:
            if it.get('title'):
                rows.append((day, it, False))
        for it in x.get('more') or []:
            if it.get('title'):
                rows.append((day, it, True))
    return rows


def clean_title(t):
    t = TAG.sub('', str(t or '')).strip()
    return re.sub(r'\s+', ' ', t)


TOPICS = [
    ('정치', '대통령 국회 의원 정당 민주당 국민의힘 탄핵 선거 장관 청문 영부인 대법원장'),
    ('경제', '코스피 주가 환율 금리 부동산 아파트 수출 기업 삼성전자 현대차 매출 영업이익'),
    ('세계', '미국 중국 일본 러시아 우크라 이스라엘 트럼프 유럽 나토 관세'),
    ('과학', '엔비디아 젠슨 GPU 인공지능 AI 반도체 우주 누리호 로켓 로봇'),
    ('문화·연예', '배우 가수 영화 드라마 방송 콘서트 아이돌 예능'),
    ('스포츠', '축구 야구 농구 올림픽 월드컵 선수 감독 리그'),
    ('사회', '수능 교육부 학교 학생 경찰 검찰 법원 재판 화재 사고 병원 리트 로스쿨 만점'),
]
def classify_topic(text, fallback=''):
    s = str(text or '')
    scored = [(sum(s.count(w) for w in words.split()), name) for name, words in TOPICS]
    best = max(scored)
    if best[0]:
        return best[1]
    if fallback in ('정치', '사회', '경제', '세계', '스포츠'):
        return fallback
    if fallback in ('과학', 'IT'):
        return '과학'
    if fallback in ('문화', '연예'):
        return '문화·연예'
    return '기타'
def build(rows, today=None):
    N = len(rows)
    if not N:
        return {'threads': []}
    # 인물·키워드·제목에 같은 말이 겹쳐 나와도 근거는 한 번만 센다. (예전에는 한 단어가 세 번 세어져
    # '탄핵' 하나만 겹쳐도 전기료 기사가 탄핵 사건에 붙었다 — 2026-12-22)
    toks, df = [], collections.Counter()
    for _, it, _m in rows:
        t = set()
        for e in it.get('entities') or []:
            if _stem(str(e)) not in GENERIC_LINK:
                t.add(_stem(str(e)))
        for k in (it.get('keywords') or [])[:8]:
            if len(str(k)) >= 2 and _stem(str(k)) not in GENERIC_LINK:
                t.add(_stem(str(k)))
        for w in re.findall(r'[0-9A-Za-z가-힣]{2,}', clean_title(it.get('title'))):
            w = _stem(w)
            if w not in GENERIC_LINK:
                t.add(w)
        t = {w for w in t if not (INFLECT.search(w) and INFLECT.sub('', w) in t)}   # '참담'·'참담한'은 한 말로 센다
        toks.append(t)
        df.update(t)
    idf = {w: math.log(N / c) for w, c in df.items()}
    common = {w for w, c in df.items() if c > N * 0.01}
    inv = collections.defaultdict(list)
    for i, t in enumerate(toks):
        for w in t:
            if w not in common:
                inv[w].append(i)
    days = [_ord(d) for d, _, _ in rows]
    # 서로 다른 말 3개 이상이 겹치거나, 아주 드문 말 2개가 겹칠 때만 같은 사건으로 잇는다.
    # 기준은 전체 기사 수(lnN)에 맞춰 움직여 아카이브가 쌓여도 엄격함이 유지된다.
    need3, need2 = LINK3 * math.log(max(N, 2)), LINK2 * math.log(max(N, 2))
    parent = list(range(N))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for i in range(N):
        sc, sh = collections.Counter(), collections.Counter()
        for w in toks[i]:
            if w in common:
                continue
            for j in inv[w]:
                if days[j] < days[i] and days[i] - days[j] <= 60:
                    sc[j] += idf[w]
                    sh[j] += 1
        best, bs = None, 0
        for j, s in sc.items():
            if (sh[j] >= 3 and s >= need3) or (sh[j] == 2 and s >= need2):
                if s > bs:
                    best, bs = j, s
        if best is not None:
            parent[find(i)] = find(best)
    comp = collections.defaultdict(list)
    for i in range(N):
        comp[find(i)].append(i)

    last_day = max(days)
    out = []
    for idx in comp.values():
        idx.sort(key=lambda i: (days[i], -(rows[i][1].get('mentions') or 0)))
        dset = sorted({rows[i][0] for i in idx})
        fresh = len(dset) < 2
        if fresh and days[idx[0]] < last_day - 6:
            continue
        # 대표 제목·사진: 보도가 가장 많았던 이슈
        top = max(idx, key=lambda i: ((rows[i][1].get('mentions') or 0), days[i]))
        it0 = rows[top][1]
        # 사슬로 이어지다 대표 보도와 겹치는 말이 하나도 없게 된 기사는 이 사건에서 뺀다
        idx = [i for i in idx if i == top or toks[i] & toks[top]]
        dset = sorted({rows[i][0] for i in idx})
        if len(dset) < 2 and days[top] < last_day - 6:
            continue
        fresh = len(dset) < 2
        img = ''
        for i in sorted(idx, key=lambda i: -(rows[i][1].get('mentions') or 0)):
            im = rows[i][1].get('image') or ''
            if im:
                img = im
                break
        cats = collections.Counter(rows[i][1].get('category') for i in idx if rows[i][1].get('category'))
        ents = collections.Counter(e for i in idx for e in (rows[i][1].get('entities') or []))
        # 하루에 하나씩 대표 보도를 이어 연표를 만든다
        by_day = {}
        for i in idx:
            d = rows[i][0]
            if d not in by_day or (rows[i][1].get('mentions') or 0) > (rows[by_day[d]][1].get('mentions') or 0):
                by_day[d] = i
        ev_idx = [by_day[d] for d in sorted(by_day)]
        if len(ev_idx) > MAX_EV:
            keep = [ev_idx[0]] + ev_idx[-(MAX_EV - 1):]
            ev_idx = keep
        ev = [[rows[i][0], clean_title(rows[i][1].get('title')), rows[i][1].get('url') or '', rows[i][1].get('press') or ''] for i in ev_idx]
        seen_titles, dedup_ev = set(), []  # 같은 제목이 날짜만 바꿔 반복되는 연표는 마지막 한 건만 남긴다
        for e in reversed(ev):
            k = re.sub(r'[^0-9A-Za-z가-힣]', '', e[1].lower())
            if k and k not in seen_titles:
                seen_titles.add(k)
                dedup_ev.append(e)
        ev = list(reversed(dedup_ev))
        if not fresh and len(ev) < 2:
            continue   # 같은 제목의 기사 한 건이 이틀 목록에 남아 있던 것뿐, 이어진 보도가 아니다
        out.append({
            'id': 't' + hashlib.sha1((rows[idx[0]][0] + str(rows[idx[0]][1].get('id') or rows[idx[0]][1].get('title'))).encode('utf-8')).hexdigest()[:9],
            'title': clean_title(it0.get('title')),
            'cat': classify_topic(clean_title(it0.get('title')) + ' ' + ' '.join(e for e, _ in ents.most_common(5)) + ' ' + ' '.join(e[1] for e in ev), cats.most_common(1)[0][0] if cats else ''),
            'start': dset[0],
            'last': dset[-1],
            'days': len(dset),
            'n': sum((rows[i][1].get('mentions') or 1) for i in idx),
            'pr': max((rows[i][1].get('presses') or 0) for i in idx),
            'img': img,
            'ent': [e for e, _ in ents.most_common(3)],
            'new': fresh,
            'ev': ev,
        })
    out.sort(key=lambda t: (t['last'], t['n']), reverse=True)
    return {'threads': out, 'range': {'from': min(r[0] for r in rows), 'to': max(r[0] for r in rows)}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default='data')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    src = os.path.join(a.data, 'archive')
    if not os.path.isdir(src):
        print('[track] data/archive 없음 — 건너뜀')
        return 0
    res = build(load_rows(src))
    res['updated'] = datetime.now(KST).isoformat(timespec='seconds')
    os.makedirs(a.out, exist_ok=True)
    p = os.path.join(a.out, 'v4_tracks.json')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, separators=(',', ':'))
    # 하루 한 번 요약 알림(assets/v6/alert.js)이 읽는 가벼운 파일: 마지막 날에 보도가 있던 사건의 이름만
    day = res['range']['to']
    with open(os.path.join(a.out, 'v4_track_latest.json'), 'w', encoding='utf-8') as f:
        json.dump({'date': day, 'today': {t['id']: t['title'] for t in res['threads'] if t['last'] == day}}, f, ensure_ascii=False, separators=(',', ':'))
    th = res['threads']
    print('[track] 누적 추적 %d건(2일 이상 %d, 새로 시작 %d) → %s (%.0fKB)' % (len(th), sum(1 for t in th if not t['new']), sum(1 for t in th if t['new']), p, os.path.getsize(p) / 1024))
    return 0


if __name__ == '__main__':
    sys.exit(main())
