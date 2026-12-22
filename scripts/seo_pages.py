"""검색엔진용 산출물: 이슈 정적 본문·구조화 데이터·sitemap.xml·feed.xml. 로컬 데이터만 읽는다(외부 호출 없음).

- 본문은 화면에도 나오는 제목·요약 첫 문장·언론사 기사 제목과 원문 링크뿐이다. 기사 전문을 싣지 않는다.
- 렛츠뉴스는 기사를 쓴 곳이 아니므로 NewsArticle 이 아니라 기사 목록(CollectionPage·ItemList)으로 표시한다.
- 사이트맵에는 '오늘의 이슈'와 최근 2주 이슈만 넣는다. 인물·기자·검색어 페이지는 넣지 않는다.
"""
import html
import json
import os
import re
from datetime import datetime
from email.utils import format_datetime

DOW = '월화수목금토일'


def esc(s):
    return html.escape(re.sub(r'\s+', ' ', str(s or '')).strip(), quote=True)


def kday(d):
    try:
        t = datetime.fromisoformat(str(d)[:10])
        return '%s (%s)' % (t.strftime('%Y.%m.%d'), DOW[t.weekday()])
    except ValueError:
        return ''


def articles(i, limit=12):
    """이슈가 묶은 기사: 제목이 같은 것은 한 번만, 원문 주소가 있는 것만."""
    out, seen = [], set()
    for x in [i] + list(i.get('sources') or []):
        t, u = re.sub(r'\s+', ' ', str(x.get('title') or '')).strip(), str(x.get('url') or '')
        k = re.sub(r'\W', '', t)
        if not t or k in seen or not re.match(r'https?://', u):
            continue
        seen.add(k)
        out.append((t, u, str(x.get('press') or '')))
    return out[:limit]


def lead(i):
    sm = i.get('summary')
    s = (sm[0] if isinstance(sm, list) and sm else sm) or i.get('lead') or ''
    s = re.sub(r'\s+', ' ', str(s)).strip()
    return s if len(s) <= 160 else s[:159] + '…'


def body(i, day, home):
    """<main> 안에 넣을 본문. 자바스크립트가 화면을 그리면 바뀐다."""
    rows = ''.join('<li><a href="%s" target="_blank" rel="noopener noreferrer">%s</a>%s</li>' % (esc(u), esc(t), ' · ' + esc(p) if p else '')
                   for t, u, p in articles(i))
    kd = kday(day)
    return ('<article class="wrap seo"><h1>%s</h1>' % esc(i.get('title'))
            + ('<p>%s</p>' % kd if kd else '')
            + ('<p>%s</p>' % esc(lead(i)) if lead(i) else '')
            + ('<h2>이 사건을 다룬 기사</h2><ul>%s</ul>' % rows if rows else '')
            + '<p><a href="%s">오늘의 이슈 보기</a></p></article>' % esc(home))


def jsonld(i, day, url):
    d = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': i.get('title'), 'url': url, 'inLanguage': 'ko',
         'isPartOf': {'@type': 'WebSite', 'name': '렛츠뉴스', 'url': url.split('issue/')[0]},
         'mainEntity': {'@type': 'ItemList', 'itemListElement': [
             {'@type': 'ListItem', 'position': n, 'url': u, 'name': t} for n, (t, u, _) in enumerate(articles(i), 1)]}}
    if lead(i):
        d['description'] = lead(i)
    if kday(day):
        d['dateModified'] = str(day)[:10]
    return '<script type="application/ld+json">%s</script>' % json.dumps(d, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')


def write(site, origin, issues, updated):
    """issues: [(이슈, 날짜)] — 정적 페이지를 실제로 만든 것만."""
    up = str(updated or '')[:10]
    urls = [(origin, up), (origin + 'lawcases/', up if os.path.isdir(os.path.join(site, 'lawcases')) else None),
            (origin + 'archive/', up if os.path.isdir(os.path.join(site, 'archive')) else None)]
    urls = [u for u in urls if u[1] is not None]
    urls += [(origin + 'issue/%s/' % i['id'], str(day)[:10]) for i, day in issues]
    x = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    x += ['<url><loc>%s</loc>%s</url>' % (esc(u), '<lastmod>%s</lastmod>' % d if kday(d) else '') for u, d in urls]
    open(os.path.join(site, 'sitemap.xml'), 'w', encoding='utf-8').write('\n'.join(x + ['</urlset>', '']))
    try:
        pub = format_datetime(datetime.fromisoformat(str(updated)))
    except ValueError:
        pub = ''
    top = [i for i, day in issues if str(day)[:10] == up][:20]
    f = ['<?xml version="1.0" encoding="UTF-8"?>', '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
         '<title>렛츠뉴스 · 오늘의 이슈</title><link>%s</link><description>같은 사건을 다룬 기사를 묶어 보여주는 오늘의 이슈</description><language>ko</language>' % origin,
         '<atom:link href="%sfeed.xml" rel="self" type="application/rss+xml"/>' % origin]
    if pub:
        f.append('<lastBuildDate>%s</lastBuildDate>' % pub)
    for i in top:
        u = esc(origin + 'issue/%s/' % i['id'])
        f.append('<item><title>%s</title><link>%s</link><guid isPermaLink="true">%s</guid><description>%s</description>%s</item>' % (
            esc(i.get('title')), u, u, esc(lead(i)), '<pubDate>%s</pubDate>' % pub if pub else ''))
    open(os.path.join(site, 'feed.xml'), 'w', encoding='utf-8').write('\n'.join(f + ['</channel></rss>', '']))
    return len(urls), len(top)
