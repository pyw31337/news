#!/usr/bin/env python3
"""뉴스 기사 장부 — 제목·언론사·날짜만 모은 중복 없는 누적 아카이브(월별 샤드).

저장: 'news-ledger' 브랜치의 정적 JSON(D1·R2 쓰기 없음, RULE #79). 기사 본문은 저장하지 않는다(메타데이터만).
  n/YYYY-MM.json   {m, items:[{t,p,d,n?,u?,k?,i?}]}   t 제목 · p 언론사 · d 날짜 · n 같은 제목을 낸 언론사 수 · u 링크 · k 키워드 · i 이슈 id
  n/manifest.json  {months:[{m,n,f}], total, updated}
  n/state.json     백필 체크포인트 {done:{"질의|YYYY-MM":건수}}
중복 제거: 제목에서 [태그]·구두점·공백·대소문자를 지운 값의 sha1을 키로, 같은 달 안에서 같은 키는 한 줄로 합친다
  (가장 이른 날짜 유지, 언론사 수 n 누적, 링크·키워드는 먼저 들어온 것 유지). 장부 용량과 건수는 이 규칙으로만 늘어난다.
사용:
  news_ledger.py <장부폴더> ingest <data폴더>        data/archive의 이슈·출처 기사를 장부에 합침(여러 번 돌려도 같은 결과)
  news_ledger.py <장부폴더> backfill <분> [시작년]   구글뉴스 RSS 기간 검색으로 과거 기사(2005~) 백필, 체크포인트로 이어서
  news_ledger.py <장부폴더> manifest                 manifest.json 다시 만들기
  news_ledger.py <장부폴더> stats                    실측 건수·용량
"""
import datetime, hashlib, html, json, os, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

KST = datetime.timezone(datetime.timedelta(hours=9))
TAG = re.compile(r'^\s*(\[[^\]]*\]|【[^】]*】|\([^)]*\)|<[^>]*>)\s*')
UA = 'Mozilla/5.0 (NewsBoardLedger; https://pyw31337.github.io/news/)'
# 구글뉴스는 질의 한 번에 최대 100건 → 분야 질의 × 달 단위로 훑는다(분야가 겹치는 기사는 위 규칙으로 합쳐짐)
QUERIES = ['정치', '경제', '사회', '국제', 'IT 과학', '스포츠', '연예', '문화', '건강', '환경', '부동산', '증시', '검찰 재판', '북한', '대통령', '국회']


def nkey(title):
    t = html.unescape(str(title or ''))
    for _ in range(2):
        t = TAG.sub('', t)
    t = re.sub(r'[^0-9A-Za-z가-힣]+', '', t).lower()
    return hashlib.sha1(t.encode('utf-8')).hexdigest()[:10] if t else ''


def jl(p, d=None):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d


class Ledger:
    def __init__(self, root):
        self.dir = os.path.join(root, 'n')
        os.makedirs(self.dir, exist_ok=True)
        self.shards, self.dirty = {}, set()

    def _load(self, m):
        if m not in self.shards:
            doc = jl(os.path.join(self.dir, m + '.json'), {}) or {}
            self.shards[m] = {nkey(x['t']): x for x in doc.get('items', []) if x.get('t')}
        return self.shards[m]

    def add(self, t, p, d, u='', k='', i=''):
        """한 건 추가. 새로 들어가면 True, 기존 기사와 합쳐지면 False."""
        t = re.sub(r'\s+', ' ', html.unescape(str(t or ''))).strip()
        key = nkey(t)
        if not key or not re.match(r'^\d{4}-\d{2}-\d{2}$', str(d or '')):
            return False
        sh = self._load(d[:7])
        cur = sh.get(key)
        if cur is None:
            it = {'t': t, 'p': p or '', 'd': d}
            if u: it['u'] = u
            if k: it['k'] = k
            if i: it['i'] = i
            sh[key] = it; self.dirty.add(d[:7])
            return True
        changed = False
        if d < cur['d']: cur['d'] = d; changed = True
        if p and p != cur.get('p') and p not in cur.get('pp', ''):
            cur['pp'] = (cur.get('pp', '') + '|' + p).strip('|')[:80]; cur['n'] = cur.get('n', 1) + 1; changed = True
        for f, v in (('u', u), ('k', k), ('i', i)):
            if v and not cur.get(f): cur[f] = v; changed = True
        if changed: self.dirty.add(d[:7])
        return False

    def save(self):
        for m in sorted(self.dirty):
            items = sorted(self.shards[m].values(), key=lambda x: (x['d'], x['t']), reverse=True)
            tmp = os.path.join(self.dir, m + '.json.tmp')
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump({'m': m, 'items': items}, f, ensure_ascii=False, separators=(',', ':'))
            os.replace(tmp, os.path.join(self.dir, m + '.json'))
        self.dirty = set()
        self.manifest()

    def manifest(self):
        ms = []
        for fn in sorted(os.listdir(self.dir), reverse=True):
            if re.match(r'^\d{4}-\d{2}\.json$', fn):
                doc = jl(os.path.join(self.dir, fn), {}) or {}
                ms.append({'m': fn[:-5], 'n': len(doc.get('items', [])), 'f': fn})
        out = {'months': ms, 'total': sum(x['n'] for x in ms), 'updated': datetime.datetime.now(KST).isoformat(timespec='seconds')}
        with open(os.path.join(self.dir, 'manifest.json'), 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False, separators=(',', ':'))


def ingest(root, data):
    """data/archive/*.json → 장부. 이슈 대표 기사·출처 기사·'더 많은 기사'를 모두 넣고 같은 제목은 합친다."""
    L, src = Ledger(root), os.path.join(data, 'archive')
    new = seen = 0
    for fn in sorted(os.listdir(src)) if os.path.isdir(src) else []:
        m = re.match(r'^(\d{4}-\d{2}-\d{2})\.json$', fn)
        doc = jl(os.path.join(src, fn)) if m else None
        if not isinstance(doc, dict):
            continue
        day = m.group(1)
        for it in doc.get('issues') or []:
            kw = ' '.join((it.get('keywords') or [])[:6])
            rows = [(it.get('title'), it.get('press'), it.get('url'), kw, it.get('id'))] + \
                   [(s.get('title'), s.get('press'), s.get('url'), '', '') for s in it.get('sources') or []]
            for t, p, u, k, i in rows:
                seen += 1; new += L.add(t, p, day, u or '', k, i or '')
        for it in doc.get('more') or []:
            seen += 1; new += L.add(it.get('title'), it.get('press'), day, it.get('url') or '', ' '.join((it.get('keywords') or [])[:6]))
    L.save()
    print('[ledger] ingest: 들어온 %d건 → 새 기사 %d건(중복 %d건 합침)' % (seen, new, seen - new))


def _get(u, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=40) as f:
                return f.read()
        except Exception:
            if i == tries - 1: raise
            time.sleep(4 * (i + 1))


def fetch_month(q, y, m):
    a = datetime.date(y, m, 1)
    b = datetime.date(y + (m == 12), m % 12 + 1, 1)
    url = 'https://news.google.com/rss/search?q=%s&hl=ko&gl=KR&ceid=KR:ko' % urllib.parse.quote('%s after:%s before:%s' % (q, a, b))
    root = ET.fromstring(_get(url))
    out = []
    for it in root.iter('item'):
        t = it.findtext('title') or ''
        src = (it.find('source').text if it.find('source') is not None else '') or ''
        if src and t.endswith(' - ' + src): t = t[:-(len(src) + 3)]
        try:
            d = parsedate_to_datetime(it.findtext('pubDate')).astimezone(KST).date().isoformat()
        except Exception:
            continue
        if a.isoformat() <= d < b.isoformat():
            out.append((t, src, d))
    return out


def backfill(root, minutes, y0=2005):
    """시간 예산 안에서 (질의, 달) 조합을 최신 달부터 거꾸로 채운다. 연속 5회 실패하면 이번 회차를 멈춘다(속도 제한)."""
    L, sp = Ledger(root), os.path.join(root, 'n', 'state.json')
    st = jl(sp, {'done': {}}) or {'done': {}}
    t0, fails, got, new, calls = time.time(), 0, 0, 0, 0
    today = datetime.date.today()
    months = [(y, m) for y in range(today.year, y0 - 1, -1) for m in range(12, 0, -1) if (y, m) <= (today.year, today.month)]
    stop = False
    for (y, m) in months:
        for q in QUERIES:
            key = '%s|%04d-%02d' % (q, y, m)
            # 이번 달·지난달은 계속 늘어나므로 하루 한 번 다시 본다
            recent = (today.year, today.month) <= (y, m) or (today.year * 12 + today.month) - (y * 12 + m) <= 1
            if key in st['done'] and not (recent and st.get('day') != str(today)):
                continue
            if time.time() - t0 > minutes * 60 or fails >= 5:
                stop = True; break
            try:
                rows = fetch_month(q, y, m); fails = 0; calls += 1
            except Exception as ex:
                fails += 1; print('  실패 %s: %s' % (key, str(ex)[:60])); time.sleep(5); continue
            for t, p, d in rows:
                got += 1; new += L.add(t, p, d)
            st['done'][key] = len(rows)
            time.sleep(1.2)
        if stop: break
        if calls and calls % 40 == 0:
            L.save(); st['day'] = str(today); json.dump(st, open(sp, 'w'), ensure_ascii=False)
    L.save(); st['day'] = str(today)
    json.dump(st, open(sp, 'w'), ensure_ascii=False, separators=(',', ':'))
    left = sum(1 for (y, m) in months for q in QUERIES if '%s|%04d-%02d' % (q, y, m) not in st['done'])
    print('[ledger] backfill: 요청 %d회 · 받은 %d건 → 새 기사 %d건(중복 %d건 합침) · 남은 조합 %d' % (calls, got, new, got - new, left))


def stats(root):
    d = os.path.join(root, 'n'); tot = by = 0; yrs = {}
    for fn in os.listdir(d):
        if re.match(r'^\d{4}-\d{2}\.json$', fn):
            n = len((jl(os.path.join(d, fn), {}) or {}).get('items', [])); tot += n; by += os.path.getsize(os.path.join(d, fn)); yrs[fn[:4]] = yrs.get(fn[:4], 0) + n
    print('[ledger] 기사 %d건 · 샤드 %.1fMB · 연도별 %s' % (tot, by / 1048576, dict(sorted(yrs.items()))))


if __name__ == '__main__':
    root, cmd = sys.argv[1], sys.argv[2]
    if cmd == 'ingest': ingest(root, sys.argv[3])
    elif cmd == 'backfill': backfill(root, float(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) > 4 else 2005)
    elif cmd == 'manifest': Ledger(root).manifest()
    elif cmd == 'stats': stats(root)
