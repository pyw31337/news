#!/usr/bin/env python3
"""이슈 상세의 '사건이 여기까지 온 길'(flow)·'기사로 보는 흐름'(timeline) 기사 썸네일 보강.

원인: flow·timeline 기사는 구글뉴스 RSS 에서 오고 RSS 에는 썸네일이 없다. 링크도 구글 중계 주소라 og:image 를 따라갈 수
없다(중계 주소를 푸는 우회는 쓰지 않는다, CLAUDE.md §7). 그래서 이미지가 flow 140건 중 2건, timeline 376건 중 8건뿐이었다.
og 보강 맵(merge_article_meta.py)도 sources·대표 URL 에만 적용돼 flow·timeline 에는 닿지 않았다.

해결(외부 호출 없음, 결정적): 같은 화면 데이터 안에 이미 확보된 이미지를 기사에 이어 준다. 순서와 근거:
  1) 같은 제목: 태그·구두점·공백을 지운 제목이 같은 다른 기사(네이버 출처·갤러리·다른 이슈)의 이미지 — 같은 기사다.
  2) 같은 이슈에서 비슷한 제목(공통 낱말 비율 0.6 이상): 같은 사건을 다룬 같은 이슈의 기사 이미지.
  3) 같은 이슈의 같은 언론사 기사 이미지: 그 언론사가 이 사건에서 쓴 대표 사진.
  4) 위가 모두 없으면 비워 둔다(화면이 언론사 이니셜 카드로 그린다). 이슈 대표 사진을 아무 기사에나 붙이지 않는다.
기존 값은 덮어쓰지 않고, 어느 근거로 채웠는지 img_via 에 남긴다.
  5) 지난 40일 아카이브(data/archive)에서 같은 제목 기사의 이미지.
  6) (--net, CI 한정) 그래도 없으면 네이버 뉴스 검색 → 같은 기사로 보이는 결과(제목 유사도 0.5 이상)의 언론사 원문 og:image
     (robots.txt 준수)를 표준 WebP 로 R2 에 올리고 data/thumb_cache.json 에 먼저 쌓는다(story_photos.py 와 같은 규칙·같은 한도 파일).
     회차당 --budget 건, 못 찾은 기사는 3일 뒤 다시 시도. 키·한도가 없으면 조용히 건너뛴다(RULE #79).
사용: python scripts/v4/fill_thumbs.py data/today.json [--archive data/archive] [--net data --budget 60]
"""
import argparse, datetime as dt, hashlib, html, json, os, re, sys

TAG = re.compile(r'^\s*(\[[^\]]*\]|【[^】]*】|\([^)]*\)|<[^>]*>)\s*')
WORD = re.compile(r'[0-9A-Za-z가-힣]{2,}')


def key(t):
    t = html.unescape(str(t or ''))
    for _ in range(2):
        t = TAG.sub('', t)
    t = re.sub(r'[^0-9A-Za-z가-힣]+', '', t).lower()
    return hashlib.sha1(t.encode('utf-8')).hexdigest()[:10] if t else ''


def words(t):
    t = TAG.sub('', html.unescape(str(t or '')))
    return {w for w in WORD.findall(t)}


def im(x):
    return (x.get('img') or x.get('image') or '') if isinstance(x, dict) else ''


def archive_index(path, days=40):
    out = {}
    try:
        files = sorted(f for f in os.listdir(path) if re.match(r'^\d{4}-\d{2}-\d{2}\.json$', f))[-days:]
    except OSError:
        return out
    for fn in reversed(files):                                  # 최근 날짜 이미지를 우선
        try:
            doc = json.load(open(os.path.join(path, fn), encoding='utf-8'))
        except Exception:
            continue
        for it in doc.get('issues') or []:
            for x in list(it.get('sources') or []) + list(it.get('gallery') or []) + [it]:
                u = im(x)
                if u and x.get('title'):
                    out.setdefault(key(x['title']), u)
        for x in doc.get('more') or []:
            u = im(x)
            if u and x.get('title'):
                out.setdefault(key(x['title']), u)
    return out


def fill(d, extra=None, cache=None):
    issues = d.get('issues') or []
    by_title = dict(extra or {})       # 제목 키 → 이미지 (전체; 아카이브·캐시 포함)
    for k, e in ((cache or {}).get('ok') or {}).items():
        by_title.setdefault(k, e['url'])
    def learn(x, bucket):
        u = im(x)
        if u and x.get('title'):
            bucket.setdefault(key(x['title']), u)
    per_issue = []
    for it in issues:
        loc = {'t': {}, 'p': {}, 'rows': []}     # 이 이슈 안: 제목 키·언론사 → 이미지, (낱말, 이미지) 목록
        rows = list(it.get('sources') or []) + list(it.get('gallery') or []) + [it]
        for day in it.get('flow') or []:
            rows += list(day.get('items') or [])
        rows += list(it.get('timeline') or [])
        for x in rows:
            u = im(x)
            if not u:
                continue
            t = x.get('title') or ''
            if t:
                by_title.setdefault(key(t), u)
                loc['t'].setdefault(key(t), u)
                loc['rows'].append((words(t), u))
            p = x.get('press') or ''
            if p and x is not it:
                loc['p'].setdefault(p, u)
        per_issue.append(loc)
    for x in d.get('more') or []:
        learn(x, by_title)

    stat = {'title': 0, 'near': 0, 'press': 0}
    d['_thumb_todo'] = []
    for it, loc in zip(issues, per_issue):
        targets = list(it.get('timeline') or [])
        for day in it.get('flow') or []:
            targets += list(day.get('items') or [])
        for x in targets:
            if im(x) or not x.get('title'):
                continue
            k = key(x['title'])
            u, via = by_title.get(k), 'title'
            if not u:
                w = words(x['title'])
                best, bs = '', 0.0
                for rw, ru in loc['rows']:
                    if not w or not rw:
                        continue
                    s = len(w & rw) / float(len(w | rw))
                    if s > bs:
                        best, bs = ru, s
                if bs >= 0.6:
                    u, via = best, 'near'
            if not u and x.get('press') and loc['p'].get(x['press']):
                u, via = loc['p'][x['press']], 'press'
            if u:
                x['img'] = u
                x['img_via'] = via
                stat[via] += 1
            else:
                d['_thumb_todo'].append(x)
    return stat


def net_fill(d, data_dir, budget):
    """네이버 검색 → 원문 og:image → R2. story_photos.py 의 부품을 그대로 쓴다(복사하지 않는다)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    import story_photos as SP
    path = os.path.join(data_dir, 'thumb_cache.json')
    try:
        cache = json.load(open(path, encoding='utf-8'))
    except Exception:
        cache = {}
    cache.setdefault('ok', {}); cache.setdefault('skip', {})
    today = dt.datetime.now(SP.KST).date()
    st = {'tried': 0, 'ok': 0, 'skipped': 0, 'stopped': ''}
    for x in list(d.get('_thumb_todo') or []):
        k = key(x['title'])
        if im(x):
            continue
        if k in cache['ok']:
            x['img'], x['img_via'] = cache['ok'][k]['url'], 'net'; continue
        last = cache['skip'].get(k)
        if last and (today - dt.date.fromisoformat(last)).days < 3:
            st['skipped'] += 1; continue
        if st['tried'] >= budget:
            st['stopped'] = 'budget'; break
        st['tried'] += 1
        q = re.sub(r'\s+', ' ', TAG.sub('', html.unescape(x['title']))).strip()
        res = SP.naver_search(q, usage_path=os.path.join(data_dir, 'db', 'naver_usage.json'), n=10)
        if res is None:
            st['stopped'] = 'search'; break
        img = None; hit = None
        for c in SP.pick_results(q, res)[:3]:
            img = SP.page_image(c['link'])
            if img:
                hit = c; break
        got = SP.store(img, SP.fetch_image, SP.to_webp, SP.default_put) if img else None
        if got:
            cache['ok'][k] = {'url': got[0], 'src': img, 'r2': got[2], 'link': hit['link'], 'at': str(today)}
            x['img'], x['img_via'] = got[0], 'net'; st['ok'] += 1
        else:
            cache['skip'][k] = str(today)
    json.dump(cache, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('today', nargs='?', default='data/today.json')
    ap.add_argument('--archive', default='')
    ap.add_argument('--net', default='', help='data 폴더(지정하면 네이버 검색 보강까지)')
    ap.add_argument('--budget', type=int, default=60)
    a = ap.parse_args()
    d = json.load(open(a.today, encoding='utf-8'))
    cache = {}
    if a.net:
        try:
            cache = json.load(open(os.path.join(a.net, 'thumb_cache.json'), encoding='utf-8'))
        except Exception:
            cache = {}
    s = fill(d, archive_index(a.archive) if a.archive else None, cache)
    print('thumbs: 같은 제목 %(title)d · 비슷한 제목 %(near)d · 같은 언론사 %(press)d' % s, end='')
    if a.net:
        n = net_fill(d, a.net, a.budget)
        print(' · 네이버 검색 시도 %(tried)d 성공 %(ok)d 건너뜀 %(skipped)d %(stopped)s' % n, end='')
    d.pop('_thumb_todo', None)
    json.dump(d, open(a.today, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print()


if __name__ == '__main__':
    main()
