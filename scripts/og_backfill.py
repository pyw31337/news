"""수집 기사 대표 이미지(og:image) 보강 → R2 img/og/<hh>/<해시>.webp(뉴스 썸네일 서빙본 예외: 긴 변 720px·q82·200KB 상한, 원본·고해상도 후보 우선), 추가 전용.
  python scripts/og_backfill.py <data> [--upload] [--max N] [--sec S]
대상 우선순위: 1계층 인물 기사 타임라인(db/people/t) → 기사 DB(db/articles). news.google.com(중계 주소)은 제외.
robots.txt를 지키고, 같은 사이트는 1.5초에 한 번만, 회차당 --max 건·--sec 초 안에서만. 실패는 30일 뒤 다시.
목록: db/og/map.json {u: {기사주소: [키, 폭, 높이]}, skip: {기사주소: 날짜}} — 지우지 않고 더하기만.
"""
import argparse, datetime as dt, glob, gzip, hashlib, html, io, json, os, re, sys, time, urllib.parse, urllib.request, urllib.error, urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
import threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from image_hires import article_image_candidates, upgrade_candidates; from img_spec import MAX_SIDE, RECOLLECT_BELOW, encode_webp

UA = 'NewsBoardThumb/1.0 (+https://github.com/pyw31337/news)'
NOW = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
OG = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:image(?::url|:secure_url)?|twitter:image(?::src)?)["\'][^>]*>', re.I)
CONTENT = re.compile(r'content=["\']([^"\']+)["\']', re.I)
META_DATE = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:article:published_time|datepublished|publishdate|date)["\'][^>]+content=["\']([^"\']+)', re.I)
META_DESC = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:description|description|twitter:description)["\'][^>]+content=["\']([^"\']+)', re.I)
SKIP_HOST = re.compile(r'(^|\.)news\.google\.com$')
ROBOTS, LAST, LOCK = {}, defaultdict(float), threading.Lock()


def jl(p, d):
    try:
        return json.load(gzip.open(p, 'rt') if p.endswith('.gz') else open(p))
    except Exception:
        return d


def allowed(u):
    p = urllib.parse.urlsplit(u); base = p.scheme + '://' + p.netloc
    with LOCK:
        rp = ROBOTS.get(base)
    if rp is None:
        rp = urllib.robotparser.RobotFileParser()
        try:
            raw = urllib.request.urlopen(urllib.request.Request(base + '/robots.txt', headers={'User-Agent': UA}), timeout=15).read(200000).decode('utf-8', 'ignore')
            rp.parse(raw.splitlines())
        except Exception:
            rp.parse([])
        with LOCK:
            ROBOTS[base] = rp
    return rp.can_fetch(UA, u)


def polite(host):
    while True:
        with LOCK:
            w = LAST[host] + 1.5 - time.time()
            if w <= 0:
                LAST[host] = time.time(); return
        time.sleep(w)


def get(u, limit):
    polite(urllib.parse.urlsplit(u).netloc)
    r = urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': '*/*'})
    for n in range(3):
        try:
            with urllib.request.urlopen(r, timeout=20) as x:
                return x.read(limit), x.geturl()
        except urllib.error.HTTPError as e:
            # 403/401은 재시도해도 robots/접근 정책이므로 즉시 보류한다.
            if e.code not in (408, 425, 429, 500, 502, 503, 504): raise
            try: delay = min(10, max(2, int(e.headers.get('Retry-After', '2'))))
            except Exception: delay = 2 * (n + 1)
            time.sleep(delay)
    raise urllib.error.HTTPError(u, 503, 'temporary retry exhausted', {}, None)


def og_image(u):
    if not allowed(u):
        return None, 'robots', {}
    body, final = get(u, 600000)
    text = body.decode('utf-8', 'ignore')
    meta = {}
    dm = META_DATE.search(text)
    if dm:
        raw = html.unescape(dm.group(1)).strip()
        try:
            meta['t'] = dt.datetime.fromisoformat(raw.replace('Z', '+00:00')).astimezone(NOW.tzinfo).isoformat(timespec='seconds')
        except ValueError:
            if re.match(r'^\d{4}-\d{2}-\d{2}', raw): meta['t'] = raw[:19]
    sm = META_DESC.search(text)
    if sm: meta['desc'] = html.unescape(sm.group(1)).strip()[:300]
    cands = article_image_candidates(text, final)  # og:url 일치하는 기사 자신의 대표 메타만(관련 기사·목록 사진 제외)
    if not cands:
        return None, 'no_og', meta
    img = cands[0]
    if not img.startswith('http') or re.search(r'logo|default|noimage|no_image|blank', img, re.I):
        return None, 'generic', meta
    return img, '', meta


def webp(blob):
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(blob)) as s:
        s.load(); im = ImageOps.exif_transpose(s).convert('RGB')
    if min(im.size) < 160:
        raise ValueError('small')
    # 뉴스 썸네일 서빙본 예외(img_spec): 긴 변 720·q82·200KB 상한, 초과 시 q76→q70→640 단계 하향
    return encode_webp(im, method=6)


def targets(data):
    PD = os.path.join(data, 'db', 'people')
    out, seen = [], set()
    for f in sorted(glob.glob(os.path.join(PD, 't', '*', '*', '*.json.gz')), reverse=True):
        for r in jl(f, []):
            if len(r) > 2 and r[2] and r[2] not in seen:
                seen.add(r[2]); out.append(r[2])
    for f in sorted(glob.glob(os.path.join(data, 'db', 'articles', '*', '*.json.gz')), reverse=True):
        for a in jl(f, []):
            u = a.get('url')
            if u and u not in seen:
                seen.add(u); out.append(u)
    return [u for u in out if u.startswith('http') and not SKIP_HOST.search(urllib.parse.urlsplit(u).netloc)]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('data'); ap.add_argument('--upload', action='store_true')
    ap.add_argument('--max', type=int, default=2500); ap.add_argument('--sec', type=int, default=2400)
    a = ap.parse_args()
    mp = os.path.join(a.data, 'db', 'og', 'map.json'); os.makedirs(os.path.dirname(mp), exist_ok=True)
    M = jl(mp, {}); M.setdefault('u', {}); M.setdefault('skip', {}); M.setdefault('m', {}); M.setdefault('hv', {})
    T = targets(a.data)
    todo = [u for u in T if (u not in M['u'] or ((M['u'][u][1] if len(M['u'][u]) > 1 else 0) < RECOLLECT_BELOW and M['hv'].get(u) != 2)) and              (NOW.date() - dt.date.fromisoformat(M['skip'].get(u, '2000-01-01')[:10])).days >= 30][:a.max]
    print('대상', len(T), '완료', sum(1 for u in T if u in M['u']), '이번 회차', len(todo))
    put = None
    if a.upload:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import media_r2
        put = media_r2.put
    t0 = time.time()
    def one(u):
        if time.time() - t0 > a.sec:
            return u, None, None, {}
        try:
            img, why, meta = og_image(u)
            if not img:
                return u, None, why, meta
            b = sz = None
            for cand in upgrade_candidates(img):  # 원본·큰 후보부터, 실패하면 원래 주소
                try:
                    blob, _ = get(cand, 12 * 1024 * 1024)
                    got_b, got_sz = webp(blob)
                except Exception:
                    continue
                if not sz or max(got_sz) > max(sz):
                    b, sz = got_b, got_sz
                if max(sz) >= MAX_SIDE:
                    break
            if not b:
                raise ValueError('no_hires_candidate')
        except Exception as e:
            return u, None, 'err:' + str(e)[:30], {}
        h = hashlib.sha256(u.encode()).hexdigest()[:20]
        k = 'img/og/%s/%s.webp' % (h[:2], h)
        if put and not put(k, b):
            return u, None, 'upload', meta
        meta['image'] = k
        return u, [k, sz[0], sz[1]], '', meta
    ok = bad = 0; why = defaultdict(int)
    with ThreadPoolExecutor(6) as ex:
        for u, rec, w, meta in ex.map(one, todo):
            if w is None and rec is None:
                continue
            if rec:
                M['u'][u] = rec; M['skip'].pop(u, None); M['hv'][u] = 2; ok += 1
            else:
                M['skip'][u] = NOW.date().isoformat(); M['hv'][u] = 2; bad += 1; why[w.split(':')[0]] += 1
            if meta: M['m'][u] = meta
            if (ok + bad) % 250 == 0:
                json.dump(M, open(mp, 'w'), separators=(',', ':'))
    M['updated'] = NOW.isoformat(timespec='seconds')
    json.dump(M, open(mp, 'w'), separators=(',', ':'))
    print('저장', ok, '실패', bad, dict(why), '합계', len(M['u']), '/', len(T))


if __name__ == '__main__':
    main()
