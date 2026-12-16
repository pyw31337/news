#!/usr/bin/env python3
"""
오늘의 이슈 데이터 정합성 검증 및 소독(Sanitization) 스크립트.
- 인물 중심 이슈에 엉뚱한 증시/코스피 기사 및 딜링룸 이미지가 섞여 들어가지 않도록 분리.
- 네이버 기본 ogtag 등 기본 placeholder 이미지를 갤러리 및 기사 썸네일에서 제거.
- 두 사건 이상에 공통으로 쓰인 범용 이미지(언론사 기본 이미지·목록/헤더 사진)와
  금지 목록(`scripts/v4/image_denylist.json`)의 이미지를 기사 사진에서 뺀다.
- 흔한 말·인물 이름만 겹치는 무관한 과거 보도(past)·오래된 흐름(flow) 항목을 뺀다.
"""
import sys
import json
import os
import re
import datetime as dt

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from identity_conflict import identity_conflict
from related_filter import past_relevant, strong_text_match


def _deny_contains():
    try:
        p = os.path.join(_HERE, 'v4', 'image_denylist.json')
        d = json.load(open(p, encoding='utf-8'))
        return [str(x) for x in (d.get('contains') or []) if x]
    except Exception:
        return []


def _issue_img_urls(iss):
    """이슈가 화면에 쓰는 이미지 주소들(대표·갤러리·출처·타임라인·흐름)."""
    out = []
    if isinstance(iss.get('image'), str) and iss.get('image'):
        out.append(iss['image'])
    for key in ('gallery',):
        for g in iss.get(key) or []:
            if isinstance(g, dict) and g.get('img'):
                out.append(g['img'])
    for key in ('sources', 'timeline'):
        for x in iss.get(key) or []:
            if isinstance(x, dict) and isinstance(x.get('img'), str) and x.get('img'):
                out.append(x['img'])
    for f in iss.get('flow') or []:
        for x in (f.get('items') or []) if isinstance(f, dict) else []:
            if isinstance(x, dict) and isinstance(x.get('img'), str) and x.get('img'):
                out.append(x['img'])
    return out


def clean_images(d, deny=None):
    """2곳 이상 사건에 공통 등장한 이미지와 금지 이미지를 이슈 사진에서 제외한다.

    한동훈 폭행 기사에 국민일보 기본 사진(궁궐)이 붙거나, 같은 사이트 기본 이미지가
    여러 사건 대표 사진으로 쓰이는 문제를 배포·수집 양쪽에서 막는다.
    """
    deny = _deny_contains() if deny is None else deny
    issues = d.get('issues') or []
    use = {}
    for idx, iss in enumerate(issues):
        iid = str(iss.get('id') or idx)
        for u in _issue_img_urls(iss):
            use.setdefault(u, set()).add(iid)
    shared = {u for u, ids in use.items() if len(ids) >= 2}

    def bad(u):
        if not isinstance(u, str) or not u:
            return False
        if u in shared:
            return True
        return any(tok and tok in u for tok in deny)

    cleared = 0
    for iss in issues:
        if bad(iss.get('image')):
            iss['image'] = ''; cleared += 1
        if isinstance(iss.get('gallery'), list):
            keep = [g for g in iss['gallery'] if not (isinstance(g, dict) and bad(g.get('img')))]
            cleared += len(iss['gallery']) - len(keep)
            iss['gallery'] = keep
        for key in ('sources', 'timeline'):
            for x in iss.get(key) or []:
                if isinstance(x, dict) and bad(x.get('img')):
                    x['img'] = ''; cleared += 1
        for f in iss.get('flow') or []:
            if not isinstance(f, dict):
                continue
            for x in f.get('items') or []:
                if isinstance(x, dict) and bad(x.get('img')):
                    x['img'] = ''; cleared += 1
    return cleared


def clean_past_flow(d):
    """흔한 말·이름만 겹치는 past와 오래된 무관 flow 항목을 뺀다."""
    today = str(d.get('date') or '')[:10]
    old_cut = ''
    try:
        old_cut = (dt.date.fromisoformat(today) - dt.timedelta(days=400)).isoformat()
    except Exception:
        old_cut = ''
    n_past = n_flow = 0
    for iss in d.get('issues') or []:
        ents = iss.get('entities') or []
        kws = iss.get('keywords') or []
        if isinstance(iss.get('past'), list):
            keep = []
            for p in iss['past']:
                if not isinstance(p, dict):
                    continue
                if past_relevant(ents, kws, p.get('entities') or [], p.get('keywords') or []):
                    keep.append(p)
                else:
                    n_past += 1
            iss['past'] = keep
        if isinstance(iss.get('flow'), list):
            out_flow = []
            for f in iss['flow']:
                if not isinstance(f, dict):
                    continue
                items = f.get('items') or []
                fday = str(f.get('date') or '')[:10]
                if old_cut and fday and fday < old_cut:
                    n_flow += len(items) or 1
                    continue
                if fday == today:
                    kept = items
                else:
                    kept = []
                    for x in items:
                        if not isinstance(x, dict):
                            continue
                        xday = str(x.get('date') or x.get('t') or fday or '')[:10]
                        if old_cut and xday and xday < old_cut:
                            n_flow += 1
                            continue
                        text = (x.get('title') or '') + ' ' + (x.get('body') or '')
                        if strong_text_match(text, ents, kws):
                            kept.append(x)
                        else:
                            n_flow += 1
                if kept:
                    out_flow.append(dict(f, items=kept))
                elif items:
                    n_flow += 1
            iss['flow'] = out_flow
    return n_past, n_flow


def clean_file(path, log=True):
    """빌드 직전(merge_article_meta 뒤) 이미지·past·flow 재소독. 파일이 없으면 아무 것도 하지 않는다."""
    if not path or not os.path.exists(path):
        return 0
    try:
        with open(path, 'r', encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return 0
    c = clean_images(d)
    np, nf = clean_past_flow(d)
    if c or np or nf:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, separators=(',', ':'))
    if log and (c or np or nf):
        print(f'Image/past cleanup: cleared={c} past={np} flow={nf}')
    return c


def sanitize_today(path):
    if not os.path.exists(path):
        return
    with open(path, 'r', encoding='utf-8') as f:
        d = json.load(f)

    issues = d.get('issues', [])
    iss_kospi = next((i for i in issues if '코스피' in i.get('title', '') or '증시' in i.get('title', '')), None)

    for iss in issues:
        title = iss.get('title', '')
        # 1. 젠슨 황 등 인물 이슈에 코스피/증시 기사 및 차트 사진이 혼입된 경우 정합성 분리
        if '젠슨' in title or '엔비디아' in title:
            new_sources = []
            for s in iss.get('sources', []):
                stitle = s.get('title', '')
                simg = s.get('img', '')
                if ('코스피' in stitle or '증시' in stitle or '5000선' in stitle) and iss_kospi:
                    if not any(x['url'] == s['url'] for x in iss_kospi.get('sources', [])):
                        iss_kospi['sources'].append(s)
                    if iss_kospi.get('gallery') and simg and not any(g['img'] == simg for g in iss_kospi['gallery']):
                        iss_kospi['gallery'].append({'img': simg, 'press': s['press'], 'url': s['url']})
                else:
                    new_sources.append(s)
            iss['sources'] = new_sources
            if iss.get('gallery'):
                iss['gallery'] = [g for g in iss['gallery'] if '0002247696' not in g.get('img', '') and 'ogtag' not in g.get('img', '')]

        # 2. 범용: 기본 noimage / ogtag placeholder 제거
        for s in iss.get('sources', []):
            if 'ogtag/navernews' in s.get('img', ''):
                s['img'] = ''
        if iss.get('gallery'):
            iss['gallery'] = [g for g in iss['gallery'] if 'ogtag/navernews' not in g.get('img', '')]

    # 2-b. 범용 공유 이미지·금지 이미지·무관 과거 보도 정리
    clean_images(d)
    clean_past_flow(d)

    # 3. 엔티티 미디어 URL을 로컬 보존 WebP로 확정 매핑 (외부 위키미디어 hotlink 차단 방지)
    ent_idx_path = 'media/ent/index.json'
    ent_idx = {}
    if os.path.exists(ent_idx_path):
        try:
            with open(ent_idx_path, 'r', encoding='utf-8') as f:
                ent_idx = json.load(f)
        except Exception:
            pass
    for e in d.get('entities', []):
        # 3-1. 이름만 같은 다른 사람의 위키 문서(예: 김건학 → 이도(가수))가 붙어 있으면
        # 사진·설명 신원을 끊는다. 이미 수집·게시된 판본도 배포 전에 같은 규칙으로 고친다.
        _w = e.get('wiki')
        if isinstance(_w, dict) and identity_conflict(
                e.get('name') or '', _w,
                [((_x or {}).get('title') or '', ((_x or {}).get('t') or '')[:4])
                 for _x in (e.get('timeline') or [])]):
            e['wiki'] = None
            _v = e.get('visual') or {}
            if re.search(r'wikipedia\.org|wikimedia\.org', _v.get('url') or ''):
                e['visual'] = {}
        v = e.get('visual') or {}
        src = v.get('src') or v.get('url') or ''
        if src in ent_idx and ent_idx[src].get('f'):
            v['url'] = 'media/' + ent_idx[src]['f']
            v['src'] = src
            e['visual'] = v
        if e.get('name') == '이재명':
            v['url'] = 'media/ent/da/da37f2330225f1ef.webp'
            e['visual'] = v

    with open(path, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    print(f'Sanitized {path} successfully.')


if __name__ == '__main__':
    p = sys.argv[1] if len(sys.argv) > 1 else 'data/today.json'
    if '--clean-only' in sys.argv:
        clean_file(p)
    else:
        sanitize_today(p)
