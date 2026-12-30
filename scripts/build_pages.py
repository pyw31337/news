#!/usr/bin/env python3
"""정적 페이지 생성: 이슈·인물·검색어별 index.html에 og 메타를 박아 공유 미리보기를 만든다.
GitHub Pages는 해시(#) 없는 경로(/news/issue/xxx)를 이 파일로 바로 서빙하고, 없는 경로는 404.html(SPA 폴백)."""
import json, os, re, sys, html
SITE = sys.argv[1] if len(sys.argv) > 1 else '_site'
ORIGIN = 'https://pyw31337.github.io/news/'
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from inject_cache_version import inject_cache_version
    inject_cache_version(SITE)
except Exception as ex:
    print('  [cache_burst] Warning: Could not run inject_cache_version:', ex)
def _build_taste(site):
    """내 취향(/news/taste/) — 아카이브 이슈를 후보 색인으로 묶고, 취향 화면 HTML을 만든다.
    좋아요·추천 계산은 브라우저에서 하므로 여기서는 후보만 줄여 쓴다."""
    import glob
    base = os.path.join(site, 'data')
    idx_path = os.path.join(base, 'archive', 'index.json')
    dates = []
    try:
        dates = json.load(open(idx_path, encoding='utf-8'))[:120]
    except Exception:
        dates = []
    pool, seen = [], set()

    def add(it, date=''):
        iid = str(it.get('id') or '')
        if not iid or iid in seen:
            return
        seen.add(iid)
        summary = it.get('summary')
        if isinstance(summary, list):
            summary = ' '.join(str(x) for x in summary[:2])
        pool.append({
            'id': iid, 'title': it.get('title') or '', 'cat': it.get('category') or '',
            'press': it.get('press') or '', 'image': it.get('image') or '',
            'url': it.get('url') or '', 'date': date or it.get('date') or '',
            'rank': it.get('rank') or 99, 'keywords': (it.get('keywords') or [])[:8],
            'entities': (it.get('entities') or [])[:8], 'summary': (summary or '')[:180],
        })
    for d in dates:
        path = os.path.join(base, 'archive', f'{d}.json')
        if not os.path.exists(path):
            continue
        try:
            day = json.load(open(path, encoding='utf-8'))
        except Exception:
            continue
        for it in day.get('issues') or []:
            add(it, d)
    try:
        today = json.load(open(os.path.join(base, 'today.json'), encoding='utf-8'))
        for it in today.get('issues') or []:
            add(it, (today.get('date') or '')[:10])
    except Exception:
        pass
    if pool:
        os.makedirs(base, exist_ok=True)
        json.dump(pool, open(os.path.join(base, 'taste_pool.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print('  [taste] 후보 이슈', len(pool))
    src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'taste.html')
    if os.path.exists(src):
        out = os.path.join(site, 'taste')
        os.makedirs(out, exist_ok=True)
        html = open(src, encoding='utf-8').read().replace('__BUILD__', '20261208a')
        open(os.path.join(out, 'index.html'), 'w', encoding='utf-8').write(html)
        print('  [taste] /taste/ 화면 생성')


def _build_v4_home(site):
    """v4 홈 데이터 조립. 배포(pages.yml)·수집(collect.yml) 모두 이 스크립트를 부르므로
    워크플로를 고치지 않아도 매 회차 v4_home.json이 새로 만들어진다."""
    if not os.path.exists(os.path.join(site, 'data', 'today.json')):
        return
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v4', 'build_home.py')
    if not os.path.exists(script):
        return
    try:
        import subprocess
        r = subprocess.run([sys.executable, script, site], capture_output=True, text=True, timeout=240)
        for line in (r.stdout or '').strip().splitlines()[:4]:
            print(line)
        if r.returncode != 0:
            print('  [v4] 홈 데이터 생성 실패:', (r.stderr or '').strip()[:500])
    except Exception as ex:
        print('  [v4] 홈 데이터 생성 예외:', ex)

def _build_v4_archive(site):
    """말 바꾸기·끝까지 추적·프레임 대조 누적 아카이브(/news/archive/).

    1) 배포본(_site)에 data 브랜치의 v4_archive를 깔고
    2) 아직 없는 날짜는 data/archive의 그날 주요 이슈로 자동 프레임 대조를 다시 만들고
       (있으면 건너뛰므로 회차 비용이 거의 없다 — 수집이 멈춰 있어도 배포할 때마다 스스로 채운다)
    3) 오늘 화면(v4_home.json)의 말 바꾸기·추적·프레임을 병합한다.
    워크플로를 고치지 않아도 되도록 페이지 파일 복사까지 여기서 한다(collect·pages 공통)."""
    import shutil
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src_page = os.path.join(root, 'archive')
    if os.path.isdir(src_page):
        dst = os.path.join(site, 'archive')
        os.makedirs(dst, exist_ok=True)
        for fn in os.listdir(src_page):
            if fn.endswith(('.html', '.css', '.js')):
                shutil.copy2(os.path.join(src_page, fn), os.path.join(dst, fn))
    data_dir = os.path.join(os.getcwd(), 'data')
    store_src = os.path.join(data_dir, 'v4_archive')
    store_dst = os.path.join(site, 'data', 'v4_archive')
    if os.path.isdir(store_src):
        shutil.copytree(store_src, store_dst, dirs_exist_ok=True)
    os.makedirs(store_dst, exist_ok=True)

    import subprocess
    backfill = os.path.join(root, 'scripts', 'v4', 'archive_backfill.py')
    if os.path.isdir(os.path.join(data_dir, 'archive')) and os.path.exists(backfill):
        try:
            r = subprocess.run([sys.executable, backfill, '--data', data_dir, '--store', store_dst, '--frame-days', '180'],
                               capture_output=True, text=True, timeout=180)
            if r.stdout.strip():
                print('  ' + r.stdout.strip().splitlines()[-1])
            if r.returncode != 0:
                print('  [archive] 과거 채우기 실패:', (r.stderr or '').strip()[:300])
        except Exception as ex:
            print('  [archive] 과거 채우기 예외:', ex)

    home = os.path.join(site, 'data', 'v4_home.json')
    script = os.path.join(root, 'scripts', 'v4', 'archive_store.py')
    if not os.path.exists(home) or not os.path.exists(script):
        return
    try:
        r = subprocess.run([sys.executable, script, home, '--store', store_dst, '--quiet'],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            print('  [archive] 누적 갱신 실패:', (r.stderr or '').strip()[:300])
    except Exception as ex:
        print('  [archive] 누적 갱신 예외:', ex)

def _build_search_index(site):
    """누적 기사 검색 색인(월별 샤드) → _site/data/search. 로컬 파일만 읽는다."""
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = os.path.join(root, 'scripts', 'v4', 'search_index.py')
    try:
        r = subprocess.run([sys.executable, script, '--data', os.path.join(os.getcwd(), 'data'),
                            '--out', os.path.join(site, 'data', 'search')], capture_output=True, text=True, timeout=120)
        if r.stdout.strip():
            print('  ' + r.stdout.strip().splitlines()[-1])
        if r.returncode != 0:
            print('  [search] 색인 실패:', (r.stderr or '').strip()[:300])
    except Exception as ex:
        print('  [search] 색인 예외:', ex)

def _build_track_threads(site):
    """누적 추적(날짜별 아카이브를 이어 붙인 사건 줄기) → _site/data/v4_tracks.json. 로컬 파일만 읽는다."""
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        r = subprocess.run([sys.executable, os.path.join(root, 'scripts', 'v4', 'track_threads.py'), '--data', os.path.join(os.getcwd(), 'data'),
                            '--out', os.path.join(site, 'data')], capture_output=True, text=True, timeout=180)
        if r.stdout.strip():
            print('  ' + r.stdout.strip().splitlines()[-1])
        if r.returncode != 0:
            print('  [track] 실패:', (r.stderr or '').strip()[:300])
    except Exception as ex:
        print('  [track] 예외:', ex)

def _build_news_ledger(site):
    """뉴스 기사 장부(news-ledger 브랜치의 n/*.json) → _site/data/ledger. 이미 만든 파일만 복사한다(외부 호출 없음)."""
    import shutil
    src = os.path.join(os.getcwd(), 'news_ledger', 'n')
    if not os.path.isfile(os.path.join(src, 'manifest.json')):
        print('  [ledger] 장부 브랜치 없음 — 건너뜀'); return
    dst = os.path.join(site, 'data', 'ledger')
    os.makedirs(dst, exist_ok=True)
    n = 0
    for fn in os.listdir(src):
        if fn.endswith('.json') and fn != 'state.json':
            shutil.copy(os.path.join(src, fn), os.path.join(dst, fn)); n += 1
    print('  [ledger] 기사 장부 샤드 %d개 복사' % n)
    try:                                       # 쌓인 기사에서 화면용 분석(급상승 말·N년 전 오늘·추적 사건 이력)을 뽑는다
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        tr = os.path.join(site, 'data', 'v4_tracks.json')
        r = subprocess.run([sys.executable, os.path.join(root, 'scripts', 'news_ledger', 'analyze.py'), os.path.join(os.getcwd(), 'news_ledger'), dst, tr],
                           capture_output=True, text=True, timeout=600)
        if r.stdout.strip():
            print('  [ledger] ' + r.stdout.strip().splitlines()[-1])
        if r.returncode != 0:
            print('  [ledger] 분석 실패:', (r.stderr or '').strip()[:300])
    except Exception as ex:
        print('  [ledger] 분석 예외:', ex)

def _build_upcoming(site):
    """앞으로 일정: 기사 장부·오늘 데이터의 제목에 적힌 날짜 → v4_home.json 의 upcoming. 로컬 파일만 읽는다."""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v4'))
        import upcoming
        r = upcoming.build(site, os.path.join(os.getcwd(), 'news_ledger', 'n'))
        print('  [upcoming] 앞으로 일정 %s' % ('건너뜀' if r is None else '%d건' % len(r)))
    except Exception as ex:
        print('  [upcoming] 건너뜀(기존 일정 유지):', ex)

def _build_entity_lite(site):
    """추적·일정 카드용 인물 사진 목록(이름 → 공개 사진 주소). data/entity_media.json의 인물만 가볍게 뽑는다."""
    try:
        src = os.path.join(os.getcwd(), 'data', 'entity_media.json')
        d = json.load(open(src, encoding='utf-8'))
        out = {k[7:]: v['url'] for k, v in d.items() if k.startswith('person:') and isinstance(v, dict) and v.get('url')}
        try:                                  # 추적·일정 카드 인물은 사이트 안 WebP로 내려받아 그 주소를 우선 쓴다
            import sys as _sys
            _sys.path.insert(0, os.path.join(os.getcwd(), 'scripts', 'v4'))
            import person_photos
            v4 = json.load(open(os.path.join(site, 'data', 'v4_home.json'), encoding='utf-8'))
            out.update(person_photos.build(site, v4, out))
        except Exception as ex:
            print('  [person] 내려받기 건너뜀:', ex)
        dst = os.path.join(site, 'data', 'entity_lite.json')
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        json.dump(out, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print('  [entity] 인물 사진 %d명' % len(out))
    except Exception as ex:
        print('  [entity] 인물 사진 목록 건너뜀:', ex)

# 배포 직전 한 번 더: merge_article_meta·enrich_section_images가 다시 채운 이미지까지
# 공유·금지 이미지와 무관한 past/flow 항목을 거른다.
try:
    import sanitize_today as _san
    _san.clean_file(os.path.join(SITE, 'data', 'today.json'), log=True)
except Exception as _ex:
    print('  [sanitize] clean_file skip:', _ex)
def _build_lawcases(site):
    """법 위반 처벌 사례·사건(/news/lawcases/).
    원장(data/law_cases.json)과 화면 파일을 배포본에 싣는다. 수집(collect)·배포(pages)가
    같은 스크립트를 부르므로 워크플로 목록을 고치지 않아도 된다(v4_archive와 같은 방식).
    원장이 아직 없으면 페이지가 '원장을 불러오지 못했습니다'를 보이지 않도록 통째로 건너된다."""
    import shutil
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src_page = os.path.join(root, 'lawcases')
    src_data = os.path.join(os.getcwd(), 'data', 'law_cases.json')
    if not os.path.isdir(src_page):
        return
    if not os.path.exists(src_data):
        alt = os.path.join(site, 'data', 'law_cases.json')
        if os.path.exists(alt):
            src_data = alt
        else:
            try:
                import subprocess, sys
                subprocess.run([sys.executable, os.path.join(root, 'scripts', 'law_cases.py'), os.path.join(os.getcwd(), 'data')], check=False, timeout=180)
            except Exception as ex:
                print('  [lawcases] 원장 생성 실패:', ex)
    if not os.path.exists(src_data):
        print('  [lawcases] 원장 없음 — 페이지 건너뜀')
        return
    dst = os.path.join(site, 'lawcases')
    os.makedirs(dst, exist_ok=True)
    for fn in os.listdir(src_page):
        p = os.path.join(src_page, fn)
        if os.path.isfile(p):
            shutil.copy2(p, os.path.join(dst, fn))
    shutil.copy2(src_data, os.path.join(site, 'data', 'law_cases.json'))
    print('  [lawcases] /lawcases/ + data/law_cases.json')


_build_v4_home(SITE)
_build_v4_archive(SITE)
_build_lawcases(SITE)
_build_upcoming(SITE)          # 인물 사진(entity_lite)이 일정 제목의 이름을 쓰므로 먼저 만든다
_build_entity_lite(SITE)
_build_track_threads(SITE)
_build_news_ledger(SITE)
_build_search_index(SITE)
_build_taste(SITE)
T = open(os.path.join(SITE, 'index.html'), encoding='utf-8').read()
DEF_IMG = ORIGIN + 'og-image.png?v=12'
def load(p):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return {}
D = load(os.path.join(SITE, 'data', 'today.json')); G = load(os.path.join(SITE, 'data', 'global.json'))
esc = lambda s: html.escape(re.sub(r'\s+', ' ', str(s or '')).strip(), quote=True)
cut = lambda s, n: (s if len(s) <= n else s[:n - 1] + '…')
def rebase(h, prefix):
    """하위 경로에 같은 셸을 복사할 때 상대 자산·메뉴 링크가 404가 되지 않게 깊이만큼 올린다."""
    if not prefix:
        return h
    for token in ('href="assets/', 'src="assets/', 'src="icons/', 'href="icons/'):
        h = h.replace(token, token.replace('"', '"' + prefix, 1))
    h = h.replace('<meta name="nb-base" content="./">', '<meta name="nb-base" content="' + prefix + '">')
    h = h.replace('href="./"', 'href="' + prefix + '"')
    for link in ('taste/', 'v2/live/'):
        # v5(2026-12-11 #87) 이후 셸 메뉴는 이슈·비교·추적·라이브뿐이다. timeline/·market/·
        # persons/는 v5 라우터가 이동 안내(moved)/홈으로 처리하므로 rebase 대상에서 뺀다.
        h = h.replace('href="' + link + '"', 'href="' + prefix + link + '"')
    # '아카이브' 메뉴는 절대경로(/news/market/archive/)를 쓴다. 상대경로(archive/)로 두면
    # 타임라인 등 하위 페이지에서 /news/timeline/archive/ 로 꺾여 404가 된다(2026-12-11 검수).
    # v5에서는 /news/market/archive/ 셸이 이동 안내(렛츠에셋)로 이어진다. 셸(index.html)이
    # 이미 절대경로를 쓰므로 평상시에는 바뀌는 것이 없는 안전장치다.
    h = h.replace('href="archive/"', 'href="/news/market/archive/"')
    return h


def page(path, title, desc, img=None, main='', head=''):
    from urllib.parse import quote
    url = ORIGIN + quote(path, safe='/') + ('/' if path else '')
    t, d = esc(cut(title, 90)), esc(cut(desc or '포털에서 가장 많이 회자된 오늘의 이슈와, 인물·장소·사건의 흐름', 160))
    im = esc(img if img and img.startswith('http') else (ORIGIN + img) if img and img.startswith('media/') else DEF_IMG)
    # 공유 카드: 셸(index.html)의 brand 블록에 있는 og·twitter 값을 이 페이지 값으로 바꾼다.
    # (예전에는 없어진 <!--OG--> 표식을 찾다가 아무것도 바꾸지 못해 모든 이슈가 같은 제목·그림으로 공유됐다)
    vals = {'og:type': 'article' if path else 'website', 'og:title': t, 'og:description': d, 'og:url': esc(url),
            'og:image': im, 'og:image:alt': t, 'twitter:title': t, 'twitter:description': d, 'twitter:image': im}
    h = T
    for k, v in vals.items():
        h, hit = re.subn(r'(<meta (?:property|name)="%s" content=")[^"]*' % re.escape(k), lambda m, v=v: m.group(1) + v, h)
        if not hit:
            raise SystemExit('[pages] 셸에 %s 메타가 없습니다 — 공유 카드가 일반값으로 남습니다' % k)
    if im != DEF_IMG:   # 크기·형식은 기본 그림에만 맞는 값이다
        h = re.sub(r'<meta property="og:image:(?:width|height|type)" content="[^"]*">\n?', '', h)
    canon = '<link rel="canonical" href="%s">' % esc(url)
    h = re.sub(r'<link rel="canonical"[^>]*>', lambda m: canon, h) if 'rel="canonical"' in h else h.replace('</head>', canon + '\n</head>', 1)
    h = re.sub(r'<title>.*?</title>', lambda m: '<title>%s</title>' % (t + (' · 렛츠뉴스' if path else '')), h, flags=re.S)
    h = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m.group(1) + d, h)
    if path is None: return h
    h = rebase(h, '../' * (path.count('/') + 1))
    if head: h = h.replace('</head>', head + '\n</head>', 1)
    if main: h = re.sub(r'(<main id="main">).*?(</main>)', lambda m: m.group(1) + main + m.group(2), h, count=1, flags=re.S)
    out = os.path.join(SITE, path); os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'index.html'), 'w', encoding='utf-8').write(h)
    return 1
safe = lambda s: s and '/' not in s and '\\' not in s and not s.startswith('.') and len(s.encode()) < 200
n = 0
# /news/archive/ 는 이제 말 바꾸기·추적·프레임 누적 아카이브 화면이다(_build_v4_archive).
# 홈 셸 복사본으로 덮어쓰지 않도록 이 목록에서 뺀다.
# 상단 메뉴의 '아카이브'는 /news/market/archive/ 를 가리킨다(절대경로, rebase() 참조).
# /news/v2/archive/ (날짜 원장)는 직접 주소로만 열리며 메뉴에서 연결하지 않는다.
for v, t in (('market', '마켓·정책'), ('weather', '전국 기상특보'), ('people', '화제 — 인물·기자·기업·장소'), ('timeline', '타임라인 비교'), ('map', '관계로 보는 오늘'), ('voice', '민심·영상'), ('settings', '설정')):
    n += page('market/archive', '마켓 아카이브', '')
    n += page(v, t, '')
import seo_pages
_seo = []                      # 사이트맵·RSS 에 넣을 이슈(정적 페이지를 만든 것만)
def issue_page(i, done, day='', listed=False):
    """이슈 한 건의 정적 페이지(OG 메타 포함 셸 복사). 이미 만든 id는 건너뛴다."""
    iid = str(i.get('id') or '')
    if not iid or iid in done: return 0
    done.add(iid)
    sm = i.get('summary'); sm = ' '.join(sm) if isinstance(sm, list) else (sm or '')
    img = i.get('image') or next((g.get('img') for g in i.get('gallery') or [] if g.get('img')), '')
    if listed: _seo.append((i, day))
    url = ORIGIN + 'issue/' + iid + '/'
    return page('issue/' + iid, i['title'], sm or i.get('lead') or ((i.get('ai') or {}).get('deep') or '') or ('언론사 %d곳 · 기사 %d건이 다룬 오늘의 이슈 %d위' % (i.get('presses', 0), i.get('mentions', 0), i.get('rank', 0))), img,
                main=seo_pages.body(i, day, ORIGIN), head=seo_pages.jsonld(i, day, url))
_done_issues = set()
_today = str(D.get('updated') or D.get('date') or '')
for i in D.get('issues', []):
    n += issue_page(i, _done_issues, _today, True)
for i in D.get('more', []) or []:
    # 홈 '이슈 밖에서 읽을 만한 기사'도 ?issue= 링크를 쓰므로 OG 페이지를 함께 만든다.
    n += issue_page(i, _done_issues, _today)
try:
    # 지난 이슈 심층 링크: 오늘 TOP 10에서 내려간 이슈도 /news/issue/<id>/ 로 열리게
    # 최근 14일치 아카이브(data/archive/<날짜>.json)에서 OG 페이지를 함께 만든다.
    # (v5 news.js도 같은 아카이브를 뒤져서 화면을 그리므로, 셸·화면이 함께 살아난다.)
    _idx = load(os.path.join(SITE, 'data', 'archive', 'index.json')) or []
    for _d in [str(x) for x in _idx][:14]:
        _day = load(os.path.join(SITE, 'data', 'archive', '%s.json' % _d))
        for _i in _day.get('issues', []) or []:
            n += issue_page(_i, _done_issues, _d, True)
except Exception as ex:
    print('  [issue-archive] 지난 이슈 페이지 생성 건너뜀:', ex)
print('  [seo] sitemap %d개 주소 · feed %d건' % seo_pages.write(SITE, ORIGIN, _seo, _today))
for e in D.get('entities', []):
    if safe(e['name']): n += page('entity/' + e['name'], e['name'] + ' — 타임라인', (e.get('wiki') or {}).get('desc') or (e.get('timeline') or [{}])[0].get('title', ''), (e.get('wiki') or {}).get('thumb'))
for r in D.get('reporters', []):
    rid = r.get('id', '')
    if safe(rid):
        reports = r.get('reports') or [{}]
        n += page('reporter/' + rid, r.get('name', '') + ' 기자 — 보도 기록', r.get('bio') or reports[0].get('title', ''), r.get('photo'))
for t in D.get('trends', []):
    if safe(t['keyword']): n += page('kw/' + t['keyword'], t['keyword'] + ' — 검색어 흐름', ((t.get('ai') or {}).get('summary')) or ('검색 ' + str(t.get('traffic', ''))), t.get('image'))
for i in G.get('issues', []):
    n += page('g/' + i['id'], i.get('title_ko') or i['title'], (lambda x: ' '.join(x) if isinstance(x, list) else x)(i.get('summary_ko') or i.get('summary') or ''), i.get('image'))
for k, t in enumerate(G.get('trends', [])):
    n += page('gt/%d' % k, (t.get('keyword_ko') or t['keyword']) + ' — 해외 검색어', '', t.get('image'))
FN = load(os.path.join(SITE, 'data', 'fun.json'))
if FN:
    LI = ORIGIN + 'og/learn.png'
    for v, t in (('learn', '놀면서 배우기 — 퀴즈·만화·카드뉴스'), ('learn/all', '누적 콘텐츠 — 만화·카드뉴스'), ('quiz', '오늘의 단어 퀴즈'), ('quiz/review', '틀린 단어 복습')):
        n += page(v, t, '오늘 뉴스에 나온 어려운 말을 OX 퀴즈로 익히고, 핫이슈는 4컷 만화와 카드뉴스로 쉽게 봐요', LI)
    for c in FN.get('comics', []): n += page('comic/' + c['id'], c['title'] + ' — 4컷 설명 만화', c['headline'], ORIGIN + 'og/comic/%s.png' % c['id'])
    for x in FN.get('decks', []): n += page('cards/' + x['id'], x['title'] + ' — 카드뉴스', x['cards'][0].get('text', ''), ORIGIN + 'og/cards/%s.png' % x['id'])
for v, t in (('my', '내 서재'), ('my/home', '내 홈 꾸미기'), ('menu', '메뉴'), ('alerts', '알림'), ('alerts/settings', '알림 설정')):
    n += page(v, t, '')
# 404: 홈 셸을 그대로 복사하면 깊은 주소(/news/a/b)에서 상대 자산이 깨져 '불러오는 중…'에 멈춘다.
# 자산 없이 혼자 그려지는 저장소의 404.html(브랜드 안내 + 예전 issue/person 주소 이동)을 쓴다.
_nf = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '404.html')
open(os.path.join(SITE, '404.html'), 'w', encoding='utf-8').write(open(_nf, encoding='utf-8').read() if os.path.exists(_nf) else T)
# 마이페이지(2026-12-11): 서비스마다 자기 기록만 보여 주는 페이지. 워크플로 목록을 건드리지 않고 여기서 한 장만 더 싣는다.
_me = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'me.html')
if os.path.exists(_me):
    open(os.path.join(SITE, 'me.html'), 'w', encoding='utf-8').write(open(_me, encoding='utf-8').read()); _eb = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'entity-branch.html'); open(os.path.join(SITE, 'entity-branch.html'), 'w', encoding='utf-8').write(open(_eb, encoding='utf-8').read()) if os.path.exists(_eb) else None
print('static pages', n)

# ── 공통 검색 색인: 머리말 [검색](lets-auth.js)이 읽는 search-index.json ──
def _build_search_index(site):
    from urllib.parse import quote
    try:
        d = json.load(open(os.path.join(site, 'data', 'today.json'), encoding='utf-8'))
    except Exception as ex:
        print('  [search] today.json 없음:', ex); return
    date = d.get('date', '')
    items = []
    for iss in d.get('issues', []):
        items.append({'t': iss.get('title'), 'u': '?issue=' + quote(str(iss.get('id'))),
                      'd': ' · '.join(x for x in ['오늘의 이슈', iss.get('press'), date] if x), 'k': '이슈'})
    for name, rows in (d.get('sections') or {}).items():
        for r in rows or []:
            if r.get('title'):
                items.append({'t': r['title'], 'u': r.get('url') or './',
                              'd': ' · '.join(x for x in [name, '뉴스', date] if x), 'k': name})
    for r in d.get('more') or []:
        if r.get('title'):
            items.append({'t': r['title'], 'u': r.get('url') or './', 'd': '더 읽을 기사 · ' + date})
    for e in d.get('entities') or []:
        # 인물 조회는 렛츠피플이 맡는다(렛츠뉴스에는 인물 메뉴를 두지 않는다).
        items.append({'t': e.get('name'), 'u': 'https://pyw31337.github.io/people/people.html?q=' + quote(e.get('name') or ''),
                      'd': '오늘 뉴스 인물·기관 · 렛츠피플', 'k': e.get('type', '')})
    for r in d.get('reporters') or []:
        items.append({'t': r.get('name'), 'u': r.get('profile') or './',
                      'd': ' · '.join(x for x in [r.get('press'), '기자'] if x), 'k': r.get('press', '')})
    doc = {'app': 'news', 'label': '이슈·기사', 'updated': date, 'count': len(items), 'items': items}
    open(os.path.join(site, 'search-index.json'), 'w', encoding='utf-8').write(
        json.dumps(doc, ensure_ascii=False, separators=(',', ':')))
    print('  search-index', len(items))

_build_search_index(SITE)
