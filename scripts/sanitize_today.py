#!/usr/bin/env python3
"""
오늘의 이슈 데이터 정합성 검증 및 소독(Sanitization) 스크립트.
- 인물 중심 이슈에 엉뚱한 증시/코스피 기사 및 딜링룸 이미지가 섞여 들어가지 않도록 분리.
- 네이버 기본 ogtag 등 기본 placeholder 이미지를 갤러리 및 기사 썸네일에서 제거.
- 두 사건 이상에 공통으로 쓰인 범용 이미지(언론사 기본 이미지·로고/헤더 사진)와
  금지 목록(`scripts/v4/image_denylist.json`)의 이미지를 기사 사진에서 뺀다.
  단, 같은 사건 중복처럼 공유 이미지를 쓰는 모든 이슈에 정확히 같은 제목의 행이
  있으면 정확한 보도사진으로 보고 지우지 않는다.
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


def _is_placeholder_img(u):
    return isinstance(u, str) and ('ogtag/navernews' in u or 'noimage' in u.lower())


def _issue_img_rows(iss):
    """(이미지 URL, 그 행 제목) 목록. 제목 없는 행은 이슈 제목을 쓴다."""
    ititle = str(iss.get('title') or '').strip()
    rows = []
    if isinstance(iss.get('image'), str) and iss.get('image'):
        rows.append((iss['image'], ititle))
    for key in ('gallery', 'sources', 'timeline'):
        for x in iss.get(key) or []:
            if isinstance(x, dict) and isinstance(x.get('img'), str) and x.get('img'):
                rows.append((x['img'], str(x.get('title') or '').strip() or ititle))
    for f in iss.get('flow') or []:
        if not isinstance(f, dict):
            continue
        for x in f.get('items') or []:
            if isinstance(x, dict) and isinstance(x.get('img'), str) and x.get('img'):
                rows.append((x['img'], str(x.get('title') or '').strip() or ititle))
    return rows


def clean_images(d, deny=None):
    """공유·금지·placeholder 이미지를 이슈 사진에서 제외하고 사유별 건수를 반환한다.

    같은 사건이 1·2위 이슈로 중복될 때처럼, 공유 이미지를 쓰는 모든 이슈에
    정확히 같은 제목의 행이 있으면 그 이미지는 정확한 보도사진으로 보고 지우지
    않는다. 공통 제목이 없는 공유 이미지는 무관한 발행사 사진 재사용으로 보고
    종전대로 전부 지운다. 반환값은 {'cleared', 'shared', 'denylist',
    'placeholder', 'kept_shared_same_title_urls'} dict다.
    """
    deny = _deny_contains() if deny is None else deny
    issues = d.get('issues') or []
    # url -> {이슈 id: {그 이슈에서 이 이미지를 쓰는 행 제목들}}
    use = {}
    for idx, iss in enumerate(issues):
        iid = str(iss.get('id') or idx)
        for u, title in _issue_img_rows(iss):
            use.setdefault(u, {}).setdefault(iid, set()).add(title)
    shared_bad = set()
    kept_same_title = 0
    for u, by_issue in use.items():
        if len(by_issue) < 2:
            continue
        common = set.intersection(*by_issue.values()) - {''}
        if common:
            kept_same_title += 1
        else:
            shared_bad.add(u)

    def reason(u):
        if not isinstance(u, str) or not u:
            return None
        if _is_placeholder_img(u):
            return 'placeholder'
        if any(tok and tok in u for tok in deny):
            return 'denylist'
        if u in shared_bad:
            return 'shared'
        return None

    stats = {'cleared': 0, 'shared': 0, 'denylist': 0, 'placeholder': 0,
             'kept_shared_same_title_urls': kept_same_title}

    def clear_row(x, key='img'):
        r = reason(x.get(key))
        if not r:
            return False
        x[key] = ''
        x.pop('img_via', None)
        stats[r] += 1
        stats['cleared'] += 1
        return True

    for iss in issues:
        clear_row(iss, 'image')
        if isinstance(iss.get('gallery'), list):
            keep = []
            for g in iss['gallery']:
                r = reason(g.get('img')) if isinstance(g, dict) else None
                if r:
                    stats[r] += 1
                    stats['cleared'] += 1
                else:
                    keep.append(g)
            iss['gallery'] = keep
        for key in ('sources', 'timeline'):
            for x in iss.get(key) or []:
                if isinstance(x, dict):
                    clear_row(x)
        for f in iss.get('flow') or []:
            if not isinstance(f, dict):
                continue
            for x in f.get('items') or []:
                if isinstance(x, dict):
                    clear_row(x)
    return stats


def _write_image_stats(path, stats):
    """clean_images 사유별 건수를 today.json 옆 sanitize_images.json에 남긴다.

    measure_thumbnail_coverage.py가 이를 읽어 thumbnail_coverage 기록에 합친다.
    data 브랜치 흐름에서는 today.json과 같은 디렉터리라 함께 커밋된다.
    """
    try:
        out = os.path.join(os.path.dirname(os.path.abspath(path)), 'sanitize_images.json')
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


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
    stats = clean_images(d)
    _write_image_stats(path, stats)
    c = stats['cleared']
    np, nf = clean_past_flow(d)
    if c or np or nf:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, separators=(',', ':'))
    if log and (c or np or nf):
        print(f"Image/past cleanup: cleared={c} shared={stats['shared']} "
              f"denylist={stats['denylist']} placeholder={stats['placeholder']} "
              f"kept_same_title={stats['kept_shared_same_title_urls']} past={np} flow={nf}")
    return c


def sanitize_today(path):
    if not os.path.exists(path):
        return
    with open(path, 'r', encoding='utf-8') as f:
        d = json.load(f)

    issues = d.get('issues', [])
    iss_kospi = next((i for i in issues if '코스피' in i.get('title', '') or '증시' in i.get('title', '')), None)

    placeholder_pre = 0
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
                s.pop('img_via', None)
                placeholder_pre += 1
        if iss.get('gallery'):
            _keep = [g for g in iss['gallery'] if 'ogtag/navernews' not in g.get('img', '')]
            placeholder_pre += len(iss['gallery']) - len(_keep)
            iss['gallery'] = _keep

    # 2-b. 범용 공유 이미지·금지 이미지·무관 과거 보도 정리
    _stats = clean_images(d)
    _stats['placeholder'] += placeholder_pre
    _stats['cleared'] += placeholder_pre
    _write_image_stats(path, _stats)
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
