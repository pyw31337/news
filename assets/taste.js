/* 뉴스보드 — 좋아요(관심)와 취향 맞춤 이슈 추천 (assets/taste.js)
   - 이슈 카드·이슈 머리에 ♥를 붙여 렛츠 통합 계정(app:news)에 저장한다.
   - 취향 화면(/news/taste/)은 관심 이슈의 분야·키워드·인물·언론사를 겹쳐 보고
     이유가 붙은 맞춤 이슈를 골라 준다. 계산은 브라우저에서 한다. */
(function () {
  'use strict';
  var A = window.LetsAuth;
  var HEART = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.2s-7.4-4.6-9.2-9.1C1.2 7.6 3.4 4.6 6.6 4.6c2 0 3.6 1.1 4.4 2.7.8-1.6 2.4-2.7 4.4-2.7 3.2 0 5.4 3 4.8 6.5-1.8 4.5-9.2 9.1-9.2 9.1z"/></svg>';
  var ORIGIN = 'https://pyw31337.github.io/news/';

  function esc(v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; });
  }
  function issueIdFrom(el) {
    if (!el) return '';
    var d = el.getAttribute && (el.getAttribute('data-id') || el.getAttribute('data-issue'));
    if (d && /^[A-Za-z0-9_-]{3,40}$/.test(d) && /^i/.test(d)) return d;
    var a = el.closest && el.closest('a[href*="issue/"]');
    if (a) {
      var m = a.getAttribute('href').match(/issue\/([A-Za-z0-9_-]{3,40})/);
      if (m) return m[1];
    }
    return '';
  }

  /* ------------------------------------------------------------ 카드에 하트 */
  function decorate() {
    if (!document.querySelector('main')) return;
    var cards = document.querySelectorAll('.lead[data-id], .srow[data-id], a.card.mini[href*="issue/"], .ds-head, .dhead');
    cards.forEach(function (card) {
      if (card.querySelector(':scope > .nb-like')) return;
      var id = issueIdFrom(card);
      if (!id) return;
      var title = (card.querySelector('h1, h3') || {}).textContent || '';
      var img = card.getAttribute('data-img') || (card.querySelector('img') || {}).src || '';
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'nb-like';
      btn.setAttribute('data-lets-like', 'i:' + id);
      btn.setAttribute('data-lets-title', title.trim().slice(0, 160));
      btn.setAttribute('data-lets-subtitle', '뉴스 이슈');
      btn.setAttribute('data-lets-image', img || '');
      btn.setAttribute('data-lets-url', ORIGIN + 'issue/' + id);
      btn.setAttribute('aria-pressed', 'false');
      btn.setAttribute('aria-label', title.trim() ? title.trim() + ' 좋아요' : '이슈 좋아요');
      btn.innerHTML = HEART;
      if (card.classList.contains('dhead') || card.classList.contains('ds-head')) {
        var act = card.querySelector('.dh-act') || card.querySelector('.dh-bar');
        if (act) { btn.classList.add('nb-like-flat'); act.appendChild(btn); return; }
      }
      card.appendChild(btn);
    });
  }

  var timer = null;
  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(decorate, 220);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', schedule);
  else schedule();
  if (window.MutationObserver) {
    new MutationObserver(schedule).observe(document.documentElement, { childList: true, subtree: true });
  }
  window.addEventListener('load', schedule);

  /* ------------------------------------------------------------ 취향 화면 */
  var root = document.getElementById('taste-root');
  if (!root) return;

  var KIND_W = { '분야': 1.0, '키워드': 0.6, '인물': 0.65, '언론사': 0.2 };
  var pool = [];

  /* 데일리 로테이션 — 한국 시간 날짜 시드. 같은 날은 같고, 자정이 지나면 새 추천 묶음. */
  function dayKey() { return new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10); }
  function hash32(str) {
    var h = 2166136261;
    for (var i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }
  function dailyNoise(id) { return (hash32(dayKey() + '|news|' + id) % 1000) / 1000; }

  function facetsOf(it) {
    var f = [];
    if (it.cat) f.push('분야:' + it.cat);
    (it.keywords || []).slice(0, 6).forEach(function (k) { if (k) f.push('키워드:' + k); });
    (it.entities || []).slice(0, 6).forEach(function (k) { if (k) f.push('인물:' + k); });
    if (it.press) f.push('언론사:' + it.press);
    return f;
  }
  function labelOf(f) { var i = f.indexOf(':'); return { kind: f.slice(0, i), label: f.slice(i + 1) }; }
  function compute(rows) {
    var counts = new Map();
    rows.forEach(function (row) { row.facets.forEach(function (f) {
      var c = counts.get(f) || { n: 0 }; c.n += 1; counts.set(f, c);
    }); });
    var total = rows.length, weights = [];
    counts.forEach(function (c, f) {
      var kind = f.split(':')[0], share = c.n / Math.max(1, total);
      var w = share * (KIND_W[kind] || 0.3) + (c.n >= 2 ? 0.04 : 0);
      if (w > 0.02) weights.push({ f: f, w: w, share: share, n: c.n, kind: kind });
    });
    weights.sort(function (a, b) { return b.w - a.w; });
    var wmap = {}; weights.forEach(function (x) { wmap[x.f] = x.w; });
    return { weights: weights, wmap: wmap, total: total };
  }
  function score(facets, wmap) {
    var s = 0, reasons = [];
    facets.forEach(function (f) { var w = wmap[f]; if (!w) return; s += w; reasons.push({ f: f, w: w }); });
    reasons.sort(function (a, b) { return b.w - a.w; });
    return { s: s, reasons: reasons };
  }
  function diversify(list, keyOf, cap, limit) {
    var out = [], by = {};
    for (var i = 0; i < list.length && out.length < limit; i++) {
      var k = keyOf(list[i]); if ((by[k] || 0) >= cap) continue; by[k] = (by[k] || 0) + 1; out.push(list[i]);
    }
    return out;
  }
  function sentence(t) {
    var top = function (kind, k) { return t.weights.filter(function (x) { return x.kind === kind; }).slice(0, k).map(function (x) { return labelOf(x.f).label; }); };
    var parts = [];
    var cats = top('분야', 2); if (cats.length) parts.push(cats.join(' · ') + ' 이슈를 봅니다');
    var kws = top('키워드', 3); if (kws.length) parts.push(kws.join(' · ') + '에 반응합니다');
    var ents = top('인물', 2); if (ents.length) parts.push(ents.join(' · ') + '을 따라갑니다');
    return parts.length ? parts.join(', ') + '.' : '관심 이슈를 조금 더 담으면 취향이 또렷해집니다.';
  }
  function reasonsHTML(rs) {
    if (!rs || !rs.length) return '';
    return '<div class="nb-reasons">' + rs.slice(0, 3).map(function (r, i) {
      var l = labelOf(r.f);
      return '<span class="nb-reason' + (i === 0 ? ' on' : '') + '">' + esc(l.kind) + ' · ' + esc(l.label) + '</span>';
    }).join('') + '</div>';
  }
  function heart(id, title, cat, img) {
    return '<button type="button" class="nb-like nb-like-flat" data-lets-like="i:' + esc(id) + '" data-lets-title="' + esc(title) + '" data-lets-subtitle="' + esc(cat || '뉴스 이슈') + '" data-lets-image="' + esc(img || '') + '" data-lets-url="' + ORIGIN + 'issue/' + esc(id) + '" aria-pressed="false" aria-label="좋아요">' + HEART + '</button>';
  }
  function card(it, x) {
    return '<article class="nb-icard">' +
      (it.image ? '<a class="nb-ithumb" href="' + ORIGIN + 'issue/' + esc(it.id) + '"><img src="' + esc(it.image) + '" alt="" loading="lazy" referrerpolicy="no-referrer"></a>' : '<a class="nb-ithumb ph" href="' + ORIGIN + 'issue/' + esc(it.id) + '">N</a>') +
      '<div class="nb-ibody"><div class="nb-imeta"><span class="cat">' + esc(it.cat || '뉴스') + '</span><span>' + esc(it.press || '') + '</span><span>' + esc(String(it.date || '').slice(5).replace('-', '.')) + '</span></div>' +
      '<a class="nb-ititle" href="' + ORIGIN + 'issue/' + esc(it.id) + '">' + esc(it.title) + '</a>' +
      (x ? reasonsHTML(x.reasons) : '') + '</div>' + heart(it.id, it.title, it.cat, it.image) + '</article>';
  }
  function bars(t) {
    var top = t.weights.slice(0, 12), max = top.length ? top[0].w : 1;
    return '<div class="nb-bars">' + top.map(function (x, i) {
      var l = labelOf(x.f);
      return '<div class="nb-bar"><span class="k" title="' + esc(l.kind) + '">' + esc(l.kind) + ' · ' + esc(l.label) + '</span><span class="track"><i class="' + (i < 3 ? 'on' : '') + '" style="width:' + Math.max(7, Math.round(x.w / max * 100)) + '%"></i></span><span class="pc">' + Math.round(x.share * 100) + '%</span></div>';
    }).join('') + '</div>';
  }
  function chips(t, kind) {
    return t.weights.filter(function (x) { return x.kind === kind; }).slice(0, 10).map(function (x) {
      var label = labelOf(x.f).label;
      var href = kind === '키워드' ? '/news/kw/' + encodeURIComponent(label) : (kind === '인물' ? '/news/entity/' + encodeURIComponent(label) : null);
      return href ? '<a class="nb-chip" href="' + href + '">#' + esc(label) + '</a>' : '<span class="nb-chip">' + esc(label) + '</span>';
    }).join('');
  }

  function render() {
    if (!pool.length) return;
    var signed = !!(A && A.token);
    var likes = [];
    if (A && A.reactions) {
      Object.keys(A.reactions).forEach(function (k) {
        if (k.indexOf('news:i:') !== 0 || A.reactions[k].value !== 1) return;
        var id = k.slice(7), m = A.reactions[k].meta || {};
        var full = pool.find(function (p) { return p.id === id; }) || { id: id, title: m.title || id, cat: String(m.subtitle || '').split(' · ')[0] || '', keywords: [], entities: [], image: m.image_url || '', press: '' };
        likes.push(full);
      });
    }
    var sum = document.getElementById('taste-summary');
    if (sum) sum.innerHTML = likes.length ? '<b>' + likes.length + '</b>개 관심 이슈' : (signed ? '관심 0개' : '로그인 전');

    if (!likes.length) {
      var newest = pool.slice().sort(function (a, b) { return String(b.date || '').localeCompare(String(a.date || '')) || (dailyNoise(a.id) - dailyNoise(b.id)); }).slice(0, 8);
      root.innerHTML = '<div class="nb-empty"><h2>관심 이슈로 취향을 만듭니다</h2>' +
        '<p>이슈 카드의 <b>♥</b>를 누르면 분야·키워드·인물이 겹쳐지고, 그 위에 이유가 붙은 맞춤 이슈가 나옵니다. 아래 최신 이슈의 ♥로 바로 시작해도 됩니다.</p>' +
        (A && !signed ? '<button type="button" class="nb-cta" data-lauth="login">로그인하고 이어서 보기</button>' : '') + '</div>' +
        '<section class="nb-sec"><div class="nb-sech"><h2>최신 이슈</h2><span>좋아요가 없어도 둘러보기</span></div><div class="nb-grid">' + newest.map(function (it) { return card(it); }).join('') + '</div></section>';
      return;
    }
    var rows = likes.map(function (it) { return { it: it, facets: facetsOf(it) }; });
    var t = compute(rows);
    var liked = {};
    likes.forEach(function (it) { liked[it.id] = 1; });
    var scored = pool.filter(function (p) { return !liked[p.id]; }).map(function (p) {
      var r = score(facetsOf(p), t.wmap);
      var recency = 0;
      var days = (Date.now() - Date.parse(p.date || '')) / 86400000;
      if (isFinite(days)) recency = Math.max(0, 1 - days / 21) * 0.08;
      return { it: p, s: r.s + recency + dailyNoise(p.id) * 0.32, reasons: r.reasons };
    }).filter(function (x) { return x.s > 0.1; }).sort(function (a, b) { return b.s - a.s; });
    var recs = diversify(scored, function (x) { return x.it.cat || ''; }, 4, 12);

    root.innerHTML = '<p class="nb-sum">' + esc(sentence(t)) + '</p>' +
      '<section class="nb-sec"><div class="nb-sech"><h2>취향 요소</h2><span>' + t.total + '개 관심 · ' + t.weights.length + '개 축</span></div>' + bars(t) +
      '<div class="nb-chips"><span class="nb-chips-k">관심 키워드</span>' + (chips(t, '키워드') || '<span class="nb-quiet">아직 없습니다</span>') + '</div>' +
      '<div class="nb-chips"><span class="nb-chips-k">관심 인물</span>' + (chips(t, '인물') || '<span class="nb-quiet">아직 없습니다</span>') + '</div></section>' +
      '<section class="nb-sec"><div class="nb-sech"><h2>오늘의 맞춤 이슈</h2><span>' + dayKey().replace(/-/g, '.') + ' · 매일 0시 새로 골라집니다</span></div>' +
      (recs.length ? '<div class="nb-grid">' + recs.map(function (x) { return card(x.it, x); }).join('') + '</div>' : '<p class="nb-quiet">추천할 이슈가 아직 없습니다. 관심 이슈를 더 담아 보세요.</p>') +
      '</section>' +
      '<p class="nb-fine">♥ 좋아요는 렛츠 통합 계정에 저장됩니다. 뉴스보드는 기사 원문을 그대로 연결하고 판단을 대신하지 않습니다.</p>';
  }

  function boot() {
    fetch('/news/data/taste_pool.json', { cache: 'no-cache' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (j) { pool = Array.isArray(j) ? j : (j.issues || []); render(); })
      .catch(function (e) {
        root.innerHTML = '<div class="nb-empty"><h2>취향 자료를 불러오지 못했습니다</h2><p>' + esc(e.message) + ' · 잠시 뒤 새로고침해 주세요.</p></div>';
      });
    if (A) {
      A.on('ready', render); A.on('auth', render); A.on('reactions', render);
    }
    document.addEventListener('lets:reactions', render);
  }
  boot();
})();
