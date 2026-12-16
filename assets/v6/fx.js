/* 렛츠뉴스 v6 — 만지는 뉴스: 인터랙션 · 마이크로 애니메이션 · 탐험(게이미피케이션).
   모든 값은 이 기기 저장소(NBStore)의 실제 기록에서 계산한다(가짜 수치 없음, 외부 쓰기 없음 — RULE #75·#79). */
(function () {
  'use strict';
  var doc = document, NB = function () { return window.NBStore; };
  var fine = window.matchMedia && matchMedia('(hover:hover) and (pointer:fine)').matches;
  var calm = window.matchMedia && matchMedia('(prefers-reduced-motion:reduce)').matches;
  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }

  /* ── 1) 스크롤 등장 · 숫자 올라가기 ─────────────────── */
  var REV = '.v6 .sec6,.v6 .t-case,.v6 .t-pair,.v6 .h-c,.v6 .h-di,.v6 .h-rk li,.v6 .h-box,.v6 .h-ph>*,.v6 .s-c,.v6 .s-mc,.v6 .q-it,.v6 .m-box,.v6 .m-fc,.v6 .m-prof,.v6 .t-up,.v6 .fx-card';
  var io = null;
  function countUp(el) {
    var to = +el.getAttribute('data-count'); if (!isFinite(to) || el.__done) return; el.__done = 1;
    if (calm) { el.textContent = to; return; }
    var t0 = performance.now(), dur = Math.min(1100, 400 + to * 6);
    (function step(t) { var k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3); el.textContent = Math.round(to * e); if (k < 1) requestAnimationFrame(step); })(t0);
  }
  function setup() {
    var els = [].slice.call(doc.querySelectorAll(REV)).filter(function (e) { return !e.__fx; });
    var cnt = [].slice.call(doc.querySelectorAll('[data-count]'));
    if (calm || !('IntersectionObserver' in window)) { cnt.forEach(countUp); return; }
    if (io) io.disconnect();
    io = new IntersectionObserver(function (es) {
      es.forEach(function (en) {
        if (!en.isIntersecting) return;
        var t = en.target; io.unobserve(t);
        if (t.hasAttribute('data-count')) countUp(t); else t.classList.add('fx-in');
      });
    }, { rootMargin: '0px 0px -6% 0px', threshold: 0.06 });
    var seq = 0;
    els.forEach(function (e) {
      e.__fx = 1; var r = e.getBoundingClientRect();
      if (r.top < innerHeight * 1.05 && r.bottom > 0) { e.style.setProperty('--d', (seq++ % 8) * 45 + 'ms'); }
      e.classList.add('fx-r'); io.observe(e);
    });
    cnt.forEach(function (e) { e.textContent = '0'; io.observe(e); });
    setTimeout(function () { doc.querySelectorAll('.fx-r:not(.fx-in)').forEach(function (e) { var r = e.getBoundingClientRect(); if (r.top < innerHeight) e.classList.add('fx-in'); }); doc.querySelectorAll('[data-count]').forEach(function (e) { if (!e.__done && e.getBoundingClientRect().top < innerHeight) countUp(e); }); }, 1200);
  }

  /* ── 2) 카드 기울기 · 스포트라이트 · 물결 ────────────── */
  var TILT = '.t-case,.s-c,.h-c,.m-fc,.s-mc,.fx-card';
  if (fine && !calm) {
    doc.addEventListener('pointermove', function (e) {
      var c = e.target.closest && e.target.closest(TILT); if (!c) return;
      var r = c.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
      c.style.setProperty('--mx', (x * 100).toFixed(1) + '%'); c.style.setProperty('--my', (y * 100).toFixed(1) + '%');
      c.style.setProperty('--ry', ((x - .5) * 5).toFixed(2) + 'deg'); c.style.setProperty('--rx', ((.5 - y) * 4).toFixed(2) + 'deg');
      c.classList.add('fx-tilt');
    }, { passive: true });
    doc.addEventListener('pointerout', function (e) { var c = e.target.closest && e.target.closest(TILT); if (c && !(e.relatedTarget && c.contains(e.relatedTarget))) { c.classList.remove('fx-tilt'); c.style.removeProperty('--rx'); c.style.removeProperty('--ry'); } });
  }
  doc.addEventListener('pointerdown', function (e) {
    if (calm) return;
    var b = e.target.closest && e.target.closest('button:not(.h-bi):not(.scrap):not(.t-follow),.btn,.chip,.t-tab,.pill-b');
    if (!b || b.disabled) return;
    var r = b.getBoundingClientRect(), s = Math.max(r.width, r.height) * 2, sp = doc.createElement('span');
    sp.className = 'fx-rp'; sp.style.cssText = 'width:' + s + 'px;height:' + s + 'px;left:' + (e.clientX - r.left - s / 2) + 'px;top:' + (e.clientY - r.top - s / 2) + 'px';
    if (getComputedStyle(b).position === 'static') b.style.position = 'relative';
    b.style.overflow = b.style.overflow || 'hidden'; b.appendChild(sp); setTimeout(function () { sp.remove(); }, 650);
  });

  /* ── 3) 터치 효과: 스크랩·추적 누르면 불꽃놀이 ────────── */
  var SPK = ['#2450e0', '#f59e42', '#e0432f', '#5d7ff0', '#ffc21f'];
  function burst(x, y, n) {
    if (calm) return; n = n || 12;
    for (var i = 0; i < n; i++) {
      var p = doc.createElement('i'), a = Math.PI * 2 * i / n + Math.random() * .5, d = 26 + Math.random() * 34;
      p.className = 'fx-sp'; p.style.cssText = 'left:' + x + 'px;top:' + y + 'px;background:' + SPK[i % SPK.length] + ';--dx:' + (Math.cos(a) * d).toFixed(1) + 'px;--dy:' + (Math.sin(a) * d - 8).toFixed(1) + 'px;--s:' + (.6 + Math.random() * .9).toFixed(2);
      doc.body.appendChild(p); setTimeout(function (q) { return function () { q.remove(); }; }(p), 800);
    }
  }
  doc.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('.scrap,.t-follow,.m-kw .x');
    if (!b) return; var r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    setTimeout(function () { if (b.getAttribute('aria-pressed') === 'true' || b.classList.contains('on')) { burst(x, y, 14); b.classList.add('fx-pop'); setTimeout(function () { b.classList.remove('fx-pop'); }, 500); } }, 30);
  }, true);

  /* ── 4) 탐험 — 레벨 · 경험치 · 연속 읽기 · 배지 ──────── */
  var LV = [0, 40, 120, 260, 450, 700, 1000, 1400, 1900, 2500];
  var TITLE = ['새내기 독자', '호기심 탐색가', '꼼꼼한 독자', '사건 추적자', '맥락 분석가', '여론 탐험가', '편집 데스크', '수석 에디터', '뉴스 마스터', '렛츠 레전드'];
  function kst(ts) { return new Date(ts + 9 * 36e5).toISOString().slice(0, 10); }
  function stats() {
    var S = NB(); if (!S) return null;
    var reads = S.reads(), scraps = S.scraps(), fol = S.follows(), kw = S.keywords();
    var days = {}; reads.forEach(function (r) { if (r.ts) days[kst(r.ts)] = (days[kst(r.ts)] || 0) + 1; });
    var today = kst(Date.now()), streak = 0, d = Date.parse(today + 'T00:00:00Z');
    if (!days[today]) d -= 864e5;
    while (days[new Date(d).toISOString().slice(0, 10)]) { streak++; d -= 864e5; }
    var xp = reads.length * 10 + scraps.length * 15 + fol.length * 30 + kw.length * 5 + streak * 20;
    var lv = 0; LV.forEach(function (t, i) { if (xp >= t) lv = i; });
    var lo = LV[lv], hi = LV[lv + 1] == null ? LV[lv] : LV[lv + 1];
    return { reads: reads.length, readToday: days[today] || 0, scraps: scraps.length, scrapToday: scraps.filter(function (x) { return x.ts && kst(x.ts) === today; }).length, fol: fol.length, kw: kw.length, streak: streak, days: Object.keys(days).length,
      xp: xp, lv: lv, title: TITLE[lv], lo: lo, hi: hi, pct: hi > lo ? Math.min(1, (xp - lo) / (hi - lo)) : 1, max: lv >= LV.length - 1 };
  }
  var BADGES = [
    ['첫 걸음', '기사 1건 읽기', function (s) { return s.reads >= 1; }, 'M5 12l5 5L20 7'],
    ['열독가', '기사 20건 읽기', function (s) { return s.reads >= 20; }, 'M4 5h12v15H6a2 2 0 0 1-2-2zM16 9h2a2 2 0 0 1 2 2v7'],
    ['수집가', '스크랩 5건', function (s) { return s.scraps >= 5; }, 'M7 4h10v17l-5-3.5L7 21z'],
    ['추적자', '사건 1건 추적', function (s) { return s.fol >= 1; }, 'M12 3v4M12 17v4M3 12h4M17 12h4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z'],
    ['키워드 헌터', '관심 키워드 3개', function (s) { return s.kw >= 3; }, 'M4 9h16M4 15h16M10 3 8 21M16 3l-2 18'],
    ['3일 연속', '3일 연속 읽기', function (s) { return s.streak >= 3; }, 'M12 3c1 4-2 5-2 8a3 3 0 0 0 6 0c0-2-1-3-1-5 3 2 5 5 5 8a8 8 0 0 1-16 0c0-4 3-7 8-11z'],
    ['7일 연속', '7일 연속 읽기', function (s) { return s.streak >= 7; }, 'M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z']
  ];
  function ring(p, size, w, txt) {
    var r = (size - w) / 2, c = 2 * Math.PI * r;
    return '<svg class="fx-ring" viewBox="0 0 ' + size + ' ' + size + '" width="' + size + '" height="' + size + '" aria-hidden="true"><circle class="bg" cx="' + size / 2 + '" cy="' + size / 2 + '" r="' + r + '" stroke-width="' + w + '"/><circle class="fg" cx="' + size / 2 + '" cy="' + size / 2 + '" r="' + r + '" stroke-width="' + w + '" stroke-dasharray="' + c.toFixed(1) + '" stroke-dashoffset="' + (c * (1 - p)).toFixed(1) + '" transform="rotate(-90 ' + size / 2 + ' ' + size / 2 + ')"/>' + (txt ? '<text x="50%" y="53%" text-anchor="middle" dominant-baseline="middle">' + txt + '</text>' : '') + '</svg>';
  }
  var MISSIONS = [
    ['오늘 기사 3건 읽기', function (s) { return [s.readToday, 3]; }, '+30'],
    ['기사 1건 스크랩', function (s) { return [Math.min(s.scraps, 1), 1]; }, '+15'],
    ['사건 1건 추적하기', function (s) { return [Math.min(s.fol, 1), 1]; }, '+30']
  ];
  function xpChip() {
    var s = stats(), host = doc.querySelector('.gh-bell'); if (!s || !host) return;
    var a = doc.getElementById('ghXp');
    if (!a) { a = doc.createElement('a'); a.id = 'ghXp'; a.className = 'gh-xp'; a.href = '/news/me.html#xp'; host.parentNode.insertBefore(a, host); }
    a.title = s.title + ' · ' + s.xp + ' XP' + (s.max ? '' : ' (다음 레벨까지 ' + (s.hi - s.xp) + ' XP)');
    a.setAttribute('aria-label', '탐험 레벨 ' + (s.lv + 1) + ', ' + s.xp + ' 경험치');
    a.innerHTML = ring(s.pct, 30, 3, '<tspan>' + (s.lv + 1) + '</tspan>') + '<span class="xp-t"><b>Lv.' + (s.lv + 1) + '</b><small>' + s.xp + ' XP</small></span>';
  }
  function missionBar() {
    var el = doc.getElementById('missionBar'); if (!el) return; var s = stats(); if (!s) return;
    var done = 0;
    var ms = MISSIONS.map(function (m) { var v = m[1](s), ok = v[0] >= v[1]; if (ok) done++; return '<li class="' + (ok ? 'ok' : '') + '">' + ring(Math.min(1, v[0] / v[1]), 26, 3, ok ? '✓' : v[0] + '/' + v[1]) + '<span>' + esc(m[0]) + '</span><em>' + esc(m[2]) + ' XP</em></li>'; }).join('');
    el.innerHTML = '<div class="fx-mission"><div class="mh"><b>오늘의 미션</b><span>' + done + '/' + MISSIONS.length + ' 완료</span></div><ul>' + ms + '</ul><a class="mx" href="/news/me.html#xp">Lv.' + (s.lv + 1) + ' ' + esc(s.title) + (s.streak ? ' · 🔥 ' + s.streak + '일 연속' : '') + '</a></div>';
  }
  function xpBox() {
    var el = doc.getElementById('xpBox'); if (!el) return; var s = stats(); if (!s) return;
    var bd = BADGES.map(function (b) { var ok = b[2](s); return '<li class="bd' + (ok ? ' on' : '') + '" title="' + esc(b[1]) + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + b[3] + '"/></svg><b>' + esc(b[0]) + '</b><small>' + esc(b[1]) + '</small></li>'; }).join('');
    var ms = MISSIONS.map(function (m) { var v = m[1](s), ok = v[0] >= v[1]; return '<li class="' + (ok ? 'ok' : '') + '">' + ring(Math.min(1, v[0] / v[1]), 34, 3.5, ok ? '✓' : v[0] + '/' + v[1]) + '<span>' + esc(m[0]) + '</span><em>' + esc(m[2]) + ' XP</em></li>'; }).join('');
    el.innerHTML = '<section class="m-box fx-xp" id="xp" aria-label="나의 탐험"><div class="xp-top">' + ring(s.pct, 92, 8, '<tspan class="lvn">Lv.' + (s.lv + 1) + '</tspan>') +
      '<div class="xp-i"><h2>' + esc(s.title) + '</h2><p><b class="num" data-count="' + s.xp + '">' + s.xp + '</b> XP' + (s.max ? ' · 최고 레벨' : ' · 다음 레벨까지 <b class="num">' + (s.hi - s.xp) + '</b> XP') + '</p>' +
      '<div class="xp-bar"><i style="--p:' + (s.pct * 100).toFixed(1) + '%"></i></div>' +
      '<div class="xp-s"><span>🔥 연속 읽기 <b class="num">' + s.streak + '</b>일</span><span>읽은 기사 <b class="num">' + s.reads + '</b></span><span>스크랩 <b class="num">' + s.scraps + '</b></span></div></div></div>' +
      '<div class="xp-cols"><div><h3>오늘의 미션</h3><ul class="xp-ms">' + ms + '</ul></div><div><h3>배지 ' + BADGES.filter(function (b) { return b[2](s); }).length + '/' + BADGES.length + '</h3><ul class="xp-bd">' + bd + '</ul></div></div>' +
      '<p class="xp-n">기사 읽기 10 · 스크랩 15 · 사건 추적 30 · 관심 키워드 5 · 연속 읽기 하루당 20 XP. 이 기기에 저장된 기록으로만 계산돼요.</p></section>';
  }
  /* 경험치가 오르면 토스트 */
  var lastXp = null, toastT = 0;
  function toast(html, big) {
    var t = doc.getElementById('fxToast'); if (!t) { t = doc.createElement('div'); t.id = 'fxToast'; t.setAttribute('role', 'status'); t.setAttribute('aria-live', 'polite'); doc.body.appendChild(t); }
    t.className = 'fx-toast' + (big ? ' big' : ''); t.innerHTML = html; void t.offsetWidth; t.classList.add('show');
    clearTimeout(toastT); toastT = setTimeout(function () { t.classList.remove('show'); }, big ? 3200 : 2000);
  }
  var LABEL = { read: '기사 읽기', scrap: '스크랩', follow: '사건 추적', kw: '관심 키워드' };
  var lastLv = null;
  function onStore(e) {
    var k = e && e.detail, s = stats(); if (!s) return;
    if (lastXp != null && s.xp > lastXp && LABEL[k]) {
      if (lastLv != null && s.lv > lastLv) { toast('<b>레벨 업! 🎉</b> Lv.' + (s.lv + 1) + ' ' + esc(s.title), true); var c = doc.querySelector('#ghXp'); if (c) { var r = c.getBoundingClientRect(); burst(r.left + r.width / 2, r.top + r.height / 2, 22); } }
      else toast('<b>+' + (s.xp - lastXp) + ' XP</b> ' + LABEL[k]);
    }
    lastXp = s.xp; lastLv = s.lv; refresh(true);
  }
  function refresh(keep) { xpChip(); missionBar(); xpBox(); var c = doc.getElementById('ghXp'); if (c && keep) { c.classList.remove('bump'); void c.offsetWidth; c.classList.add('bump'); } }
  function init() {
    var s = stats(); if (s) { lastXp = s.xp; lastLv = s.lv; }
    refresh(); setup();
  }
  doc.addEventListener('nb:store', onStore);
  doc.addEventListener('lds:rendered', function () { refresh(); setup(); });
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', init); else init();
  window.NBFX = { burst: burst, stats: stats };
})();
