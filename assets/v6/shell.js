/* 렛츠뉴스 v6 — 공통 셸(머리글·바닥글) + 이 기기 저장소(NBStore).
   index.html(SPA)·me.html·archive 등이 같은 머리글·바닥글을 쓰도록 한 곳에서 그린다.
   저장소는 로그인 없이도 되는 '이 기기' 기록이다: 추적 구독·스크랩·읽은 기사·관심 키워드·설정.
   (RULE #79: 외부 서비스에 쓰지 않는다. 서버 동기화가 필요해지면 유닛 단위로 올린다.) */
(function () {
  'use strict';
  var ROOT = '/news/';
  var doc = document, html = doc.documentElement;

  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }

  /* ── 이 기기 저장소 ─────────────────────────────────────── */
  var P = 'nb6:';
  function rd(k, def) { try { var v = localStorage.getItem(P + k); return v == null ? def : JSON.parse(v); } catch (e) { return def; } }
  function wr(k, v) { try { localStorage.setItem(P + k, JSON.stringify(v)); } catch (e) { /* 용량·사생활 보호 모드 */ } document.dispatchEvent(new CustomEvent('nb:store', { detail: k })); }
  var S = window.NBStore = {
    get: rd, set: wr,
    follows: function () { return rd('follow', []); },
    isFollow: function (id) { return S.follows().indexOf(id) >= 0; },
    toggleFollow: function (id) {
      var a = S.follows(), i = a.indexOf(id);
      if (i >= 0) a.splice(i, 1); else a.unshift(id);
      wr('follow', a); return i < 0;
    },
    scraps: function () { return rd('scrap', []); },
    isScrap: function (u) { return S.scraps().some(function (x) { return x.u === u; }); },
    toggleScrap: function (o) {
      var a = S.scraps(), i = -1;
      a.forEach(function (x, j) { if (x.u === o.u) i = j; });
      if (i >= 0) a.splice(i, 1); else { o.ts = Date.now(); a.unshift(o); }
      wr('scrap', a.slice(0, 300)); return i < 0;
    },
    reads: function () { return rd('read', []); },
    addRead: function (o) {
      if (!o || !o.u) return;
      var a = S.reads().filter(function (x) { return x.u !== o.u; });
      o.ts = Date.now(); a.unshift(o); wr('read', a.slice(0, 300));
    },
    keywords: function () { return rd('kw', []); },
    addKeyword: function (w) {
      w = String(w || '').replace(/^#/, '').trim().slice(0, 20); if (!w) return false;
      var a = S.keywords(); if (a.indexOf(w) >= 0) return false; a.push(w); wr('kw', a.slice(0, 30)); return true;
    },
    removeKeyword: function (w) { wr('kw', S.keywords().filter(function (x) { return x !== w; })); },
    prefs: function () { return Object.assign({ kwAlert: false, weekly: false, trackAlert: true }, rd('prefs', {})); },
    setPref: function (k, v) { var p = S.prefs(); p[k] = v; wr('prefs', p); },
    theme: function () { return html.getAttribute('data-lets-theme') === 'dark' ? 'dark' : 'light'; },
    setTheme: function (t) {
      wr('theme', t);
      var A = window.LetsAuth;
      if (A && A.setSettings) { try { A.setSettings({ theme: t }); } catch (e) { /* 아래로 */ } }
      html.setAttribute('data-lets-theme', t); html.style.colorScheme = t;
    }
  };
  /* 저장한 테마를 가장 먼저 적용(깜빡임 방지). 로그인 SDK가 뒤늦게 덮어써도 다시 맞춘다. */
  (function () {
    var t = rd('theme', null);
    if (t === 'dark' || t === 'light') {
      html.setAttribute('data-lets-theme', t); html.style.colorScheme = t;
      doc.addEventListener('DOMContentLoaded', function () {
        var A = window.LetsAuth;
        if (A && A.on) A.on('ready', function () { if (S.theme() !== t && A.setSettings) A.setSettings({ theme: t }); });
      });
    }
  })();

  /* ── 머리글·바닥글 ─────────────────────────────────────── */
  var ICON = {
    news: '<path d="M4 5h12v15H6a2 2 0 0 1-2-2z"/><path d="M16 9h2a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2"/><path d="M7 9h6M7 12.5h6M7 16h4"/>',
    live: '<circle cx="12" cy="12" r="2.4"/><path d="M7.8 7.8a6 6 0 0 0 0 8.4M16.2 7.8a6 6 0 0 1 0 8.4M4.9 4.9a10 10 0 0 0 0 14.2M19.1 4.9a10 10 0 0 1 0 14.2"/>',
    track: '<path d="M7 3.5h10M7 20.5h10"/><path d="M8 3.5v2.2c0 2.6 4 3.8 4 6.3 0-2.5 4-3.7 4-6.3V3.5"/><path d="M8 20.5v-2.2c0-2.6 4-3.8 4-6.3 0 2.5 4 3.7 4 6.3v2.2"/>',
    scale: '<path d="M12 3.5v17M7.5 20.5h9"/><path d="M5 8.5h14"/><path d="M5 8.5 2.6 15h4.8z"/><path d="M19 8.5 16.6 15h4.8z"/>',
    user: '<circle cx="12" cy="8" r="3.6"/><path d="M5 20c1.2-3.4 3.8-5 7-5s5.8 1.6 7 5"/>',
    search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.4 15.4 21 21"/>',
    bell: '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.6 2H4.4z"/><path d="M10 20.5a2.2 2.2 0 0 0 4 0"/>'
  };
  function ic(n, cls) { return '<svg class="ic' + (cls ? ' ' + cls : '') + '" viewBox="0 0 24 24" aria-hidden="true">' + ICON[n] + '</svg>'; }
  var MENU = [
    ['today', '오늘', ROOT, 'news'],
    ['sections', '분야별', ROOT + '#/sections', 'live'],
    ['track', '추적', ROOT + '#/track', 'track'],
    ['lawcases', '법률', ROOT + 'lawcases/', 'scale']
  ];
  function header(active) {
    return '<div class="gh-row wrap">' +
      '<a class="brand" href="' + ROOT + '" aria-label="Let\'s News 홈"><img class="brand-sym" src="' + ROOT + 'icons/favicon-64.png" alt="" width="28" height="28" decoding="async"><span class="brand-t"><b>Let\'s</b> News</span></a>' +
      '<nav class="gh-nav" aria-label="주요 메뉴">' + MENU.map(function (m) {
        return '<a href="' + m[2] + '" data-menu="' + m[0] + '"' + (m[0] === active ? ' aria-current="page"' : '') + '><span class="nav-i">' + ic(m[3]) + '</span>' + m[1] + '</a>';
      }).join('') + '</nav>' +
      '<form class="gh-search" role="search" action="' + ROOT + '" method="get"><label class="sr-only" for="gh-q">뉴스 검색</label>' + ic('search') +
      '<input id="gh-q" type="search" name="q" placeholder="검색" autocomplete="off" enterkeyhint="search" maxlength="60"></form>' +
      '<a class="gh-av" href="' + ROOT + 'me.html" aria-label="마이페이지" title="마이페이지 · 알림"' + (active === 'me' ? ' aria-current="page"' : '') + '><span class="gh-av-i">' + ic('user') + '</span><i class="gh-dot" hidden></i></a>' +
      '</div>'
      ;
  }
  function footer() {
    return '<div class="wrap gf-in"><div class="gf-l"><b class="gf-brand">렛츠뉴스</b><small>Copyright © Let\'s News. All rights reserved.</small></div>' +
      '<nav class="gf-links" aria-label="안내"><a href="' + ROOT + 'archive/">누적 아카이브</a><a href="https://pyw31337.github.io/people/">인물은 렛츠피플</a><a href="https://pyw31337.github.io/asset/">시세는 렛츠에셋</a><a href="' + ROOT + 'terms/">이용약관</a><a href="' + ROOT + 'privacy/">개인정보처리방침</a></nav></div>';
  }
  function mount() {
    var gh = doc.getElementById('gh'), gf = doc.getElementById('gf');
    var active = (gh && gh.getAttribute('data-active')) || '';
    if (gh) { gh.className = 'gh'; gh.innerHTML = header(active); }
    if (gf) { gf.className = 'gf'; gf.innerHTML = footer(); }
    if (S._sub) S.setSub(S._sub[0], S._sub[1]);
  }
  /* 벨 점: 추적 중인 사건에 오늘 보도가 있으면 켠다(news.js·me.js가 계산해 부른다). */
  S.bell = function (n) {
    var d = doc.querySelector('.gh-dot'); if (d) d.hidden = !n;
    var b = doc.querySelector('.gh-av'); if (b) b.setAttribute('aria-label', n ? '마이페이지, 새 알림 ' + n + '건' : '마이페이지');
  };
  S.setSub = function (left, right) {
    S._sub = [left, right];
    var l = doc.getElementById('subL'), r = doc.getElementById('subR');
    if (l) l.innerHTML = left || ''; if (r) r.innerHTML = right || '';
  };
  S.setActive = function (m) {
    var av = doc.querySelector('.gh-av'); if (av) { if (m === 'me') av.setAttribute('aria-current', 'page'); else av.removeAttribute('aria-current'); }
    doc.querySelectorAll('.gh-nav [data-menu]').forEach(function (a) {
      if (a.getAttribute('data-menu') === m) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
  };
  S.esc = esc;
  /* 기업명 앞에 로고(공통 셸을 쓰는 모든 화면) */
  (function () { var s = doc.createElement('script'); s.src = ROOT + 'assets/v6/corp.js?v=20261222b'; s.async = true; doc.head.appendChild(s); })();
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', mount); else mount();
})();

/* 서비스워커 등록 — /news/ 스코프. 이 셸 스크립트 위치(assets/v6/) 기준으로 sw.js 를 찾는다. */
(function () {
  if (!('serviceWorker' in navigator)) return;
  var go = function () {
    try {
      var s = document.currentScript || document.querySelector('script[src*="assets/v6/shell.js"]');
      var url = new URL('../../sw.js', (s && s.src) || location.href).href;
      navigator.serviceWorker.register(url).catch(function () {});
    } catch (e) {}
  };
  if (document.readyState === 'complete') go(); else window.addEventListener('load', go);
})();
