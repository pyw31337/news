/* 렛츠뉴스 — 법 위반 처벌 사례·사건 (/news/lawcases/)
   원장: /news/data/law_cases.json (렛츠뉴스·렛츠로·렛츠에셋 공통)
   화면은 원장에 있는 그대로만 그린다 — 없는 사건을 만들지 않는다. */
(function () {
  'use strict';
  var PAGE = 12, FIRST = 3;
  var root = document.getElementById('lcList');
  if (!root) return;
  var $q = document.getElementById('lcQ');
  var $cats = document.getElementById('lcCats');
  var $empty = document.getElementById('lcEmpty');
  var $more = document.getElementById('lcMore');

  var S = { doc: null, laws: [], q: '', cat: '', shown: PAGE, open: {}, photos: [] };

  function esc(v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function md(iso) { return iso ? iso.slice(0, 10).replace(/-/g, '.') : ''; }
  function rel(iso) {
    if (!iso) return '';
    var d = new Date(iso + 'T00:00:00+09:00'); if (isNaN(d)) return md(iso);
    var days = Math.floor((Date.now() - d.getTime()) / 86400000);
    if (days <= 0) return '오늘'; if (days === 1) return '어제'; if (days < 7) return days + '일 전';
    if (days < 31) return Math.floor(days / 7) + '주 전';
    return md(iso);
  }
  var KIND_CLS = { '판결·처벌': '', '행정처분': 'k4', '수사·단속': 'k2', '위반 사건': 'k3' };

  function caseNode(c) {
    var meta = '<span class="lc-kind ' + (KIND_CLS[c.kind] || 'k3') + '">' + esc(c.kind || '사건') + '</span>';
    if (c.penalty) meta += '<b class="lc-pen">' + esc(c.penalty) + '</b>';
    if (c.press) meta += '<span>' + esc(c.press) + '</span>';
    if (c.date) meta += '<span>' + esc(rel(c.date)) + '</span>';
    var more = '';
    var alt = (c.more || []).filter(function (m) { return m && m.url; }).slice(0, 3);
    if (alt.length) {
      more = '<p class="lc-also">같은 사건' + alt.map(function (m) {
        return '<a href="' + esc(m.url) + '" target="_blank" rel="noopener">' + esc(m.press || '보도') + '</a>';
      }).join('') + '</p>';
    }
    return '<li class="lc-case' + (c._hide ? ' hide' : '') + '">' +
      '<a class="lc-t" href="' + esc(c.url) + '" target="_blank" rel="noopener">' + esc(c.title) + '</a>' +
      '<div class="lc-meta">' + meta + '</div>' +
      (c.snippet ? '<p class="lc-snip">' + esc(c.snippet) + '</p>' : '') + more + '</li>';
  }

  function icon(name) { var map = { '선거·정치': 'i-vote', '정치·선거': 'i-vote', 'IT·지식재산': 'i-doc', '보건·의료': 'i-heart', '세제': 'i-chart', '기타 부동산': 'i-chart', '노동·산업': 'i-hardhat', '경제·금융': 'i-chart', '의료·보건': 'i-heart', '식품·환경': 'i-leaf', '교통·안전': 'i-car', '형사·치안': 'i-shield', '판결': 'i-gavel', '기소·구속': 'i-lock', '수사·단속': 'i-search', '행정처분': 'i-doc' }; return '<svg class="ic" aria-hidden="true"><use href="#' + (map[name] || 'i-scale') + '"/></svg>'; }
  function photoFor(law) { var words = [String(law.law || '').replace(/법$/, '')].concat((law.cases || []).slice(0, 3).map(function (c) { return c.title || ''; })); var toks = words.join(' ').match(/[가-힣]{3,}/g) || []; for (var i = 0; i < S.photos.length; i++) { var g = S.photos[i]; if (toks.some(function (w) { return g.hay.indexOf(w) >= 0; })) return g.img; } return ''; }
  function visual(law) { var img = photoFor(law), n = (law.cases || []).length; return '<div class="lc-visual' + (img ? '' : ' art') + '">' + (img ? '<img src="' + esc(img) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.parentNode.classList.add(&quot;art&quot;);this.remove()">' : '') + '<span class="lc-visual-ic">' + icon(law.re_category) + '</span><span class="lc-visual-n">사례 ' + n + '건</span></div>'; }
  function drawStats() { var el = document.getElementById('lcStats'); if (!el) return; var cases = S.laws.reduce(function (a, l) { return a + (l.cases || []).length; }, 0); var today = S.laws.reduce(function (a, l) { return a + (l.cases || []).filter(function (c) { return rel(c.date) === '오늘'; }).length; }, 0); var cats = {}; S.laws.forEach(function (l) { if (l.re_category) cats[l.re_category] = 1; }); el.innerHTML = [['i-scale', S.laws.length, '개 법'], ['i-gavel', cases, '건 처벌 사례'], ['i-clock', today, '건 오늘 보도'], ['i-tag', Object.keys(cats).length, '개 분야']].map(function (x) { return '<div class="lc-stat"><span class="lc-stat-ic"><svg class="ic" aria-hidden="true"><use href="#' + x[0] + '"/></svg></span><b class="num">' + x[1].toLocaleString('ko-KR') + '</b><span>' + x[2] + '</span></div>'; }).join(''); }
  function lawNode(law) {
    var cases = law.cases || [];
    var shown = S.open[law.law] ? cases.length : Math.min(FIRST, cases.length);
    var links = law.links || {};
    var primary = law.source === 'supplement'
      ? '<a href="' + esc(links.statutes || '') + '" target="_blank" rel="noopener">법령 원문</a>'
      : '<a href="' + esc(links.bills || '') + '" target="_blank" rel="noopener">법안 원장</a>';
    var sub = primary + '<span class="dot"></span>' +
      '<a href="' + esc(links.cases || '') + '" target="_blank" rel="noopener">판례</a>';
    var rb = (law.recent_bills || [])[0];
    if (rb && rb.name) {
      var bits = [];
      if (rb.propose_dt) bits.push(md(rb.propose_dt) + ' 발의');
      if (rb.proc_result) bits.push(rb.proc_result);
      if (rb.prom_dt) bits.push(md(rb.prom_dt) + ' 공포');
      var txt = rb.name + (bits.length ? ' · ' + bits.join(' · ') : '');
      sub += '<span class="dot"></span>' + (rb.link
        ? '<a class="lc-bill" href="' + esc(rb.link) + '" target="_blank" rel="noopener" title="' + esc(txt) + '">최근 법안 ' + esc(txt) + '</a>'
        : '<span class="lc-bill">최근 법안 ' + esc(txt) + '</span>');
    }
    var list = cases.slice(0, shown).map(function (c) { return caseNode(c); }).join('');
    var rest = cases.length - shown;
    var toggle = '';
    if (cases.length > FIRST) {
      toggle = '<button class="lc-toggle" type="button" data-law="' + esc(law.law) + '" aria-expanded="' +
        (S.open[law.law] ? 'true' : 'false') + '">' +
        (S.open[law.law] ? '접기' : '사례 ' + rest + '건 더') +
        '<svg class="ic" aria-hidden="true"><use href="#i-chev"/></svg></button>';
    }
    return '<article class="lc-law" data-law="' + esc(law.law) + '">' + visual(law) +
      '<div class="lc-law-h"><h2><a href="' + esc(links.cases || links.bills || '#') + '" target="_blank" rel="noopener">' +
      esc(law.law) + '</a></h2>' +
      (law.re_category ? '<span class="lc-pill">' + esc(law.re_category) + '</span>' : '') +
      (law.latest ? '<span class="lc-when">' + esc(rel(law.latest)) + '</span>' : '') + '</div>' +
      '<div class="lc-sub">' + sub + '</div>' +
      '<ul class="lc-cases">' + list + '</ul>' + toggle +
      '</article>';
  }

  function filtered() {
    var q = S.q.toLowerCase();
    return S.laws.filter(function (l) {
      if (S.cat && l.re_category !== S.cat) return false;
      if (!q) return true;
      if ((l.law || '').toLowerCase().indexOf(q) >= 0) return true;
      return (l.cases || []).some(function (c) {
        return ((c.title || '') + ' ' + (c.snippet || '')).toLowerCase().indexOf(q) >= 0;
      });
    });
  }

  function draw() {
    var rows = filtered();
    if (!rows.length) {
      root.innerHTML = '';
      $more.hidden = true;
      $empty.hidden = false;
      var what = S.q || S.cat || '';
      $empty.innerHTML = '<b>' + (what ? '‘' + esc(what) + '’' : '조건에 맞는') + ' 처벌 사례를 아직 찾지 못했습니다</b>' +
        '<p>이 법의 사건 기사가 아직 원장에 없을 수 있습니다. 법안과 판례는 렛츠로에서 바로 볼 수 있습니다.</p>' +
        '<a href="https://pyw31337.github.io/law/bills.html' + (S.q ? '?q=' + encodeURIComponent(S.q) : '') +
        '" target="_blank" rel="noopener">렛츠로에서 ‘' + esc(S.q || '법안') + '’ 찾기 →</a>';
      return;
    }
    $empty.hidden = true;
    var page = rows.slice(0, S.shown);
    root.innerHTML = page.map(lawNode).join('');
    $more.hidden = rows.length <= S.shown;
    $more.textContent = '더 보기 (' + (rows.length - S.shown) + ')';
  }

  function chips() {
    var cats = [];
    S.laws.forEach(function (l) { if (l.re_category && cats.indexOf(l.re_category) < 0) cats.push(l.re_category); });
    cats.sort();
    $cats.innerHTML = ['전체'].concat(cats).map(function (c) {
      var v = c === '전체' ? '' : c;
      return '<button class="lc-cat-btn" type="button" data-cat="' + esc(v) + '" aria-pressed="' +
        ((S.cat === v) ? 'true' : 'false') + '">' + esc(c) + '</button>';
    }).join('');
  }

  function boot(doc) {
    S.doc = doc;
    S.laws = (doc.laws || []).slice().sort(function (a, b) {
      return String(b.latest || '').localeCompare(String(a.latest || '')) ||
        (b.cases || []).length - (a.cases || []).length;
    });
    chips(); drawStats();
    fetch('../data/v4_home.json', { cache: 'no-cache' }).then(function (r) { return r.json(); }).then(function (h) { S.photos = ((h.story_groups || {}).groups || []).map(function (g) { var img = g.image || g.img || ((g.items || []).filter(function (x) { return x.image || x.img; })[0] || {}).image || ((g.items || []).filter(function (x) { return x.image || x.img; })[0] || {}).img || ''; return { img: img, hay: (g.title || '') + ' ' + (g.items || []).map(function (x) { return x.title || ''; }).join(' ') }; }).filter(function (g) { return g.img; }); draw(); }).catch(function () {});
    draw();
    if (window.NBStore && window.NBStore.setActive) window.NBStore.setActive('lawcases');
  }

  $q.addEventListener('input', function () {
    S.q = $q.value.trim(); S.shown = PAGE; draw();
  });
  $cats.addEventListener('click', function (e) {
    var b = e.target.closest('[data-cat]'); if (!b) return;
    S.cat = b.dataset.cat; S.shown = PAGE;
    Array.prototype.forEach.call($cats.querySelectorAll('[data-cat]'), function (x) {
      x.setAttribute('aria-pressed', String(x === b));
    });
    draw();
  });
  root.addEventListener('click', function (e) {
    var t = e.target.closest('.lc-toggle'); if (!t) return;
    var law = t.dataset.law;
    S.open[law] = !S.open[law]; draw();
    var again = root.querySelector('.lc-toggle[data-law="' + law.replace(/"/g, '\\"') + '"]');
    if (again) again.focus();
  });
  $more.addEventListener('click', function () { S.shown += PAGE; draw(); });

  var url = '../data/law_cases.json?v=' + (new Date().toISOString().slice(0, 13).replace(/\D/g, ''));
  fetch(url, { cache: 'no-cache' })
    .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
    .then(boot)
    .catch(function (err) {
      root.innerHTML = '';
      $empty.hidden = false;
      $empty.innerHTML = '<b>원장을 불러오지 못했습니다</b><p>잠시 뒤 새로고침해 주세요. (' + esc(err.message || '연결 오류') + ')</p>';
    });
})();
