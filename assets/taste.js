/* 렛츠뉴스 — 좋아요(♥)와 취향(👍/👎) (assets/taste.js)
   두 가지는 쓰임이 다르다.
     · 좋아요 ♥  — 마이페이지에 모으는 목록(스크랩). 서버 bookmarks(/me/likes).
     · 추천해요 👍 · 별로예요 👎 — 취향 표시. 분야·키워드·인물·언론사로 취향을 배워 맞춤 이슈를 고른다.
   계산은 브라우저에서 한다(A.localTaste/A.rankByTaste 와 같은 식). */
(function () {
  'use strict';
  var A = window.LetsAuth;
  var HEART = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.2s-7.4-4.6-9.2-9.1C1.2 7.6 3.4 4.6 6.6 4.6c2 0 3.6 1.1 4.4 2.7.8-1.6 2.4-2.7 4.4-2.7 3.2 0 5.4 3 4.8 6.5-1.8 4.5-9.2 9.1-9.2 9.1z"/></svg>';
  var THUMB_UP = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 21V9l4.2-6 1.3 1a3 3 0 0 1 1 2.3V9h4.2a2 2 0 0 1 2 2.4l-1.2 7A2.2 2.2 0 0 1 16.3 20H7Z"/><path d="M3 9h4v12H3z"/></svg>';
  var THUMB_DOWN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17 3v12l-4.2 6-1.3-1a3 3 0 0 1-1-2.3V15H6.3a2 2 0 0 1-2-2.4l1.2-7A2.2 2.2 0 0 1 7.7 4H17Z"/><path d="M21 15h-4V3h4z"/></svg>';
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
  function catOf(el) {
    var c = el.querySelector && el.querySelector('.imeta .cat, .cat, .kicker, [data-cat]');
    return c ? (c.getAttribute('data-cat') || c.textContent || '').trim().slice(0, 20) : '';
  }

  /* ------------------------------------------------------------ 좋아요 ♥ (목록·기사) */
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
      btn.setAttribute('data-lds-heart', 'true');
      btn.setAttribute('aria-label', title.trim() ? title.trim() + ' 좋아요' : '이슈 좋아요');
      btn.title = '좋아요 — 마이페이지에 모읍니다';
      btn.innerHTML = HEART;
      if (card.classList.contains('dhead') || card.classList.contains('ds-head')) {
        var act = card.querySelector('.dh-act') || card.querySelector('.dh-bar');
        if (act) {
          btn.classList.add('nb-like-flat');
          act.appendChild(btn);
          act.appendChild(prefNode(id, title.trim(), catOf(card) ? ['분야:' + catOf(card)] : []));
          return;
        }
      }
      card.appendChild(btn);
    });
  }

  function prefNode(id, title, tags) {
    var host = document.createElement('span');
    host.className = 'nb-pref';
    host.setAttribute('data-re', 'i:' + id);
    host.setAttribute('data-lets-title', title || '');
    host.setAttribute('data-lets-tags', (tags || []).join(','));
    host.setAttribute('data-lets-url', ORIGIN + 'issue/' + id);
    host.setAttribute('role', 'group');
    host.setAttribute('aria-label', '취향 표시 — 추천해요·별로예요');
    host.innerHTML =
      '<button type="button" class="nb-pref-b up" data-re-val="1" aria-pressed="false" aria-label="추천해요" title="추천해요 — 내 취향으로 배워 맞춤 추천에 씁니다">' + THUMB_UP + '</button>' +
      '<button type="button" class="nb-pref-b down" data-re-val="-1" aria-pressed="false" aria-label="별로예요" title="별로예요 — 맞춤 추천에서 줄입니다">' + THUMB_DOWN + '</button>';
    return host;
  }

  /* 01 하트 터뜨리기 — 좋아요를 켜는 클릭에서만. lets-auth 가 document 캡처에서 이벤트를 멈추므로 window 캡처에서 먼저 본다. */
  window.addEventListener('click', function (e) {
    var btn = e.target.closest && e.target.closest('[data-lets-like]');
    if (!btn || !window.LDSMotion) return;
    var A = window.LetsAuth;
    if (A && !A.token) return;
    if (btn.getAttribute('aria-pressed') === 'true') return;
    var host = btn.closest('.nb-icard, .lead, .srow, .card, .dhead, .ds-head') || btn;
    var ph = host.querySelector && host.querySelector('img');
    window.LDSMotion.heartBurst(btn, { target: ph || host, size: 112 });
  }, true);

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
  var DOWN_W = 1.5;   // 별로예요는 같은 축에서 1.5배로 덜어낸다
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
  function byId(id) { return pool.find(function (p) { return p.id === id; }) || null; }

  /* 취향 표시(👍/👎)만 모아 축을 만든다. 좋아요(♥)는 여기에 넣지 않는다. */
  function prefRows() {
    var out = [];
    if (!A || !A.prefs) return out;
    Object.keys(A.prefs).forEach(function (k) {
      if (k.indexOf('news:i:') !== 0) return;
      var id = k.slice(7), r = A.prefs[k];
      if (!r || (r.value !== 1 && r.value !== -1)) return;
      var it = byId(id);
      var facets = (r.tags && r.tags.length) ? r.tags.slice() : (it ? facetsOf(it) : []);
      out.push({ id: id, it: it || { id: id, title: (r.meta && r.meta.title) || id, cat: '' }, value: r.value, facets: facets });
    });
    return out;
  }
  function likeRows() {
    var out = [];
    if (!A || !A.likes) return out;
    Object.keys(A.likes).forEach(function (k) {
      if (k.indexOf('news:i:') !== 0) return;
      var id = k.slice(7), m = A.likes[k] || {};
      out.push(byId(id) || { id: id, title: m.title || id, cat: '', image: m.image || '', date: m.at || '' });
    });
    return out;
  }

  function compute(rows) {
    var acc = {};
    var up = 0, down = 0;
    rows.forEach(function (row) {
      var sign = row.value === -1 ? -1 : 1;
      if (sign === -1) down++; else up++;
      row.facets.forEach(function (f) {
        var kind = f.split(':')[0];
        var a = acc[f] || (acc[f] = { f: f, kind: kind, up: 0, down: 0, score: 0 });
        if (sign === 1) a.up += 1; else a.down += 1;
        a.score += sign * (KIND_W[kind] || 0.3) * (sign === -1 ? DOWN_W : 1);
      });
    });
    var weights = Object.keys(acc).map(function (f) { return acc[f]; })
      .filter(function (x) { return Math.abs(x.score) > 0.01; })
      .sort(function (a, b) { return b.score - a.score; });
    var posSum = weights.reduce(function (m, x) { return x.score > 0 ? m + x.score : m; }, 0) || 1;
    weights.forEach(function (x) { x.share = x.score > 0 ? x.score / posSum : 0; });
    var wmap = {};
    weights.forEach(function (x) { wmap[x.f] = x.score; });
    return { weights: weights, pos: weights.filter(function (x) { return x.score > 0; }), neg: weights.filter(function (x) { return x.score < 0; }), wmap: wmap, total: rows.length, up: up, down: down };
  }
  function scoreOf(facets, wmap) {
    var s = 0, reasons = [];
    facets.forEach(function (f) { var w = wmap[f]; if (!w || w <= 0) return; s += w; reasons.push({ f: f, w: w }); });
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
    var top = function (kind, n) { return t.pos.filter(function (x) { return x.kind === kind; }).slice(0, n).map(function (x) { return labelOf(x.f).label; }); };
    var parts = [];
    var cats = top('분야', 2); if (cats.length) parts.push(cats.join(' · ') + ' 이슈를 좋아합니다');
    var kws = top('키워드', 3); if (kws.length) parts.push(kws.join(' · ') + '에 반응합니다');
    var ents = top('인물', 2); if (ents.length) parts.push(ents.join(' · ') + '을 따라갑니다');
    return parts.length ? parts.join(', ') + '.' : '추천해요·별로예요를 조금 더 누르면 취향이 또렷해집니다.';
  }
  function reasonsHTML(rs) {
    if (!rs || !rs.length) return '';
    return '<div class="nb-reasons">' + rs.slice(0, 3).map(function (r, i) {
      var l = labelOf(r.f);
      return '<span class="nb-reason' + (i === 0 ? ' on' : '') + '">' + esc(l.kind) + ' · ' + esc(l.label) + '</span>';
    }).join('') + '</div>';
  }
  function heart(id, title, cat, img) {
    return '<button type="button" class="nb-like nb-like-flat" data-lets-like="i:' + esc(id) + '" data-lets-title="' + esc(title) + '" data-lets-subtitle="' + esc(cat || '뉴스 이슈') + '" data-lets-image="' + esc(img || '') + '" data-lets-url="' + ORIGIN + 'issue/' + esc(id) + '" aria-pressed="false" data-lds-heart="true" aria-label="좋아요" title="좋아요 — 마이페이지에 모읍니다">' + HEART + '</button>';
  }
  function card(it, x) {
    var tags = facetsOf(it);
    return '<article class="nb-icard">' +
      (it.image ? '<a class="nb-ithumb" href="' + ORIGIN + 'issue/' + esc(it.id) + '"><img src="' + esc(it.image) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-lds-blur></a>' : '<a class="nb-ithumb ph" href="' + ORIGIN + 'issue/' + esc(it.id) + '">N</a>') +
      '<div class="nb-ibody"><div class="nb-imeta"><span class="cat">' + esc(it.cat || '뉴스') + '</span><span>' + esc(it.press || '') + '</span><span>' + esc(String(it.date || '').slice(5).replace('-', '.')) + '</span></div>' +
      '<a class="nb-ititle" href="' + ORIGIN + 'issue/' + esc(it.id) + '">' + esc(it.title) + '</a>' +
      (x ? reasonsHTML(x.reasons) : '') + '</div>' +
      '<div class="nb-acts">' + heart(it.id, it.title, it.cat, it.image) + prefNode(it.id, it.title, tags).outerHTML + '</div></article>';
  }
  function bars(t) {
    var top = t.pos.slice(0, 12), max = top.length ? top[0].score : 1;
    return '<div class="nb-bars">' + top.map(function (x, i) {
      var l = labelOf(x.f);
      return '<div class="nb-bar"><span class="k" title="' + esc(l.kind) + '">' + esc(l.kind) + ' · ' + esc(l.label) + '</span><span class="track"><i class="' + (i < 3 ? 'on' : '') + '" style="width:' + Math.max(7, Math.round(x.score / max * 100)) + '%"></i></span><span class="pc">' + Math.round(x.share * 100) + '%</span></div>';
    }).join('') + '</div>';
  }
  function chips(t, kind) {
    return t.pos.filter(function (x) { return x.kind === kind; }).slice(0, 10).map(function (x) {
      var label = labelOf(x.f).label;
      var href = kind === '키워드' ? '/news/kw/' + encodeURIComponent(label) : (kind === '인물' ? '/news/entity/' + encodeURIComponent(label) : null);
      return href ? '<a class="nb-chip" href="' + href + '">#' + esc(label) + '</a>' : '<span class="nb-chip">' + esc(label) + '</span>';
    }).join('');
  }
  function negChips(t) {
    if (!t.neg.length) return '';
    return '<div class="nb-chips nb-chips-neg"><span class="nb-chips-k">덜 보여 줄 결</span>' +
      t.neg.slice(0, 8).map(function (x) { return '<span class="nb-chip nb-chip-neg">' + esc(labelOf(x.f).label) + '</span>'; }).join('') + '</div>';
  }

  function render() {
    if (!pool.length) return;
    var signed = !!(A && A.token);
    var prefs = prefRows();
    var likes = likeRows();
    var t = compute(prefs);
    var sum = document.getElementById('taste-summary');
    if (sum) sum.innerHTML = signed
      ? '<b>' + likes.length + '</b>개 좋아요 · 취향 <b>' + t.up + '👍 ' + t.down + '👎</b>'
      : '<b>로그인 전</b> · 좋아요 0개';

    var latest = pool.slice().sort(function (a, b) { return String(b.date || '').localeCompare(String(a.date || '')) || (dailyNoise(a.id) - dailyNoise(b.id)); }).slice(0, 9);

    if (!prefs.length) {
      root.innerHTML = '<div class="nb-empty"><h2>취향은 👍·👎로 배웁니다</h2>' +
        '<p><b>♥ 좋아요</b>는 마이페이지에 모으는 목록이고, <b>👍 추천해요 · 👎 별로예요</b>는 내 취향을 배워 맞춤 이슈를 고르는 표시입니다. 아래 이슈에서 두 버튼을 눌러 보세요.</p>' +
        (A && !signed ? '<button type="button" class="nb-cta" data-lauth="login">로그인하고 이어서 보기</button>' : '') + '</div>' +
        '<section class="nb-sec"><div class="nb-sech"><h2>최신 이슈에서 취향 알려주기</h2><span>👍 추천해요 · 👎 별로예요</span></div><div class="nb-grid">' + latest.map(function (it) { return card(it); }).join('') + '</div></section>';
      return;
    }

    var skip = {};
    likes.forEach(function (it) { skip[it.id] = 1; });
    prefs.forEach(function (r) { skip[r.id] = 1; });
    var scored = pool.filter(function (p) { return !skip[p.id]; }).map(function (p) {
      var r = scoreOf(facetsOf(p), t.wmap);
      var days = (Date.now() - Date.parse(p.date || '')) / 86400000;
      var recency = isFinite(days) ? Math.max(0, 1 - days / 21) * 0.08 : 0;
      return { it: p, s: r.s + recency + dailyNoise(p.id) * 0.32, reasons: r.reasons };
    }).filter(function (x) { return x.s > 0.08; }).sort(function (a, b) { return b.s - a.s; });
    var recs = diversify(scored, function (x) { return x.it.cat || ''; }, 4, 12);

    root.innerHTML = '<p class="nb-sum">' + esc(sentence(t)) + '</p>' +
      '<section class="nb-sec"><div class="nb-sech"><h2>취향 요소</h2><span>' + t.total + '개 표시 · ' + t.pos.length + '개 취향 축</span></div>' + bars(t) +
      '<div class="nb-chips"><span class="nb-chips-k">관심 키워드</span>' + (chips(t, '키워드') || '<span class="nb-quiet">아직 없습니다</span>') + '</div>' +
      '<div class="nb-chips"><span class="nb-chips-k">관심 인물</span>' + (chips(t, '인물') || '<span class="nb-quiet">아직 없습니다</span>') + '</div>' + negChips(t) + '</section>' +
      '<section class="nb-sec"><div class="nb-sech"><h2>오늘의 맞춤 이슈</h2><span>' + dayKey().replace(/-/g, '.') + ' · 매일 0시 새로 골라집니다</span></div>' +
      (recs.length ? '<div class="nb-grid">' + recs.map(function (x) { return card(x.it, x); }).join('') + '</div>' : '<p class="nb-quiet">추천할 이슈가 아직 없습니다. 취향 표시를 더 남겨 보세요.</p>') +
      '</section>' +
      (likes.length ? '<section class="nb-sec"><div class="nb-sech"><h2>♥ 좋아요로 모은 이슈</h2><span><a href="https://pyw31337.github.io/lets-sdk/me.html">마이페이지에서 전체 보기</a></span></div><div class="nb-grid">' + likes.slice(0, 9).map(function (it) { return card(it); }).join('') + '</div></section>' : '') +
      '<p class="nb-fine">♥ 좋아요는 마이페이지 목록에, 👍👎 취향 표시는 맞춤 추천에만 씁니다(공개하지 않습니다). 렛츠뉴스는 기사 원문을 그대로 연결하고 판단을 대신하지 않습니다.</p>';
  }

  function boot() {
    fetch('/news/data/taste_pool.json', { cache: 'no-cache' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (j) { pool = Array.isArray(j) ? j : (j.issues || []); render(); })
      .catch(function (e) {
        root.innerHTML = '<div class="nb-empty"><h2>취향 자료를 불러오지 못했습니다</h2><p>' + esc(e.message) + ' · 잠시 뒤 새로고침해 주세요.</p></div>';
      });
    if (A) {
      A.on('ready', render); A.on('auth', render); A.on('prefs', render); A.on('likes', render);
    }
    document.addEventListener('lets:prefs', render);
    document.addEventListener('lets:likes', render);
  }
  boot();
})();
