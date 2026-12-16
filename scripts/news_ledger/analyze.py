#!/usr/bin/env python3
"""기사 장부 분석 — 쌓인 기사에서 화면 품질을 올리는 자료를 결정적으로 뽑는다(LLM·외부 호출 없음, §7·RULE #75).

입력  <ledger>/n/YYYY-MM.json (news_ledger.py 가 만든 월별 샤드)
출력  <out>/analysis/
  trends.json        많이 나온 말 400개의 월별 건수 + 최근 급상승 말   → 검색 칩·추이
  onthisday.json     '오늘' 월-일별로 지난 해 같은 날의 가장 널리 보도된 기사(연도당 2건)
  track_history.json 추적 사건(v4_tracks.json)마다 장부에서 찾은 첫 보도·연도별 보도량·이른 기사 3건
화면에는 실측 값(건수·날짜·제목)만 낸다. 제목에 실제로 들어 있는 말만 센다.
사용: python scripts/news_ledger/analyze.py <장부폴더> <out폴더> [v4_tracks.json]
"""
import collections, json, os, re, sys

JOSA = re.compile(r'(에서|으로|에게|까지|부터|은|는|이|가|을|를|의|에|로|과|와|도|만)$')
TOK = re.compile(r'[가-힣]{2,}|[A-Za-z][A-Za-z0-9]{1,}')
STOP = set('대한 위한 통해 관련 이후 지난 오늘 내일 올해 최근 가운데 대해 따라 모두 이번 다시 또다시 사실상 전격 논란 의혹 종합 속보 단독 영상 사진 포토 시각 현장 한편 결국 이어 연속 최초 역대 기록 만에 오는 오전 오후 어제 정부 대통령 한국 서울'.split())


def load(root):
    d = os.path.join(root, 'n')
    out = []
    for fn in sorted(os.listdir(d)):
        if re.match(r'^\d{4}-\d{2}\.json$', fn):
            try:
                doc = json.load(open(os.path.join(d, fn), encoding='utf-8'))
            except Exception:
                continue
            out.append((fn[:7], doc.get('items') or []))
    return out


def toks(t):
    seen = []
    for w in TOK.findall(t or ''):
        if w[0].isascii():
            w = w.upper() if len(w) <= 4 else w
        else:
            w = JOSA.sub('', w) if len(w) > 2 else w
        if len(w) >= 2 and w not in STOP and w not in seen:
            seen.append(w)
    return seen


def trends(shards):
    months = [m for m, _ in shards]
    per_month = {m: len(it) for m, it in shards}
    tot, by = collections.Counter(), collections.defaultdict(collections.Counter)
    for m, items in shards:
        for x in items:
            for w in toks(x['t']):
                tot[w] += 1
                by[w][m] += 1
    N = sum(per_month.values()) or 1
    # 어느 달에나 흔한 말(전체 제목의 1.5% 이상)은 사건을 가리지 못해 뺀다
    terms = [w for w, c in tot.most_common(1500) if c / N < 0.015][:400]
    series = {w: [by[w].get(m, 0) for m in months] for w in terms}
    rising = []
    if len(months) >= 14:
        for w in terms:
            s = series[w]
            recent, base = sum(s[-2:]), sum(s[-14:-2]) / 12.0
            rn = max(1, sum(per_month[m] for m in months[-2:]))
            if recent >= 25 and recent / rn > 3 * (base / max(1, sum(per_month[m] for m in months[-14:-2]) / 12.0) or 1e-9):
                rising.append((recent, w))
    rising = [w for _, w in sorted(rising, reverse=True)[:30]]
    return {'months': months, 'perMonth': [per_month[m] for m in months], 'series': series, 'rising': rising}


MAJOR = set('연합뉴스 KBS MBC SBS YTN JTBC 뉴스1 뉴시스 조선일보 중앙일보 동아일보 한겨레 경향신문 한국경제 매일경제 서울신문 한국일보 세계일보 문화일보 이데일리 머니투데이 연합뉴스TV'.split())
JUNK = re.compile(r'포토|사진|부고|인사|게시판|운세|알림|\[표\]|오늘의|날씨|화보|영상')


def _score(x):
    t = x['t']
    if JUNK.search(t) or not 12 <= len(t) <= 70:
        return -1
    return int(x.get('n') or 1) * 10 + (6 if x.get('p') in MAJOR else 0)


def onthisday(shards):
    best = collections.defaultdict(lambda: collections.defaultdict(list))
    for m, items in shards:
        for x in items:
            d = x.get('d') or ''
            if len(d) == 10 and _score(x) >= 6:             # 여러 언론이 냈거나 주요 언론 기사만
                best[d[5:]][d[:4]].append(x)
    out = {}
    for md, ys in best.items():
        row = []
        for y in sorted(ys):
            for x in sorted(ys[y], key=lambda x: -_score(x))[:2]:
                u = x.get('u', '')
                row.append([int(y), x['t'], x.get('p', ''), '' if 'news.google.com' in u else u])
        out[md] = row
    return out


def track_history(shards, tracks):
    """사건의 대표 인물·주제(ent 첫 항목)가 사건 시작 전에 장부에 얼마나 나왔는지. 흔한 말은 근거에서 뺀다."""
    out = {}
    if not tracks:
        return out
    by_ent = collections.defaultdict(list)
    ents = {(th.get('ent') or [''])[0] for th in tracks.get('threads', [])} - {''}
    N = 0
    for m, items in shards:
        for x in items:
            N += 1
            for w in toks(x['t']):
                if w in ents:
                    by_ent[w].append((x.get('d') or m, x['t'], x.get('p', ''), x.get('u', ''), _score(x)))
    for th in tracks.get('threads', []):
        e = (th.get('ent') or [''])[0]
        rows = by_ent.get(e)
        if not rows or len(rows) / max(N, 1) > 0.004:       # 전체 제목의 0.4% 넘게 나오는 말(지역·정당 등)은 이력으로 보지 않는다
            continue
        start = (th.get('start') or '9999')[:7]
        old = [r for r in rows if r[0][:7] < start]
        if len(old) < 5 or len({r[0][:4] for r in old}) < 2:
            continue
        years = collections.Counter(r[0][:4] for r in rows)
        pick = sorted([r for r in old if r[4] >= 6] or old, key=lambda r: (r[0], -r[4]))[:3]
        out[th['id']] = {'ent': e, 'first': min(r[0] for r in old)[:7], 'n': len(old),
                         'years': {y: years[y] for y in sorted(years)},
                         'ev': [[r[0], r[1], r[2], '' if 'news.google.com' in r[3] else r[3]] for r in pick]}
    return out


def main(argv):
    root, out = argv[1], argv[2]
    shards = load(root)
    if not shards:
        print('장부 없음'); return 0
    d = os.path.join(out, 'analysis')
    os.makedirs(d, exist_ok=True)
    tr = None
    if len(argv) > 3 and os.path.isfile(argv[3]):
        tr = json.load(open(argv[3], encoding='utf-8'))
    for name, obj in (('trends.json', trends(shards)), ('onthisday.json', onthisday(shards)), ('track_history.json', track_history(shards, tr))):
        with open(os.path.join(d, name), 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    print('장부 분석: 월 %d개, 급상승 %d, 이력 사건 %d' % (len(shards), len(json.load(open(os.path.join(d, 'trends.json')))['rising']),
                                              len(json.load(open(os.path.join(d, 'track_history.json'))))))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
