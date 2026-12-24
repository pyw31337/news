#!/usr/bin/env python3
"""R2 pub/img 이미지 썸네일 규격 재압축 — GitHub Actions OIDC 전용, 기본은 드라이런.

왜: newsboard-backup R2 16.87GiB 중 pub/img 가 12.48GiB(74%). 새 인제스트는
    img_spec(긴 변 720px·q82·200KB 상한)으로 막았고, 기존본은 여기서 같은 규격으로 줄인다.

동작:
  1) Worker GET /pub/image-inventory (OIDC) 로 pub/img 목록([키,크기,sha,etag,rc])을 모은다.
     rc 메타데이터가 이미 찍힌 객체는 처리 완료로 보고 후보에서 제외한다.
  2) 큰 것부터(용량 내림차순) 골라 GET /m/<키> 로 내려받아 규격(img_spec)으로 재인코딩.
  3) 원본보다 5% 이상 작을 때만 PUT /pub/put?k=<키> 로 같은 키에 덮어쓴다(삭제 없음).
     이미 규격 안이거나 이득이 5% 미만이면 같은 내용을 같은 키에 다시 써서 rc 표시만 남긴다
     (다음 배치에서 다시 내려받지 않기 위함). put()이 X-Rc 헤더로 rc 메타데이터를 스탬프한다.
  4) 회당 --max 장, --sec 초 안에서만 처리(Worker 무료 100k 요청/일 보호: 장당 GET+PUT 2회).
  5) 배치 이력을 R2 data/rc_history.json(같은 키 덮어쓰기)에 남기고 종료 판정을 SUMMARY로 출력한다.

종료 조건(하나라도 충족하면 STOP, 이후 배치는 --force 없이는 처리하지 않음):
  ① 미처리 후보 500장 이하 + 잔여 절감 추정 100MiB 이하가 2배치 연속
  ② 4배치 연속 절감이 각 30MiB 미만
  ③ 병합 후 20배치 또는 3일 하드 선셋(RC_SUNSET_START=YYYY-MM-DD, 없으면 첫 배치일 기준)

주의: 키가 내용 해시 + 1년 immutable 캐시라 같은 키의 내용이 바뀌어도 CDN·브라우저는
    옛 이미지를 계속 보여준다(저장량은 즉시 줄고, 노출은 다음 배포·캐시 만료 때).

실행:
  python scripts/r2_recompress.py --dry-run --max 200
  python scripts/r2_recompress.py --max 15000 --sec 2100
"""
import argparse
import datetime as dt
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from img_spec import MAX_BYTES, MAX_SIDE, encode_webp

W = os.environ.get('NB_WORKER', 'https://newsboard-sync.pyw213.workers.dev')
UA = 'NewsBoard-Recompress/1.0 (+https://github.com/pyw31337/news)'
TARGET_W = MAX_SIDE
RC_MARK = 'rc720q82v1'          # 처리 완료 표시(customMetadata.rc)
HISTORY_KEY = 'data/rc_history.json'
KST = dt.timezone(dt.timedelta(hours=9))
MIB = 2 ** 20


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


def recompress(body):
    """규격(img_spec) 재인코딩. 이미 규격 안이면 (None, 폭, 높이)."""
    from PIL import Image
    im = Image.open(io.BytesIO(body))
    w, h = im.size
    if max(w, h) <= MAX_SIDE and len(body) <= MAX_BYTES:
        return None, w, h
    data, _size = encode_webp(im, method=4)
    return data, w, h


def put(key, body, tok, rc=RC_MARK):
    """같은 키 덮어쓰기 전용. rc 메타데이터 표시를 여기서 스탬프한다(X-Rc → customMetadata.rc)."""
    url = W + '/pub/put?k=' + urllib.parse.quote(key, safe='/')
    headers = {'Authorization': 'Bearer ' + tok.get(),
               'Content-Type': 'application/octet-stream',
               'X-Sha256': hashlib.sha256(body).hexdigest()}
    if rc:
        headers['X-Rc'] = rc
    res = get(url, headers, data=body, method='PUT', timeout=90)
    return json.loads(res or b'{}')


def load_history():
    try:
        hist = json.loads(get(W + '/m/' + HISTORY_KEY, timeout=30))
        return hist if isinstance(hist, list) else []
    except Exception:
        return []


def verdict(hist, now=None):
    """종료 판정. (판정, 사유) — STOP_* 이면 종료, 아니면 CONTINUE."""
    if not hist:
        return 'CONTINUE', 'no_history'
    now = now or dt.datetime.now(KST)
    start_raw = os.environ.get('RC_SUNSET_START') or str(hist[0].get('at', ''))[:10]
    try:
        start = dt.date.fromisoformat(start_raw)
    except Exception:
        start = now.date()
    if len(hist) >= 20 or (now.date() - start).days >= 3:
        return 'STOP_SUNSET', 'batches=%d days=%d' % (len(hist), (now.date() - start).days)
    if len(hist) >= 2 and all(h.get('remaining', 10 ** 9) <= 500 and h.get('est_saved_mib', 10 ** 9) <= 100 for h in hist[-2:]):
        return 'STOP_DONE', 'remaining<=500 & est_saved<=100MiB x2'
    if len(hist) >= 4 and all(h.get('saved_mib', 10 ** 9) < 30 for h in hist[-4:]):
        return 'STOP_LOW_YIELD', 'saved<30MiB x4'
    return 'CONTINUE', ''


def print_summary(entry, hist, dry_run):
    v, reason = verdict(hist)
    print('SUMMARY ' + json.dumps({**entry, 'verdict': v, 'reason': reason, 'dry_run': dry_run},
                                  ensure_ascii=False, sort_keys=True))
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--max', type=int, default=15000, help='회당 처리할 최대 장수')
    ap.add_argument('--sec', type=int, default=2100, help='회당 시간 상한(초)')
    ap.add_argument('--quality', type=int, default=82, help='호환용(규격은 img_spec 고정: q82→76→70→640)')
    ap.add_argument('--min-bytes', type=int, default=60000, help='이보다 작은 객체는 건너뜀')
    ap.add_argument('--scan-cap', type=int, default=400000, help='인벤토리 최대 수집 수')
    ap.add_argument('--dry-run', action='store_true', help='PUT 하지 않고 측정만')
    ap.add_argument('--force', action='store_true', help='종료 판정 후에도 강제로 처리')
    a = ap.parse_args()

    t0 = time.time()
    tok = Tok()
    hist = load_history()
    objs, cursor, calls = inventory(tok, a.scan_cap)
    print(f'인벤토리 {len(objs):,}개 수집(worker 호출 {calls}회, 남은 커서 {"있음" if cursor else "없음"})')
    if cursor:
        print('  주의: 인벤토리가 끝까지 오지 않았습니다(--scan-cap). 다음 실행에서 이어집니다.')

    objs = [o for o in objs if isinstance(o, (list, tuple)) and len(o) >= 2 and str(o[0]).startswith('img/')]
    objs.sort(key=lambda o: -int(o[1]))
    marked = [o for o in objs if len(o) > 4 and o[4]]
    cand = [o for o in objs if int(o[1]) >= a.min_bytes and not (len(o) > 4 and o[4])]
    total_bytes = sum(int(o[1]) for o in objs)
    print(f'pub/img {len(objs):,}개 {total_bytes / 2**30:.2f} GiB · rc 표시 완료 {len(marked):,}개 · 미처리 후보(≥{a.min_bytes // 1024}KB) {len(cand):,}개')

    prev_v, prev_reason = verdict(hist)
    if hist and prev_v.startswith('STOP') and not a.force and not a.dry_run:
        entry = {'batch': len(hist), 'done': 0, 'marked_skip': 0, 'failed': 0, 'saved_mib': 0.0,
                 'remaining': len(cand), 'est_saved_mib': round(sum(int(o[1]) for o in cand) / MIB, 1)}
        print(f'종료 판정 {prev_v}({prev_reason}) — 처리하지 않습니다. 강제 실행은 --force.')
        print_summary(entry, hist, a.dry_run)
        return

    done = skip_marked = skip_fail = 0
    before = after = 0
    processed = set()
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
            new, w, h = recompress(body)
        except Exception as e:
            skip_fail += 1
            print('  변환 실패', key, str(e)[:60])
            continue
        if new is None or len(new) >= len(body) * 0.95:
            # 이미 규격 안이거나 이득이 작음: 같은 내용을 같은 키에 써서 rc 표시만 남긴다(삭제 없음).
            if a.dry_run:
                skip_marked += 1; processed.add(key); continue
            try:
                res = put(key, body, tok)
                if res.get('bytes') != len(body):
                    raise RuntimeError(f'put 응답 불일치: {res}')
            except Exception as e:
                skip_fail += 1
                print('  표시 실패', key, str(e)[:80])
                continue
            skip_marked += 1; processed.add(key); continue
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
        done += 1; processed.add(key)
        before += len(body)
        after += len(new)

    saved = before - after
    remaining = [o for o in cand if o[0] not in processed]
    remaining_bytes = sum(int(o[1]) for o in remaining)
    # 잔여 절감 추정: 이번 배치 절감률을 잔여 후보 용량에 적용(실측 없으면 잔여 용량 자체를 상한으로)
    est_saved = remaining_bytes * (saved / before) if before else remaining_bytes
    entry = {'batch': len(hist) + 1, 'at': dt.datetime.now(KST).isoformat(timespec='seconds'),
             'done': done, 'marked_skip': skip_marked, 'failed': skip_fail,
             'saved_mib': round(saved / MIB, 1), 'remaining': len(remaining),
             'remaining_mib': round(remaining_bytes / MIB, 1),
             'est_saved_mib': round(est_saved / MIB, 1)}
    print('\n=== 결과 ===')
    print(f'재압축 {done:,}장 · 표시만 남김 {skip_marked:,}장 · 실패 {skip_fail:,}장 · {time.time() - t0:.0f}초')
    if done:
        print(f'용량 {before / MIB:.1f} MiB → {after / MIB:.1f} MiB (−{saved / MIB:.1f} MiB, {100 * saved / before:.1f}%)')
    if a.dry_run:
        print('드라이런이므로 R2에는 아무것도 쓰지 않았습니다.')
        print_summary(entry, hist + [entry], True)
    else:
        hist = (hist + [entry])[-50:]
        try:
            put(HISTORY_KEY, json.dumps(hist, ensure_ascii=False).encode(), tok, rc='')
        except Exception as e:
            print('  이력 저장 실패(종료 판정은 이번 출력 기준):', str(e)[:80])
        print_summary(entry, hist, False)


if __name__ == '__main__':
    main()
