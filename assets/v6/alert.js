/* 렛츠뉴스 — 하루 한 번 요약 알림. 화면과 서비스워커(sw.js)가 같은 파일을 쓴다.
   서버에 구독 정보를 보내지 않는다. 설정은 이 기기에만 있고(nb6:*), 서비스워커가 읽을 수 있도록
   같은 내용을 이 기기의 캐시 저장소(nbalert)에 한 벌 둔다. 새 보도가 없으면 알리지 않는다.
   닫아 둔 상태의 확인은 브라우저의 '주기적 백그라운드 동기화'가 허용된 기기에서만 된다. */
(function (root) {
  'use strict';
  var BOX = 'nbalert', KEY = '/news/__alert', FROM = 12, TO = 22, TAG = 'nb-daily';
  function arr(a) { return Array.isArray(a) ? a : []; }
  function ymd(d) { return new Date(d.getTime() + 9 * 3600000).toISOString().slice(0, 10); }   // 한국 날짜
  function hour(d) { return new Date(d.getTime() + 9 * 3600000).getUTCHours(); }
  function read() { return caches.open(BOX).then(function (c) { return c.match(KEY); }).then(function (r) { return r ? r.json() : null; }).catch(function () { return null; }); }
  function write(o) { return caches.open(BOX).then(function (c) { return c.put(KEY, new Response(JSON.stringify(o), { headers: { 'Content-Type': 'application/json' } })); }); }
  function cut(s, n) { s = String(s || ''); return s.length > n ? s.slice(0, n - 1) + '…' : s; }

  /* 오늘 새 보도가 있는 추적 사건·관심 키워드 → 알림 한 건. 없으면 null */
  function digest(st, v4, latest, day) {
    var follow = arr(st && st.follows), tr = [], seen = {}, kw = [];
    function add(t) { if (t && !seen[t]) { seen[t] = 1; tr.push(t); } }
    if (st && st.track !== false) {
      arr(v4 && v4.tracked && v4.tracked.cases).forEach(function (c) { if (follow.indexOf(c.id) >= 0 && c.last_date === day) add(c.title); });
      if (latest && latest.date === day) follow.forEach(function (id) { var x = latest.today && latest.today[id]; if (x) add(x); });
    }
    var fresh = v4 && v4.date === day, S = root.NBSyn;
    if (st && st.kw && fresh && S) arr(st.keywords).forEach(function (w) {
      var t = S.tokens(w);
      if (t.length && arr(v4.story_groups && v4.story_groups.groups).some(function (g) { return S.all(t, g.title) || arr(g.items).some(function (x) { return S.all(t, x.title); }); })) kw.push(w);
    });
    if (!tr.length && !kw.length) return null;
    var lines = tr.slice(0, 3).map(function (t) { return '· ' + cut(t, 40); });
    if (tr.length > 3) lines.push('외 ' + (tr.length - 3) + '건');
    if (kw.length) lines.push('관심 키워드: ' + kw.slice(0, 4).join(', ') + (kw.length > 4 ? ' 외 ' + (kw.length - 4) + '개' : ''));
    return { title: tr.length ? '추적 중인 사건 ' + tr.length + '건에 오늘 새 보도가 있어요' : '관심 키워드가 오늘 보도에 나왔어요', body: lines.join('\n') };
  }
  function due(st, now) { return !!(st && st.on && st.last !== ymd(now) && hour(now) >= FROM && hour(now) < TO); }
  function get(u) { return fetch(u, { cache: 'no-store' }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).catch(function () { return null; }); }

  /* 하루 한 번: 정오~밤 10시 사이 첫 확인에서 새 보도가 있으면 한 건만 */
  function run(reg, base, now) {
    now = now || new Date();
    return read().then(function (st) {
      if (!due(st, now)) return false;
      return Promise.all([get(base + 'data/v4_home.json'), get(base + 'data/v4_track_latest.json')]).then(function (r) {
        var d = digest(st, r[0], r[1], ymd(now)); if (!d) return false;
        return read().then(function (cur) {              // 화면과 서비스워커가 겹쳐 두 번 알리지 않게 다시 확인
          if (!due(cur, now)) return false;
          cur.last = ymd(now);
          return write(cur).then(function () { return reg.showNotification(d.title, { body: d.body, tag: TAG, icon: base + 'icons/icon-192.png', lang: 'ko', data: { url: base + 'me.html#alerts' } }); }).then(function () { return true; });
        });
      });
    });
  }
  var A = root.NBAlert = { TAG: TAG, digest: digest, due: due, run: run, read: read, write: write, ymd: ymd };
  if (typeof document === 'undefined') return;

  /* ── 화면 쪽 ── */
  var S = function () { return root.NBStore; };
  A.supported = function () { return 'Notification' in root && 'serviceWorker' in navigator && 'caches' in root; };
  A.isOn = function () { return A.supported() && Notification.permission === 'granted' && !!S().prefs().daily; };
  A.sync = function () {
    if (!A.supported() || !S()) return Promise.resolve();
    var p = S().prefs();
    return read().then(function (o) {
      if (!o && !p.daily) return;
      o = o || {}; o.on = A.isOn(); o.follows = S().follows(); o.keywords = S().keywords(); o.track = p.trackAlert; o.kw = p.kwAlert;
      return write(o);
    }).catch(function () {});
  };
  function ready() { return Promise.race([navigator.serviceWorker.ready, new Promise(function (_, no) { setTimeout(function () { no(new Error('sw')); }, 8000); })]); }
  /* 'bg' 닫아 둬도 확인 · 'open' 열어 둔 동안만 · 'denied' · 'off' · 'none' */
  A.mode = function () {
    if (!A.supported()) return Promise.resolve('none');
    if (Notification.permission === 'denied') return Promise.resolve('denied');
    if (!A.isOn()) return Promise.resolve('off');
    return ready().then(function (reg) { return reg.periodicSync ? reg.periodicSync.getTags().then(function (t) { return t.indexOf(TAG) >= 0 ? 'bg' : 'open'; }) : 'open'; }).catch(function () { return 'open'; });
  };
  function register() { return ready().then(function (reg) { return reg.periodicSync ? reg.periodicSync.register(TAG, { minInterval: 12 * 3600000 }).catch(function () {}) : null; }).catch(function () {}); }
  A.enable = function () {
    if (!A.supported()) return Promise.resolve('none');
    return Promise.resolve(Notification.requestPermission()).then(function (p) {
      if (p !== 'granted') { S().setPref('daily', false); return p === 'denied' ? 'denied' : 'off'; }
      S().setPref('daily', true);
      return A.sync().then(register).then(A.mode);
    });
  };
  A.disable = function () {
    S().setPref('daily', false);
    return A.sync().then(ready).then(function (reg) { return reg.periodicSync ? reg.periodicSync.unregister(TAG) : null; }).catch(function () {});
  };
  function tick() {                                       // 보고 있을 때는 머리글의 점이 알린다. 뒤에 열어 둔 탭에서만 알림을 띄운다
    if (document.hidden && A.isOn()) ready().then(function (reg) { return run(reg, '/news/'); }).catch(function () {});
  }
  if (A.supported()) {
    document.addEventListener('nb:store', function (e) { if (['follow', 'kw', 'prefs'].indexOf(e.detail) >= 0) A.sync(); });
    root.addEventListener('load', function () { if (A.isOn()) A.sync().then(register); });
    setInterval(tick, 20 * 60000);
  }
})(typeof self !== 'undefined' ? self : this);
