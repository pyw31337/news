/* 렛츠뉴스 — 법률 (/news/lawcases/)
   원장: /news/data/law_cases.json (렛츠뉴스·렛츠로·렛츠에셋 공통)
   화면은 원장에 있는 그대로만 그린다 — 없는 사건을 만들지 않는다.
   보기 두 가지: ‘최신 사건’(날짜별 피드) · ‘법별로 보기’(법마다 카드, 눌러서 펼침). */
(function () {
  'use strict';
  var PAGE = 30, LAW_PAGE = 18;
  var root = document.getElementById('lcList');
  if (!root) return;
  var $q = document.getElementById('lcQ');
  var $cats = document.getElementById('lcCats');
  var $kinds = document.getElementById('lcKinds');
  var $empty = document.getElementById('lcEmpty');
  var $more = document.getElementById('lcMore');
  var $stats = document.getElementById('lcStats');
  var $seg = document.querySelector('.lc-seg');

  var S = { laws: [], cases: [], q: '', cat: '', kind: '', view: 'feed', shown: PAGE, open: {} };
  var KIND_CLS = { '판결·처벌': 'k1', '행정처분': 'k4', '수사·단속': 'k2', '위반 사건': 'k3' };
  var KIND_ORDER = ['판결·처벌', '행정처분', '수사·단속', '위반 사건'];
  var DOW = ['일', '월', '화', '수', '목', '금', '토'];

  function esc(v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  /* LDS §27: 2026.12.17 (수) */
  function fd(iso) {
    if (!iso) return '';
    var d = new Date(iso.slice(0, 10) + 'T12:00:00+09:00'); if (isNaN(d)) return iso.slice(0, 10);
    return iso.slice(0, 10).replace(/-/g, '.') + ' (' + DOW[d.getUTCDay()] + ')';
  }
  function days(iso) {
    var d = new Date(iso + 'T00:00:00+09:00'); if (isNaN(d)) return 999;
    return Math.floor((Date.now() - d.getTime()) / 86400000);
  }
  function dayLabel(iso) {
    var n = days(iso);
    return (n <= 0 ? '오늘' : n === 1 ? '어제' : '') ;
  }
  function norm(s) { return String(s || '').toLowerCase(); }

  /* ── 사건 한 줄 ── */
  function caseRow(c, withLaw) {
    var tags = '<span class="lc-kind ' + (KIND_CLS[c.kind] || 'k3') + '">' + esc(c.kind || '사건') + '</span>';
    if (withLaw) tags += '<button class="lc-law-chip" type="button" data-law="' + esc(c.law) + '">' + esc(c.law) + '</button>';
    var also = (c.more || []).filter(function (m) { return m && m.url; }).slice(0, 3);
    return '<li class="lc-case"><div class="lc-tags">' + tags + '</div>' +
      '<a class="lc-t" href="' + esc(c.url) + '" target="_blank" rel="noopener">' + esc(c.title) + '</a>' +
      (c.penalty ? '<p class="lc-pen"><span>처분</span>' + esc(c.penalty) + '</p>' : '') +
      (c.snippet ? '<p class="lc-snip">' + esc(c.snippet) + '</p>' : '') +
      '<p class="lc-by">' + (c.press ? esc(c.press) : '') +
      (also.length ? '<span class="lc-also">같은 사건 ' + also.map(function (m) {
        return '<a href="' + esc(m.url) + '" target="_blank" rel="noopener">' + esc(m.press || '보도') + '</a>';
      }).join('') + '</span>' : '') + '</p></li>';
  }

  /* ── 필터 ── */
  function match(c) {
    if (S.cat && c.cat !== S.cat) return false;
    if (S.kind && c.kind !== S.kind) return false;
    if (S.q) {
      var q = norm(S.q);
      if (norm(c.law).indexOf(q) < 0 && norm(c.title + ' ' + (c.snippet || '')).indexOf(q) < 0) return false;
    }
    return true;
  }

  /* ── 최신 사건 피드 ── */
  function drawFeed() {
    var rows = S.cases.filter(match);
    if (!rows.length) return emptyMsg();
    $empty.hidden = true;
    var page = rows.slice(0, S.shown), html = '', cur = '';
    page.forEach(function (c) {
      var d = (c.date || '').slice(0, 10);
      if (d !== cur) {
        if (cur !== '' || html) html += '</ul></section>';
        cur = d;
        var lb = dayLabel(d);
        html += '<section class="lc-day"><h2 class="lc-day-h">' + (lb ? '<b>' + lb + '</b>' : '') + '<span>' + esc(d ? fd(d) : '날짜 미상') + '</span></h2><ul class="lc-cases">';
      }
      html += caseRow(c, true);
    });
    root.className = 'lc-list feed';
    root.innerHTML = html + '</ul></section>';
    $more.hidden = rows.length <= S.shown;
    $more.textContent = '더 보기 (' + (rows.length - S.shown) + ')';
  }

  /* ── 법별 카드 ── */
  function lawNode(law) {
    var all = law.cases || [], cs = all.filter(match);
    var links = law.links || {};
    var primary = law.source === 'supplement'
      ? '<a href="' + esc(links.statutes || '') + '" target="_blank" rel="noopener">법령 원문</a>'
      : '<a href="' + esc(links.bills || '') + '" target="_blank" rel="noopener">법안 원장</a>';
    var open = !!S.open[law.law];
    var kinds = {};
    cs.forEach(function (c) { kinds[c.kind] = (kinds[c.kind] || 0) + 1; });
    var kt = KIND_ORDER.filter(function (k) { return kinds[k]; }).map(function (k) {
      return '<span class="lc-kind ' + KIND_CLS[k] + '">' + esc(k) + ' ' + kinds[k] + '</span>';
    }).join('');
    var top = cs[0];
    return '<article class="lc-law' + (open ? ' open' : '') + '" data-law="' + esc(law.law) + '">' +
      '<div class="lc-law-top"><div class="lc-law-h"><h2>' + esc(law.law) + '</h2>' +
      (law.re_category ? '<span class="lc-pill">' + esc(law.re_category) + '</span>' : '') + '</div>' +
      '<div class="lc-law-n"><p><b>' + cs.length + '</b>건</p>' + (law.latest ? '<span>' + esc(fd(law.latest)) + '</span>' : '') + '</div></div>' +
      '<div class="lc-kinds">' + kt + '</div>' +
      (!open && top ? '<a class="lc-lead-t" href="' + esc(top.url) + '" target="_blank" rel="noopener">' + esc(top.title) + '</a>' : '') +
      (open ? '<ul class="lc-cases">' + cs.map(function (c) { return caseRow(c, false); }).join('') + '</ul>' : '') +
      '<div class="lc-law-f"><button class="lc-toggle" type="button" data-law="' + esc(law.law) + '" aria-expanded="' + open + '">' +
      (open ? '접기' : '사건 ' + cs.length + '건 펼치기') + '<svg class="ic" aria-hidden="true"><use href="#i-chev"/></svg></button>' +
      '<span class="lc-law-l">' + primary + '<a href="' + esc(links.cases || '') + '" target="_blank" rel="noopener">판례</a></span></div></article>';
  }
  function drawLaws() {
    var rows = S.laws.filter(function (l) { return (l.cases || []).some(match); });
    if (!rows.length) return emptyMsg();
    $empty.hidden = true;
    var shown = Math.max(S.shown === PAGE ? LAW_PAGE : S.shown, LAW_PAGE);
    root.className = 'lc-list laws';
    root.innerHTML = rows.slice(0, shown).map(lawNode).join('');
    $more.hidden = rows.length <= shown;
    $more.textContent = '더 보기 (' + (rows.length - shown) + ')';
  }

  function emptyMsg() {
    root.className = 'lc-list'; root.innerHTML = ''; $more.hidden = true; $empty.hidden = false;
    var what = S.q || S.cat || S.kind || '';
    $empty.innerHTML = '<b>' + (what ? '‘' + esc(what) + '’' : '조건에 맞는') + ' 사건을 아직 찾지 못했습니다</b>' +
      '<p>이 법의 사건 기사가 아직 원장에 없을 수 있습니다. 법안과 판례는 렛츠로에서 바로 볼 수 있습니다.</p>' +
      '<a href="https://pyw31337.github.io/law/bills.html' + (S.q ? '?q=' + encodeURIComponent(S.q) : '') +
      '" target="_blank" rel="noopener">렛츠로에서 ‘' + esc(S.q || '법안') + '’ 찾기 →</a>';
  }
  function draw() { if (S.view === 'laws') drawLaws(); else drawFeed(); }

  /* ── 요약·칩 ── */
  function drawStats() {
    var today = S.cases.filter(function (c) { return days((c.date || '').slice(0, 10)) <= 0; }).length;
    var judged = S.cases.filter(function (c) { return c.kind === '판결·처벌'; }).length;
    var bits = [['법', S.laws.length], ['사건', S.cases.length], ['판결·처벌', judged], ['오늘 보도', today]];
    $stats.innerHTML = bits.map(function (b) { return '<span><b>' + b[1] + '</b>' + b[0] + '</span>'; }).join('');
  }
  function chipRow($el, list, key, all) {
    $el.innerHTML = [all].concat(list).map(function (c) {
      var v = c === all ? '' : c;
      return '<button class="lc-cat-btn" type="button" data-' + key + '="' + esc(v) + '" aria-pressed="' + (S[key] === v) + '">' + esc(c) + '</button>';
    }).join('');
  }
  function chips() {
    var cats = [];
    S.laws.forEach(function (l) { if (l.re_category && cats.indexOf(l.re_category) < 0) cats.push(l.re_category); });
    cats.sort();
    chipRow($cats, cats, 'cat', '전체 분야');
    var ks = KIND_ORDER.filter(function (k) { return S.cases.some(function (c) { return c.kind === k; }); });
    chipRow($kinds, ks, 'kind', '모든 종류');
  }

  function boot(doc) {
    S.laws = (doc.laws || []).slice().sort(function (a, b) {
      return String(b.latest || '').localeCompare(String(a.latest || '')) || (b.cases || []).length - (a.cases || []).length;
    });
    var seen = {};
    S.laws.forEach(function (l) {
      (l.cases || []).forEach(function (c) {
        c.cat = l.re_category || ''; c.law = c.law || l.law;
        var k = c.url || c.id;
        if (seen[k]) return; seen[k] = 1; S.cases.push(c);
      });
    });
    S.cases.sort(function (a, b) { return String(b.date || '').localeCompare(String(a.date || '')); });
    chips(); drawStats(); draw();
    if (window.NBStore && window.NBStore.setActive) window.NBStore.setActive('lawcases');
  }

  function reset() { S.shown = PAGE; draw(); }
  $q.addEventListener('input', function () { S.q = $q.value.trim(); reset(); });
  function bindChips($el, key) {
    $el.addEventListener('click', function (e) {
      var b = e.target.closest('[data-' + key + ']'); if (!b) return;
      S[key] = b.getAttribute('data-' + key);
      Array.prototype.forEach.call($el.querySelectorAll('button'), function (x) { x.setAttribute('aria-pressed', String(x === b)); });
      reset();
    });
  }
  bindChips($cats, 'cat'); bindChips($kinds, 'kind');
  $seg.addEventListener('click', function (e) {
    var b = e.target.closest('[data-view]'); if (!b) return;
    S.view = b.getAttribute('data-view');
    Array.prototype.forEach.call($seg.querySelectorAll('button'), function (x) { x.setAttribute('aria-selected', String(x === b)); });
    reset();
  });
  root.addEventListener('click', function (e) {
    var chip = e.target.closest('.lc-law-chip');
    if (chip) { $q.value = chip.dataset.law; S.q = chip.dataset.law; reset(); window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
    var t = e.target.closest('.lc-toggle'); if (!t) return;
    var law = t.dataset.law; S.open[law] = !S.open[law]; draw();
    var again = root.querySelector('.lc-toggle[data-law="' + law.replace(/"/g, '\\"') + '"]');
    if (again) again.focus();
  });
  $more.addEventListener('click', function () { S.shown += (S.view === 'laws' ? LAW_PAGE : PAGE); draw(); });

  var url = '../data/law_cases.json?v=' + (new Date().toISOString().slice(0, 13).replace(/\D/g, ''));
  fetch(url, { cache: 'no-cache' })
    .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
    .then(boot)
    .catch(function (err) {
      root.innerHTML = ''; $empty.hidden = false;
      $empty.innerHTML = '<b>원장을 불러오지 못했습니다</b><p>잠시 뒤 새로고침해 주세요. (' + esc(err.message || '연결 오류') + ')</p>';
    });
})();
