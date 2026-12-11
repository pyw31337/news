/* 렛츠뉴스 v4 홈 — data/v4_home.json 을 읽어 그린다.
   상대 시간(추적 N일째 · N년 N개월 전 · D-3)은 빌드 값이 아니라
   화면에서 날짜로 다시 계산한다(캐시된 화면·자정 넘김에도 맞게). */
(function () {
  'use strict';

  /* 하위 경로(/timeline/ 등)에서도 같은 데이터·사진을 찾도록 스크립트 위치를 기준으로 삼는다 */
  var BASE = (function () {
    var meta = document.querySelector('meta[name="nb-base"]');
    var b = meta && meta.getAttribute('content');
    return b ? b.replace(/\/?$/, '/') : './';
  })();

  function asset(u) {
    if (!u) return '';
    return /^(https?:|data:|\/)/.test(u) ? u : BASE + u;
  }

  var ICON = {
    briefcase: 'i-briefcase', cal: 'i-cal', scale: 'i-scale', quote: 'i-quote', news: 'i-news',
    search: 'i-search', mega: 'i-mega', gavel: 'i-gavel', mute: 'i-mute', clock: 'i-clock',
    eye: 'i-eye', swap: 'i-swap', plus: 'i-plus', minus: 'i-minus', external: 'i-external',
    won: 'i-won', droplet: 'i-droplet', chart: 'i-chart', percent: 'i-percent', coin: 'i-coin',
    basket: 'i-basket', arrowDown: 'i-arrow-down', user: 'i-user', trend: 'i-trending-up'
  };

  function svg(name, cls) {
    var id = ICON[name] || ICON.news;
    return '<svg class="ic' + (cls ? ' ' + cls : '') + '" aria-hidden="true"><use href="#' + id + '"/></svg>';
  }

  var ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  function esc(v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return ESC[c]; });
  }
  function attr(v) { return esc(v); }

  function num(v) { return String(v == null ? '' : v); }

  /* ── 날짜 ─────────────────────────────────────────────── */
  function parse(iso) {
    if (!iso) return null;
    var s = String(iso).slice(0, 10);
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
    if (!m) return null;
    return new Date(+m[1], +m[2] - 1, +m[3]);
  }
  function today() {
    var n = new Date();
    return new Date(n.getFullYear(), n.getMonth(), n.getDate());
  }
  function daysBetween(a, b) {
    return Math.round((b - a) / 86400000);
  }
  function elapsedText(a, b) {
    if (!a || !b) return '';
    var months = (b.getFullYear() - a.getFullYear()) * 12 + (b.getMonth() - a.getMonth());
    if (b.getDate() < a.getDate()) months -= 1;
    if (months <= 0) return daysBetween(a, b) + '일';
    var y = Math.floor(months / 12), m = months % 12;
    if (y && m) return y + '년 ' + m + '개월';
    if (y) return y + '년';
    return m + '개월';
  }
  function ddayShort(iso) {
    var d = parse(iso);
    if (!d) return '';
    var n = daysBetween(today(), d);
    if (n === 0) return 'D-day';
    return n > 0 ? 'D-' + n : 'D+' + Math.abs(n);
  }
  function dday(iso) {
    var d = parse(iso);
    if (!d) return '';
    var n = daysBetween(today(), d);
    if (n === 0) return '오늘';
    if (n === 1) return '내일';
    if (n > 1) return n + '일 뒤';
    return Math.abs(n) + '일 전';
  }
  function relLabel(iso) {
    var d = parse(iso);
    if (!d) return '';
    var n = daysBetween(d, today());
    if (n === 0) return '오늘';
    if (n === 1) return '1일 전';
    if (n < 30) return n + '일 전';
    return elapsedText(d, today()) + ' 전';
  }
  function timeAgo(iso) {
    if (!iso) return '';
    var t = new Date(iso);
    if (isNaN(t.getTime())) return '';
    var mins = Math.max(0, Math.round((Date.now() - t.getTime()) / 60000));
    if (mins < 60) return mins + '분 전';
    var h = Math.floor(mins / 60), m = mins % 60;
    if (h < 24) return h + '시간' + (m ? ' ' + m + '분' : '') + ' 전';
    return Math.floor(h / 24) + '일 전';
  }
  function ageLabel(startIso) {
    var s = parse(startIso);
    if (!s) return { n: '', unit: '일째' };
    var days = Math.max(0, daysBetween(s, today()));
    if (days < 60) return { n: String(days), unit: '일째' };
    return { n: String(Math.max(1, Math.round(days / 30.44))), unit: '개월째' };
  }
  function lastLabel(iso) {
    var d = parse(iso);
    if (!d) return { text: '', quiet: false, today: false };
    var gap = Math.max(0, daysBetween(d, today()));
    if (gap === 0) return { text: '오늘 보도', quiet: false, today: true };
    if (gap <= 3) return { text: gap + '일 전 보도', quiet: false, today: false };
    return { text: gap + '일째 조용', quiet: true, today: false };
  }

  /* ── 히어로 ───────────────────────────────────────────── */
  function heroHTML(h, steps) {
    if (!h) return '';
    var meta = (h.meta || []).map(function (m) {
      var tail = m.date ? ' · <span data-dday="' + attr(m.date) + '">' + esc(dday(m.date)) + '</span>'
        : (m.tail ? esc(m.tail) : '');
      return '<span>' + svg(m.icon || 'news') + ' ' + esc(m.lead || '') + ' <b>' + esc(m.strong || '') + '</b>' + tail + '</span>';
    }).join('');
    var photo = h.photo ? '<figure class="hero-ph">' +
      (h.photo.src ? '<img src="' + attr(asset(h.photo.src)) + '" alt="' + attr(h.photo.alt || '') + '" width="800" height="480" loading="eager">' : '') +
      (h.photo.caption ? '<figcaption>' + esc(h.photo.caption) + '</figcaption>' : '') + '</figure>' : '';
    var title = (h.title || []).map(function (t) { return t ? '<span>' + esc(t) + '</span>' : ''; }).join('');
    return '<section class="hero wrap" id="deepdive">' +
      '<div>' +
        '<p class="hero-role">' + svg(h.role_icon || 'briefcase') + ' ' + esc(h.role) + '</p>' +
        '<h1>' + title + '</h1>' +
        '<p class="hero-line">' + esc(h.line) + '</p>' +
        '<div class="hero-meta">' + meta + '</div>' + '<a class="hero-cta" href="#deepdive">오늘의 딥다이브 보기</a>' +
      '</div>' + photo +
      '</section>' +
      (steps && steps.length ? '<ol class="steps wrap" aria-label="답이 바뀐 시점">' + steps.map(function (s, i) {
        var now = s.now || i === steps.length - 1;
        return '<li class="step' + (now ? ' is-now' : '') + '">' +
          '<span class="step-y">' + esc(s.date) + '</span>' +
          '<span class="step-n">' + esc(s.label) + '</span>' +
          '<span class="step-s">' + esc(s.src) + '</span></li>';
      }).join('') + '</ol>' : '') +
      kpisHTML(h.kpis);
  }

  function kpisHTML(kpis) {
    if (!kpis || !kpis.length) return '';
    return '<div class="kpis wrap">' + kpis.map(function (k) {
      var value = k.value;
      if (k.from) value = '<span data-elapsed="' + attr(k.from) + '">' + esc(value) + '</span>';
      if (k.date) value = '<span data-dday="' + attr(k.date) + '" data-dday-mode="D">' + esc(ddayShort(k.date)) + '</span>';
      return '<div class="kpi">' +
        '<p class="kpi-l">' + esc(k.label) + '</p>' +
        '<p class="kpi-v">' + value + (k.unit ? '<small>' + esc(k.unit) + '</small>' : '') + '</p>' +
        '<p class="kpi-s">' + esc(k.sub || '') + '</p></div>';
    }).join('') + '</div>';
  }

  /* ── 스티키 목차 ─────────────────────────────────────── */
  function tocHTML(items) {
    var inner = items.map(function (it) {
      return '<a class="toc-i' + (it.on ? ' is-on' : '') + '" href="#' + attr(it.id) + '" data-target="' + attr(it.id) + '">' +
        svg(it.icon) + esc(it.label) + '<small>' + esc(it.count) + '</small></a>';
    }).join('');
    return '<aside aria-label="섹션 목차">' +
      '<nav class="toc" aria-label="섹션 목차">' + inner + '</nav>' +
      '<nav class="toc toc--bar" aria-label="섹션 목차">' + inner + '</nav></aside>';
  }

  /* ── ① 말 바꾸기 ─────────────────────────────────────── */
  function ganttHTML(s) {
    var axis = (s.axis || []).map(function (t) {
      return '<span style="left:' + t.left + '%">' + t.year + '</span>';
    }).join('');
    var rows = (s.rows || []).map(function (r) {
      if (r.gap) {
        return '<div class="gantt-r gantt-r--gap" role="listitem">' +
          '<span class="gantt-d">' + esc(r.date) + '</span>' +
          '<span class="gantt-l">' + esc(r.label) + '</span>' +
          '<span class="gantt-tr" aria-hidden="true"><span class="gantt-bar" style="left:' + r.bar.left + '%;width:' + r.bar.width + '%"></span></span></div>';
      }
      var cls = r.tone === 'fail' ? ' is-fail' : r.tone === 'mixed' ? ' is-mixed' : '';
      if (r.now) cls += ' is-now';
      return '<div class="gantt-r' + cls + '" role="listitem">' +
        '<span class="gantt-d">' + esc(r.date) + '</span>' +
        '<span class="gantt-l">' + esc(r.label) + '</span>' +
        '<span class="gantt-tr" aria-hidden="true"><span class="gantt-b" style="left:' + r.left + '%"></span></span></div>';
    }).join('');
    var quotes = (s.quotes || []).map(function (q) {
      var link = q.source_url
        ? '<a href="' + attr(q.source_url) + '" target="_blank" rel="noopener">' + esc(q.source_label || '원문') + ' ' + svg('external') + '</a>'
        : esc(q.source_label || '');
      return '<article class="reg-i">' +
        '<span class="reg-d">' + esc(q.date) + '</span>' +
        '<b>' + esc(q.who) + '</b>' +
        '<p class="reg-q">' + (q.quote_html || '') + '</p>' +
        '<span class="reg-g">' + link + '</span></article>';
    }).join('');
    return '<div class="sub-block"><div class="badges"><span class="subj ' + attr(s.subject_type || 'person') + '">' + esc(SUBJ[s.subject_type || 'person'] || '인물') + '</span>' +
        (s.issue ? '<span class="issue">' + esc(s.issue) + '</span>' : '') + '</div>' +
      '<h3 class="sub-t">' + esc(s.heading) + '</h3>' +
      '<div class="gantt" role="list" aria-label="진술의 시간 위치">' +
        '<div class="gantt-ax" aria-hidden="true">' + axis + '</div>' + rows + '</div>' +
      '<p class="gantt-key">' +
        '<span><i></i>‘합격’ 계열</span><span><i class="fail"></i>‘실패’ 계열</span><span><i class="mixed"></i>1차만 합격</span></p>' +
      '<div class="reg-l">' + quotes + '</div></div>';
  }

  function pairHTML(p) {
    function side(x, isNow) {
      var head = '';
      if (x.headline) {
        head = x.url
          ? '<a class="pair-t" href="' + attr(x.url) + '" target="_blank" rel="noopener">' + esc(x.headline) + svg('external') + '</a>'
          : '<p class="pair-t">' + esc(x.headline) + '</p>';
      }
      var src = esc(x.src) + (x.bureau ? ' · ' + esc(x.bureau) : '');
      if (isNow) {
        return '<div class="pair-side is-now">' +
          '<p class="pair-rel"><b>지금</b><span>' + esc(x.date) + '</span></p>' +
          '<p class="pair-src">' + svg(x.src_icon) + src + '</p>' +
          head +
          (x.quote_html ? '<blockquote>' + x.quote_html + '</blockquote>' : '') +
          (x.note ? '<p class="pair-note">' + esc(x.note) + '</p>' : '') + '</div>';
      }
      return '<div class="pair-side is-neg">' +
        '<p class="pair-rel"><b>이전</b><span>' + esc(x.date) + '</span></p>' +
        '<p class="pair-src">' + svg(x.src_icon) + src + '</p>' +
        head +
        (x.quote_html ? '<blockquote>' + x.quote_html + '</blockquote>' : '') +
        (x.note ? '<p class="pair-note">' + esc(x.note) + '</p>' : '') + '</div>';
    }
    var st = p.subject_type || 'person';
    var badges = '<div class="badges"><span class="subj ' + attr(st) + '">' + esc(SUBJ[st] || '인물') + '</span>' +
      (p.issue ? '<span class="issue">' + esc(p.issue) + '</span>' : '') +
      '<span class="basis">' + ((p.basis === 'body') ? '본문 대조' : (p.auto ? '제목만 대조' : '원문 대조')) + '</span></div>';
    var head = p.auto
      ? '<h3 class="sub-t">' + esc(p.heading) + '</h3>'
      : '<h3 class="sub-t">' + esc(p.heading) + (p.role ? '<small>' + esc(p.role) + '</small>' : '') + '</h3>';
    var ctx = '';
    if (p.context) {
      ctx = '<p class="pair-ctx">' + esc(p.context) +
        (p.context_url ? ' <a href="' + attr(p.context_url) + '" target="_blank" rel="noopener">' + esc(p.context_label || '관련 보도') + svg('external') + '</a>' : '') + '</p>';
    }
    return '<article class="fl" data-stype="' + attr(st) + '">' + badges + head +
      '<div class="pair">' + side(p.old, false) +
        '<div class="pair-gap" aria-hidden="true">' +
          '<span class="pair-elapsed">+' + esc(p.old.elapsed || '') + '</span>' +
          '<span class="pair-rule">' + svg('swap') + '</span>' + svg('arrowDown', 'pair-down') + '</div>' +
        side(p.new, true) + '</div>' + ctx + '</article>';
  }

  var SUBJ = { person: '인물', press: '언론사', org: '단체' };
  var TYPE_ORDER = ['person', 'press', 'org'];

  function flipHTML(d, counts) {
    var stories = (d.storylines || []).filter(function (s) { return s.home !== false; });
    if (!stories.length) return '';
    var all = d.storylines || [];
    var tally = { person: 0, press: 0, org: 0 };
    stories.forEach(function (s) { var t = s.subject_type || 'person'; tally[t] = (tally[t] || 0) + 1; });
    var chips = '<div class="fchips" role="group" aria-label="주체별 보기">' +
      '<button type="button" class="fchip on" data-f="all">전체' + stories.length + '</button>' +
      TYPE_ORDER.filter(function (t) { return tally[t]; }).map(function (t) {
        return '<button type="button" class="fchip" data-f="' + t + '">' + SUBJ[t] + tally[t] + '</button>';
      }).join('') + '</div>';
    var more = Math.max(0, (counts.flip_all || all.length) - stories.length);
    var head = '<div class="sh"><h2 class="sh-t">' + svg('swap') + ' 말 바꾸기 <span class="sh-n">' + stories.length + '건</span></h2>' +
      '<div class="sh-a"><a class="sh-more" href="/news/archive/#flip">' + esc(more ? '아카이브에 ' + more + '건 더' : '말 바꾸기 전체보기') + svg('external') + '</a></div></div>';
    var body = stories.map(function (s) {
      return s.kind === 'gantt' ? '<article class="fl" data-stype="' + attr(s.subject_type || 'person') + '">' + ganttHTML(s) + '</article>' : pairHTML(s);
    }).join('');
    return '<section class="sec" id="flip">' + head + chips + body + '</section>';
  }

  /* ── ② 프레임 대조 ───────────────────────────────────── */
  function framesHTML(f, count) {
    if (!f) return '';
    var presses = (f.presses || []).map(function (p) {
      var time = p.time
        ? '<time datetime="' + attr(p.time) + '">' + esc(String(p.time).slice(11, 16)) + '</time>'
        : (p.date ? '<time datetime="' + attr(p.date) + '">' + esc(String(p.date).slice(5, 10).replace('-', '. ')) + '.</time>' : '');
      var ago = p.time ? '<i data-timeago="' + attr(p.time) + '">' + esc(timeAgo(p.time)) + '</i>' : '';
      var plus = (p.plus || []).map(function (x) { return '<dd>' + esc(x) + '</dd>'; }).join('');
      var minus = (p.minus || []).map(function (x) { return '<dd class="miss">' + esc(x) + '</dd>'; }).join('');
      return '<article class="press"><header><h3>' + esc(p.press) + '</h3>' +
        (time ? '<p class="press-time">' + time + ago + '</p>' : '') + '</header>' +
        '<p class="press-headline">' + esc(p.headline) + '</p><dl>' +
        (plus ? '<dt>' + svg('plus') + ' 앞세운 것</dt>' + plus : '') +
        (minus ? '<dt class="miss">' + svg('minus') + ' 본문에 없는 것</dt>' + minus : '') +
        '</dl></article>';
    }).join('');

    var table = '';
    if (f.table && f.table.length) {
      var short = { '한겨레': '한겨레', '조선일보': '조선', '국민일보': '국민', '문화일보': '문화', '중앙일보': '중앙', '동아일보': '동아', '경향신문': '경향', '한국일보': '한국', '연합뉴스': '연합', '뉴시스': '뉴시스', '뉴스1': '뉴스1' };
      var th = (f.presses || []).map(function (p) {
        return '<th scope="col"><span class="p-full">' + esc(p.press) + '</span><span class="p-short">' + esc(short[p.press] || p.press) + '</span></th>';
      }).join('');
      var rows = f.table.map(function (r) {
        return '<tr><th scope="row">' + esc(r.issue) + '</th>' + r.yes.map(function (y) {
          return y ? '<td class="yes">●</td>' : '<td class="no">○</td>';
        }).join('') + '</tr>';
      }).join('');
      table = '<div class="tbl-w"><table class="tbl"><caption class="sr-only">언론사별 보도 비교. ●는 있음, ○는 없음.</caption>' +
        '<thead><tr><th scope="col">쟁점</th>' + th + '</tr></thead><tbody>' + rows + '</tbody></table>' +
        (f.table_note ? '<p class="tbl-note">' + esc(f.table_note) + '</p>' : '') + '</div>';
    }

    var other = '';
    if (f.other && f.other.length) {
      other = '<h3 class="sub-t" style="margin-top:var(--s-8)">' + esc(f.other_title || '같은 날, 다른 사건') + '</h3>' +
        '<div class="case-3">' + f.other.map(function (o) {
          return '<article class="c3"><p class="c3-press"><b>' + esc(o.press) + '</b><time datetime="' + attr(o.date) + '">' +
            esc(String(o.date).slice(5, 10).replace('-', '. ')) + '.</time></p>' +
            '<p class="c3-head">' + esc(o.headline) + '</p>' +
            (o.note ? '<p class="c3-note">' + esc(o.note) + '</p>' : '') + '</article>';
        }).join('') + '</div>';
    }

    return '<section class="sec" id="frames"><div class="sh"><h2 class="sh-t">' + svg('news') +
      ' 프레임 대조 <span class="sh-n">' + count + '개 신문</span></h2>' +
      '<div class="sh-a"><a class="sh-more" href="/news/archive/#frame">' + esc('프레임 대조 전체보기') + svg('external') + '</a></div></div>' +
      '<div class="press-grid">' + presses + '</div>' + table +
      (f.verdict ? '<div class="verdict"><p>' + f.verdict + '</p></div>' : '') +
      other + '</section>';
  }

  /* ── ③ 끝까지 추적 ───────────────────────────────────── */
  function followHTML(t, upcoming) {
    if (!t || !t.count) return '';
    var seg = '<button class="seg-i is-on" data-stage="all" aria-pressed="true">전체 <small>' + t.count + '</small></button>' +
      (t.lanes || []).filter(function (l) { return l.count; }).map(function (l) {
        return '<button class="seg-i" data-stage="' + attr(l.id) + '" aria-pressed="false">' + esc(l.name) + ' <small>' + l.count + '</small></button>';
      }).join('');

    var lanes = (t.lanes || []).filter(function (l) { return l.count; }).map(function (lane) {
      var cases = t.cases.filter(function (c) { return c.lane === lane.id; }).map(caseHTML).join('');
      return '<section class="lane" data-lane="' + attr(lane.id) + '">' +
        '<div class="lane-head">' + svg(lane.icon) + '<h3>' + esc(lane.name) + '</h3><small>' + lane.count + '건</small></div>' +
        cases + '</section>';
    }).join('');

    var up = '';
    if (upcoming && upcoming.length) {
      up = '<div class="upcoming">' + upcoming.map(function (e) {
        return '<div class="up"><p class="up-d" data-dday="' + attr(e.date) + '" data-dday-mode="D">' + esc(ddayShort(e.date)) + '</p>' +
          '<b>' + esc(e.title) + '</b><p>' + esc(e.note || '') + '</p></div>';
      }).join('') + '</div>';
    }

    return '<section class="sec" id="follow"><div class="sh"><h2 class="sh-t">' + svg('search') +
      ' 끝까지 추적 <span class="sh-n">' + t.count + '건</span></h2>' +
      '<div class="sh-a"><div class="seg" role="group" aria-label="사건 단계 필터">' + seg + '</div>' +
      '<a class="sh-more" href="/news/archive/#track">' + esc('끝까지 추적 전체보기') + svg('external') + '</a></div></div>' +
      '<div class="lanes" id="lanes">' + lanes + '</div>' + up + '</section>';
  }

  function caseHTML(c) {
    var age = ageLabel(c.start);
    var lastIso = c.last_date || c.start || '';
    var last = lastLabel(lastIso);
    var ageN = c.age || age.n, ageU = c.age_unit || age.unit;
    var trail = (c.trail || []).map(function (t) {
      return '<li><span class="tr-dot"></span><p class="tr-when">' + esc(t.date) +
        ' <i>' + esc(relLabel(t.iso || '')) + '</i></p>' +
        (t.title ? '<p class="tr-text">' + esc(t.title) + '</p>' : '') + '</li>';
    }).join('');
    var icon = last.quiet ? 'mute' : 'eye';
    return '<article class="case" data-stage="' + attr(c.lane) + '">' +
      '<div class="case-age">' +
        '<p class="age-num"><span>추적</span> <strong data-age="' + attr(c.start) + '">' + esc(ageN) + '</strong> <span data-age-unit>' + esc(ageU) + '</span></p>' +
        '<p class="age-last' + (last.today ? ' is-today' : '') + '">' + svg(icon) + ' ' +
          '<span data-last="' + attr(lastIso) + '">' + esc(last.text) + '</span></p>' +
      '</div>' +
      '<div class="case-main"><h4>' + esc(c.title) + '</h4>' +
        '<ol class="trail">' + trail + '</ol></div>' +
      '<div class="case-now"><p class="now-label">' + svg('clock') + ' 지금</p><p>' + esc(c.status || '') + '</p></div>' +
      '</article>';
  }

  /* ── ④ 내 생활 번역 ──────────────────────────────────── */
  function moneyHTML(d, count) {
    if (!d.money || !d.money.length) return '';
    var ticks = (d.ticks || []).map(function (t) {
      return '<div class="tick"><p class="tick-name">' + esc(t.name) + '</p>' +
        '<p class="tick-val">' + esc(t.value) + '</p>' +
        '<p class="tick-rate ' + (t.dir === 'up' ? 'up' : 'down') + '">' + esc(t.rate) + '</p>' +
        (t.path ? '<svg viewBox="0 0 100 34" preserveAspectRatio="none" aria-hidden="true"><path d="' + attr(t.path) + '"/></svg>' : '') +
        '</div>';
    }).join('');
    var cards = d.money.map(function (m) {
      return '<article class="money"><p class="money-tag">' + svg(m.icon) + esc(m.tag) + '</p>' +
        '<p class="money-num">' + esc(m.num) + (m.unit ? '<span>' + esc(m.unit) + '</span>' : '') + '</p>' +
        '<p class="money-delta ' + (m.dir === 'up' ? 'up' : 'down') + '">' + esc(m.delta) + '</p>' +
        '<p class="money-mean">' + esc(m.mean) + '</p>' +
        '<p class="money-where">' + esc(m.where) + '</p></article>';
    }).join('');
    var ind = '';
    if (d.industry) {
      ind = '<div class="industry"><div>' +
        '<p class="industry-k">' + svg('chart') + '오늘의 산업 변수</p>' +
        '<h3>' + (d.industry.title_html || esc(d.industry.title || '')) + '</h3></div>' +
        '<div><p class="industry-body">' + esc(d.industry.body) + '</p>' +
        '<p class="industry-where"><span>내 생활</span> ' + esc(d.industry.where) + '</p></div></div>';
    }
    return '<section class="sec" id="money"><div class="sh"><h2 class="sh-t">' + svg('won') +
      ' 내 생활 번역 <span class="sh-n">' + count + '건</span></h2></div>' +
      '<div class="ticker" aria-label="오늘의 주요 시세">' + ticks + '</div>' +
      '<div class="money-grid">' + cards + '</div>' + ind + '</section>';
  }

  /* ── 푸터 ─────────────────────────────────────────────── */
  function footHTML(d) {
    var columns = [
      ['말 바꾸기', d.sources.flip],
      ['프레임 대조', d.sources.frames],
      ['끝까지 추적 · 생활 번역', d.sources.follow]
    ].filter(function (c) { return c[1] && c[1].length; });
    return '<div class="foot-top"><p class="foot-brand"><b>렛츠</b>뉴스<i>.</i><span>' + esc(d.foot.date) + '</span></p>' +
      '<p class="foot-fine">' + esc(d.foot.fine) + ' · <a href="https://pyw31337.github.io/lets/">렛츠 허브로 돌아가기</a></p></div>' +
      '<div class="sources">' + columns.map(function (c) {
        return '<div><p class="src-head">' + esc(c[0]) + '</p><ul>' + c[1].map(function (l) {
          return '<li><a href="' + attr(l.url) + '" target="_blank" rel="noopener">' + esc(l.label) + ' ' + svg('external') + '</a></li>';
        }).join('') + '</ul></div>';
      }).join('') + '</div>';
  }

  /* ── 데이터 기준일 (i) 마크 ─────────────────────────── */
  /* 기준일은 data/v4_home.json 의 date 필드(YYYY-MM-DD).
     저장소 자체 SLA가 없어 7일(일주일)을 오래됨 기준으로 쓴다.
     기준일은 화면에 직접 쓰지 않고 (i) 마크 뒤 툴팁에 둔다. */
  var FRESH_STALE_DAYS = 7;
  function freshInfoHTML(d) {
    var iso = d && d.date;
    var dt = parse(iso);
    var tip;
    if (!dt) {
      tip = '데이터 기준일을 확인할 수 없습니다. 잠시 후 다시 확인해 주세요.';
    } else {
      var gap = Math.max(0, daysBetween(dt, today()));
      var label = String(iso).slice(0, 10).replace(/-/g, '.');
      var text = gap === 0 ? '오늘 수집된 자료입니다' : gap + '일 전 자료입니다';
      var stale = gap > FRESH_STALE_DAYS
        ? ' 오래된 데이터입니다. 수집이 지연되고 있으니 잠시 후 다시 확인해 주세요.' : '';
      tip = '데이터 기준일 ' + label + ' · ' + text + stale;
    }
    return '<div class="wrap data-fresh-row"><span class="info-mark-wrap">' +
      '<button type="button" class="info-mark" id="freshInfoMark" aria-label="데이터 기준일 안내" aria-expanded="false">i</button>' +
      '<span class="info-tip" id="freshInfoTip" role="tooltip" hidden>' + esc(tip) + '</span></span></div>';
  }

  /* (i) 정보 마크 — hover / click / touch 모두로 열리고, 바깥 클릭·Esc로 닫힌다.
     숨김 지연 150ms(경계 떨림으로 깜빡이지 않게). news 공용 말풍선(tip.js)과 같은 결. */
  function wireInfoMark(markId, tipId) {
    var mark = document.getElementById(markId);
    var tip = document.getElementById(tipId);
    if (!mark || !tip) return;
    var HIDE_MS = 150, hideTimer = null, pinned = false;
    function clampInfoTip(t) { var r = t.getBoundingClientRect(); var M = 8; t.classList.toggle('info-tip--above', r.bottom > window.innerHeight - M); var r2 = t.getBoundingClientRect(); if (r2.left < M) t.style.transform = 'translateX(' + (M - r2.left) + 'px)'; else if (r2.right > window.innerWidth - M) t.style.transform = 'translateX(' + (window.innerWidth - M - r2.right) + 'px)'; else t.style.transform = ''; } function show() {
      clearTimeout(hideTimer);
      tip.hidden = false; clampInfoTip(tip);
      mark.setAttribute('aria-expanded', 'true');
    }
    function hide() {
      clearTimeout(hideTimer);
      hideTimer = setTimeout(function () {
        if (pinned) return;
        tip.hidden = true; tip.classList.remove('info-tip--above'); tip.style.transform = '';
        mark.setAttribute('aria-expanded', 'false');
      }, HIDE_MS);
    }
    function hideNow() {
      clearTimeout(hideTimer);
      pinned = false; tip.classList.remove('info-tip--above'); tip.style.transform = '';
      tip.hidden = true;
      mark.setAttribute('aria-expanded', 'false');
    }
    mark.addEventListener('mouseenter', show);
    mark.addEventListener('mouseleave', hide);
    mark.addEventListener('focus', show);
    mark.addEventListener('blur', hide);
    mark.addEventListener('click', function (e) {
      e.stopPropagation();
      if (!tip.hidden && pinned) { hideNow(); return; }
      pinned = true;
      show();
    });
    document.addEventListener('click', function (e) {
      if (!tip.hidden && !mark.contains(e.target) && !tip.contains(e.target)) hideNow();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !tip.hidden) hideNow();
    });
  }

  /* ── 페이지 라우팅 ──────────────────────────────────────── */
  /* build_pages.py가 홈 셸을 복사해 timeline/·market/ 등을 만든다.
     본문은 전부 같은 home.js가 그리므로, 경로를 보고 각 페이지에 맞는
     보기를 그린다. 홈은 오늘의 대조, 타임라인은 시간 순 흐름,
     마켓은 시세·지표, 마켓 아카이브는 장기 계열이다. */
  function pageKind() {
    var p = (location.pathname || '').replace(/\/+$/, '');
    var seg = p.split('/').filter(function (s) { return !!s; });
    var i = seg.indexOf('news');
    var rest = i >= 0 ? seg.slice(i + 1) : seg.slice(-2);
    if (rest.length === 1 && rest[0] === 'timeline') return 'timeline';
    if (rest.length === 1 && rest[0] === 'market') return 'market';
    if (rest.length === 2 && rest[0] === 'market' && rest[1] === 'archive') return 'market-archive';
    return 'home';
  }

  function setActiveNav(kind) {
    var map = { timeline: 'timeline/', market: 'market/', 'market-archive': 'market/' };
    var want = map[kind] || '';
    var links = document.querySelectorAll('header.top nav a[href]');
    Array.prototype.forEach.call(links, function (a) {
      var href = (a.getAttribute('href') || '').replace(/^(\.\.\/|\.\/)+/, '');
      var on = !!want && href === want;
      a.classList.toggle('on', on);
      if (on) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });
  }

  /* (i) 정보 마크 — freshInfoHTML과 같은 결. id는 접두사만 주면
     <id>Mark / <id>Tip 으로 만든다. */
  function infoMarkHTML(id, tip) {
    return '<span class="info-mark-wrap">' +
      '<button type="button" class="info-mark" id="' + attr(id) + 'Mark" aria-label="안내" aria-expanded="false">i</button>' +
      '<span class="info-tip" id="' + attr(id) + 'Tip" role="tooltip" hidden>' + esc(tip) + '</span></span>';
  }

  /* 스파크라인 — 값 배열을 polyline으로 그린다. */
  function sparkSVG(values, w, h) {
    var vs = (values || []).filter(function (v) { return typeof v === 'number' && isFinite(v); });
    if (vs.length < 2) return '';
    var min = Math.min.apply(null, vs), max = Math.max.apply(null, vs);
    var span = (max - min) || 1;
    var pts = vs.map(function (v, i) {
      var x = (i / (vs.length - 1)) * w;
      var y = h - 2 - ((v - min) / span) * (h - 4);
      return x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');
    return '<svg class="mk-spark" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none" aria-hidden="true"><polyline points="' + pts + '" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>';
  }

  /* 꼬리말 — 홈의 footHTML은 v4_home 데이터가 필요해서, 다른 보기에서는
     간략한 꼬리말을 쓴다. */
  function footSimpleHTML(date) {
    return '<div class="foot-top"><p class="foot-brand"><b>렛츠</b>뉴스<i>.</i>' +
      (date ? '<span>' + esc(String(date).slice(0, 10).replace(/-/g, '.')) + '</span>' : '') + '</p>' +
      '<p class="foot-fine"><a href="' + attr(BASE) + 'terms/">이용약관</a> · <a href="' + attr(BASE) + 'privacy/">개인정보처리방침</a> · <a href="https://pyw31337.github.io/lets/">렛츠 허브로 돌아가기</a></p></div>';
  }

  /* ── 타임라인 ───────────────────────────────────────────── */
  /* 오늘 이슈에 딸린 보도를 시각 순으로 늘어놓는다. 날짜 칩을 고르면
     그날 아카이브의 주요 이슈를 보여 준다. */
  function renderTimeline(d) {
    var main = document.getElementById('main');
    var date = (d && d.date) || '';
    var events = [];
    (d.issues || []).forEach(function (iss) {
      (iss.timeline || []).forEach(function (ev) {
        if (!ev || !ev.t) return;
        events.push({ t: ev.t, title: ev.title, url: ev.url, press: ev.press, issue: iss.title });
      });
    });
    events.sort(function (a, b) { return new Date(b.t) - new Date(a.t); });
    var groups = [], byDate = {};
    events.forEach(function (ev) {
      var day = String(ev.t).slice(0, 10);
      if (!byDate[day]) { byDate[day] = []; groups.push(day); }
      byDate[day].push(ev);
    });
    var feed = groups.map(function (day) {
      var items = byDate[day].map(function (ev) {
        var time = String(ev.t).slice(11, 16);
        var link = ev.url ? '<a href="' + attr(ev.url) + '" target="_blank" rel="noopener">' + esc(ev.title) + '</a>' : esc(ev.title);
        return '<li class="tl-ev"><span class="tl-time">' + esc(time) + '</span>' +
          '<span class="tl-dot" aria-hidden="true"></span>' +
          '<div><p class="tl-t">' + link + '</p>' +
          '<p class="tl-s">' + esc(ev.press || '') + ' · ' + esc(ev.issue || '') + '</p></div></li>';
      }).join('');
      var label = day.replace(/-/g, '.');
      return '<section class="tl-day"><h2 class="tl-date">' + esc(label) + ' <small>' + esc(relLabel(day)) + '</small></h2><ol class="tl-list">' + items + '</ol></section>';
    }).join('');
    if (!feed) feed = '<p class="tl-empty">오늘 시간 순으로 모은 보도가 아직 없습니다.</p>';

    var infoTip = '오늘 이슈에 딸린 보도를 시각 순으로 모았습니다. ' +
      '날짜를 고르면 그날의 주요 이슈를 볼 수 있습니다.' +
      (date ? ' 오늘 기준일 ' + String(date).slice(0, 10).replace(/-/g, '.') + '.' : '');
    main.innerHTML =
      '<div class="wrap data-fresh-row">' + infoMarkHTML('tlInfo', infoTip) + '</div>' +
      '<div class="wrap"><header class="page-head"><h1>타임라인</h1>' +
      '<p>오늘의 이슈가 시간 순으로 어떻게 흘렀는지 봅니다.</p></header>' +
      '<div class="tl-days" id="tlDays" role="group" aria-label="날짜 고르기"></div>' +
      '<div id="tlDayList"></div>' +
      '<div class="tl-feed">' + feed + '</div></div>';
    var foot = document.getElementById('foot');
    if (foot) foot.innerHTML = footSimpleHTML(date);
    document.title = '타임라인 · 렛츠뉴스';
    setActiveNav('timeline');
    wireInfoMark('tlInfoMark', 'tlInfoTip');
    renderDayList(d, null);
    loadDayStrip(d);
  }

  function renderDayList(dd, day) {
    var box = document.getElementById('tlDayList');
    if (!box) return;
    if (!dd || !(dd.issues || []).length) {
      box.innerHTML = '<p class="tl-empty">' + esc(day ? day + ' 자료를 불러오지 못했습니다.' : '오늘의 주요 이슈가 아직 없습니다.') + '</p>';
      return;
    }
    var label = String(dd.date || day || '').slice(0, 10).replace(/-/g, '.');
    var items = (dd.issues || []).slice(0, 10).map(function (iss, idx) {
      var link = iss.url ? '<a href="' + attr(iss.url) + '" target="_blank" rel="noopener">' + esc(iss.title) + '</a>' : esc(iss.title);
      return '<li><span class="tl-rank">' + (idx + 1) + '</span><div><p class="tl-t">' + link + '</p>' +
        '<p class="tl-s">' + esc(iss.press || '') + ' · 언급 ' + esc(iss.mentions || '') + '건</p></div></li>';
    }).join('');
    box.innerHTML = '<section class="tl-daylist"><h2>' + esc(label) + ' 주요 이슈</h2><ol class="tl-list">' + items + '</ol></section>';
  }

  function loadDayStrip(todayData) {
    var box = document.getElementById('tlDays');
    if (!box) return;
    var todayDate = (todayData && todayData.date) || '';
    getJSON(BASE + 'data/archive/index.json')
      .then(function (dates) {
        var list = (dates || []).slice(0, 14);
        if (!list.length) return;
        box.innerHTML = '<button type="button" class="tl-chip on" data-day="">오늘</button>' +
          list.filter(function (dt) { return dt !== todayDate; }).map(function (dt) {
            return '<button type="button" class="tl-chip" data-day="' + attr(dt) + '">' + esc(String(dt).slice(5).replace('-', '.')) + '</button>';
          }).join('');
        Array.prototype.forEach.call(box.querySelectorAll('.tl-chip'), function (btn) {
          btn.addEventListener('click', function () {
            Array.prototype.forEach.call(box.querySelectorAll('.tl-chip'), function (b) { b.classList.toggle('on', b === btn); });
            var day = btn.getAttribute('data-day');
            if (!day) { renderDayList(todayData, null); return; }
            getJSON(BASE + 'data/archive/' + day + '.json')
              .then(function (dd) { renderDayList(dd, day); })
              .catch(function () { renderDayList(null, day); });
          });
        });
      })
      .catch(function () { /* 날짜 목록이 없으면 칩을 두지 않는다 */ });
  }

  /* ── 마켓 ───────────────────────────────────────────────── */
  /* 오늘 수집 기준의 지수·환율·원자재와 시가총액 상위 종목, 경제 뉴스.
     장기 계열은 마켓 아카이브에서 본다. */
  function renderMarket(d) {
    var main = document.getElementById('main');
    var items = d.market || [];
    var byKind = function (k) { return items.filter(function (m) { return m.kind === k; }); };
    var idx = byKind('index'), fx = byKind('fx'), com = byKind('commodity');
    function rateText(m) {
      var r = (m.rate != null ? (Number(m.rate) > 0 ? '+' : '') + m.rate + '%' : '');
      return r;
    }
    function card(m) {
      var dir = m.dir === 'FALLING' ? 'down' : 'up';
      var sign = m.dir === 'FALLING' ? '▼' : '▲';
      return '<article class="mk-card"><p class="mk-name">' + esc(m.name) + '</p>' +
        '<p class="mk-price">' + esc(m.price) + '</p>' +
        '<p class="mk-rate ' + dir + '">' + esc(sign + ' ' + (m.diff || '') + ' (' + rateText(m) + ')') + '</p>' +
        sparkSVG(m.series, 220, 44) + '</article>';
    }
    function tile(m) {
      var dir = m.dir === 'FALLING' ? 'down' : 'up';
      var sign = m.dir === 'FALLING' ? '▼' : '▲';
      return '<div class="mk-tile"><p class="mk-name">' + esc(m.name) + '</p>' +
        '<p class="mk-price sm">' + esc(m.price) + '</p>' +
        '<p class="mk-rate ' + dir + '">' + esc(sign + ' ' + rateText(m)) + '</p></div>';
    }
    var stocks = (d.stocks || []).slice().sort(function (a, b) { return (b.cap || 0) - (a.cap || 0); }).slice(0, 10);
    var stockRows = stocks.map(function (s) {
      var dir = (s.rate || 0) < 0 ? 'down' : 'up';
      var rate = (s.rate != null ? (s.rate > 0 ? '+' : '') + s.rate + '%' : '');
      var link = s.url ? '<a href="' + attr(s.url) + '" target="_blank" rel="noopener">' + esc(s.name) + '</a>' : esc(s.name);
      return '<tr><td>' + link + '</td><td class="num">' + esc(s.price) + '</td>' +
        '<td class="num mk-rate ' + dir + '">' + esc(rate) + '</td>' +
        '<td class="num">' + esc(s.per != null ? s.per : '-') + '</td>' +
        '<td class="num">' + esc(s.pbr != null ? s.pbr : '-') + '</td></tr>';
    }).join('');
    var econ = ((d.sections || {}).경제 || []).slice(0, 8).map(function (a) {
      var t = a.time ? String(a.time).slice(11, 16) : '';
      var link = a.url ? '<a href="' + attr(a.url) + '" target="_blank" rel="noopener">' + esc(a.title) + '</a>' : esc(a.title);
      return '<li><span class="tl-time">' + esc(t) + '</span><div><p class="tl-t">' + link + '</p>' +
        '<p class="tl-s">' + esc(a.press || '') + '</p></div></li>';
    }).join('');
    var date = (d && d.date) || '';
    var infoTip = '지수·환율·원자재는 오늘 수집 기준이며, 시세는 지연될 수 있습니다. 투자 권유가 아닙니다.' +
      (date ? ' 오늘 기준일 ' + String(date).slice(0, 10).replace(/-/g, '.') + '.' : '');
    main.innerHTML =
      '<div class="wrap data-fresh-row">' + infoMarkHTML('mkInfo', infoTip) + '</div>' +
      '<div class="wrap"><header class="page-head"><h1>마켓</h1>' +
      '<p>오늘의 지수·환율·원자재와 시가총액 상위 종목을 한눈에 봅니다.</p></header>' +
      '<section class="sec" id="mk-idx"><div class="sh"><h2 class="sh-t">' + svg('chart') + ' 주요 지수</h2></div>' +
      '<div class="mk-grid">' + idx.map(card).join('') + '</div></section>' +
      '<section class="sec"><div class="sh"><h2 class="sh-t">' + svg('coin') + ' 환율 · 원자재</h2></div>' +
      '<div class="mk-tiles">' + fx.concat(com).map(tile).join('') + '</div></section>' +
      '<section class="sec"><div class="sh"><h2 class="sh-t">' + svg('basket') + ' 시가총액 상위 종목</h2></div>' +
      '<div class="tbl-w"><table class="tbl mk-tbl"><thead><tr><th scope="col">종목</th><th scope="col" class="num">현재가</th><th scope="col" class="num">등락률</th><th scope="col" class="num">PER</th><th scope="col" class="num">PBR</th></tr></thead><tbody>' + stockRows + '</tbody></table></div></section>' +
      '<section class="sec"><div class="sh"><h2 class="sh-t">' + svg('news') + ' 경제 뉴스</h2><div class="sh-a"><a class="sh-more" href="/news/market/archive/">마켓 아카이브' + svg('external') + '</a></div></div>' +
      '<ol class="tl-list mk-news">' + econ + '</ol></section></div>';
    var foot = document.getElementById('foot');
    if (foot) foot.innerHTML = footSimpleHTML(date);
    document.title = '마켓 · 렛츠뉴스';
    setActiveNav('market');
    wireInfoMark('mkInfoMark', 'mkInfoTip');
  }

  /* ── 마켓 아카이브 ──────────────────────────────────────── */
  /* market_detail.json(일별 종가)과 ecos_series.json(금리·물가 등)의
     장기 계열을 본다. */
  function renderMarketArchive(md, eco) {
    var main = document.getElementById('main');
    var items = (md && md.items) || {};
    var names = Object.keys(items);
    function mergedSeries(item) {
      /* long(2년 일별 종가)과 day(최근 60거래일)를 날짜 기준으로 합친다.
         겹치는 날짜는 day(최신 수집)를 우선한다. long이 없으면 day만 쓴다.
         day만으로는 90거래일을 못 채워 90일 변동률이 비고,
         day가 없는 원자재·금리·비트코인은 종가·스파크라인이 전부 비던 문제를 고친다. */
      var byDate = {};
      var lg = item.long || {};
      (lg.d || []).forEach(function (dt, i) {
        var v = Number((lg.c || [])[i]);
        if (dt && isFinite(v)) byDate[dt] = v;
      });
      var dy = item.day || {};
      (dy.d || []).forEach(function (dt, i) {
        var v = Number((dy.c || [])[i]);
        if (dt && isFinite(v)) byDate[dt] = v;
      });
      var dates = Object.keys(byDate).sort();
      return { dates: dates, closes: dates.map(function (dt) { return byDate[dt]; }) };
    }
    function changePct(closes, days) {
      if (!closes || closes.length <= days) return null;
      var now = closes[closes.length - 1], prev = closes[closes.length - 1 - days];
      if (!prev) return null;
      return ((now - prev) / prev) * 100;
    }
    function pct(v) { return v == null ? '-' : (v > 0 ? '+' : '') + v.toFixed(2) + '%'; }
    var rows = names.map(function (name) {
      var ser = mergedSeries(items[name]);
      var closes = ser.closes;
      var dates = ser.dates;
      var last = closes.length ? closes[closes.length - 1] : null;
      var lastDate = dates.length ? dates[dates.length - 1] : '';
      var c30 = changePct(closes, 30);
      var c90 = changePct(closes, 90);
      return '<article class="mk-card"><div class="mka-top"><p class="mk-name">' + esc(name) + '</p>' +
        '<p class="mk-price">' + (last != null ? esc(Number(last).toLocaleString('ko-KR')) : '-') + '</p>' +
        '<p class="mka-sub">' + esc(lastDate) + ' 종가</p></div>' +
        sparkSVG(closes.slice(-90), 220, 44) +
        '<p class="mka-chg"><span>30일 <b class="' + (c30 != null && c30 < 0 ? 'down' : 'up') + '">' + pct(c30) + '</b></span>' +
        '<span>90일 <b class="' + (c90 != null && c90 < 0 ? 'down' : 'up') + '">' + pct(c90) + '</b></span></p></article>';
    }).join('');
    var ecoRows = '';
    if (eco && eco.series) {
      ecoRows = Object.keys(eco.series).map(function (k) {
        var s = eco.series[k];
        var pts = s.data || [];
        var last = pts.length ? pts[pts.length - 1] : null;
        if (!last) return '';
        return '<tr><td>' + esc(s.name || k) + '</td><td class="num">' + esc(last[1]) + '</td>' +
          '<td>' + esc(s.unit || '') + '</td><td class="num">' + esc(last[0]) + '</td></tr>';
      }).join('');
    }
    var upd = (md && md.updated) || (eco && eco.updated) || '';
    var infoTip = '장기 흐름은 일별 종가 기준입니다. 계열 마지막 갱신 ' +
      (upd ? String(upd).slice(0, 10).replace(/-/g, '.') + '.' : '확인할 수 없습니다.') +
      ' 투자 권유가 아닙니다.';
    main.innerHTML =
      '<div class="wrap data-fresh-row">' + infoMarkHTML('mkaInfo', infoTip) + '</div>' +
      '<div class="wrap"><header class="page-head"><h1>마켓 아카이브</h1>' +
      '<p>지수·환율·원자재·금리의 긴 흐름을 종가 기준으로 봅니다.</p>' +
      '<p><a class="sh-more" href="../">← 마켓으로 돌아가기</a></p></header>' +
      '<section class="sec"><div class="sh"><h2 class="sh-t">' + svg('chart') + ' 계열별 장기 흐름</h2></div>' +
      '<div class="mk-grid">' + rows + '</div></section>' +
      (ecoRows ? '<section class="sec"><div class="sh"><h2 class="sh-t">' + svg('scale') + ' 주요 경제 지표</h2></div>' +
      '<div class="tbl-w"><table class="tbl mk-tbl"><thead><tr><th scope="col">지표</th><th scope="col" class="num">최근 값</th><th scope="col">단위</th><th scope="col" class="num">기준</th></tr></thead><tbody>' + ecoRows + '</tbody></table></div></section>' : '') +
      '</div>';
    var foot = document.getElementById('foot');
    if (foot) foot.innerHTML = footSimpleHTML('');
    document.title = '마켓 아카이브 · 렛츠뉴스';
    setActiveNav('market-archive');
    wireInfoMark('mkaInfoMark', 'mkaInfoTip');
  }

  /* ── 오늘의 TOP 이슈 ──────────────────────────────────── */
  /* 홈 첫 화면이 단일 이슈 딥다이브 하나로 고정되지 않게, 히어로 위에
     오늘 이슈 상위 3개와 전체 타임라인 진입을 둔다. 순서는
     data/today.json의 issues 배열 앞 3개(타임라인 '오늘 주요 이슈'와 같은
     순서)이며 새 수집은 없다. 제목 링크는 build_pages.py가 today.json의
     모든 이슈에 대해 만드는 사이트 내 이슈 페이지(/news/issue/<id>/)를
     우선하고, id가 없을 때만 원문 URL(새 탭)로 간다. */
  function top3SectionHTML() {
    var tip = '오늘의 이슈 중 상위에 오른 3개입니다. 제목을 누르면 해당 이슈 페이지로 이동하고, ' +
      '전체 타임라인에서는 오늘의 흐름을 시간 순으로 볼 수 있습니다.';
    return '<section class="sec top3" id="top3" aria-label="오늘의 TOP 이슈">' +
      '<div class="wrap"><div class="sh"><h2 class="sh-t">' + svg('news') +
      ' 오늘의 TOP 이슈 <span class="sh-n">3개</span></h2>' +
      '<div class="sh-a">' + infoMarkHTML('top3Info', tip) +
      '<a class="sh-more top3-all" href="/news/timeline/">전체 타임라인 보기' + svg('external') + '</a></div></div>' +
      '<div class="top3-grid" id="top3Grid"><p class="tl-empty">오늘의 이슈를 불러오는 중…</p></div>' +
      '<p class="top3-deep"><a href="#deepdive">오늘의 딥다이브 보기 ↓</a></p>' +
      '</div></section>';
  }

  function top3CardHTML(iss, rank) {
    var inSite = !!iss.id;
    var href = inSite ? '/news/issue/' + encodeURIComponent(iss.id) + '/'
      : (iss.url || '/news/timeline/');
    var ext = !inSite && !!iss.url;
    var title = ext
      ? '<a class="top3-t" href="' + attr(href) + '" target="_blank" rel="noopener">' + esc(iss.title) + svg('external') + '</a>'
      : '<a class="top3-t" href="' + attr(href) + '">' + esc(iss.title) + '</a>';
    var meta = [iss.press, iss.mentions != null ? '언급 ' + iss.mentions + '건' : '',
      iss.presses != null ? '언론사 ' + iss.presses + '곳' : '']
      .filter(function (x) { return !!x; }).join(' · ');
    var latest = null;
    (iss.timeline || []).forEach(function (ev) {
      if (ev && ev.t && (!latest || ev.t > latest.t)) latest = ev;
    });
    var latestHTML = '';
    if (latest) {
      var when = String(latest.t).slice(11, 16);
      var lt = latest.url
        ? '<a href="' + attr(latest.url) + '" target="_blank" rel="noopener">' + esc(latest.title || '') + '</a>'
        : esc(latest.title || '');
      latestHTML = '<p class="top3-latest"><b>최근 ' + esc(when) + '</b> ' + lt + '</p>';
    }
    return '<article class="top3-card"><span class="top3-rank" aria-label="' + rank + '위">' + rank + '</span>' +
      title +
      (meta ? '<p class="top3-m">' + esc(meta) + '</p>' : '') +
      latestHTML + '</article>';
  }

  function loadTopIssues() {
    var box = document.getElementById('top3Grid');
    if (!box) return;
    getJSON(BASE + 'data/today.json?ts=' + Date.now(), { cache: 'no-store' })
      .then(function (d) {
        var issues = (d && d.issues) || [];
        if (!issues.length) {
          box.innerHTML = '<p class="tl-empty">오늘의 이슈를 아직 모으지 못했습니다. 전체 타임라인에서 확인해 주세요.</p>';
          return;
        }
        box.innerHTML = issues.slice(0, 3).map(function (iss, i) {
          return top3CardHTML(iss, i + 1);
        }).join('');
      })
      .catch(function () {
        box.innerHTML = '<p class="tl-empty">오늘의 이슈를 불러오지 못했습니다. 전체 타임라인에서 확인해 주세요.</p>';
      });
  }

  /* ── 렌더 ─────────────────────────────────────────────── */
  function render(d) {
    var main = document.getElementById('main');
    var counts = d.counts || {};
    var toc = [];
    if (counts.flip) toc.push({ id: 'flip', icon: 'swap', label: '말 바꾸기', count: counts.flip, on: true });
    if (d.frames) toc.push({ id: 'frames', icon: 'news', label: '프레임 대조', count: counts.presses || '', on: !toc.length });
    if (d.tracked && d.tracked.count) toc.push({ id: 'follow', icon: 'search', label: '끝까지 추적', count: d.tracked.count });
    if (d.money && d.money.length) toc.push({ id: 'money', icon: 'won', label: '내 생활 번역', count: d.money.length });

    var sections = flipHTML(d, counts) +
      framesHTML(d.frames, counts.presses || 0) +
      followHTML(d.tracked, d.upcoming) +
      moneyHTML(d, counts.money || 0);
    if (!toc.length) {
      /* 대조할 섹션이 하나도 없을 때: 비어 있는 이유와 다음 행동을 밝힌다. */
      sections = '<div class="wrap" role="status" style="box-sizing:border-box;padding:32px 20px;text-align:center">' +
        '<p style="font-size:15px;font-weight:700;color:var(--c-ink)">오늘 표시할 대조 자료가 아직 없습니다</p>' +
        '<p style="margin-top:8px;font-size:14px;color:var(--c-ink-2)">오늘 수집된 말 바꾸기·프레임 대조·추적 자료가 없습니다. 수집이 끝나면 여기에 표시됩니다.</p>' +
        '<p style="margin-top:12px;font-size:13px"><a href="v2/live/" style="color:var(--c-accent)">실시간 기사 보기</a></p></div>';
    }
    main.innerHTML =
      freshInfoHTML(d) +
      top3SectionHTML() +
      heroHTML(d.hero, d.steps) +
      '<div class="wrap"><div class="body">' + tocHTML(toc) + '<div>' +
        sections +
      '</div></div></div>';

    var foot = document.getElementById('foot');
    if (foot) foot.innerHTML = footHTML(d);
    document.title = (d.hero && d.hero.title ? d.hero.title.join(' ') : '오늘의 이슈') + ' · 렛츠뉴스';

    initInteractions(toc);
    refreshTimes();
    wireInfoMark('freshInfoMark', 'freshInfoTip');
    wireInfoMark('top3InfoMark', 'top3InfoTip');
    loadTopIssues();
  }

  /* ── 상호작용 ─────────────────────────────────────────── */
  var clockTimer = null;
  function initInteractions(toc) {
    var links = Array.prototype.slice.call(document.querySelectorAll('.toc-i'));
    var secs = toc.map(function (t) { return document.getElementById(t.id); }).filter(Boolean);

    function setActive(id) {
      links.forEach(function (a) {
        var on = a.dataset.target === id;
        a.classList.toggle('is-on', on);
        if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
      });
    }
    var ticking = false;
    function onScroll() {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(function () {
        var y = window.scrollY + 140, current = secs.length ? secs[0].id : '';
        secs.forEach(function (s) { if (s.offsetTop <= y) current = s.id; });
        setActive(current);
        ticking = false;
      });
    }
    document.addEventListener('scroll', onScroll, { passive: true });
    onScroll();

    links.forEach(function (a) {
      a.addEventListener('click', function () {
        var bar = a.closest('.toc--bar');
        if (bar && bar.scrollWidth > bar.clientWidth) {
          bar.scrollTo({ left: Math.max(0, a.offsetLeft - 16), behavior: 'smooth' });
        }
      });
    });

    var buttons = Array.prototype.slice.call(document.querySelectorAll('.seg-i[data-stage]'));
    var lanes = Array.prototype.slice.call(document.querySelectorAll('.lane[data-lane]'));
    buttons.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var stage = btn.dataset.stage;
        buttons.forEach(function (b) {
          var on = b === btn;
          b.classList.toggle('is-on', on);
          b.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        lanes.forEach(function (lane) {
          lane.hidden = stage !== 'all' && lane.dataset.lane !== stage;
        });
      });
    });

    // 말 바꾸기 — 주체(인물·언론사·단체)별로 카드를 거른다.
    var flipSec = document.getElementById('flip');
    if (flipSec) {
      var fchips = Array.prototype.slice.call(flipSec.querySelectorAll('.fchip'));
      fchips.forEach(function (b) {
        b.addEventListener('click', function () {
          var f = b.dataset.f;
          flipSec.setAttribute('data-filter', f);
          fchips.forEach(function (x) {
            var on = x === b;
            x.classList.toggle('on', on);
            x.setAttribute('aria-pressed', on ? 'true' : 'false');
          });
        });
      });
    }

    // 자정·캐시된 화면: 10분마다 상대 시간 다시 계산
    if (clockTimer) clearInterval(clockTimer);
    clockTimer = setInterval(refreshTimes, 600000);
  }

  function refreshTimes() {
    document.querySelectorAll('[data-elapsed]').forEach(function (el) {
      var from = parse(el.dataset.elapsed);
      var until = el.dataset.until ? parse(el.dataset.until) : today();
      if (from && until) el.textContent = elapsedText(from, until);
    });
    document.querySelectorAll('[data-dday]').forEach(function (el) {
      el.textContent = el.dataset.ddayMode === 'D' ? ddayShort(el.dataset.dday) : dday(el.dataset.dday);
    });
    document.querySelectorAll('[data-rel]').forEach(function (el) {
      el.textContent = relLabel(el.dataset.rel);
    });
    document.querySelectorAll('[data-timeago]').forEach(function (el) {
      el.textContent = timeAgo(el.dataset.timeago);
    });
    document.querySelectorAll('[data-age]').forEach(function (el) {
      var a = ageLabel(el.dataset.age);
      el.textContent = a.n;
      var unit = el.parentElement && el.parentElement.querySelector('[data-age-unit]');
      if (unit) unit.textContent = a.unit;
    });
    document.querySelectorAll('[data-last]').forEach(function (el) {
      var last = lastLabel(el.dataset.last);
      var p = el.closest('.age-last');
      el.textContent = last.text;
      if (p) {
        p.classList.toggle('is-today', last.today);
        var use = p.querySelector('use');
        if (use) use.setAttribute('href', last.quiet ? '#i-mute' : '#i-eye');
      }
    });
  }

  /* ── 시작 ─────────────────────────────────────────────── */
  function fail(msg) {
    var main = document.getElementById('main');
    if (!main) return;
    var last = '';
    try { last = localStorage.getItem('news.lastData') || ''; } catch (e) { /* ignore */ }
    var offline = typeof navigator !== 'undefined' && navigator.onLine === false;
    main.innerHTML = '<div class="wrap" role="alert" style="box-sizing:border-box;padding:80px 20px;text-align:center;word-break:keep-all">' +
      '<p style="font-size:16px;font-weight:700;color:var(--c-ink)">' + esc(msg) + '</p>' +
      '<p style="margin-top:8px;font-size:14px;color:var(--c-ink-2)">' + (offline ? '인터넷 연결이 끊겨 있습니다. 연결을 확인한 뒤 다시 시도해 주세요.' : '일시적인 네트워크 문제일 수 있습니다. 잠시 후 다시 시도해 주세요.') + '</p>' +
      (last ? '<p style="margin-top:6px;font-size:13px;color:var(--c-ink-3,var(--c-ink-2))">마지막으로 확인된 판: ' + esc(last.replace(/-/g, '.')) + '</p>' : '') +
      '<p style="margin-top:18px"><button type="button" id="homeRetry" style="min-height:44px;padding:0 22px;border-radius:999px;border:0;background:var(--c-accent);color:#fff;font:inherit;font-weight:700;cursor:pointer">다시 시도</button></p>' +
      '<p style="margin-top:12px;font-size:13px"><a href="v2/live/" style="color:var(--c-accent)">실시간 기사 보기</a></p></div>';
    var b = document.getElementById('homeRetry');
    if (b) b.addEventListener('click', function () {
      main.innerHTML = '<div class="wrap" role="status" style="padding:80px 20px;text-align:center;color:var(--c-ink-2)">다시 불러오는 중…</div>';
      start();
    });
  }

  /* 12초 제한 — 응답이 없으면 끝나지 않는 로딩 대신 오류 화면으로 */
  function getJSON(url, opts) {
    var ac = typeof AbortController === 'function' ? new AbortController() : null;
    var t = ac ? setTimeout(function () { ac.abort(); }, 12000) : 0;
    var o = opts || {};
    if (ac) o.signal = ac.signal;
    return fetch(url, o)
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (d) { clearTimeout(t); return d; }, function (e) { clearTimeout(t); throw e; });
  }
  function ok(d) {
    if (!d || !d.counts) throw new Error('empty');
    try { if (d.date) localStorage.setItem('news.lastData', d.date); } catch (e) { /* ignore */ }
    render(d);
  }

  function start() {
    var kind = pageKind();
    setActiveNav(kind);
    if (kind === 'timeline') {
      getJSON(BASE + 'data/today.json?ts=' + Date.now(), { cache: 'no-store' })
        .then(function (d) { renderTimeline(d); })
        .catch(function () { fail('타임라인을 불러오지 못했습니다'); });
      return;
    }
    if (kind === 'market') {
      getJSON(BASE + 'data/today.json?ts=' + Date.now(), { cache: 'no-store' })
        .then(function (d) { renderMarket(d); })
        .catch(function () { fail('마켓 화면을 불러오지 못했습니다'); });
      return;
    }
    if (kind === 'market-archive') {
      Promise.all([
        getJSON(BASE + 'data/market_detail.json').catch(function () { return null; }),
        getJSON(BASE + 'data/ecos_series.json').catch(function () { return null; })
      ]).then(function (r) { renderMarketArchive(r[0], r[1]); })
        .catch(function () { fail('마켓 아카이브를 불러오지 못했습니다'); });
      return;
    }
    var url = BASE + 'data/v4_home.json?ts=' + Date.now();
    getJSON(url, { cache: 'no-store' })
      .then(ok)
      .catch(function () {
        // 한 번은 캐시된 판본으로 시도한다(방금 배포가 반영되기 전 등)
        getJSON(BASE + 'data/v4_home.json')
          .then(ok)
          .catch(function () { fail('오늘 화면을 불러오지 못했습니다'); });
      });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();

