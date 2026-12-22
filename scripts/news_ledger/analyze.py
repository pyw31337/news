#!/usr/bin/env python3
"""기사 장부 분석 — 쌓인 기사에서 화면 품질을 올리는 자료를 결정적으로 뽑는다(LLM·외부 호출 없음, §7·RULE #75).

입력  <ledger>/n/YYYY-MM.json (news_ledger.py 가 만든 월별 샤드)
출력  <out>/analysis/
  trends.json        많이 나온 말 400개의 월별 건수 + 최근 급상승 말   → 검색 칩·추이
  onthisday/MM-DD.json  그 월-일에 지난 해 같은 날의 가장 널리 보도된 기사(연도당 2건)
  track_history.json 추적 사건(v4_tracks.json)마다 장부에서 찾은 첫 보도·연도별 보도량·이른 기사 3건
화면에는 실측 값(건수·날짜·제목)만 낸다. 제목에 실제로 들어 있는 말만 센다.
사용: python scripts/news_ledger/analyze.py <장부폴더> <out폴더> [v4_tracks.json]
"""
import collections, datetime as dt, json, os, re, sys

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


def write_onthisday(d, otd, base=None):
    """하루치씩 나눠 낸다(onthisday/MM-DD.json). 화면은 오늘 8줄만 쓰는데 1년치 600KB를 받던 문제(2026-12-22).
    배포가 며칠 멈춰도 비지 않게 어제 전후 열흘치만 만든다."""
    base = base or (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=9)).date()
    out = os.path.join(d, 'onthisday')
    os.makedirs(out, exist_ok=True)
    for k in range(-2, 9):
        day = base + dt.timedelta(days=k)
        rows = [r for r in otd.get(day.strftime('%m-%d'), []) if r[0] < day.year]
        with open(os.path.join(out, day.strftime('%m-%d') + '.json'), 'w', encoding='utf-8') as f:
            json.dump(sorted(rows, key=lambda r: -r[0])[:8], f, ensure_ascii=False, separators=(',', ':'))


# 지역·정당·지수·대기업 단독 이름은 사건 이력이 아니라 흔한 말의 이력이라 뺀다(2005년부터 수백 건으로 부풀던 문제)
GENERIC_ENT = set('삼성 삼성전자 현대차 코스피 코스닥 유럽 이란 민주당 국민의힘 강원 진주 보령 영등포 우크라 AI 정부 국회 검찰 경찰 법원 서울 한국 미국 중국 일본'.split())


def track_history(shards, tracks):
    """사건의 대표 인물·주제(ent 첫 항목)가 사건 시작 전에 장부에 얼마나 나왔는지. 흔한 말은 근거에서 뺀다."""
    out = {}
    if not tracks:
        return out
    by_ent = collections.defaultdict(list)
    ents = {(th.get('ent') or [''])[0] for th in tracks.get('threads', [])} - {''} - GENERIC_ENT
    N = 0
    for m, items in shards:
        for x in items:
            N += 1
            for w in toks(x['t']):
                if w in ents:
                    by_ent[w].append((x.get('d') or m, x['t'], x.get('p', ''), x.get('u', ''), _score(x)))
    for th in tracks.get('threads', []):
        e = (th.get('ent') or [''])[0]
        if e in GENERIC_ENT:
            continue
        rows = by_ent.get(e)
        if rows:  # 같은 날짜·같은 제목 중복 수집은 한 건으로 센다
            seen_rows, uniq = set(), []
            for r in rows:
                k = (r[0], re.sub(r'[^0-9A-Za-z가-힣]', '', r[1].lower()))
                if k not in seen_rows:
                    seen_rows.add(k)
                    uniq.append(r)
            rows = uniq
        if not rows or len(rows) / max(N, 1) > 0.004:       # 전체 제목의 0.4% 넘게 나오는 말(지역·정당 등)은 이력으로 보지 않는다
            continue
        start = (th.get('start') or '9999')[:7]
        old = [r for r in rows if r[0][:7] < start]
        if len(old) < 5 or len({r[0][:4] for r in old}) < 2:
            continue
        years = collections.Counter(r[0][:4] for r in old)  # 사건 시작 전 이력만: 수집 밀도가 다른 올해 건수와 섞지 않는다
        pick = sorted([r for r in old if r[4] >= 6] or old, key=lambda r: (r[0], -r[4]))[:3]
        first = min(r[0] for r in old)[:7]
        out[th['id']] = {'ent': e, 'first': first, 'n': len(old), 'ledger_from': shards[0][0] if shards else '', 'first_censored': bool(shards and first <= shards[0][0]),
                         'years': {y: years[y] for y in sorted(years)},
                         'ev': [[r[0], r[1], r[2], '' if 'news.google.com' in r[3] else r[3]] for r in pick]}
    out['_quality'] = {'months': len(shards), 'from': shards[0][0] if shards else '', 'to': shards[-1][0] if shards else '', 'items': N, 'histories': len(out)}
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
    for name, obj in (('trends.json', trends(shards)), ('track_history.json', track_history(shards, tr))):
        with open(os.path.join(d, name), 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    write_onthisday(d, onthisday(shards))
    print('장부 분석: 월 %d개, 급상승 %d, 이력 사건 %d' % (len(shards), len(json.load(open(os.path.join(d, 'trends.json')))['rising']),
                                              len(json.load(open(os.path.join(d, 'track_history.json'))))))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
