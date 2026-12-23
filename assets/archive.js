/* 렛츠뉴스 — 누적 아카이브 (assets/archive.js)
   data/v4_archive/index.json 하나를 읽어 브라우저에서 거른다.
   말 바꾸기 · 끝까지 추적 · 프레임 대조를 한 화면에서 탭·검색·기간·주체·쟁점으로 찾는다.
   말 바꾸기의 주체는 인물·언론사·단체를 함께 다룬다(특정 정파나 의도를 단정하지 않는다). */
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


  /* ── LDS §18: 언론사 이름은 항상 [심볼 + 텍스트] ─────────────────────
     assets/press/index.json(이름→파일)과 assets/press/*.webp(309곳)를 쓴다.
     로고가 없으면 첫 글자 모노그램. 심볼 단독·텍스트 단독으로 두지 않는다. */
  var PRESS = {}, PRESS_READY = null;
  function pressIndex() {
    if (PRESS_READY) return PRESS_READY;
    PRESS_READY = fetch(BASE + 'assets/press/index.json?v=2')
      .then(function (r) { return r.json(); })
      .then(function (d) { PRESS = d || {}; return PRESS; })
      .catch(function () { return {}; });
    return PRESS_READY;
  }
  function pressFile(name) {
    var n = String(name || '').trim();
    if (!n) return null;
    if (PRESS[n]) return PRESS[n];
    if (PRESS[n.toLowerCase()]) return PRESS[n.toLowerCase()];
    var clean = n.replace(/^(www\.|m\.)/, '').replace(/\s*(뉴스|신문|일보|닷컴|인터넷신문)$/, '').trim();
    if (clean && PRESS[clean]) return PRESS[clean];
    return null;
  }
  function pbrand(name, opts) {
    var n = String(name || '').trim();
    if (!n) return '';
    var f = pressFile(n);
    var cls = 'pbrand' + (opts && opts.cls ? ' ' + opts.cls : '');
    var tone = opts && opts.tone ? opts.tone : '';
    if (f) {
      return '<span class="' + cls + '"><img src="' + BASE + 'assets/press/' + esc(f) + '" alt="" loading="lazy" width="14" height="14"'
        + ' onerror="this.style.display=\'none\'"><span class="pbrand__n"' + (tone ? ' style="color:' + tone + '"' : '') + '>' + hl(n) + '</span></span>';
    }
    var ch = String(n).replace(/^[\s\[(\'"“‘]+/, '').charAt(0) || '?';
    return '<span class="' + cls + '"><i class="pbrand__mono" aria-hidden="true" style="--h:' + (n.split('').reduce(function (a, c) { return a + c.charCodeAt(0); }, 0) % 360) + '">' + esc(ch) + '</i>'
      + '<span class="pbrand__n"' + (tone ? ' style="color:' + tone + '"' : '') + '>' + hl(n) + '</span></span>';
  }

  var TYPES = [
    { k: 'all', n: '전체' },
    { k: 'person', n: '인물' },
    { k: 'press', n: '언론사' },
    { k: 'org', n: '단체' }
  ];
  function typeName(k) {
    for (var i = 0; i < TYPES.length; i++) if (TYPES[i].k === k) return TYPES[i].n;
    return '인물';
  }

  var DATA = null;
  var STATE = { tab: 'all', q: '', period: 'all', type: 'all', issue: '', shown: {}, open: {} };

  /* ── 날짜 ─────────────────────────────────────────── */
  function parse(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''));
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  }
  function today() { var n = new Date(); return new Date(n.getFullYear(), n.getMonth(), n.getDate()); }
  /* 날짜 표기(LDS §27): 2026.12.16 (수) · 축약 26.12.16 (수) · 시각 포함 2026.12.16 (수) 17:02:21 */
  var DOW = '일월화수목금토';
  function fmt(iso) {
    var d = parse(iso);
    return d ? d.getFullYear() + '.' + pad(d.getMonth() + 1) + '.' + pad(d.getDate()) + ' (' + DOW.charAt(d.getDay()) + ')' : '';
  }
  function fmtCompact(iso) {
    var d = parse(iso);
    return d ? pad(d.getFullYear() % 100) + '.' + pad(d.getMonth() + 1) + '.' + pad(d.getDate()) + ' (' + DOW.charAt(d.getDay()) + ')' : '';
  }
  function fmtAt(iso) {
    var ms = Date.parse(iso); if (isNaN(ms)) return fmt(iso);
    var k = new Date(ms + 9 * 3600000);
    return k.getUTCFullYear() + '.' + pad(k.getUTCMonth() + 1) + '.' + pad(k.getUTCDate()) + ' (' + DOW.charAt(k.getUTCDay()) + ') ' + pad(k.getUTCHours()) + ':' + pad(k.getUTCMinutes()) + ':' + pad(k.getUTCSeconds());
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
      parts.push(rec.subject, rec.role, rec.topic, rec.issue, rec.title, rec.summary, rec.context, (rec.tags || []).join(' '));
      (rec.statements || []).forEach(function (s) { parts.push(s.who, s.src, s.headline, s.quote, s.step, s.note, s.source_label); });
      (rec.sides || []).forEach(function (s) { parts.push(s.headline, s.quote, s.note, s.src); });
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

  /* ── 그리기: 말 바꾸기 ─────────────────────────────── */
  function badge(r) {
    var st = r.subject_type || 'person';
    var out = '<span class="subj ' + st + '">' + esc(typeName(st)) + '</span>';
    if (r.issue) {
      var on = STATE.issue === r.issue;
      out += '<button type="button" class="issue' + (on ? ' on' : '') + '" data-issue="' + esc(r.issue) + '"' +
        ' aria-pressed="' + (on ? 'true' : 'false') + '">' + esc(r.issue) + '</button>';
    }
    var basis = r.basis || (r.auto ? 'title' : 'editorial');
    out += '<span class="badge ' + (basis === 'editorial' ? 'seed' : 'auto') + '">' +
      (basis === 'body' ? '본문 대조(자동)' : (basis === 'title' ? '제목만 대조' : '원문 대조')) + '</span>';
    return '<div class="badges">' + out + '</div>';
  }

  function sideHTML(s, rel) {
    var head = s.headline
      ? (s.url
        ? '<a class="c2-t" href="' + esc(s.url) + '" target="_blank" rel="noopener">' + hl(s.headline) + svg('external') + '</a>'
        : '<p class="c2-t">' + hl(s.headline) + '</p>')
      : '';
    var quote = (s.quote_html || s.quote)
      ? '<blockquote class="c2-q">' + quoteText(s) + '</blockquote>'
      : '';
    var note = s.note ? '<p class="c2-n">' + hl(s.note) + '</p>' : '';
    var src = s.src ? pbrand(s.src) : '';
    if (s.bureau) src += (src ? ' · ' : '') + esc(s.bureau);
    var link = (s.url && s.headline) ? '' :
      (s.url ? '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">원문 ' + svg('external') + '</a>' : '');
    return '<div class="c2-s">' +
      '<p class="c2-h"><span class="c2-rel">' + esc(rel) + '</span><time datetime="' + esc(s.date) + '">' + esc(fmt(s.date)) + '</time></p>' +
      head + quote + note +
      '<p class="c2-src">' + src + (link ? ' ' + link : '') + '</p></div>';
  }

  function flipHTML(r) {
    var first = parse(r.first), last = parse(r.last);
    var span = first && last && r.first !== r.last ? elapsed(first, last) : '';
    var meta = [r.role, (r.first && r.last ? fmt(r.first) + ' → ' + fmt(r.last) : ''), span].filter(Boolean).map(esc).join(' · ');

    var figs = '';
    if (r.changes) figs += '<div class="fig"><b>' + esc(r.changes) + '회</b><span>말 바뀐 횟수</span></div>';
    if (span) figs += '<div class="fig"><b>' + esc(span) + '</b><span>경과</span></div>';

    var summary = '';
    if (r.summary) {
      summary = '<p class="summary">' + r.summary.split(/\s*→\s*/).map(function (x) { return hl(x); })
        .join('<span class="arw">→</span>') + '</p>';
    }

    var ctx = '';
    if (r.context) {
      ctx = '<p class="ctx">' + hl(r.context) +
        (r.context_url ? ' <a href="' + esc(r.context_url) + '" target="_blank" rel="noopener">' +
          esc(r.context_label || '관련 보도') + svg('external') + '</a>' : '') + '</p>';
    }

    var sides = (r.sides || []).filter(function (s) { return s && (s.headline || s.quote_html || s.quote); });
    var cmp = (r.kind !== 'gantt' && sides.length === 2)
      ? '<div class="c2" role="group" aria-label="이전과 이후 비교">' + sideHTML(sides[0], '이전') + sideHTML(sides[1], '이후') + '</div>'
      : '';

    var stmts = r.statements || [];
    var showMarks = r.kind === 'gantt' || stmts.length > 2;
    var marks = showMarks ? '<ol class="marks">' + stmts.map(function (s) {
      var tone = s.tone || 'ok';
      var src = s.url
        ? '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + (s.src ? pbrand(s.src) : esc(s.source_label || '원문')) + ' ' + svg('external') + '</a>'
        : (s.src ? pbrand(s.src) : esc(s.source_label || ''));
      return '<li class="mk ' + esc(tone) + '">' +
        '<p class="mk-d">' + esc(fmtCompact(s.date)) + '</p>' +
        '<span class="mk-rail" aria-hidden="true"><span class="mk-dot"></span></span>' +
        '<div class="mk-body"><p class="mk-who">' + (s.who && !pressFile(s.who) ? hl(s.who) : (s.who || s.src ? pbrand(s.who || s.src) : '')) +
          (s.step ? '<span class="step">' + hl(s.step) + '</span>' : '') + '</p>' +
          (s.headline ? '<p class="mk-h">' + hl(s.headline) + '</p>' : '') +
          '<p class="mk-q">' + quoteText(s) + '</p>' +
          (s.note ? '<p class="mk-note">' + hl(s.note) + '</p>' : '') + '</div>' +
        '<p class="mk-src">' + src + '</p></li>';
    }).join('') + '</ol>' : '';

    var up = '';
    var nx = (r.upcoming || [])[0];
    if (nx) {
      up = '<p class="upnext">' + svg('clock') + '<b>다음</b> ' + esc(fmt(nx.date)) + ' · ' + hl(nx.quote || nx.who || '') + '</p>';
    } else if (r.next && r.next.date) {
      up = '<p class="upnext">' + svg('clock') + '<b>다음</b> ' + esc(fmt(r.next.date)) + ' · ' + hl(r.next.label || '') +
        (r.next.sub ? ' — ' + hl(r.next.sub) : '') + '</p>';
    }

    return '<article class="rec" id="rec-flip-' + esc(r.id) + '" data-type="' + esc(r.subject_type || 'person') + '">' +
      badge(r) +
      '<div class="rec-h"><div><h3>' + hl(r.title || r.subject) + '</h3>' +
        (meta ? '<p class="rec-sub">' + meta + '</p>' : '') + '</div>' +
        (figs ? '<div class="rec-figs">' + figs + '</div>' : '') + '</div>' +
      summary + ctx + cmp + marks + up + '</article>';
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
        '<p class="tk-meta">' + (r.lane_name ? '<span class="lane">' + esc(r.lane_name) + '</span>' : '') +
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
      if (cat === 'flip') {
        if (STATE.type !== 'all' && (r.subject_type || 'person') !== STATE.type) return false;
        if (STATE.issue && r.issue !== STATE.issue) return false;
      }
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
    var narrowed = tokens().length || cutLabel() || STATE.type !== 'all' || STATE.issue;
    document.getElementById('countline').innerHTML = narrowed
      ? '<span><b>' + total + '</b>건 찾음</span><button type="button" class="chip" id="reset">조건 지우기</button>'
      : '<span><b>' + total + '</b>건 · 쌓인 기록 전체</span>';
    if (!html) {
      html = '<div class="empty"><h2>' + (DATA.counts && (DATA.counts.flip + DATA.counts.track + DATA.counts.frame) ? '조건에 맞는 기록이 없습니다' : '아직 쌓인 기록이 없습니다') + '</h2>' +
        '<p>' + (DATA.counts && (DATA.counts.flip + DATA.counts.track + DATA.counts.frame)
          ? '검색어를 줄이거나 기간·주체·쟁점 조건을 넓혀 보세요.'
          : '아카이브는 매일 아침 홈에 실린 말 바꾸기·끝까지 추적·프레임 대조를 날짜별로 쌓습니다. 첫 수집이 끝나면 여기에 나타납니다.') + '</p></div>';
    }
    root.innerHTML = html;
    paintFilters();
    var r = document.getElementById('reset');
    if (r) r.addEventListener('click', function () { setQuery(''); setPeriod('all'); setType('all'); setIssue(''); });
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
    Array.prototype.forEach.call(root.querySelectorAll('[data-issue]'), function (b) {
      b.addEventListener('click', function () { setIssue(b.getAttribute('data-issue')); });
    });
  }
  function cutLabel() {
    return { '1m': '최근 1개월', '3m': '최근 3개월', '6m': '최근 6개월', '1y': '최근 1년' }[STATE.period] || '';
  }

  /* ── 주체·쟁점 필터 ───────────────────────────────── */
  function typeCounts() {
    var out = { all: 0, person: 0, press: 0, org: 0 };
    (DATA.flip || []).forEach(function (r) {
      var st = r.subject_type || 'person';
      out.all += 1;
      out[st] = (out[st] || 0) + 1;
    });
    return out;
  }
  function issueCounts() {
    var counts = {};
    (DATA.flip || []).forEach(function (r) {
      var k = String(r.issue || '').trim();
      if (k) counts[k] = (counts[k] || 0) + 1;
    });
    return counts;
  }
  function paintFilters() {
    var box = document.getElementById('types');
    var flipOn = STATE.tab === 'all' || STATE.tab === 'flip';
    if (box) {
      if (!flipOn) { box.innerHTML = ''; box.hidden = true; }
      else {
        var c = typeCounts();
        box.hidden = false;
        box.innerHTML = '<span class="fl-l">주체</span>' + TYPES.map(function (t) {
          var on = STATE.type === t.k;
          return '<button type="button" class="chip' + (on ? ' on' : '') + '" data-type="' + t.k + '"' +
            ' aria-pressed="' + (on ? 'true' : 'false') + '">' + t.n + '<small>' + (c[t.k] || 0) + '</small></button>';
        }).join('');
        Array.prototype.forEach.call(box.querySelectorAll('[data-type]'), function (b) {
          b.addEventListener('click', function () { setType(b.getAttribute('data-type')); });
        });
      }
    }
    var issueBox = document.getElementById('chips');
    if (issueBox) {
      if (!flipOn) { issueBox.innerHTML = ''; issueBox.hidden = true; paintMobileFilters(false); return; }
      var ic = issueCounts();
      var keys = Object.keys(ic).sort(function (a, b) { return ic[b] - ic[a]; }).slice(0, 10);
      issueBox.hidden = !keys.length;
      issueBox.innerHTML = keys.length
        ? '<span class="fl-l">쟁점</span>' + keys.map(function (k) {
          var on = STATE.issue === k;
          return '<button type="button" class="chip' + (on ? ' on' : '') + '" data-q-issue="' + esc(k) + '"' +
            ' aria-pressed="' + (on ? 'true' : 'false') + '">' + esc(k) + '</button>';
        }).join('')
        : '';
      Array.prototype.forEach.call(issueBox.querySelectorAll('[data-q-issue]'), function (b) {
        b.addEventListener('click', function () { setIssue(b.getAttribute('data-q-issue')); });
      });
    }
    paintMobileFilters(flipOn);
  }

  /* ── 모바일(≤767px): 주체·쟁점 칩을 1줄 접힘 버튼 + 백드롭 바텀시트로 ───── */
  var MQ = window.matchMedia ? window.matchMedia('(max-width:767px)') : { matches: false };
  var SHEET = { bg: null, trigger: null, key: null };
  function closeSheet() {
    var bg = SHEET.bg;
    if (!bg || bg.hidden) return;
    bg.classList.remove('is-open');
    document.documentElement.classList.remove('nb-sheet-open');
    if (SHEET.trigger) { SHEET.trigger.setAttribute('aria-expanded', 'false'); }
    var t = SHEET.trigger; SHEET.trigger = null;
    if (SHEET.key) { document.removeEventListener('keydown', SHEET.key); SHEET.key = null; }
    setTimeout(function () { if (!bg.classList.contains('is-open')) bg.hidden = true; }, 220);
    if (t && t.isConnected) t.focus({ preventScroll: true });
  }
  function openSheet(title, options, value, trigger, onPick) {
    if (!SHEET.bg) {
      var bg = document.createElement('div');
      bg.className = 'm-sheet-backdrop';
      bg.setAttribute('role', 'dialog');
      bg.setAttribute('aria-modal', 'true');
      bg.hidden = true;
      bg.innerHTML = '<div class="m-sheet">' +
        '<div class="m-sheet-handle" aria-hidden="true"></div>' +
        '<div class="m-sheet-hd"><h3 class="m-sheet-title"></h3><button type="button" class="m-sheet-close" aria-label="닫기"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M18 6L6 18M6 6l12 12"/></svg></button></div>' +
        '<div class="m-sheet-body"><div class="m-sheet-opts"></div></div></div>';
      bg.addEventListener('click', function (e) {
        if (e.target === bg || e.target.closest('.m-sheet-close')) closeSheet();
      });
      document.body.appendChild(bg);
      SHEET.bg = bg;
    }
    var bg2 = SHEET.bg;
    bg2.querySelector('.m-sheet-title').textContent = title;
    bg2.setAttribute('aria-label', title);
    var box = bg2.querySelector('.m-sheet-opts');
    box.innerHTML = options.map(function (o, i) {
      var sel = String(o.v) === String(value);
      return '<button type="button" class="m-sheet-opt" data-i="' + i + '" aria-pressed="' + (sel ? 'true' : 'false') + '"><span>' + esc(o.n) + '</span>' +
        (o.c != null ? '<small>' + Number(o.c).toLocaleString('ko-KR') + '건</small>' : '') +
        (sel ? '<svg class="m-sheet-chk" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 13l4 4L19 7"/></svg>' : '') + '</button>';
    }).join('');
    box.onclick = function (e) {
      var b = e.target.closest('.m-sheet-opt');
      if (!b) return;
      var o = options[+b.getAttribute('data-i')];
      closeSheet();
      if (o) onPick(o.v);
    };
    if (SHEET.trigger && SHEET.trigger !== trigger) SHEET.trigger.setAttribute('aria-expanded', 'false');
    SHEET.trigger = trigger || null;
    if (trigger) trigger.setAttribute('aria-expanded', 'true');
    bg2.hidden = false;
    document.documentElement.classList.add('nb-sheet-open');
    requestAnimationFrame(function () { bg2.classList.add('is-open'); });
    if (SHEET.key) document.removeEventListener('keydown', SHEET.key);
    SHEET.key = function (e) { if (e.key === 'Escape') closeSheet(); };
    document.addEventListener('keydown', SHEET.key);
    var cur = box.querySelector('[aria-pressed="true"]') || box.querySelector('.m-sheet-opt');
    if (cur) cur.focus({ preventScroll: true });
  }
  function mBtn(kind, label, active) {
    return '<button type="button" class="m-filter-btn' + (active ? ' is-active' : '') + '" data-mf="' + kind + '" aria-haspopup="dialog" aria-expanded="false">' +
      '<span class="m-f-val">' + esc(label) + '</span>' +
      '<svg class="m-f-chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg></button>';
  }
  function paintMobileFilters(flipOn) {
    var m = document.getElementById('mfilters');
    if (!m) return;
    if (!flipOn || !DATA) { m.innerHTML = ''; m.hidden = true; return; }
    var c = typeCounts(), ic = issueCounts();
    var keys = Object.keys(ic).sort(function (a, b) { return ic[b] - ic[a]; }).slice(0, 10);
    if (STATE.issue && keys.indexOf(STATE.issue) < 0) keys.push(STATE.issue);
    var typeLabel = STATE.type === 'all' ? '모든 주체' : typeName(STATE.type);
    var issueLabel = STATE.issue ? STATE.issue : '모든 쟁점';
    m.hidden = false;
    m.innerHTML = mBtn('type', typeLabel, STATE.type !== 'all') + (keys.length ? mBtn('issue', issueLabel, !!STATE.issue) : '');
    Array.prototype.forEach.call(m.querySelectorAll('[data-mf]'), function (b) {
      b.addEventListener('click', function () {
        if (b.getAttribute('data-mf') === 'type') {
          openSheet('주체', TYPES.map(function (t) { return { v: t.k, n: t.k === 'all' ? '모든 주체' : t.n, c: c[t.k] || 0 }; }), STATE.type, b, function (v) { setType(v); });
        } else {
          openSheet('쟁점', [{ v: '', n: '모든 쟁점', c: c.all }].concat(keys.map(function (k) { return { v: k, n: k, c: ic[k] || 0 }; })), STATE.issue, b, function (v) { if ((v || '') !== STATE.issue) setIssue(v || ''); });
        }
      });
    });
  }
  function syncPlaceholder() {
    var q = document.getElementById('q');
    if (!q) return;
    if (!q.getAttribute('data-d-ph')) q.setAttribute('data-d-ph', q.getAttribute('placeholder') || '');
    q.setAttribute('placeholder', MQ.matches ? (q.getAttribute('data-m-ph') || q.getAttribute('data-d-ph')) : q.getAttribute('data-d-ph'));
  }
  if (MQ.addEventListener) MQ.addEventListener('change', function () { syncPlaceholder(); if (!MQ.matches) closeSheet(); });

  /* ── 탭·검색·기간·주체·쟁점 ───────────────────────── */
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
  function setType(t) {
    STATE.type = t || 'all';
    STATE.shown = {};
    render();
    syncURL();
  }
  function setIssue(i) {
    STATE.issue = STATE.issue === i ? '' : (i || '');
    STATE.shown = {};
    render();
    syncURL();
  }
  function syncURL() {
    var qs = [];
    if (STATE.q) qs.push('q=' + encodeURIComponent(STATE.q));
    if (STATE.period !== 'all') qs.push('p=' + STATE.period);
    if (STATE.type !== 'all') qs.push('t=' + STATE.type);
    if (STATE.issue) qs.push('i=' + encodeURIComponent(STATE.issue));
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
    if (DATA.updated) meta.push('<span>최근 갱신 ' + esc(fmtAt(DATA.updated)) + '</span>');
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

  function init(d) {
    DATA = d;
    syncPlaceholder();
    summary();
    var input = document.getElementById('q');
    input.addEventListener('input', function () {
      clearTimeout(qTimer);
      qTimer = setTimeout(function () { setQuery(input.value); }, 120);
    });
    document.querySelector('.search .x').addEventListener('click', function () { setQuery(''); input.focus(); });
    /* 검색 버튼·엔터: 입력값을 바로 적용 */
    function runSearch() { clearTimeout(qTimer); setQuery(input.value.trim()); }
    var go = document.getElementById('searchGo');
    if (go) go.addEventListener('click', runSearch);
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); runSearch(); if (MQ.matches) input.blur(); }
    });
    document.getElementById('period').addEventListener('change', function (e) { setPeriod(e.target.value); });
    Array.prototype.forEach.call(document.querySelectorAll('.tab'), function (t) {
      t.addEventListener('click', function () { setTab(t.getAttribute('data-tab')); });
    });
    readURL();
    paintTabs();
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
    if (['flip', 'track', 'frame', 'all'].indexOf(tab) >= 0) STATE.tab = tab;
    if (parts[1]) {
      parts[1].split('&').forEach(function (kv) {
        var p = kv.split('=');
        if (p[0] === 'q' && p[1]) STATE.q = p[1];
        if (p[0] === 'p' && p[1]) STATE.period = p[1];
        if (p[0] === 't' && p[1]) STATE.type = p[1];
        if (p[0] === 'i' && p[1]) STATE.issue = p[1];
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
      '<p>수집된 기록 파일(data/v4_archive/index.json)을 읽지 못했습니다. 잠시 뒤 새로고침하거나 <a href="/news/" style="text-decoration:underline">오늘의 렛츠뉴스</a>에서 지금 상황을 볼 수 있습니다.</p></div>';
    document.getElementById('sumline').innerHTML = '<span>기록 파일 없음</span>';
  }

  function boot() {
    var i = 0;
    function next() {
      if (i >= SOURCES.length) { fail(); return; }
      fetch(SOURCES[i++], { cache: 'no-cache' })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (d) { return pressIndex().then(function () { init(d); }); })
        .catch(next);
    }
    next();
  }


  /* ── 모바일 기간 백드롭 시트: 각 기간 오른쪽에 해당 기록 건수 ───────── */
  function periodCount(p) {
    if (!DATA) return null;
    var saved = STATE.period, n = 0;
    STATE.period = p;
    ['flip', 'track', 'frame'].forEach(function (cat) {
      if (STATE.tab === 'all' || STATE.tab === cat) n += filtered(cat).length;
    });
    STATE.period = saved;
    return n;
  }
  var PERIOD_BY_LABEL = { '전체 기간': 'all', '최근 1개월': '1m', '최근 3개월': '3m', '최근 6개월': '6m', '최근 1년': '1y' };
  function fillPeriodCounts() {
    if (!window.matchMedia('(max-width:767px)').matches) return;
    document.querySelectorAll('.lds-sheet .lds-opt').forEach(function (opt) {
      var label = opt.querySelector('.lds-opt__n');
      if (!label) return;
      var p = PERIOD_BY_LABEL[label.textContent.trim()];
      if (!p) return;
      var n = periodCount(p);
      if (n == null) return;
      var el = opt.querySelector('.nb-opt-n');
      if (!el) {
        el = document.createElement('small');
        el.className = 'nb-opt-n';
        var ck = opt.querySelector('.lds-opt__ck');
        if (ck) opt.insertBefore(el, ck); else opt.appendChild(el);
      }
      var txt = n.toLocaleString('ko-KR') + '건';
      if (el.textContent !== txt) el.textContent = txt;
    });
  }
  if (window.MutationObserver) {
    new MutationObserver(function () { fillPeriodCounts(); }).observe(document.documentElement, { childList: true, subtree: true });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
