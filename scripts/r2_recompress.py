#!/usr/bin/env python3
"""R2 pub/img 이미지 720px 재압축 — GitHub Actions OIDC 전용, 기본은 드라이런.

왜: newsboard-backup R2 16.87GiB 중 pub/img 가 12.48GiB(74%). 그중 폭 720px 초과분은
    표본 실측에서 720px·품질 72로 다시 인코딩하면 28~81% 줄었습니다(표본 전체 -49.9%).

동작:
  1) Worker GET /pub/image-inventory (OIDC) 로 pub/img 목록([키,크기,sha,etag])을 모읍니다.
  2) 큰 것부터(용량 내림차순) 골라 GET /m/<키> 로 내려받아 폭이 720을 넘으면 재인코딩.
  3) 원본보다 5% 이상 작을 때만 PUT /pub/put?k=<키> 로 같은 키에 덮어씁니다.
  4) 회당 --max 장, --sec 초 안에서만 처리(Worker 무료 100k 요청/일 보호: 장당 GET+PUT 2회).

주의:
  - 키가 내용 해시 + 1년 immutable 캐시라, 같은 키의 내용이 바뀌어도 CDN·브라우저는
    옛 이미지를 계속 보여줍니다(저장량은 즉시 줄고, 화질 개선 노출은 다음 배포·캐시 만료 때).
  - 이미 720px 이하이거나 재인코딩 이득이 5% 미만인 이미지는 건드리지 않습니다(재실행 안전).

실행:
  python scripts/r2_recompress.py --dry-run --max 200
  python scripts/r2_recompress.py --max 15000 --sec 2100 --quality 82
"""
import argparse
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

W = os.environ.get('NB_WORKER', 'https://newsboard-sync.pyw213.workers.dev')
UA = 'NewsBoard-Recompress/1.0 (+https://github.com/pyw31337/news)'
TARGET_W = 720


def oidc():
    u, t = os.environ.get('ACTIONS_ID_TOKEN_REQUEST_URL'), os.environ.get('ACTIONS_ID_TOKEN_REQUEST_TOKEN')
    if not (u and t):
        raise SystemExit('OIDC 없음 — GitHub Actions 에서만 실행됩니다.')
    req = urllib.request.Request(u + '&audience=newsboard-sync',
                                 headers={'Authorization': 'bearer ' + t, 'User-Agent': UA})
    return json.load(urllib.request.urlopen(req, timeout=20))['value']


class Tok:
    def __init__(self):
        self.v, self.at = None, 0.0

    def get(self):
        if not self.v or time.time() - self.at > 180:
            self.v, self.at = oidc(), time.time()
        return self.v


def get(url, headers=None, data=None, method=None, timeout=90):
    req = urllib.request.Request(url, headers={'User-Agent': UA, **(headers or {})}, data=data, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def inventory(tok, scan_cap):
    """Worker /pub/image-inventory 페이지를 끝까지 모읍니다."""
    out, cursor, calls = [], None, 0
    while True:
        url = W + '/pub/image-inventory' + (('?' + urllib.parse.urlencode({'cursor': cursor})) if cursor else '')
        page = json.loads(get(url, {'Authorization': 'Bearer ' + tok.get()}))
        out.extend(page.get('objects') or [])
        cursor = page.get('next_cursor')
        calls += 1
        if not cursor or len(out) >= scan_cap:
            break
    return out, cursor, calls


def recompress(body, quality):
    from PIL import Image
    im = Image.open(io.BytesIO(body))
    w, h = im.size
    if w <= TARGET_W:
        return None, w, h
    nh = max(1, round(h * TARGET_W / w))
    # 투명도가 있는 이미지(로고·아이콘)는 알파를 잃지 않게 RGBA로 유지한다
    alpha = im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info)
    im = im.convert('RGBA' if alpha else 'RGB').resize((TARGET_W, nh), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, 'WEBP', quality=quality, method=4)
    return buf.getvalue(), w, h


def put(key, body, tok):
    url = W + '/pub/put?k=' + urllib.parse.quote(key, safe='/')
    res = get(url, {'Authorization': 'Bearer ' + tok.get(),
                    'Content-Type': 'application/octet-stream',
                    'X-Sha256': hashlib.sha256(body).hexdigest()}, data=body, method='PUT', timeout=90)
    return json.loads(res or b'{}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--max', type=int, default=15000, help='회당 처리할 최대 장수')
    ap.add_argument('--sec', type=int, default=2100, help='회당 시간 상한(초)')
    ap.add_argument('--quality', type=int, default=82, help='webp 품질(72~88 권장)')
    ap.add_argument('--min-bytes', type=int, default=60000, help='이보다 작은 객체는 건너뜀')
    ap.add_argument('--scan-cap', type=int, default=400000, help='인벤토리 최대 수집 수')
    ap.add_argument('--dry-run', action='store_true', help='PUT 하지 않고 측정만')
    a = ap.parse_args()

    t0 = time.time()
    tok = Tok()
    objs, cursor, calls = inventory(tok, a.scan_cap)
    print(f'인벤토리 {len(objs):,}개 수집(worker 호출 {calls}회, 남은 커서 {"있음" if cursor else "없음"})')
    if cursor:
        print('  주의: 인벤토리가 끝까지 오지 않았습니다(--scan-cap). 다음 실행에서 이어집니다.')

    objs = [o for o in objs if isinstance(o, (list, tuple)) and len(o) >= 2 and str(o[0]).startswith('img/')]
    objs.sort(key=lambda o: -int(o[1]))
    cand = [o for o in objs if int(o[1]) >= a.min_bytes]
    total_bytes = sum(int(o[1]) for o in objs)
    print(f'pub/img {len(objs):,}개 {total_bytes / 2**30:.2f} GiB · 후보(≥{a.min_bytes // 1024}KB) {len(cand):,}개')

    done = skip_small = skip_fail = 0
    before = after = 0
    for key, size, *_ in cand[:a.max]:
        if time.time() - t0 > a.sec:
            print('시간 상한 도달 — 다음 실행에서 이어집니다.')
            break
        try:
            body = get(W + '/m/' + urllib.parse.quote(key, safe='/'), timeout=60)
        except Exception as e:
            skip_fail += 1
            print('  내려받기 실패', key, str(e)[:60])
            continue
        try:
            new, w, h = recompress(body, a.quality)
        except Exception as e:
            skip_fail += 1
            print('  변환 실패', key, str(e)[:60])
            continue
        if new is None:
            skip_small += 1
            continue
        if len(new) >= len(body) * 0.95:
            skip_small += 1
            continue
        if a.dry_run:
            print(f'  [dry] {key} {w}x{h} {len(body) / 1024:.1f}KB → {len(new) / 1024:.1f}KB')
        else:
            try:
                res = put(key, new, tok)
                if res.get('bytes') != len(new):
                    raise RuntimeError(f'put 응답 불일치: {res}')
            except Exception as e:
                skip_fail += 1
                print('  덮어쓰기 실패', key, str(e)[:80])
                continue
        done += 1
        before += len(body)
        after += len(new)

    saved = before - after
    print('\n=== 결과 ===')
    print(f'재압축 {done:,}장 · 그대로 둠 {skip_small:,}장 · 실패 {skip_fail:,}장 · {time.time() - t0:.0f}초')
    if done:
        print(f'용량 {before / 2**20:.1f} MiB → {after / 2**20:.1f} MiB (−{saved / 2**20:.1f} MiB, {100 * saved / before:.1f}%)')
    if a.dry_run:
        print('드라이런이므로 R2에는 아무것도 쓰지 않았습니다.')


if __name__ == '__main__':
    main()
