#!/usr/bin/env python3
"""이슈 상세의 '사건이 여기까지 온 길'(flow)·'기사로 보는 흐름'(timeline) 기사 썸네일 보강.

원인: flow·timeline 기사는 구글뉴스 RSS 에서 오고 RSS 에는 썸네일이 없다. 링크도 구글 중계 주소라 og:image 를 따라갈 수
없다(중계 주소를 푸는 우회는 쓰지 않는다, CLAUDE.md §7). 그래서 이미지가 flow 140건 중 2건, timeline 376건 중 8건뿐이었다.
og 보강 맵(merge_article_meta.py)도 sources·대표 URL 에만 적용돼 flow·timeline 에는 닿지 않았다.

해결: 이미 확보된 이미지를 기사에 이어 준다. 순서와 근거:
  1) 같은 제목: 태그·구두점·공백을 지운 제목이 같은 다른 기사(네이버 출처·갤러리·다른 이슈)의 이미지 — 같은 기사다.
     학습 범위는 오늘 데이터의 sources·gallery·flow·timeline·more·엔티티 timeline, 지난 40일 아카이브의
     sources·gallery·flow·timeline·more, story 캐시(data/story_photos.json)·thumb 캐시다(전부 정규화 제목 정확 일치).
  2) 같은 이슈에서 비슷한 제목(공통 낱말 비율 0.6 이상): 같은 사건을 다룬 같은 이슈의 기사 이미지.
  3) 위가 모두 없으면 비워 둔다(화면이 언론사 이니셜 카드로 그린다). 언론사만 같다는 이유로 다른 기사 사진을 붙이지 않는다.
기존 값은 덮어쓰지 않고, 어느 근거로 채웠는지 img_via 에 남긴다.
  4) (--net, CI 한정) 그래도 없으면 네이버 뉴스 검색 → 정규화 제목이 정확히 일치하는 결과만 골라 언론사 원문
     og:image(robots.txt 준수, 건당 최대 OG_TRIES 회 시도)를 표준 WebP 로 R2 에 올리고 data/thumb_cache.json 에
     먼저 쌓는다(story_photos.py 와 같은 규칙·같은 한도 파일). 회차당 --budget(기본 200)건, 못 찾은 기사는
     1일 뒤 다시 시도. 대상은 이슈 라운드로빈으로 돌리고, 이슈 안에서는 flow·최신 기사를 먼저 시도한다.
저장: 결정적 채움 직후 today.json 을 먼저 저장하고, net 보강은 진행할 때마다 증분 저장한다. 시간 초과나
net 실패가 나도 이미 채운 썸네일은 남는다. 채운 건수·경로별 잔여·실패 건수는 today.json 옆
thumbnail_fill.json 에 기록해 measure_thumbnail_coverage.py 가 thumbnail_coverage 에 병합한다.
사용: python scripts/v4/fill_thumbs.py data/today.json [--archive data/archive] [--net data --budget 200]
"""
import argparse, datetime as dt, hashlib, html, json, os, re, sys
import time

TAG = re.compile(r'^\s*(\[[^\]]*\]|【[^】]*】|\([^)]*\)|<[^>]*>)\s*')
WORD = re.compile(r'[0-9A-Za-z가-힣]{2,}')
DEFAULT_BUDGET = 200          # 회차당 네이버 보강 시도 상한(대상 약 511건이라 60건으로는 뒤쪽이 굶었다)
OG_TRIES = 3                  # 기사 1건당 og:image 시도 상한
RETRY_DAYS = 1                # 실패한 기사 재시도 간격(일)
STATS_NAME = 'thumbnail_fill.json'
NET_SECONDS = 300             # 네이버 보강에 쓰는 시간 상한(초) — 워크플로 단계 제한 6분보다 먼저 스스로 멈춘다
CACHE_V = 2                   # 올리면 '사진 없음' 기록만 비운다(찾아 둔 사진은 그대로)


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


def _learn(x, bucket):
    if isinstance(x, dict):
        u = im(x)
        if u and x.get('title'):
            bucket.setdefault(key(x['title']), u)


def _issue_rows(it):
    rows = list(it.get('sources') or []) + list(it.get('gallery') or []) + [it]
    rows += list(it.get('timeline') or [])
    for day in it.get('flow') or []:
        rows += list(day.get('items') or [])
    return rows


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
            for x in _issue_rows(it):
                _learn(x, out)
        for ent in doc.get('entities') or []:
            for x in ent.get('timeline') or []:
                _learn(x, out)
        for x in doc.get('more') or []:
            _learn(x, out)
    return out


def story_index(path):
    """story 캐시(data/story_photos.json)의 ok 항목을 정규화 제목 정확 일치로 학습한다."""
    out = {}
    try:
        doc = json.load(open(path, encoding='utf-8'))
    except Exception:
        return out
    for e in (doc.get('ok') or {}).values():
        if isinstance(e, dict) and e.get('title') and e.get('url'):
            out.setdefault(key(e['title']), e['url'])
    return out


def _targets(it):
    """(경로, 날짜문자열, 기사) 목록. flow 가 timeline 보다 먼저, 같은 경로에서는 최신 먼저."""
    rows = []
    for day in it.get('flow') or []:
        for x in day.get('items') or []:
            rows.append(('flow', str(x.get('t') or x.get('date') or day.get('date') or ''), x))
    for x in it.get('timeline') or []:
        rows.append(('timeline', str(x.get('t') or x.get('date') or ''), x))
    rows.sort(key=lambda r: r[1], reverse=True)
    rows.sort(key=lambda r: 0 if r[0] == 'flow' else 1)         # 안정 정렬: 경로 안 최신순 유지
    return rows


def remaining_by_path(d):
    out = {'flow': 0, 'timeline': 0}
    for it in d.get('issues') or []:
        for kind, _when, x in _targets(it):
            if x.get('title') and not im(x):
                out[kind] += 1
    return out


def fill(d, extra=None, cache=None):
    issues = d.get('issues') or []
    by_title = dict(extra or {})       # 제목 키 → 이미지 (전체; 아카이브·story 캐시 포함)
    for k, e in ((cache or {}).get('ok') or {}).items():
        if isinstance(e, dict) and e.get('url'):
            by_title.setdefault(k, e['url'])
    per_issue = []
    for it in issues:
        loc = {'rows': []}                       # 이 이슈 안: (낱말, 이미지) 목록
        for x in _issue_rows(it):
            u = im(x)
            if not u:
                continue
            t = x.get('title') or ''
            if t:
                by_title.setdefault(key(t), u)
                loc['rows'].append((words(t), u))
        per_issue.append(loc)
    for x in d.get('more') or []:
        _learn(x, by_title)
    for ent in d.get('entities') or []:          # 엔티티 timeline 기사도 정확 제목 학습 대상
        for x in ent.get('timeline') or []:
            _learn(x, by_title)

    stat = {'title': 0, 'near': 0}
    queues = []
    for it, loc in zip(issues, per_issue):
        queue = []
        for _kind, _when, x in _targets(it):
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
            if u:
                x['img'] = u
                x['img_via'] = via
                stat[via] += 1
            else:
                queue.append(x)
        queues.append(queue)
    # 이슈 라운드로빈: 앞쪽 이슈가 예산을 독식해 뒤쪽 이슈·flow 차례가 늦지 않게 한 건씩 돌아가며 시도한다.
    todo = []
    while any(queues):
        for queue in queues:
            if queue:
                todo.append(queue.pop(0))
    d['_thumb_todo'] = todo
    stat['todo'] = len(todo)
    stat['remaining_by_path'] = remaining_by_path(d)
    return stat


def _dump(obj, path):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path)


def save_today(d, path):
    _dump({k: v for k, v in d.items() if k != '_thumb_todo'}, path)


def write_stats(stats, d, path):
    stats['remaining_by_path'] = remaining_by_path(d)
    stats['remaining_total'] = sum(stats['remaining_by_path'].values())
    stats['filled_total'] = sum(stats['filled'].values())
    stats['updated_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
    _dump(stats, path)


def net_fill(d, data_dir, budget, progress=None):
    """네이버 검색 → 원문 og:image → R2. story_photos.py 의 부품을 그대로 쓴다(복사하지 않는다).

    progress(st) 는 기사 한 건을 처리할 때마다 불린다(증분 저장용). 실패는 st['failed'] 에 세고
    다음 기사로 넘어간다 — 조용히 사라지지 않는다.
    """
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    import story_photos as SP
    path = os.path.join(data_dir, 'thumb_cache.json')
    try:
        cache = json.load(open(path, encoding='utf-8'))
    except Exception:
        cache = {}
    cache.setdefault('ok', {}); cache.setdefault('skip', {})
    if cache.get('v') != CACHE_V:                # 프로그램 오류로 잘못 쌓인 '사진 없음' 기록을 한 번 비운다
        cache['skip'], cache['v'] = {}, CACHE_V
    today = dt.datetime.now(SP.KST).date(); started = time.monotonic()
    st = {'tried': 0, 'ok': 0, 'skipped': 0, 'failed': 0, 'og_tries': 0, 'cache_hits': 0, 'errors': 0, 'last_error': '',
          'stopped': ''}
    for x in list(d.get('_thumb_todo') or []):
        k = key(x['title'])
        if im(x):
            continue
        if k in cache['ok']:
            x['img'], x['img_via'] = cache['ok'][k]['url'], 'net'
            st['cache_hits'] += 1
            if progress:
                progress(st)
            continue
        last = cache['skip'].get(k)
        try:
            recent = bool(last) and (today - dt.date.fromisoformat(last)).days < RETRY_DAYS
        except ValueError:
            recent = False
        if recent:
            st['skipped'] += 1
            continue
        if st['tried'] >= budget:
            st['stopped'] = 'budget'; break
        if time.monotonic() - started > NET_SECONDS:
            st['stopped'] = 'time'; break
        st['tried'] += 1
        try:
            q = re.sub(r'\s+', ' ', TAG.sub('', html.unescape(x['title']))).strip()
            res = SP.naver_search(q, usage_path=os.path.join(data_dir, 'db', 'naver_usage.json'), n=30)
            if res is None:
                st['stopped'] = 'search'
                st['failed'] += 1
                break
            # 채택은 정규화 제목 정확 일치만 — 비슷한 제목의 다른 기사 사진은 붙이지 않는다.
            exact = [c for c in SP.pick_results(q, res) if key(SP.CLEAN(c.get('title'))) == k]
            img = None; hit = None
            for c in exact[:OG_TRIES]:
                st['og_tries'] += 1
                img = SP.page_image(c['link'])
                if img:
                    hit = c; break
            got = SP.store(img, SP.fetch_image, SP.to_webp, SP.default_put) if img else None
        except Exception as e:                   # 오류는 '사진 없음'이 아니다 — 세어 두고 다음 회차에 다시 시도한다
            st['failed'] += 1; st['errors'] += 1; st['last_error'] = repr(e)[:200]
            if progress:
                progress(st)
            continue
        if got:
            cache['ok'][k] = {'url': got[0], 'src': img, 'r2': got[2], 'link': hit['link'], 'at': str(today)}
            x['img'], x['img_via'] = got[0], 'net'; st['ok'] += 1
        else:
            cache['skip'][k] = str(today)
            st['failed'] += 1
        _dump(cache, path)                       # 캐시도 증분 저장 — 시간 초과에도 성공분이 남는다
        if progress:
            progress(st)
    _dump(cache, path)
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('today', nargs='?', default='data/today.json')
    ap.add_argument('--archive', default='')
    ap.add_argument('--net', default='', help='data 폴더(지정하면 네이버 검색 보강까지)')
    ap.add_argument('--budget', type=int, default=DEFAULT_BUDGET)
    a = ap.parse_args()
    d = json.load(open(a.today, encoding='utf-8'))
    data_dir = a.net or os.path.dirname(os.path.abspath(a.today))
    cache = {}
    if a.net:
        try:
            cache = json.load(open(os.path.join(a.net, 'thumb_cache.json'), encoding='utf-8'))
        except Exception:
            cache = {}
    extra = archive_index(a.archive) if a.archive else {}
    for k, u in story_index(os.path.join(data_dir, 'story_photos.json')).items():
        extra.setdefault(k, u)
    s = fill(d, extra, cache)
    stats = {'stage': 'deterministic', 'budget': a.budget, 'todo_before_net': s['todo'],
             'filled': {'title': s['title'], 'near': s['near'], 'net': 0, 'cache': 0},
             'net': None, 'error': ''}
    stats_path = os.path.join(os.path.dirname(os.path.abspath(a.today)), STATS_NAME)
    save_today(d, a.today)                       # 결정적 채움을 먼저 저장 — net 이 죽어도 남는다
    write_stats(stats, d, stats_path)
    print('thumbs: 같은 제목 %(title)d · 비슷한 제목 %(near)d · 잔여 %(todo)d' % s, end='')
    if a.net:
        stats['stage'] = 'net'
        saved = {'tried': -1, 'ok': -1}
        def progress(st):
            stats['filled']['net'] = st['ok']
            stats['filled']['cache'] = st['cache_hits']
            stats['net'] = dict(st)
            if st['ok'] != saved['ok'] or st['tried'] % 10 == 0:
                saved.update(tried=st['tried'], ok=st['ok'])
                save_today(d, a.today)           # net 보강 증분 저장
                write_stats(stats, d, stats_path)
        try:
            n = net_fill(d, a.net, a.budget, progress=progress)
            stats['filled']['net'] = n['ok']
            stats['filled']['cache'] = n['cache_hits']
            stats['net'] = n
            print(' · 네이버 검색 시도 %(tried)d 성공 %(ok)d 실패 %(failed)d 건너뜀 %(skipped)d 오류 %(errors)d %(last_error)s %(stopped)s' % n, end='')
        except Exception as e:                   # 실패를 통계 파일에 남기고 결정적 채움은 유지한다
            stats['error'] = repr(e)
            print(' · 네이버 보강 실패 %r' % (e,), end='', file=sys.stderr)
    d.pop('_thumb_todo', None)
    stats['stage'] = 'error' if stats['error'] else 'done'
    save_today(d, a.today)
    write_stats(stats, d, stats_path)
    print(' · 경로별 잔여 %s' % (stats['remaining_by_path'],))


if __name__ == '__main__':
    main()
