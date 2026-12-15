/* 렛츠뉴스 v5 — 오늘의 이슈를 '읽고 · 추적'하는 화면 + 이슈 상세.
   데이터: data/today_lite.json(화면용 경량본 — 인물 타임라인 12건·이슈 타임라인 20건; 없으면 data/today.json) + data/v4_home.json(말 바꾸기·추적·프레임·일정).
   인물은 렛츠피플, 시세는 렛츠에셋으로 보낸다(여기서 조회 메뉴를 두지 않는다).
   모든 문자열은 esc()를 거치고, 링크는 http(s)만 허용한다. */
(function () {
  'use strict';

  var BASE = (function () {
    var m = document.querySelector('meta[name="nb-base"]');
    var b = m && m.getAttribute('content');
    return b ? b.replace(/\/?$/, '/') : './';
  })();
  var PEOPLE = 'https://pyw31337.github.io/people/people.html?q=';
  var ASSET = 'https://pyw31337.github.io/asset/';
  var PEOPLE_HOME = 'https://pyw31337.github.io/people/';

  var $main = document.getElementById('main');
  var $foot = document.getElementById('foot');
  var D = null, V = null;
  /* 지난 이슈 심층 조회 상태: 오늘 TOP 10에 없는 id는 data/archive/에서 찾는다. */
  var ARCH = { state: 'idle', issue: null, date: '', id: '' };

  /* ── 유틸 ─────────────────────────────────────────────── */
  var ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return ESC[c]; }); }
  function url(u) { return /^https?:\/\//i.test(u || '') ? esc(u) : '#'; }
  function n(v) { return Number(v || 0).toLocaleString('ko-KR'); }
  function ic(id) { return '<svg class="ic" aria-hidden="true"><use href="#' + id + '"/></svg>'; }
  function arr(v) { return Array.isArray(v) ? v : []; }
  function sentSplit(s) { return String(s || '').split(/(?<=다\.)\s+/).map(function (x) { return x.trim(); }).filter(Boolean); }
  function deckText(it, n, useTimeline) {
    /* 홈 행·리드·상세 머리말에 쓸 요약 문장. 요약이 비면 리드 → (옵션) 최신 타임라인 한 줄 → AI 심층 첫 문장 순으로 메운다.
       요약·리드·심층이 모두 비어도 빈 <p>를 그리지 않기 위해, 호출처는 빈 문자열이면 해당 줄을 생략한다. */
    var s = arr(it.summary);
    if (s.length) return s.slice(0, n || 1).join(' ');
    if (it.lead) return it.lead;
    if (useTimeline) {
      var last = arr(it.timeline).slice(-1)[0];
      if (last) return '최근 ' + hm(last.t) + ' · ' + last.title;
    }
    var deep = it.ai && it.ai.deep;
    if (deep) return sentSplit(deep).slice(0, 1).join(' ');
    return '';
  }

  var KST = { timeZone: 'Asia/Seoul' };
  function hm(iso) {
    var d = new Date(iso); if (isNaN(d)) return '';
    return new Intl.DateTimeFormat('ko-KR', Object.assign({ hour: '2-digit', minute: '2-digit', hour12: false }, KST)).format(d);
  }
  function md(iso) {
    var d = new Date(iso); if (isNaN(d)) return '';
    return new Intl.DateTimeFormat('ko-KR', Object.assign({ month: 'numeric', day: 'numeric' }, KST)).format(d).replace(/\s/g, '');
  }
  function today() {
    return new Intl.DateTimeFormat('en-CA', KST).format(new Date()); /* YYYY-MM-DD (KST) */
  }
  function daysFrom(iso) {
    var a = Date.parse((iso || '').slice(0, 10) + 'T00:00:00+09:00'), b = Date.parse(today() + 'T00:00:00+09:00');
    return isNaN(a) ? null : Math.round((b - a) / 86400000);
  }
  function ago(iso) {
    var d = Date.parse(iso); if (isNaN(d)) return '';
    var m = Math.max(0, Math.round((Date.now() - d) / 60000));
    if (m < 1) return '방금';
    if (m < 60) return m + '분 전';
    if (m < 1440) return Math.floor(m / 60) + '시간 전';
    return Math.floor(m / 1440) + '일 전';
  }
  function dateKo(s) {
    var d = new Date((s || today()) + 'T00:00:00+09:00');
    return new Intl.DateTimeFormat('ko-KR', Object.assign({ year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' }, KST)).format(d);
  }
  function getJSON(path, opt) {
    return fetch(BASE + path, opt || {}).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }
  function img(src, alt) {
    return '<img src="' + (src ? url(src) : thumbFallback(alt || '뉴스')) + '" alt="' + esc(alt || '') + '" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-thumb="1" data-press="' + esc(alt || '뉴스') + '">';
  }
  /* 모든 기사 썸네일 + 모든 언론사 좌측 로고/심볼 (LDS §18) */ var PRESS = {}; function pressFile(name) { var n = String(name || '').trim(); if (!n) return null; if (PRESS[n]) return PRESS[n]; if (PRESS[n.toLowerCase()]) return PRESS[n.toLowerCase()]; var clean = n.replace(/^(www\.|m\.)/, '').replace(/\s*(뉴스|신문|일보|닷컴|인터넷신문)$/, '').trim(); if (clean && PRESS[clean]) return PRESS[clean]; return null; } function pressMark(name) { var n = String(name || '').trim(); if (!n) return ''; var f = pressFile(n); var ch = n.replace(/^[\s(\["']/, '').charAt(0) || '?'; var hue = n.split('').reduce(function (a, c) { return a + c.charCodeAt(0); }, 0) % 360; return '<span class="press-mark"><span class="press-logo" aria-hidden="true" style="--ph:' + hue + '"><span class="press-init">' + esc(ch) + '</span>' + (f ? '<img src="' + BASE + 'assets/press/' + esc(f) + '" alt="" loading="lazy" decoding="async" data-press-logo="1">' : '') + '</span><span class="press-name">' + esc(n) + '</span></span>'; } function thumbFallback(label) { var n = String(label || '뉴스').trim() || '뉴스'; var ch = n.replace(/^[\s(\["']/, '').slice(0, 2) || '뉴스'; var hue = n.split('').reduce(function (a, c) { return a + c.charCodeAt(0); }, 0) % 360; var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200" viewBox="0 0 320 200"><rect width="320" height="200" fill="hsl(' + hue + ',55%,88%)"/><circle cx="252" cy="42" r="58" fill="hsl(' + hue + ',60%,72%)" opacity=".65"/><rect x="34" y="38" width="150" height="124" rx="14" fill="#fff" opacity=".92"/><rect x="54" y="60" width="110" height="12" rx="6" fill="hsl(' + hue + ',45%,45%)"/><rect x="54" y="88" width="88" height="10" rx="5" fill="#9aa3ad"/><rect x="54" y="110" width="98" height="10" rx="5" fill="#c2c9d1"/><text x="160" y="178" text-anchor="middle" font-family="sans-serif" font-size="30" font-weight="700" fill="hsl(' + hue + ',45%,32%)">' + esc(ch) + '</text></svg>'; return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg); } function thumb(x, cls) { var src = typeof x === 'string' ? x : ((x && (x.img || x.image)) || ''); var label = (x && x.press) || (x && x.title) || '뉴스'; return '<span class="art-thumb' + (cls ? ' ' + cls : '') + '"><img src="' + (src ? url(src) : thumbFallback(label)) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-thumb="1" data-press="' + esc(label) + '"></span>'; } function artRow(x, meta, hot, noPress) { return '<a class="art" href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + thumb(x) + '<span class="art-b"><span class="t">' + esc(x.title) + (hot ? ' ' + hot : '') + '</span><span class="s">' + (noPress ? '' : pressMark(x.press)) + (meta ? ' <span class="art-meta">' + meta + '</span>' : '') + '</span></span></a>'; } function info(text) {
    return '<button type="button" class="lds-info" data-info="' + esc(text) + '" aria-label="안내"></button>';
  }
  /* 화제도: 같은 사건의 기사 수와 서로 다른 언론사 수를 합쳐 센다.
     불꽃은 4겹 패스(fl-o/fl-m/fl-c/fl-w)가 서로 다른 주기로 일렁이고 불씨가 피어오른다(news.css 리얼 불꽃). */
  function hotScore(x) {
    x = x || {};
    var arts = Number(x.article_count || x.mentions || 0);
    var presses = Number(x.press_count || x.presses || 0);
    var rows = arr(x.items).length ? arr(x.items) : arr(x.sources);
    if (!arts && rows.length) arts = rows.length + (Number(x.folded_wire) || 0);
    if (!presses && rows.length) {
      var seen = {};
      rows.forEach(function (r) { if (r && r.press) seen[r.press] = 1; });
      presses = Object.keys(seen).length;
    }
    if (!arts && arr(x.timeline).length) arts = arr(x.timeline).length;
    return Math.max(1, arts + presses);
  }
  function hotMark(x, extra) {
    var score = typeof x === 'number' ? Math.max(1, Math.round(x)) : hotScore(x);
    var lv = score >= 80 ? 4 : score >= 40 ? 3 : score >= 12 ? 2 : score >= 4 ? 1 : 0;
    var cls = lv >= 4 ? ' flame-peak' : lv >= 2 ? ' flame-high' : lv === 0 ? ' flame-subtle' : '';
    var sparks = lv === 0 ? '' : '<i class="flame-sparks" aria-hidden="true"><span></span><span></span><span></span><span></span><span></span><span></span><span></span><span></span></i>';
    return '<span class="hot-mark lv' + lv + (extra ? ' ' + extra : '') + '" data-hot="' + score + '" style="--hd:-' + ((score * 37) % 120 / 100) + 's" role="img" aria-label="화제도 ' + score + '">' +
      '<span class="flame-fx' + cls + '" aria-hidden="true"><svg class="flame-live" viewBox="0 0 24 24" aria-hidden="true"><path class="fl-o" d="M12.8 1.6c.9 3.6-.6 5.9-2.4 8.2C8.7 12 6.8 13.6 6.8 16a5.2 5.2 0 0 0 10.4 0c0-2.1-.9-3.9-2.1-5.5-.4 1.2-1.1 2.1-2.1 2.7.8-4 .7-8.1-.2-11.6z"/><path class="fl-m" d="M12.3 7.2c.5 2.3-.4 3.8-1.6 5.3-1.1 1.4-2.3 2.5-2.3 4.3a3.6 3.6 0 0 0 7.2 0c0-1.5-.6-2.7-1.4-3.8-.3.8-.8 1.4-1.5 1.8.6-2.7.5-5.3-.4-7.6z"/><path class="fl-c" d="M12.1 12.4c.3 1.4-.2 2.3-1 3.2-.7.9-1.4 1.6-1.4 2.7a2.3 2.3 0 0 0 4.6 0c0-.9-.4-1.7-.9-2.4-.2.5-.5.9-.9 1.1.3-1.6.2-3.2-.4-4.6z"/><path class="fl-w" d="M12 15.6c.7.9 1.2 1.6 1.2 2.5a1.25 1.25 0 0 1-2.5 0c0-.9.6-1.6 1.3-2.5z"/></svg>' + sparks + '</span>' +
      '<b class="num">' + n(score) + '</b></span>';
  }
  var HOT_INDEX = null;
  function hotWords(title) {
    return String(title || '').replace(/^\[[^\]]*\]\s*/, '').replace(/[^0-9A-Za-z가-힣]+/g, ' ').trim().split(/\s+/)
      .filter(function (w) { return w.length >= 2; });
  }
  function hotIndex() {
    if (HOT_INDEX) return HOT_INDEX;
    var rows = [];
    function add(x, title) { if (x && title) rows.push({ words: hotWords(title), score: hotScore(x) }); }
    arr(V && V.story_groups && V.story_groups.groups).forEach(function (g) {
      add(g, g.title);
      arr(g.items).forEach(function (x) { add(g, x.title); });
    });
    arr(D && D.issues).forEach(function (it) {
      add(it, it.title);
      arr(it.sources).forEach(function (x) { add(it, x.title); });
      arr(it.timeline).forEach(function (x) { add(it, x.title); });
    });
    arr(D && D.more).forEach(function (m) { add(m, m.title); });
    HOT_INDEX = rows;
    return rows;
  }
  /* 묶음 정보가 없는 기사(라이브·추적)는 제목이 겹치는 묶음의 화제도를 쓰고,
     없으면 같은 제목이 다른 언론사에서 반복된 횟수를 센다. */
  function hotForTitle(title, pool) {
    var words = hotWords(title), set = {}, best = 0;
    words.forEach(function (w) { set[w] = 1; });
    hotIndex().forEach(function (r) {
      if (!r.words.length || !words.length) return;
      var hit = 0;
      r.words.forEach(function (w) { if (set[w]) hit++; });
      var ratio = hit / Math.min(r.words.length, words.length);
      if (((hit >= 3 && ratio >= 0.6) || (hit >= 2 && hit === words.length && hit === r.words.length)) && r.score > best) best = r.score;
    });
    if (best) return best;
    var seen = {}, count = 0, norm = words.join(' ');
    arr(pool).forEach(function (x) {
      if (!x || hotWords(x.title).join(' ') !== norm) return;
      count++;
      if (x.press) seen[x.press] = 1;
    });
    return Math.max(1, count + Object.keys(seen).length - (count ? 1 : 0));
  }
  function personType(name) {
    var e = arr(D && D.entities).filter(function (x) { return x.name === name; })[0];
    return e ? e.type : '';
  }

  /* ── 라우팅 ───────────────────────────────────────────── */
  function route() {
    var q = new URLSearchParams(location.search);
    var seg = location.pathname.replace(/\/+$/, '').split('/').filter(Boolean);
    var i = seg.indexOf('news');
    var rest = i >= 0 ? seg.slice(i + 1) : seg.slice(-2);
    var id = q.get('issue') || (rest[0] === 'issue' && rest[1]) || '';
    var gid = q.get('group');
    if (gid && !id) return { name: 'group', id: gid };
    if (id) return { name: 'issue', id: decodeURIComponent(id), tab: (location.hash.match(/^#(flow|press|context|voice)$/) || [])[1] || 'flow' };
    if (rest[0] === 'market') return { name: 'moved', to: 'asset' };
    if (rest[0] === 'persons' || rest[0] === 'person' || rest[0] === 'politicians') return { name: 'moved', to: 'people' };
    if (rest[0] === 'archive' || rest[0] === 'timeline') return { name: 'home' };
    /* 메뉴 없음: #/compare·#/track·#/live도 홈 원페이지로 모은다. */



    return { name: 'home' };
  }


  /* ── 공통 조각 ────────────────────────────────────────── */
  function freshness() {
    /* (i) 표시 규칙: 'N분 전 갱신' 같은 마지막 수집 시각을 화면에 직접 두지 않고
       (i) 뒤에 둔다. (i)는 lets lds-info가 호버·클릭·터치 모두로 연다. */
    var up = D && D.updated, stale = up && (Date.now() - Date.parse(up) > 3 * 3600 * 1000);
    if (!up) return '';
    return '<span class="fresh' + (stale ? ' stale' : '') + '">' +
      info(stale ? '수집이 3시간 넘게 멈췄을 수 있어요. 아래 내용은 마지막으로 모은 기준입니다.' : '약 30분마다 포털·언론사 기사를 새로 모읍니다.') + '</span>';
  }
  function issueHref(id) { return '?issue=' + encodeURIComponent(id); }

  function rowHTML(it) {
    var last = arr(it.timeline).slice(-1)[0] || arr(it.timeline)[0];
    var lastLine = last ? '최근 ' + hm(last.t) + ' ' + pressMark(last.press) + ' · ' + esc(last.title) : '';
    var deck = deckText(it, 1, false);
    return '<a class="row" href="' + issueHref(it.id) + '" data-cat="' + esc(it.category) + '">' +
      '<span class="row-n num" aria-hidden="true">' + it.rank + '</span>' +
      '<span class="row-img">' + img(it.image || (arr(it.gallery)[0] || {}).img || (arr(it.sources).filter(function (x) { return x && x.img; })[0] || {}).img, it.press || it.title) + '</span>' +
      '<span class="row-b"><span class="row-top"><span class="cat">' + esc(it.category) + '</span>' + hotMark(it) +
      '<span>언론사 <b class="num">' + n(it.presses) + '</b>곳 · 기사 <b class="num">' + n(it.mentions) + '</b>건</span></span>' +
      '<h3>' + esc(it.title) + '</h3>' +
      (deck ? '<span class="deck">' + esc(deck) + '</span>' : '') +
      (lastLine ? '<span class="last">' + lastLine + '</span>' : '') + '</span></a>';
  }


  
  /* ── 스토리 그룹: 같은 사건 기사를 한 카드로 묶어 분야별로 보여준다 (v4_home.json story_groups) ── */
  function sgIndex() {
    var sg = V && V.story_groups, m = {};
    arr(sg && sg.groups).forEach(function (g) { m[g.id] = g; });
    return m;
  }
  function sgItems(g) {
    var rows = arr(g.items);
    if (!rows.length) return '';
    return '<details class="sg-more"><summary>대표 기사 ' + rows.length + '건 보기' + (g.folded_wire ? ' <small>(제목이 같은 ' + g.folded_wire + '건은 접음)</small>' : '') + '</summary><ul class="sg-list">' +
      rows.map(function (x) {
        return '<li>' + artRow(x, '', hotMark(g, 'hot-sm')) + '</li>';
      }).join('') + '</ul></details>';
  }
  function sgTitle(g) {
    /* 수집기 이슈에서 온 묶음은 이슈 상세로, 나머지는 대표 기사 원문으로 연결한다. */
    var seedIssue = g.seed && findIssue(g.id);
    return seedIssue ? '<a href="' + issueHref(g.id) + '">' + esc(g.title) + '</a>'
      : '<a href="?group=' + encodeURIComponent(g.id) + '">' + esc(g.title) + '</a>';
  }
  function sgMeta(g) {
    return '<span class="sg-meta">' + hotMark(g) + '<span>언론사 <b class="num">' + n(g.press_count) + '</b>곳 · 기사 <b class="num">' + n(g.article_count) + '</b>건</span>' +
      (g.flags && g.flags.press_release ? '<span class="sg-pr">보도자료로 보임 ' + info('여러 전문지가 거의 같은 제목·사진으로 낸 기사예요. 같은 자료를 받아 쓴 것으로 보여 한 묶음으로 보여드립니다.') + '</span>' : '') + '</span>';
  }
  function sgPhotos(g, max) {
    var ph = arr(g.photos).slice(0, max || 1); if (!ph.length) { var it0 = arr(g.items).filter(function (x) { return x && x.img; })[0]; if (it0) ph = [{ url: it0.img, press: it0.press || '' }]; }
    if (!ph.length) { var fx = arr(g.items)[0] || {}; return '<div class="sg-ph n1"><figure>' + img('', fx.press || g.title) + (fx.press ? '<figcaption>' + pressMark(fx.press) + '</figcaption>' : '') + '</figure></div>'; }
    return '<div class="sg-ph n' + ph.length + '">' + ph.map(function (p) {
      return '<figure>' + img(p.url, p.press || g.title) + (p.press ? '<figcaption>' + pressMark(p.press) + '</figcaption>' : '') + '</figure>';
    }).join('') + '</div>';
  }
  function sgHero(g) {
    var seed = g.seed && findIssue(g.id);
    return '<div class="lead sg-hero">' + sgPhotos(g, 3) +
      '<div class="lead-body"><span class="badge">오늘 가장 많이 다뤄진 사건 · ' + esc(g.lane_name) + '</span>' +
      '<h2>' + sgTitle(g) + '</h2>' +
      (g.lead ? '<p>' + esc(g.lead) + '</p>' : (seed ? '<p>' + esc(deckText(seed, 3, true)) + '</p>' : '')) +
      sgMeta(g) + sgItems(g) + '</div></div>';
  }
  function sgCard(g) {
    return '<article class="sg-card">' + sgPhotos(g, 1) +
      '<div class="sg-b"><h3>' + sgTitle(g) + '</h3>' + sgMeta(g) + sgItems(g) + '</div></article>';
  }
  /* 오늘의 사진: 묶음 대표 사진만 모아 보여 준다. 누르면 그 묶음 상세로 간다. */
  function sgPhotoFeed() {
    var sg = V && V.story_groups, by = sgIndex();
    var ids = arr(sg && sg.home && sg.home.photos).filter(function (id) { return by[id] && arr(by[id].photos).length; });
    if (ids.length < 3) return '';
    return '<section class="sec" aria-labelledby="h-ph"><div class="sec-h"><h2 id="h-ph">오늘의 사진</h2></div><div class="sg-feed">' +
      ids.slice(0, 5).map(function (id) {
        var g = by[id], p = g.photos[0];
        var seed = g.seed && findIssue(g.id);
        return '<a class="sg-tile" href="' + (seed ? issueHref(g.id) : '?group=' + encodeURIComponent(g.id)) + '"><figure>' + img(p.url, '') + hotMark(g, 'hot-photo') +
          '<figcaption><b>' + esc(g.title) + '</b>' + (p.press ? '<small>' + pressMark(p.press) + '</small>' : '') + '</figcaption></figure></a>';
      }).join('') + '</div></section>';
  }

  /* 묶음 상세(?group=ID): 사진·같은 사건 기사 목록·함께 보기. 수집기 이슈에서 온 묶음은 이슈 상세를 쓴다. */
  function viewGroup(r) {
    var by = sgIndex(), g = by[r.id];
    var back = '<a class="back" href="' + BASE + '">' + ic('i-arrow-left') + ' 오늘의 이슈</a>';
    if (!g) return '<div class="view">' + back + empty('이 묶음은 지금 목록에 없어요', '수집이 갱신되며 사라졌을 수 있어요. 오늘의 이슈에서 다시 찾아 주세요.', '오늘의 이슈로', BASE) + '</div>';
    var rel = arr(g.related).map(function (id) { return by[id]; }).filter(Boolean);
    var rows = arr(g.items);
    return '<div class="view">' + back +
      '<div class="phead"><span class="badge">' + esc(g.lane_name || '기사 묶음') + '</span><h1 style="font-size:var(--fs-2xl)">' + esc(g.title) + '</h1>' + sgMeta(g) + '</div>' +
      '<div class="sg-gphotos">' + sgPhotos(g, 3) + '</div>' +
      (g.lead ? '<p class="deck" style="margin:var(--s-4) 0">' + esc(g.lead) + '</p>' : '') +
      '<section class="sec"><div class="sec-h"><h2>같은 사건을 다룬 기사</h2><small>대표 ' + rows.length + '건 · 원문으로 연결</small></div><ul class="sg-list sg-open">' +
      rows.map(function (x) {
        return '<li>' + artRow(x, '', hotMark(g, 'hot-sm')) + '</li>';
      }).join('') + '</ul></section>' +
      (rel.length ? '<section class="sec"><div class="sec-h"><h2>함께 보기</h2><small>같은 인물·주체를 다룬 다른 사건</small></div><div class="sg-grid">' + rel.map(sgCard).join('') + '</div></section>' : '') +
      '</div>';
  }

  /* 홈 카드 자격: 화제도 4 미만(불꽃 lv0)이면서 썸네일이 없으면 플레이스홀더 카드가 되므로 홈에서 제외한다.
     이미 생성된 데이터에도 적용되도록 화면에서도 거른다(선정 단계는 story_groups.select_home). */
  function sgHomeOk(g) {
    if (hotScore(g) >= 4) return true;
    return arr(g.photos).some(function (p) { return p && p.url; }) ||
      arr(g.items).some(function (x) { return x && x.img; });
  }
  
  /* 오늘의 키워드: G20 같은 행사·인물·주제가 여러 사건 묶음에 걸쳐 나오면 키워드로 잡아
     관련 기사 묶음을 화제도순으로 보여준다. 그날 데이터에서만 뽑는 결정적 규칙(LLM 없음). */
  var KW_STOP = {};
  ('오늘 어제 내일 기사 속보 단독 종합 영상 인터뷰 사진 포토 기자 뉴스 보도 포착 현장 이후 대한 위해 통해 대해 따르면 밝혔다 말했다 전했다 나타났다 확인 가능 예정 계획 추진 발표 진행 개최 지난 올해 내년 최근 오전 오후 이날 정도 이상 이하 가장 매우 모든 다시 또한 한편 현재 우리 한국 국내 대통령 장관 정부 경찰 검찰 법원 국회 여당 야당 대표 후보 위원장 총리 의원 시장 도지사 검사 판사 변호사 관계자 논란 관련 문제 상황 이번 최대 최고 해외 전국 지역 업계 기업 발언 규탄 여성 남성 공방 아냐 사망 넘어 확대 사고 시간 임명 회동 정세 진전 정권 폭행 구속 수사 조사 재판 선고 판결 혐의 의혹 비판 주장 요구 촉구 반발 항의 집회 시위 방문 참석 회의 회담 모두 내가 사람 협력 연구 허용 각국 고백 공부 올라 전면 다음 먼저 직접 정치 경제 사회 세계 스포츠 건강 문화 연예 환경 과학 TV 아파트 화재 학교 병원 학생 시민 주민').split(' ').forEach(function (w) { KW_STOP[w] = 1; });
  var KW_JOSA = ['에서는', '에서', '으로', '에게', '까지', '부터', '이라고', '라고', '하며', '하고', '에는', '에도', '이다', '이', '가', '은', '는', '을', '를', '의', '에', '로', '와', '과', '도', '만', '들'];
  function kwStem(w) {
    if (/^[A-Za-z0-9]+$/.test(w)) return w.toUpperCase();
    for (var i = 0; i < KW_JOSA.length; i++) {
      var j = KW_JOSA[i];
      if (w.length - j.length >= 2 && w.slice(-j.length) === j) return w.slice(0, -j.length);
    }
    return w;
  }
  function kwTokens(title) {
    var out = {}, m, re = /[가-힣]{2,}|[A-Za-z][A-Za-z0-9]{1,}/g;
    var s = String(title || '').replace(/^\[[^\]]*\]\s*/, '');
    while ((m = re.exec(s))) {
      var w = kwStem(m[0]);
      if (w.length >= 2 && w.length <= 8 && !KW_STOP[w]) out[w] = 1;
    }
    return Object.keys(out);
  }
  function kwClusters() {
    var sg = V && V.story_groups;
    if (!sg || !arr(sg.groups).length) return [];
    var hero = sg.home && sg.home.hero, map = {};
    arr(sg.groups).forEach(function (g) {
      if (!g || g.id === hero || !sgHomeOk(g)) return;
      var ev = {};
      kwTokens(g.title).forEach(function (w) { ev[w] = (ev[w] || 0) + 3; });
      if (g.focus) {
        var f = kwStem(String(g.focus));
        if (f.length >= 2 && !KW_STOP[f]) ev[f] = (ev[f] || 0) + 3;
      }
      arr(g.items).forEach(function (x) {
        kwTokens(x && x.title).forEach(function (w) { ev[w] = (ev[w] || 0) + 1; });
      });
      Object.keys(ev).forEach(function (w) {
        if (ev[w] < 3) return;
        var c = map[w] || (map[w] = { word: w, hot: 0, hits: 0, groups: [] });
        c.hot += hotScore(g); c.hits += ev[w]; c.groups.push(g);
      });
    });
    var list = Object.keys(map).map(function (w) { return map[w]; })
      .filter(function (c) { return c.groups.length >= 2; });
    list.forEach(function (c) {
      c.groups.sort(function (a, b) { return hotScore(b) - hotScore(a); });
      /* 화제도순: 관련 묶음의 화제도 합 + 퍼진 정도 + 제목 언급. G20·APEC 같은 행사 키워드는 여러 인물 기사를 하나로 묶는 우산이라 우선한다. */
      c.score = c.hot + 20 * (c.groups.length - 1) + c.hits + (/^(G\d{1,2}|APEC|ASEAN|COP\d*|UN|EU|NATO|WHO|IMF|OECD|CES|MWC|IFA|WTO|IAEA)$/.test(c.word) ? 100 : 0);
    });
    list.sort(function (a, b) { return b.score - a.score || b.hot - a.hot || (a.word < b.word ? -1 : 1); });
    var picked = [];
    list.forEach(function (c) {
      if (picked.length >= 5 || (picked.length >= 3 && c.score < 60)) return;
      var dup = picked.some(function (p) {
        var inter = c.groups.filter(function (g) { return p.groups.indexOf(g) >= 0; }).length;
        return inter >= Math.min(c.groups.length, p.groups.length) * 0.75;
      });
      if (!dup) picked.push(c);
    });
    return picked;
  }
  function kwCard(g) {
    return '<article class="sg-card kw-card">' + sgPhotos(g, 1) +
      '<div class="sg-b">' + (g.lane_name ? '<span class="kw-lane">' + esc(g.lane_name) + '</span>' : '') +
      '<h3>' + sgTitle(g) + '</h3>' + sgMeta(g) + '</div></article>';
  }
  function sectionKeywords() {
    var clusters = kwClusters();
    if (!clusters.length) return '';
    return '<section class="sec kw-sec" aria-labelledby="h-kw"><div class="sec-h"><h2 id="h-kw">오늘의 키워드</h2>' +
      '<small>화제도순 · 여러 사건에 걸친 키워드부터</small></div>' +
      clusters.map(function (c, i) {
        return '<div class="kw-group"><div class="kw-h"><span class="kw-rank num">' + (i + 1) + '</span>' +
          '<h3>#' + esc(c.word) + '</h3><span class="kw-count">관련 기사 묶음 <b class="num">' + c.groups.length + '</b>개</span></div>' +
          '<div class="sg-grid kw-grid">' + c.groups.slice(0, 5).map(kwCard).join('') + '</div></div>';
      }).join('') + '</section>';
  }

  function homeToday() {
    var sg = V && V.story_groups;
    var s = '<section class="sec" aria-labelledby="h-today"><div class="sec-h"><h2 id="h-today">오늘의 사건</h2>' +
      '</div>';
    if (!sg || !arr(sg.groups).length || !sg.home) {
      return s + empty('오늘의 사건을 모으는 중이에요', '') + '</section>';
    }
    var by = sgIndex(), home = sg.home;
    if (home.hero && by[home.hero] && sgHomeOk(by[home.hero])) s += sgHero(by[home.hero]);
    s += '</section>' + sectionKeywords() + sgPhotoFeed();
    arr(home.lanes).forEach(function (ln) {
      var gs = arr(ln.groups).map(function (id) { return by[id]; }).filter(function (g) { return g && sgHomeOk(g); });
      if (!gs.length) return;
            s += '<section class="sec" aria-label="' + esc(ln.name) + '"><div class="sec-h"><h2>' + esc(ln.name) + '</h2></div><div class="sg-grid">' + gs.map(sgCard).join('') + '</div></section>';
    });
    return s;
  }

       function viewHome() {
    var st = D.stats || {};
    var total = (st.naver || 0) + (st.daum || 0) + (st.rss || 0) + (st.google || 0);
    var more = arr(D.more);
    var s = '<div class="view">';
    s += '<div class="phead"><h1>오늘의 이슈</h1>' +

      '<div class="meta"><b>' + esc(dateKo(D.date)) + '</b>' +
      (total ? '<span>기사 <b class="num">' + n(total) + '</b>건 · 언론사 <b class="num">' + n(st.presses) + '</b>곳</span>' : '') + freshness() + '</div></div>';

    s += homeToday() + sectionTrack() + sectionLive();

    var tr = arr(D.trends).slice(0, 10);
    if (tr.length) {
      s += '<section class="sec" aria-labelledby="h-tr"><div class="sec-h"><h2 id="h-tr">지금 많이 검색되는 말</h2></div><div class="chips">' +
        tr.map(function (t) {
          var nw = arr(t.news)[0];
          var tag = nw && (nw.url || '').indexOf('http') === 0 ? 'a' : 'span';
          return '<' + tag + ' class="chip"' + (tag === 'a' ? ' href="' + url(nw.url) + '" target="_blank" rel="noopener noreferrer"' : '') + '>' + esc(t.keyword) + (t.traffic ? ' <small class="num">' + esc(t.traffic) + '</small>' : '') + '</' + tag + '>';
        }).join('') + '</div></section>';
    }


    if (more.length) {
      s += '<section class="sec" aria-labelledby="h-more"><div class="sec-h"><h2 id="h-more">이슈 밖에서 읽을 만한 기사</h2><small class="num">' + more.length + '건</small></div>' +
        '<ul class="plain" id="more">' + more.map(function (m, i) {
          /* more 항목은 요약·흐름 데이터가 없어 이슈 페이지로 가면 "요약 정보만 있어요" 막다른 화면이 된다.
             그래서 원문으로 바로 연결한다. */
          return '<li' + (i >= 6 ? ' class="fold"' : '') + '>' + artRow(m, '· 언론사 ' + n(m.presses) + '곳 · 기사 ' + n(m.mentions) + '건', hotMark(m, 'hot-sm')) + '</li>';
        }).join('') + '</ul>' + (more.length > 6 ? '<button type="button" class="btn" id="moreBtn" aria-expanded="false">' + (more.length - 6) + '건 더 보기</button>' : '') + '</section>';
    }
    return s + '</div>';
  }

   /* ── 라이브 ────────────────────────────────────────────── */
   var GLOB = null, LIVE_REGION = 'kr', KEEP_Y = null; /* 라이브 해외 데이터(지연 로드): 국내가 기본, 해외를 누를 때만 global.json을 받는다 */
   function sectionLive() {
        /* v2/live/를 v5로 통합(D3): sections.js의 live()와 같은 데이터(D.sections)를 v5 크롬으로 그린다.
             해외는 기존 라이브 페이지와 같이 global.json의 sections를 쓴다. */
        var src = LIVE_REGION === 'global' ? (GLOB || {}) : D;
        var s = '<div class="sec" aria-labelledby="h-live"><div class="sec-h"><h2 id="h-live">라이브</h2></div>' +
               '';
        s += '<div class="tabs" role="tablist" aria-label="지역"><button type="button" role="tab" class="chip" data-live-region="kr" aria-selected="' + (LIVE_REGION === 'kr') + '">국내</button>' +
         '<button type="button" role="tab" class="chip" data-live-region="global" aria-selected="' + (LIVE_REGION === 'global') + '">해외</button></div>';
        var secs = src.sections || {};
        var secKeys = Object.keys(secs).filter(function (k) { return arr(secs[k]).length; });
        var livePool = []; secKeys.forEach(function (k) { livePool = livePool.concat(arr(secs[k])); });
        if (!secKeys.length) return s + empty(LIVE_REGION === 'global' ? '해외 라이브 기사가 없어요' : '라이브 기사가 없어요', '') + '</div>';
        s += '<h3>분야별 실시간 기사</h3><div class="secs">' +
               secKeys.map(function (k) {
                        var items = arr(secs[k]).slice(0, 10);
                        return '<article class="card"><h3>' + esc(k) + '</h3><ul class="plain">' +
                  items.map(function (x) {
                               var t = x.time || x.t;
                               return '<li>' + artRow(x, (t ? '· ' + esc(md(t)) + ' ' + esc(hm(t)) : ''), hotMark(hotForTitle(x.title, livePool), 'hot-sm')) + '</li>';
                  }).join('') +
                                   '</ul></article>';
               }).join('') + '</div>';
        return s + '</div>';
   }
   function bindLiveToggle() {
        document.querySelectorAll('[data-live-region]').forEach(function (b) {
               b.onclick = function () {
                        var r = b.getAttribute('data-live-region');
                        if (r === LIVE_REGION) return;
                        if (r === 'global' && !GLOB) { KEEP_Y = window.scrollY;
                                   getJSON('data/global.json?ts=' + Math.floor(Date.now() / 60000), { cache: 'no-store' }).then(function (g) { GLOB = g || {}; LIVE_REGION = 'global'; render(); }).catch(function () { GLOB = {}; LIVE_REGION = 'global'; render(); });
                                   return;
                        }
                        KEEP_Y = window.scrollY; LIVE_REGION = r; render();
               };
        });
   }

  /* ── 추적 ─────────────────────────────────────────────── */
  function sectionTrack() {
    var trk = V && V.tracked, cases = arr(trk && trk.cases), lanes = arr(trk && trk.lanes);
    var story = arr(V && V.storylines), up = arr(V && V.upcoming);
    if (!V) return empty('추적 데이터를 불러오지 못했어요', '');
    var s = '<div class="sec" aria-labelledby="h-track"><div class="sec-h"><h2 id="h-track">추적</h2></div>';


    if (up.length) {
      s += '<section class="sec"><div class="sec-h"><h2>앞으로 일정</h2></div><ul class="sched">' + up.map(function (u) {
        var d = daysFrom(u.date), dd = d == null ? '' : d === 0 ? '오늘' : d < 0 ? '' : 'D-' + (-d);
        var dn = d == null ? 0 : -d;
        return '<li><span class="d num">' + esc(md(u.date + 'T00:00:00+09:00')) + (dn > 0 ? ' · D-' + dn : dn === 0 ? ' · 오늘' : '') + '</span><div><div class="t">' + esc(u.title) + '</div><div class="s">' + esc(u.note) + '</div></div></li>';
      }).join('') + '</ul></section>';
    }

    s += '<section class="sec"><div class="sec-h"><h2>추적 중인 사건</h2><small class="num">' + cases.length + '건</small></div>';
    if (lanes.length) {
      s += '<div class="chips" role="group" aria-label="진행 단계"><button type="button" class="chip" data-lane="" aria-pressed="true">전체 <small class="num">' + cases.length + '</small></button>' +
        lanes.map(function (l) { return '<button type="button" class="chip" data-lane="' + esc(l.id) + '" aria-pressed="false">' + esc(l.name) + ' <small class="num">' + l.count + '</small></button>'; }).join('') + '</div>';
    }
    s += '<div class="cases" id="cases" style="margin-top:12px">' + cases.map(function (c) {
      var d = daysFrom(c.start);
      return '<article class="card case" data-lane="' + esc(c.lane) + '"><h3>' + esc(c.title) + '</h3><div class="age">' +
        (d != null ? '<b class="num">' + d + '일째</b>' : '') +
        '<span class="tag' + (c.last_today ? ' today' : c.last_quiet ? ' quiet' : '') + '">' + esc(c.last || '') + '</span></div>' +
        '<ol class="trail">' + arr(c.trail).slice(-4).map(function (t) {
          return '<li class="trail-art">' + thumb(t) + '<span class="art-b"><time class="num">' + esc(t.date) + '</time>' + (t.press ? pressMark(t.press) : '') + '<a href="' + url(t.url) + '" target="_blank" rel="noopener noreferrer">' + esc(t.title) + ' ' + hotMark(hotForTitle(t.title), 'hot-sm') + '</a></span></li>';
        }).join('') + '</ol></article>';
    }).join('') + '</div></section>';

    var pairs = story.filter(function (x) { return x.kind === 'pair'; }); if (pairs.length) {
      s += '<section class="sec"><div class="sec-h"><h2>같은 곳, 다른 보도</h2><small class="num">' + pairs.length + '건</small></div><div class="cmp" id="pairs">' +
        pairs.map(function (p, i) {
          return '<article class="card' + (i >= 3 ? ' fold-c' : '') + '"' + (i >= 3 ? ' hidden' : '') + '><h3>' + esc(p.heading) + '</h3><p class="sub">' + esc(p.role) + '</p>' +
            '<div class="flip">' + flipSide(p.old, false) + '<span class="ar" aria-hidden="true">' + ic('i-arrow-right') + '</span>' + flipSide(p.new, true) + '</div>' +
            (p.context ? '<p class="ctx">' + esc(p.context) + '</p>' : '') + '</article>';
        }).join('') + '</div>' + (pairs.length > 3 ? '<button type="button" class="btn" id="pairBtn" aria-expanded="false">' + (pairs.length - 3) + '건 더 보기</button>' : '') + '</section>';
    }
    return s + '</div>';
  }
  /* 두 시점 카드의 '· 오늘': 생성기(scripts/v4/build_home.py)가 새 시점에 늘 '오늘'을 붙여
     과거 기사까지 오늘 보도처럼 보이던 결함이 있었다. 화면에서 실제 날짜(iso)로 다시 계산하고,
     날짜가 없을 때만 데이터의 rel을 쓴다. */
  function relLabel(x) {
    var days = daysFrom(x && x.iso);
    if (days == null) return (x && x.rel) || '';
    if (days === 0) return '오늘';
    if (days < 0) return 'D-' + (-days);
    if (days === 1) return '어제';
    if (days < 30) return days + '일 전';
    var months = Math.max(1, Math.round(days / 30.44));
    var y = Math.floor(months / 12), mm = months % 12;
    if (y && mm) return y + '년 ' + mm + '개월 전';
    if (y) return y + '년 전';
    return mm + '개월 전';
  }
  function flipSide(x, now) {
    x = x || {};
    var rel = relLabel(x), head = String(x.headline || '').trim();
    /* 제목이 없는 카드(인용 중심 편집 앵커)는 빈 링크로 두지 않고 인용문을 카드 본문으로 보여 준다. */
    var quote = esc(x.quote_html || '').replace(/&lt;em&gt;/g, '<em>').replace(/&lt;\/em&gt;/g, '</em>');
    var hasUrl = /^https?:\/\//i.test(x.url || ''), body;
    if (head) {
      body = '<a href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + esc(head) + ' ' + hotMark(hotForTitle(head), 'hot-sm') + '</a>';
    } else if (quote) {
      var qin = '<span class="quote">' + quote + '</span>' + (x.src ? '<span class="who">' + esc(x.src) + '</span>' : '');
      body = hasUrl ? '<a class="q" href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + qin + '</a>' : '<div class="q">' + qin + '</div>';
    } else if (x.src) {
      body = hasUrl ? '<a href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + esc(x.src) + ' 원문 보기</a>' : '<span class="who">' + esc(x.src) + '</span>';
    } else {
      body = hasUrl ? '<a href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">원문 보기</a>' : '';
    }
    return '<div class="b' + (now ? ' nw' : '') + '">' + thumb({ img: x.img || x.image, press: x.press || x.src, title: head || x.src }) + '<time class="num">' + esc(x.date) + (rel ? ' · ' + esc(rel) : '') + '</time>' + ((x.press || x.src) && head ? pressMark(x.press || x.src) : '') + body + '</div>';
  }

  /* ── 이슈 상세 ────────────────────────────────────────── */
  /* 이슈 찾기: 오늘 TOP 10 → 이슈 밖 목록 → 지난 이슈(아카이브에서 찾은 것) 순. */
  function findIssue(id) {
    return arr(D.issues).filter(function (x) { return x.id === id; })[0] ||
      arr(D.more).filter(function (x) { return x.id === id; })[0] ||
      (ARCH.issue && ARCH.issue.id === id ? ARCH.issue : null);
  }
  function lookupArchiveIssue(id) {
    /* data/archive/index.json의 최근 7일치를 순서대로 뒤져 id를 찾는다.
       build_pages.py가 같은 아카이브에서 정적 OG 페이지를 만들므로, 셸·화면이 함께 산다. */
    return getJSON('data/archive/index.json').then(function (idx) {
      var dates = (Array.isArray(idx) ? idx : []).slice(0, 7), chain = Promise.resolve(null);
      dates.forEach(function (d) {
        chain = chain.then(function (found) {
          if (found) return found;
          return getJSON('data/archive/' + d + '.json').catch(function () { return null; }).then(function (day) {
            var hit = day && arr(day.issues).filter(function (x) { return x.id === id; })[0];
            if (hit) { ARCH.issue = hit; ARCH.date = d; }
            return hit || null;
          });
        });
      });
      return chain;
    }).catch(function () { return null; });
  }
  function relatedIssues(it) {
    /* 같은 분야(+2) · 겹치는 인물·기관(+1개당) 순으로 오늘의 다른 이슈를 고른다. */
    var mine = {};
    arr(it.entities).forEach(function (e) { mine[e] = 1; });
    return arr(D.issues).filter(function (x) { return x.id !== it.id; }).map(function (x) {
      var sc = 0;
      if (x.category && x.category === it.category) sc += 2;
      arr(x.entities).forEach(function (e) { if (mine[e]) sc += 1; });
      return { it: x, sc: sc };
    }).filter(function (x) { return x.sc > 0; }).sort(function (a, b) { return b.sc - a.sc; }).slice(0, 4).map(function (x) { return x.it; });
  }
  function viewIssue(r) {
    var it = findIssue(r.id);
    /* TOP 10 밖 요약만 있는 건(D.more)은 흐름 탭이 없어 요약 화면으로, 아카이브에서 찾은
       지난 이슈는 당일 TOP 이슈였으므로 전체 화면으로 그린다. */
    var fromMore = !!it && arr(D.issues).filter(function (x) { return x.id === it.id; }).length === 0 &&
      arr(D.more).filter(function (x) { return x.id === it.id; }).length > 0;
    if (fromMore) {
      /* 직접 주소로 들어온 more 항목: 요약·흐름이 없어 막다른 화면이 되지 않게
         키워드가 겹치는 오늘의 TOP 이슈를 함께 보여준다. */
      var mkw = arr(it.keywords);
      var relMore = arr(D.issues).filter(function (x) {
        return arr(x.keywords).some(function (k) { return mkw.indexOf(k) >= 0; });
      }).slice(0, 4);
      return '<div class="view"><a class="back" href="' + BASE + '">' + ic('i-arrow-left') + ' 오늘의 이슈</a>' +
        '<div class="state">' + thumb(it, 'art-thumb-lg') + '<span class="badge">요약 정보만 있어요</span><h2>' + esc(it.title) + '</h2><p>' + pressMark(it.press) + ' 외 언론사 ' + n(it.presses) + '곳이 ' + n(it.mentions) + '건을 보도했습니다. 상세 흐름은 TOP 이슈에 든 사건만 제공합니다.</p>' +
        '<a class="btn" href="' + url(it.url) + '" target="_blank" rel="noopener noreferrer">원문 보기 ' + ic('i-external') + '</a></div>' +
        (relMore.length ? '<section class="sec"><div class="sec-h"><h2>관련된 오늘의 이슈</h2></div><div class="list">' + relMore.map(rowHTML).join('') + '</div></section>' : '') + '</div>';
    }
    if (!it) {
      return '<div class="view"><a class="back" href="' + BASE + '">' + ic('i-arrow-left') + ' 오늘의 이슈</a>' + empty('지나간 이슈이거나 주소가 달라요', '이슈는 매일 새로 묶입니다. 오늘의 이슈에서 다시 찾아보세요.', '오늘의 이슈 보기', BASE) + '</div>';
    }
    document.title = it.title + ' · 렛츠뉴스';
    var tabs = [['flow', '보도 흐름'], ['press', '언론사별'], ['context', '지난 맥락'], ['voice', '독자 반응']];
    var rel = arr(it.entities).filter(function (e) { return personType(e) === 'person'; });
    var s = '<div class="view"><a class="back" href="' + BASE + '">' + ic('i-arrow-left') + ' 오늘의 이슈</a>' +
      '<div class="dhead"><div><span class="badge">#' + it.rank + ' · ' + esc(it.category) + '</span>' + (ARCH.issue && ARCH.issue.id === it.id ? ' <span class="badge">지난 이슈 · ' + esc(ARCH.date) + '</span>' : '') + '<h1>' + esc(it.title) + '</h1>' +
      '<p>' + esc(deckText(it, 1, true)) + '</p>' +
      '<div class="meta">' + hotMark(it) + '<span>언론사 <b class="num">' + n(it.presses) + '</b>곳</span><span>기사 <b class="num">' + n(it.mentions) + '</b>건</span>' + freshness() + '</div>' +
      '<div style="margin-top:12px"><a class="btn" style="margin-top:0" href="' + url(it.url) + '" target="_blank" rel="noopener noreferrer">대표 기사 원문 · ' + pressMark(it.press) + ' ' + ic('i-external') + '</a></div></div>' +
      '<div class="dimg">' + img(it.image || (arr(it.gallery)[0] || {}).img || (arr(it.sources).filter(function (x) { return x && x.img; })[0] || {}).img, it.press || it.title) + '</div></div>';
    var g = it.gloss && Object.keys(it.gloss);
    if (g && g.length) s += '<dl class="gloss"><span class="sr-only">쉬운 말 풀이</span>' + g.map(function (k) { return '<div><dt>' + esc(k) + '</dt><dd>' + esc(it.gloss[k]) + '</dd></div>'; }).join('') + '</dl>';
    /* 사진 갤러리: 여러 매체가 대표 이미지로 쓴 사진을 모아두는 필드(gallery)는
       지금까지 화면에 나오지 않았다. 이슈당 2~11장이 이미 수집돼 있다. */
    var gal = arr(it.gallery).slice(0, 8);
    if (gal.length) {
      s += '<section class="sec"><div class="sec-h"><h2>사진으로 보는 이슈</h2><small class="num">' + gal.length + '장</small></div><div class="gal">' +
        gal.map(function (gg) { return '<figure><a href="' + url(gg.url) + '" target="_blank" rel="noopener noreferrer"><span class="gal-img">' + img(gg.img, gg.press || it.title) + '</span></a><figcaption>' + pressMark(gg.press) + '</figcaption></figure>'; }).join('') + '</div></section>';
    }
    /* 날짜별 흐름: 일자별 보도 묶음(flow)도 지금까지 화면에 나오지 않았다.
       AI 의미 해설(ai.flow)이 있으면 날짜에 붙이고, 없으면 제목만 나열한다. */
    var fl = arr(it.flow);
    if (fl.length) {
      var meanByDate = {};
      arr(it.ai && it.ai.flow).forEach(function (f) { if (f && f.date) meanByDate[f.date] = f.meaning; });
      s += '<section class="sec"><div class="sec-h"><h2>사건이 여기까지 온 길 ' + info('날짜별로 묶은 보도입니다. 의미 해설은 AI 분석이 있을 때만 붙습니다.') + '</h2></div><ol class="flowdays">' +
        fl.map(function (d) {
          var fitems = arr(d.items).slice(0, 4);
          return '<li><time class="num">' + esc(d.date) + '</time>' +
            (meanByDate[d.date] ? '<p class="fmean">' + esc(meanByDate[d.date]) + '</p>' : '') +
            '<ul>' + fitems.map(function (x) { return '<li>' + artRow(x, '', hotMark(it, 'hot-sm')) + '</li>'; }).join('') + '</ul></li>';
        }).join('') + '</ol></section>';
    }
    /* 핵심 사실: 요약 문장(첫 문장은 위 머리말에 이미 있음) + 심층 한 줄을 사실 목록으로 모은다.
       원문 확인은 아래 '보도 흐름' 탭에서 한다. */
    var summ = arr(it.summary), deep = it.ai && it.ai.deep;
    var facts = summ.slice(1).concat(deep && summ.indexOf(deep) < 0 ? [deep] : []);
    if (facts.length) {
      s += '<section class="sec"><div class="sec-h"><h2>핵심 사실 ' + info('기사에서 확인된 내용을 순서대로 모았습니다. 각 항목의 원문은 아래 보도 흐름에서 확인할 수 있습니다.') + '</h2></div><ul class="facts">' +
        facts.map(function (f) { return '<li>' + esc(f) + '</li>'; }).join('') + '</ul></section>';
    } else {
      /* 요약도 심층도 없으면 빈 섹션이 아니라 최신 기사 제목으로 흐름을 보여준다.
         2026-12-12 기준 TOP 10 중 2개 이슈(#8·#9)가 여기에 해당한다. */
      var tl5 = arr(it.timeline).slice(-5).reverse();
      if (tl5.length) {
        s += '<section class="sec"><div class="sec-h"><h2>기사로 보는 흐름 ' + info('요약이 아직 없어 최신 기사 제목으로 흐름을 보여드립니다.') + '</h2></div><ul class="facts">' +
          tl5.map(function (t) { return '<li>' + artRow(t, '', hotMark(it, 'hot-sm')) + '</li>'; }).join('') + '</ul></section>';
      }
    }
    if (rel.length) {
      s += '<section class="sec"><div class="sec-h"><h2>관련 인물 ' + info('인물 정보는 렛츠피플의 DB를 그대로 씁니다. 눌러서 약력·관계를 확인하세요.') + '</h2></div><div class="rel">' +
        rel.map(function (p) { return '<a href="' + PEOPLE + encodeURIComponent(p) + '" target="_blank" rel="noopener">' + esc(p) + ' <small>렛츠피플 ↗</small></a>'; }).join('') + '</div></section>';
    }
    s += '<div class="tabs" role="tablist" aria-label="이슈 정보">' + tabs.map(function (t) {
      return '<button type="button" role="tab" class="chip" id="t-' + t[0] + '" data-tab="' + t[0] + '" aria-selected="' + (r.tab === t[0]) + '" aria-controls="panel">' + t[1] + '</button>';
    }).join('') + '</div><div id="panel" role="tabpanel" tabindex="0">' + panel(it, r.tab) + '</div>';
    var relIss = relatedIssues(it);
    if (relIss.length) {
      s += '<section class="sec"><div class="sec-h"><h2>관련 이슈</h2><small>같은 분야 · 겹치는 인물</small></div><div class="list">' + relIss.map(rowHTML).join('') + '</div></section>';
    }
    return s + '</div>';
  }
  function panel(it, tab) {
    if (tab === 'press') {
      var by = {}, order = [];
      arr(it.sources).forEach(function (x) { if (!x.press) return; if (!by[x.press]) { by[x.press] = []; order.push(x.press); } by[x.press].push(x); });
      if (!order.length) return empty('언론사별 기사가 아직 없어요', '수집이 더 쌓이면 나타납니다.');
      return '<p style="margin-bottom:8px">' + info('각 언론사의 원문 기사로 연결됩니다. 같은 사건을 신문마다 어떻게 썼는지 제목으로 비교해 보세요.') + '</p><div class="prs" style="margin-top:0">' + order.map(function (p) {
        return '<div class="pr"><span class="p">' + pressMark(p) + '</span><div>' + by[p].slice(0, 3).map(function (x) { return artRow(x, '', hotMark(it, 'hot-sm'), true); }).join('') + '</div></div>';
      }).join('') + '</div>';
    }
    if (tab === 'context') {
      var cont = arr(it.continuity).slice().sort(function (a, b) { return String(a.date).localeCompare(String(b.date)); });
      var past = arr(it.past);
      if (!cont.length && !past.length) return empty('이어지는 과거 기사가 아직 없어요', '같은 사건의 지난 보도가 쌓이면 이곳에 이어서 보여드립니다.');
      var s = '';
      if (cont.length) s += '<h3 class="sub" style="margin-bottom:8px">이 사건이 여기까지 온 길</h3><ol class="trail">' + cont.slice(-12).map(function (c) {
        return '<li class="trail-art">' + thumb(c) + '<span class="art-b"><time class="num">' + esc(c.date) + (c.stage ? ' · ' + esc(c.stage) : '') + '</time>' + (c.press ? pressMark(c.press) : '') + '<a href="' + url(c.url) + '" target="_blank" rel="noopener noreferrer">' + esc(c.title) + ' ' + hotMark(hotForTitle(c.title), 'hot-sm') + '</a></span></li>';
      }).join('') + '</ol>';
      if (past.length) s += '<h3 class="sub" style="margin:20px 0 8px">비슷한 지난 보도</h3><ul class="plain">' + past.slice(0, 6).map(function (p) {
        return '<li>' + artRow(p, '· ' + esc(p.date), hotMark(hotForTitle(p.title), 'hot-sm')) + '</li>';
      }).join('') + '</ul>';
      return s;
    }
    if (tab === 'voice') {
      var o = it.opinion; if (!o || !o.total) return empty('아직 모인 반응이 없어요', '댓글이 달리면 연령·성별과 많이 쓰인 말을 보여드립니다.');
      var ages = o.ages || {}, ak = Object.keys(ages).filter(function (k) { return ages[k] > 0; });
      var st = it.ai && it.ai.opinion && arr(it.ai.opinion.stances);
      var s2 = '<div class="kv"><div><b class="num">' + n(o.total) + '</b><span>댓글 수(' + n(o.articles) + '개 기사)</span></div>' +
        (o.gender ? '<div><b class="num">' + o.gender.male + ':' + o.gender.female + '</b><span>남성:여성(%)</span></div>' : '') + '</div>';
      if (ak.length) s2 += '<div class="bars" style="margin-bottom:20px">' + ak.map(function (k) { return bar(k + '대', ages[k] + '%', ages[k], ''); }).join('') + '</div>';
      if (arr(o.words).length) s2 += '<h3 class="sub" style="margin-bottom:8px">댓글에 많이 쓰인 말</h3><div class="chips">' + o.words.slice(0, 12).map(function (w) { return '<span class="chip">' + esc(w[0]) + '</span>'; }).join('') + '</div>';
      if (st && st.length) s2 += '<h3 class="sub" style="margin:20px 0 8px">반응의 갈래 ' + info('댓글을 AI가 묶은 요약입니다. 참고용이며 원문 댓글에서 확인하세요.') + '</h3><div class="bars">' + st.map(function (x) { return bar(x.label, x.share + '%', x.share, x.desc); }).join('') + '</div>';
      return s2;
    }
    var tl = arr(it.timeline).slice().sort(function (a, b) { return String(b.t).localeCompare(String(a.t)); });
    if (!tl.length) return empty('보도 흐름이 아직 없어요', '기사가 더 모이면 시간순으로 이어서 보여드립니다.');
    return '<ol class="tl">' + tl.slice(0, 20).map(function (t) {
      return '<li><time class="num">' + esc(hm(t.t)) + '</time>' + artRow(t, '', hotMark(it, 'hot-sm')) + '</li>';
    }).join('') + '</ol>' + (tl.length > 20 ? '<p class="sub" style="margin-top:12px">최근 20건만 보여드립니다. 전체 ' + n(tl.length) + '건</p>' : '');
  }
  function bar(t, v, pct, desc) {
    return '<div class="bar"><div class="bar-t"><span>' + esc(t) + '</span><span class="num">' + esc(v) + '</span></div><i><b style="width:' + Math.max(2, Math.min(100, Number(pct) || 0)) + '%"></b></i>' + (desc ? '<p>' + esc(desc) + '</p>' : '') + '</div>';
  }

  /* ── 안내 · 상태 ──────────────────────────────────────── */
  function empty(t, p, cta, href) {
    return '<div class="state"><h2>' + esc(t) + '</h2><p>' + esc(p) + '</p>' + (cta ? '<a class="btn" href="' + esc(href) + '">' + esc(cta) + '</a>' : '') + '</div>';
  }
  function viewMoved(r) {
    var asset = r.to === 'asset';
    return '<div class="view"><div class="state"><h2>' + (asset ? '시세는 렛츠에셋에서 봐요' : '인물은 렛츠피플에서 봐요') + '</h2>' +
      '<p>' + (asset ? '렛츠뉴스는 뉴스를 읽고 비교하는 데 집중합니다. 지수·환율·종목은 렛츠에셋에서 확인하세요.' : '렛츠뉴스는 기사 속 인물 정보를 렛츠피플에서 가져다 씁니다. 인물 검색과 관계도는 렛츠피플에서 제공합니다.') + '</p>' +
      '<a class="btn" href="' + (asset ? ASSET : PEOPLE_HOME) + '">' + (asset ? '렛츠에셋 열기' : '렛츠피플 열기') + ' ' + ic('i-external') + '</a>' +
      '<a class="btn" href="' + BASE + '" style="margin-top:0">오늘의 이슈로</a></div></div>';
  }

  function foot() {
    /* 출처 안내 문장은 (i) 뒤에 둔다(표시 규칙). 기준일은 날짜 맥락이라 그대로 둔다. */
    $foot.innerHTML = '<p>' + info('기사 제목과 링크는 각 언론사 원문이며, 렛츠뉴스는 같은 사건끼리 묶어 보여드립니다.') + (D && D.date ? ' 기준일 ' + esc(D.date) : '') + '</p>' +
      '<div class="links"><a href="' + PEOPLE_HOME + '">인물은 렛츠피플</a><a href="' + ASSET + '">시세는 렛츠에셋</a><a href="' + BASE + 'privacy/">개인정보</a><a href="' + BASE + 'terms/">이용약관</a></div>';
  }

  /* ── 상호작용 ─────────────────────────────────────────── */
  document.addEventListener('click', function (e) {
    var t = e.target.closest && e.target.closest('button, a');
    if (!t) return;
    if (t.matches('.chip[data-cat]')) {
      var c = t.getAttribute('data-cat');
      document.querySelectorAll('.chip[data-cat]').forEach(function (b) { b.setAttribute('aria-pressed', String(b === t)); });
      document.querySelectorAll('#list .row').forEach(function (r) { r.classList.toggle('hide', !!c && r.getAttribute('data-cat') !== c); });
    } else if (t.matches('.chip[data-lane]')) {
      var l = t.getAttribute('data-lane');
      document.querySelectorAll('.chip[data-lane]').forEach(function (b) { b.setAttribute('aria-pressed', String(b === t)); });
      document.querySelectorAll('#cases .case').forEach(function (r) { r.hidden = !!l && r.getAttribute('data-lane') !== l; });
    } else if (t.id === 'moreBtn') {
      var ul = document.getElementById('more'), op = ul.classList.toggle('open');
      t.setAttribute('aria-expanded', String(op)); t.textContent = op ? '접기' : (ul.querySelectorAll('.fold').length + '건 더 보기');
    } else if (t.id === 'pairBtn') {
      var host = document.getElementById('pairs'), hid = host.querySelectorAll('.fold-c'), open = t.getAttribute('aria-expanded') !== 'true';
      hid.forEach(function (x) { x.hidden = !open; });
      t.setAttribute('aria-expanded', String(open)); t.textContent = open ? '접기' : (hid.length + '건 더 보기');
    } else if (t.matches('[data-tab]')) {
      var it = arr(D.issues).filter(function (x) { return x.id === currentRoute.id; })[0], tab = t.getAttribute('data-tab');
      document.querySelectorAll('[data-tab]').forEach(function (b) { b.setAttribute('aria-selected', String(b === t)); });
      document.getElementById('panel').innerHTML = panel(it, tab);
      history.replaceState(null, '', '#' + tab);
      if (window.LdsInfo && window.LdsInfo.init) window.LdsInfo.init();
    }
  });
  window.addEventListener('error', function (e) {
    var el = e.target; if (!el || el.tagName !== 'IMG') return; if (el.hasAttribute('data-press-logo')) { el.remove(); return; } if (el.hasAttribute('data-thumb') && !el.hasAttribute('data-thumb-fb')) { el.setAttribute('data-thumb-fb', '1'); el.style.visibility = 'visible'; el.src = thumbFallback(el.getAttribute('data-press') || '뉴스'); return; } el.style.visibility = 'hidden';
  }, true);

  /* ── 렌더 ─────────────────────────────────────────────── */
  var currentRoute = { name: 'home' };
  function render() {
    currentRoute = route();
    document.title = '렛츠뉴스 · 오늘의 이슈';
    var html;
    if (currentRoute.name === 'moved') html = viewMoved(currentRoute);
    else if (!D) html = '<div class="state"><h2>오늘의 이슈를 불러오지 못했어요</h2><p>네트워크를 확인하고 다시 시도해 주세요.</p><button type="button" class="btn" id="retry">다시 시도</button></div>';
    else if (currentRoute.name === 'issue') {
      if (ARCH.id !== currentRoute.id) ARCH = { state: 'idle', issue: null, date: '', id: currentRoute.id };
      if (!findIssue(currentRoute.id) && ARCH.state === 'idle') {
        ARCH.state = 'loading';
        lookupArchiveIssue(currentRoute.id).then(function () {
          ARCH.state = 'done';
          if (currentRoute.name === 'issue') render();
        });
        html = '<div class="view"><a class="back" href="' + BASE + '">' + ic('i-arrow-left') + ' 오늘의 이슈</a>' +
          empty('지난 이슈를 찾는 중이에요', '아카이브에서 해당 이슈를 찾고 있습니다.') + '</div>';
      } else html = viewIssue(currentRoute);
    }
    else if (currentRoute.name === 'group') { html = viewGroup(currentRoute); var gg = sgIndex()[currentRoute.id]; document.title = (gg ? gg.title + ' · ' : '') + '렛츠뉴스'; }



    else html = viewHome();
    $main.innerHTML = '<div class="wrap">' + html + '</div>';
    foot();
    if (KEEP_Y != null) { window.scrollTo(0, KEEP_Y); KEEP_Y = null; } else if (currentRoute.name !== 'issue') window.scrollTo(0, 0);
    document.dispatchEvent(new Event('lds:rendered'));
    if (window.LdsInfo && window.LdsInfo.init) { try { window.LdsInfo.init(); } catch (x) {} }
    var rb = document.getElementById('retry'); if (rb) rb.onclick = load; bindLiveToggle();
  }
  window.addEventListener('hashchange', function () {
    var r = route(); if (r.name === 'issue' && currentRoute.name === 'issue') return; render();
  });


  function load() {
    $main.innerHTML = '<div class="wrap"><div class="skel" aria-busy="true" aria-label="불러오는 중"><i></i><i></i><i></i><i></i></div></div>';
    var bust = '?ts=' + Math.floor(Date.now() / 60000);
    Promise.all([
      getJSON('data/today_lite.json' + bust, { cache: 'no-store' }).catch(function () { return getJSON('data/today.json' + bust, { cache: 'no-store' }).catch(function () { return null; }); }),
      getJSON('data/v4_home.json' + bust, { cache: 'no-store' }).catch(function () { return null; }), getJSON('assets/press/index.json?v=2').catch(function () { return {}; })
    ]).then(function (r) { D = r[0]; V = r[1]; PRESS = r[2] || {}; render(); });
  }
  load();
})();
