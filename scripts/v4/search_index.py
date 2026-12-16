#!/usr/bin/env python3
"""누적 기사 검색 색인 — 월별 샤드(정적 파일).

data/archive/YYYY-MM-DD.json(그날 이슈 + 더 많은 기사)에서 제목·언론사·날짜·링크·키워드만 뽑아
  <out>/manifest.json          {months:[{m:'2026-12', n:건수, f:'2026-12.json'}…], updated}
  <out>/YYYY-MM.json           {m, items:[{t,u,p,d,k,i}]}   (i = 그날 이슈 id, 있으면 사이트 안 상세로 연결)
을 만든다. 외부 서비스 읽기·쓰기 없음(RULE #79), LLM 없음, 같은 입력이면 같은 출력.
같은 날 같은 제목은 하나로 합친다. 날짜 파일이 늘면 그 달 샤드만 다시 쓴다.
사용: python scripts/v4/search_index.py --data data --out _site/data/search
"""
import argparse, json, os, re, sys
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))
DAY = re.compile(r'^(\d{4}-\d{2}-\d{2})\.json$')


def load(p):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def rows(day, doc):
    out = []
    for it in doc.get('issues') or []:
        t = (it.get('title') or '').strip()
        if not t:
            continue
        kw = ' '.join((it.get('keywords') or [])[:6])
        out.append({'t': t, 'u': it.get('url') or '', 'p': it.get('press') or '', 'd': day, 'k': kw, 'i': it.get('id') or ''})
    for it in doc.get('more') or []:
        t = (it.get('title') or '').strip()
        if not t:
            continue
        kw = ' '.join((it.get('keywords') or [])[:6])
        out.append({'t': t, 'u': it.get('url') or '', 'p': it.get('press') or '', 'd': day, 'k': kw, 'i': ''})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default='data')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    src = os.path.join(a.data, 'archive')
    if not os.path.isdir(src):
        print('[search] data/archive 없음 — 건너뜀'); return 0
    months = {}
    for fn in sorted(os.listdir(src)):
        m = DAY.match(fn)
        if not m:
            continue
        day = m.group(1)
        doc = load(os.path.join(src, fn))
        if isinstance(doc, dict):
            months.setdefault(day[:7], {})[day] = rows(day, doc)
    os.makedirs(a.out, exist_ok=True)
    man = []
    for mo in sorted(months, reverse=True):
        seen, items = set(), []
        for day in sorted(months[mo], reverse=True):
            for r in months[mo][day]:
                k = (day, re.sub(r'\W+', '', r['t'])[:40])
                if k in seen:
                    continue
                seen.add(k); items.append(r)
        path = os.path.join(a.out, mo + '.json')
        blob = json.dumps({'m': mo, 'items': items}, ensure_ascii=False, separators=(',', ':'))
        if not (os.path.exists(path) and open(path, encoding='utf-8').read() == blob):
            with open(path, 'w', encoding='utf-8') as f:
                f.write(blob)
        man.append({'m': mo, 'n': len(items), 'f': mo + '.json'})
    with open(os.path.join(a.out, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump({'updated': datetime.now(KST).strftime('%Y-%m-%d %H:%M'), 'months': man}, f, ensure_ascii=False, separators=(',', ':'))
    print('[search] 색인 %d개월, 기사 %d건' % (len(man), sum(x['n'] for x in man)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
