/* 뉴스보드 — 누적 아카이브 (assets/archive.js)
   data/v4_archive/index.json 하나를 읽어 브라우저에서 거른다.
   말 바꾸기 · 끝까지 추적 · 프레임 대조를 한 화면에서 탭·검색·기간으로 찾는다. */
(function () {
  'use strict';

  var BASE = '/news/';
  var SOURCES = [BASE + 'data/v4_archive/index.json', '../data/v4_archive/index.json', 'data/v4_archive/index.json'];
  var PAGE = 24;                    // 한 번에 그리는 카드 수(모바일 부담 줄이기)
  var ICON = {
    swap: 'i-swap', search: 'i-search', news: 'i-news', external: 'i-external',
    plus: 'i-plus', minus: 'i-minus', clock: 'i-clock', arrow: 'i-arrow-down'
  };
  function svg(name, cls) {
    var id = ICON[name] || ICON.news;
    return '<svg class="ic' + (cls ? ' ' + cls : '') + '" aria-hidden="true"><use href="#' + id + '"/></svg>';
  }
  var ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return ESC[c]; }); }

  var DATA = null;
  var STATE = { tab: 'all', q: '', period: 'all', shown: {}, open: {} };

  /* ── 날짜 ─────────────────────────────────────────── */
  function parse(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''));
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  }
  function today() { var n = new Date(); return new Date(n.getFullYear(), n.getMonth(), n.getDate()); }
  function fmt(iso) {
    var d = parse(iso);
    return d ? d.getFullYear() + '. ' + pad(d.getMonth() + 1) + '. ' + pad(d.getDate()) + '.' : '';
  }
  function fmtCompact(iso) {
    var d = parse(iso);
    return d ? d.getFullYear() + '.' + pad(d.getMonth() + 1) + '.' + pad(d.getDate()) : '';
  }
  function fmtShort(iso) {
    var d = parse(iso);
    return d ? pad(d.getMonth() + 1) + '. ' + pad(d.getDate()) + '.' : '';
  }
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function days(a, b) { return Math.round((b - a) / 86400000); }
  function elapsed(a, b) {
    if (!a || !b) return '';
    var months = (b.getFullYear() - a.getFullYear()) * 12 + (b.getMonth() - a.getMonth());
    if (b.getDate() < a.getDate()) months -= 1;
    if (months <= 0) return days(a, b) + '일';
    var y = Math.floor(months / 12), m = months % 12;
    if (y && m) return y + '년 ' + m + '개월';
    if (y) return y + '년';
    return m + '개월';
  }
  function ageOf(startIso) {
    var s = parse(startIso);
    if (!s) return null;
    var n = days(s, today());
    if (n < 0) return { n: 'D-' + Math.abs(n), unit: '' };
    if (n < 60) return { n: n, unit: '일째' };
    var mo = Math.max(1, Math.round(n / 30.44));
    return { n: mo, unit: '개월째' };
  }

  /* ── 검색 ─────────────────────────────────────────── */
  function plain(s) {
    return String(s || '').replace(/<[^>]+>/g, ' ').replace(/&quot;/g, '"').replace(/&#39;/g, "'")
      .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
  }
  function norm(s) { return plain(s).toLowerCase(); }
  function tokens() { return STATE.q.trim().toLowerCase().split(/\s+/).filter(Boolean); }
  function match(hay) {
    var t = tokens();
    if (!t.length) return true;
    var h = hay.toLowerCase();
    for (var i = 0; i < t.length; i++) if (h.indexOf(t[i]) < 0) return false;
    return true;
  }
  function hl(text) {
    var s = esc(text);
    var t = tokens();
    if (!t.length) return s;
    t.sort(function (a, b) { return b.length - a.length; });
    var re = new RegExp('(' + t.map(function (x) { return x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }).join('|') + ')', 'gi');
    return s.replace(re, '<mark>$1</mark>');
  }
  function quoteText(st) {
    if (!tokens().length && st.quote_html) return st.quote_html;
    return hl(st.quote);
  }
  function haystack(rec, cat) {
    var parts = [];
    if (cat === 'flip') {
      parts.push(rec.subject, rec.role, rec.topic, rec.title, rec.summary, (rec.tags || []).join(' '));
      (rec.statements || []).forEach(function (s) { parts.push(s.who, s.src, s.quote, s.step, s.note, s.source_label); });
      (rec.upcoming || []).forEach(function (s) { parts.push(s.who, s.quote); });
    } else if (cat === 'track') {
      parts.push(rec.title, rec.lane_name, rec.status);
      (rec.events || []).forEach(function (e) { parts.push(e.title); });
    } else {
      parts.push(rec.issue, rec.verdict);
      (rec.presses || []).forEach(function (p) { parts.push(p.press, p.headline, (p.plus || []).join(' '), (p.minus || []).join(' ')); });
      (rec.table || []).forEach(function (r) { parts.push(r.issue); });
    }
    return parts.filter(Boolean).join(' \u0000 ');
  }
  function lastDate(rec, cat) { return cat === 'frame' ? rec.date : rec.last; }
  function periodCutoff() {
    var days = { '1m': 31, '3m': 93, '6m': 186, '1y': 366 }[STATE.period];
    if (!days) return null;
    var n = today();
    n.setDate(n.getDate() - days);
    return n;
  }

  /* ── 그리기 ───────────────────────────────────────── */
  function flipHTML(r) {
    var first = parse(r.first), last = parse(r.last);
    var span = first && last ? elapsed(first, last) : '';
    var figs = '';
    if (r.changes) figs += '<div class="fig"><b>' + esc(r.changes) + '회</b><span>말 바뀐 횟수</span></div>';
    if (span && r.first !== r.last) figs += '<div class="fig"><b>' + esc(span) + '</b><span>경과</span></div>';

    var summary = '';
    if (r.summary) {
      summary = '<p class="summary">' + r.summary.split(/\s*→\s*/).map(function (x) { return hl(x); })
        .join('<span class="arw">→</span>') + '</p>';
    }

    var marks = (r.statements || []).map(function (s) {
      var tone = s.tone || 'ok';
      var src = s.url
        ? '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.source_label || s.src || '원문') + ' ' + svg('external') + '</a>'
        : esc(s.source_label || s.src || '');
      return '<li class="mk ' + esc(tone) + '">' +
        '<p class="mk-d">' + esc(fmtCompact(s.date)) + '</p>' +
        '<span class="mk-rail" aria-hidden="true"><span class="mk-dot"></span></span>' +
        '<div class="mk-body"><p class="mk-who">' + hl(s.who || s.src || '') +
          (s.step ? '<span class="step">' + hl(s.step) + '</span>' : '') + '</p>' +
          '<p class="mk-q">' + quoteText(s) + '</p>' +
          (s.note ? '<p class="mk-note">' + hl(s.note) + '</p>' : '') + '</div>' +
        '<p class="mk-src">' + src + '</p></li>';
    }).join('');

    var up = '';
    var nx = (r.upcoming || [])[0];
    if (nx) {
      up = '<p class="upnext">' + svg('clock') + '<b>다음</b> ' + esc(fmt(nx.date)) + ' · ' + hl(nx.quote || nx.who || '') + '</p>';
    } else if (r.next && r.next.date) {
      up = '<p class="upnext">' + svg('clock') + '<b>다음</b> ' + esc(fmt(r.next.date)) + ' · ' + hl(r.next.label || '') +
        (r.next.sub ? ' — ' + hl(r.next.sub) : '') + '</p>';
    }

    return '<article class="rec" id="rec-flip-' + esc(r.id) + '">' +
      '<div class="rec-h"><div><h3>' + hl(r.title || r.subject) + '</h3>' +
        '<p class="rec-sub">' + [hl(r.role || r.subject), (r.first ? esc(fmt(r.first)) + ' → ' + esc(fmt(r.last)) : ''),
          (r.auto ? '제목에 인용된 발언' : '원문 대조')].filter(Boolean).join(' · ') + '</p></div>' +
        (figs ? '<div class="rec-figs">' + figs + '</div>' : '') + '</div>' +
      summary + '<ol class="marks">' + marks + '</ol>' + up + '</article>';
  }

  function trackHTML(r) {
    var age = ageOf(r.start);
    var evs = r.events || [];
    var open = STATE.open['track-' + r.id];
    var lim = open ? evs.length : Math.min(evs.length, 6);
    var tl = evs.slice(0, lim).map(function (e, i) {
      var now = i === evs.length - 1;
      return '<li class="' + (now ? 'now' : '') + '"><p class="tl-d">' + esc(fmt(e.date)) + '</p>' +
        '<p class="tl-t">' + (e.url ? '<a href="' + esc(e.url) + '" target="_blank" rel="noopener">' + hl(e.title) + '</a>' : hl(e.title)) + '</p></li>';
    }).join('');
    var more = evs.length > lim
      ? '<button type="button" class="tl-more" data-more="track-' + esc(r.id) + '">' + svg('plus') + ' ' + (evs.length - lim) + '건 더 보기</button>'
      : '';
    return '<article class="rec" id="rec-track-' + esc(r.id) + '">' +
      '<div class="tk"><div class="tk-h"><h3>' + hl(r.title) + '</h3>' +
        '<p class="tk-meta"><span class="lane">' + esc(r.lane_name || '') + '</span>' +
        '<span>시작 ' + esc(fmt(r.start)) + '</span>' +
        (r.last && r.last !== r.start ? '<span>최근 ' + esc(fmt(r.last)) + '</span>' : '') +
        '<span>' + evs.length + '건의 보도</span></p></div>' +
        (age ? '<div class="tk-age"><b>' + esc(age.n) + '</b><span>' + esc(age.unit) + '</span></div>' : '') + '</div>' +
      '<ol class="tl">' + tl + '</ol>' + more +
      (r.status ? '<p class="nowtext"><b>지금</b>' + hl(r.status) + '</p>' : '') + '</article>';
  }

  function frameHTML(r) {
    var heads = (r.presses || []);
    var press = heads.map(function (p) {
      var tags = [];
      (p.plus || []).forEach(function (x) { tags.push('<span class="tg" title="앞세운 말">+ ' + hl(x) + '</span>'); });
      (p.minus || []).forEach(function (x) { tags.push('<span class="tg miss" title="본문에 없는 말">− ' + hl(x) + '</span>'); });
      return '<div class="pr"><b>' + esc(p.press) + '</b><p>' +
        (p.url ? '<a href="' + esc(p.url) + '" target="_blank" rel="noopener">' + hl(p.headline) + '</a>' : hl(p.headline)) + '</p>' +
        (tags.length ? '<div class="tags">' + tags.join('') + '</div>' : '') + '</div>';
    }).join('');

    var key = 'frame-' + r.id;
    var open = STATE.open[key];
    var table = '';
    if (r.table && r.table.length) {
      var th = heads.map(function (p) { return '<th scope="col">' + esc(shortPress(p.press)) + '</th>'; }).join('');
      var rows = r.table.map(function (row) {
        return '<tr><th scope="row">' + hl(row.issue) + '</th>' + (row.yes || []).map(function (y) {
          return y ? '<td class="yes">●</td>' : '<td class="no">○</td>';
        }).join('') + '</tr>';
      }).join('');
      table = '<button type="button" class="toggle" data-toggle="' + esc(key) + '" aria-expanded="' + (open ? 'true' : 'false') + '">' +
        svg(open ? 'minus' : 'plus') + ' 제목에 쓴 말 ●○ 대조표 ' + (open ? '접기' : '보기') + '</button>' +
        (open ? '<div class="tblwrap"><table class="cmp"><caption>●는 그 신문 제목에 있는 말, ○는 없습니다.</caption>' +
          '<thead><tr><th scope="col">쟁점</th>' + th + '</tr></thead><tbody>' + rows + '</tbody></table></div>' : '');
    }
    return '<article class="rec" id="rec-frame-' + esc(r.id) + '">' +
      '<div class="fr-h"><span class="fr-date">' + esc(fmt(r.date)) + '</span><h3>' + hl(r.issue) + '</h3></div>' +
      '<div class="press-row">' + press + '</div>' +
      (r.verdict ? '<p class="verdict">' + hl(r.verdict) + '</p>' : '') + table + '</article>';
  }

  function shortPress(p) {
    return ({ '한겨레': '한겨레', '경향신문': '경향', '조선일보': '조선', '중앙일보': '중앙', '동아일보': '동아',
      '국민일보': '국민', '한국일보': '한국', '문화일보': '문화', '서울신문': '서울', '세계일보': '세계',
      '연합뉴스': '연합', '뉴시스': '뉴시스', '뉴스1': '뉴스1', '한국경제': '한경', '매일경제': '매경' })[p] || p;
  }

  var GROUP = {
    flip: { name: '말 바꾸기', icon: 'swap', render: flipHTML },
    track: { name: '끝까지 추적', icon: 'search', render: trackHTML },
    frame: { name: '프레임 대조', icon: 'news', render: frameHTML }
  };

  function filtered(cat) {
    var cut = periodCutoff();
    return (DATA[cat] || []).filter(function (r) {
      if (!match(haystack(r, cat))) return false;
      if (cut) {
        var last = parse(lastDate(r, cat));
        if (last && last < cut) return false;
      }
      return true;
    });
  }

  function render() {
    var root = document.getElementById('archive-root');
    if (!DATA) return;
    var total = 0, html = '';
    ['flip', 'track', 'frame'].forEach(function (cat) {
      if (STATE.tab !== 'all' && STATE.tab !== cat) return;
      var rows = filtered(cat);
      total += rows.length;
      if (!rows.length) return;
      var shown = STATE.shown[cat] || PAGE;
      var vis = rows.slice(0, shown);
      html += '<section class="grp" id="grp-' + cat + '">' +
        '<div class="grp-h">' + svg(GROUP[cat].icon) + esc(GROUP[cat].name) + '<small>' + rows.length + '건</small></div>' +
        vis.map(GROUP[cat].render).join('') +
        (rows.length > vis.length
          ? '<button type="button" class="tl-more" data-more="grp-' + cat + '">' + svg('arrow') + ' ' + GROUP[cat].name + ' ' + (rows.length - vis.length) + '건 더 보기</button>'
          : '') +
        '</section>';
    });
    document.getElementById('countline').innerHTML = tokens().length || cutLabel()
      ? '<span><b>' + total + '</b>건 찾음' + (cutLabel() ? ' · ' + cutLabel() : '') + '</span><button type="button" class="chip" id="reset">조건 지우기</button>'
      : '<span><b>' + total + '</b>건 · 쌓인 기록 전체</span><span>최근 것이 위에 옵니다</span>';
    if (!html) {
      html = '<div class="empty"><h2>' + (DATA.counts && (DATA.counts.flip + DATA.counts.track + DATA.counts.frame) ? '조건에 맞는 기록이 없습니다' : '아직 쌓인 기록이 없습니다') + '</h2>' +
        '<p>' + (DATA.counts && (DATA.counts.flip + DATA.counts.track + DATA.counts.frame)
          ? '검색어를 줄이거나 기간을 넓혀 보세요.' 
          : '아카이브는 매일 아침 홈에 실린 말 바꾸기·끝까지 추적·프레임 대조를 날짜별로 쌓습니다. 첫 수집이 끝나면 여기에 나타납니다.') + '</p></div>';
    }
    root.innerHTML = html;
    var r = document.getElementById('reset');
    if (r) r.addEventListener('click', function () { setQuery(''); setPeriod('all'); });
    Array.prototype.forEach.call(root.querySelectorAll('[data-more]'), function (b) {
      b.addEventListener('click', function () {
        var k = b.getAttribute('data-more');
        if (k.indexOf('grp-') === 0) { var c = k.slice(4); STATE.shown[c] = (STATE.shown[c] || PAGE) + PAGE; }
        else STATE.open[k] = true;
        render();
      });
    });
    Array.prototype.forEach.call(root.querySelectorAll('[data-toggle]'), function (b) {
      b.addEventListener('click', function () {
        var k = b.getAttribute('data-toggle');
        STATE.open[k] = !STATE.open[k];
        render();
      });
    });
  }
  function cutLabel() {
    return { '1m': '최근 1개월', '3m': '최근 3개월', '6m': '최근 6개월', '1y': '최근 1년' }[STATE.period] || '';
  }

  /* ── 탭·검색·기간 ─────────────────────────────────── */
  function paintTabs() {
    Array.prototype.forEach.call(document.querySelectorAll('.tab'), function (t) {
      var on = t.getAttribute('data-tab') === STATE.tab;
      t.classList.toggle('on', on);
      t.setAttribute('aria-selected', on ? 'true' : 'false');
    });
  }
  function setTab(tab, keepScroll) {
    STATE.tab = tab;
    STATE.shown = {};
    paintTabs();
    if (location.hash.slice(1) !== tab && !/^rec-/.test(location.hash.slice(1))) {
      history.replaceState(null, '', '#' + tab + (STATE.q ? '?q=' + encodeURIComponent(STATE.q) : ''));
    }
    render();
    if (!keepScroll) {
      var el = document.querySelector('.tools');
      if (el && window.scrollY > el.offsetTop) el.scrollIntoView();
    }
  }
  var qTimer = null;
  function setQuery(q) {
    STATE.q = q;
    STATE.shown = {};
    var input = document.getElementById('q');
    if (input && input.value !== q) input.value = q;
    document.querySelector('.search').classList.toggle('has', !!q);
    render();
    syncURL();
  }
  function setPeriod(p) {
    STATE.period = p;
    STATE.shown = {};
    var sel = document.getElementById('period');
    if (sel && sel.value !== p) sel.value = p;
    render();
    syncURL();
  }
  function syncURL() {
    var qs = [];
    if (STATE.q) qs.push('q=' + encodeURIComponent(STATE.q));
    if (STATE.period !== 'all') qs.push('p=' + STATE.period);
    var h = '#' + STATE.tab + (qs.length ? '?' + qs.join('&') : '');
    history.replaceState(null, '', h);
  }

  function summary() {
    var c = DATA.counts || { flip: 0, track: 0, frame: 0 };
    var r = DATA.range || {};
    var counts = [
      '<span><b>' + (c.flip || 0) + '</b>말 바꾸기</span>',
      '<span><b>' + (c.track || 0) + '</b>끝까지 추적</span>',
      '<span><b>' + (c.frame || 0) + '</b>프레임 대조</span>'
    ];
    var meta = [];
    if (r.from && r.to) meta.push('<span>' + esc(fmt(r.from)) + ' ~ ' + esc(fmt(r.to)) + '</span>');
    if (DATA.updated) meta.push('<span>최근 갱신 ' + esc(fmt(DATA.updated)) + ' ' + esc(String(DATA.updated).slice(11, 16)) + '</span>');
    document.getElementById('sumline').innerHTML =
      '<span class="sumgrp">' + counts.join('') + '</span>' +
      (meta.length ? '<span class="sumgrp">' + meta.join('') + '</span>' : '');
    Array.prototype.forEach.call(document.querySelectorAll('.tab'), function (t) {
      var k = t.getAttribute('data-tab');
      var n = t.querySelector('small');
      if (!n) return;
      n.textContent = k === 'all' ? (c.flip || 0) + (c.track || 0) + (c.frame || 0) : (c[k] || 0);
    });
  }

  function chips() {
    var out = [];
    var seen = {};
    function add(x) {
      var k = String(x || '').trim();
      if (!k || k.length < 2 || seen[k]) return;
      seen[k] = 1; out.push(k);
    }
    (DATA.flip || []).forEach(function (r) { add(r.subject); });
    var counts = {};
    (DATA.frame || []).slice(0, 60).forEach(function (r) {
      (r.table || []).slice(0, 3).forEach(function (row) { counts[row.issue] = (counts[row.issue] || 0) + 1; });
    });
    Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a]; }).slice(0, 6).forEach(add);
    var box = document.getElementById('chips');
    if (!out.length) { box.innerHTML = ''; return; }
    box.innerHTML = '<span class="grp-h" style="border:0;padding:0 6px 0 0;font-size:11.5px;font-weight:800;color:var(--c-ink-4)">자주 나온 말</span>' +
      out.slice(0, 10).map(function (x) { return '<button type="button" class="chip" data-q="' + esc(x) + '">' + esc(x) + '</button>'; }).join('');
    Array.prototype.forEach.call(box.querySelectorAll('[data-q]'), function (b) {
      b.addEventListener('click', function () { setQuery(b.getAttribute('data-q')); });
    });
  }

  function init(d) {
    DATA = d;
    summary(); chips();
    var input = document.getElementById('q');
    input.addEventListener('input', function () {
      clearTimeout(qTimer);
      qTimer = setTimeout(function () { setQuery(input.value); }, 120);
    });
    document.querySelector('.search .x').addEventListener('click', function () { setQuery(''); input.focus(); });
    document.getElementById('period').addEventListener('change', function (e) { setPeriod(e.target.value); });
    Array.prototype.forEach.call(document.querySelectorAll('.tab'), function (t) {
      t.addEventListener('click', function () { setTab(t.getAttribute('data-tab')); });
    });
    readURL();
    paintTabs();
    if (STATE.tab === 'all' && !STATE.q) { /* 그대로 */ }
    render();
    if (/^#rec-/.test(location.hash)) {
      var el = document.getElementById(location.hash.slice(1));
      if (el) el.scrollIntoView();
    }
  }

  function readURL() {
    var h = decodeURIComponent(location.hash.slice(1));
    var parts = h.split('?');
    var tab = parts[0];
    if (['flip', 'track', 'frame', 'all'].indexOf(tab) >= 0) STATE.tab = tab === 'frame' ? 'frame' : tab;
    if (parts[1]) {
      parts[1].split('&').forEach(function (kv) {
        var p = kv.split('=');
        if (p[0] === 'q' && p[1]) STATE.q = p[1];
        if (p[0] === 'p' && p[1]) STATE.period = p[1];
      });
    }
    if (STATE.q) {
      var input = document.getElementById('q');
      if (input) input.value = STATE.q;
      document.querySelector('.search').classList.add('has');
    }
    var sel = document.getElementById('period');
    if (sel) sel.value = STATE.period;
  }

  function fail() {
    document.getElementById('archive-root').innerHTML =
      '<div class="empty"><h2>아카이브를 불러오지 못했습니다</h2>' +
      '<p>수집된 기록 파일(data/v4_archive/index.json)을 읽지 못했습니다. 잠시 뒤 새로고침하거나 <a href="/news/" style="text-decoration:underline">오늘의 뉴스보드</a>에서 지금 상황을 볼 수 있습니다.</p></div>';
    document.getElementById('sumline').innerHTML = '<span>기록 파일 없음</span>';
  }

  function boot() {
    var i = 0;
    function next() {
      if (i >= SOURCES.length) { fail(); return; }
      fetch(SOURCES[i++], { cache: 'no-cache' })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (d) { init(d); })
        .catch(next);
    }
    next();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
