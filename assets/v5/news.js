/* 렛츠뉴스 v5 — 오늘의 이슈를 '읽고 · 추적'하는 화면 + 이슈 상세.
   데이터: data/today_lite.json(화면용 경량본 — 인물 타임라인 12건·이슈 타임라인 20건; 없으면 data/today.json) + data/v4_home.json(말 바꾸기·추적·프레임·일정).
   인물은 렛츠피플, 시세는 렛츠에셋으로 보낸다(여기서 조회 메뉴를 두지 않는다).
   모든 문자열은 esc()를 거치고, 링크는 http(s)만 허용한다. */
(function () {
  'use strict';

  var BASE = (function () {
    var m = document.querySelector('meta[name="nb-base"]');
    var b = m && m.getAttribute('content');
    return b ? b.replace(/\/?$/, '/') : './';
  })();
  var PEOPLE = 'https://pyw31337.github.io/people/people.html?q=';
  var ASSET = 'https://pyw31337.github.io/asset/';
  var PEOPLE_HOME = 'https://pyw31337.github.io/people/';
  /* 위키백과가 연결되듯 이름이 렛츠피플의 한 사람과 정확히 맞으면 그 사람의 상세 페이지(person.html?id=)로 잇는다.
     동명이인이 여럿이면 사람을 고르는 검색 화면(people.html?q=)으로, 없으면 아무것도 만들지 않는다(이름만으로 추측해 잇지 않음). */
  var PEOPLE_BUCKETS = {};
  function peopleBucket(name) {
    var q = String(name || '').normalize('NFKC').toLowerCase().replace(/\s+/g, ' ').trim();
    var b = Array.from(q).reduce(function (n, c) { return (n * 31 + c.codePointAt(0)) % 256; }, 0).toString(16);
    return { q: q, b: b.length < 2 ? '0' + b : b };
  }
  function resolvePerson(name) {
    var k = peopleBucket(name);
    if (!k.q) return Promise.resolve([]);
    if (!PEOPLE_BUCKETS[k.b]) PEOPLE_BUCKETS[k.b] = fetch(PEOPLE_HOME + 'data/search/exact/' + k.b + '.json').then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; });
    return PEOPLE_BUCKETS[k.b].then(function (tb) { return Object.prototype.hasOwnProperty.call(tb, k.q) ? tb[k.q] : []; });
  }
  /* 관련 인물에는 사람만 싣는다: 정당·기관·지명은 렛츠피플에 같은 이름의 항목이 있어도 제외('민주당' → '의원'으로 잇던 문제).
     수집기의 유형 표시(type)는 '정청래=org'처럼 틀리는 경우가 있어 지명만 믿고, 기관은 이름 모양으로 가른다. */
  var ORG_NAME = /(?:당|총학|총학생회|대학교?|위원회|위|협회|재단|노조|연합|연대|청|처|부처|법원|검찰|경찰|은행|그룹|전자|증권|건설|방송|신문|일보|뉴스|회담|구단|병원)$|^(?:국힘|민주|여당|야당|정부|국회|청와대|대통령실|공수처|국정원|합참|헌재|대법|금감원|한전|북한|미국|중국|일본)$/;
  function isPersonName(e) { return typeof e === 'string' && e.length >= 2 && !ORG_NAME.test(e) && personType(e) !== 'place'; }
  /* 정치 기사에서는 정치·법조·공공·경제 분야의 사람만 잇는다. 이름만 같은 선수·연구자로 잘못 이어지느니 비워 둔다
     (정치 기사의 김민석 → 피겨 선수·연구자 김민석). */
  function personFits(row, cat) { return cat !== '정치' || /^(?:politics|legal|public|social|business|economy)$/.test(row[2] || ''); }
  function waitLetsSdk(ms) {
    if (window.LetsEntity && typeof window.LetsEntity.resolve === 'function') return Promise.resolve(window.LetsEntity);
    return new Promise(function (resolve) {
      var elapsed = 0, step = 100;
      var t = setInterval(function () {
        elapsed += step;
        if (window.LetsEntity && typeof window.LetsEntity.resolve === 'function') { clearInterval(t); resolve(window.LetsEntity); return; }
        if (elapsed >= (ms || 2500)) { clearInterval(t); resolve(null); }
      }, step);
    });
  }
  function hydratePeople() {
    var box = document.getElementById('relPeople'); if (!box) return;
    var cat = box.getAttribute('data-cat') || '';
    var names = (box.getAttribute('data-names') || '').split('|').filter(Boolean).slice(0, 14);
    Promise.all([waitLetsSdk(1500), Promise.all(names.map(function (n) { return resolvePerson(n).then(function (rows) { return { n: n, rows: rows }; }); }))]).then(function (pair) {
      var sdk = pair[0], res = pair[1];
      var filtered = res.map(function (x) { return { n: x.n, rows: x.rows.filter(function (r) { return personFits(r, cat); }) }; }).filter(function (x) { return x.rows.length; });
      Promise.all(filtered.map(function (x) {
        if (x.rows.length > 1) return Promise.resolve('<a class="lds-entity" data-kind="person" href="' + PEOPLE + encodeURIComponent(x.n) + '" target="_blank" rel="noopener">' + esc(x.n) + ' <small>동명 ' + x.rows.length + '명 · 렛츠피플 ↗</small></a>');
        var r = x.rows[0], photo = /^https:/.test(r[8] || '') ? '<img src="' + esc(r[8]) + '" alt="" width="28" height="28" loading="lazy" style="border-radius:50%;object-fit:cover;vertical-align:middle;margin-right:6px">' : '';
        var urlP = (sdk && typeof sdk.urlAsync === 'function')
          ? sdk.urlAsync('person', r[0]).catch(function () { return PEOPLE_HOME + 'person.html?id=' + encodeURIComponent(r[0]); })
          : Promise.resolve(PEOPLE_HOME + 'person.html?id=' + encodeURIComponent(r[0]));
        return urlP.then(function (href) {
          return '<a class="lds-entity" data-kind="person" href="' + esc(href || (PEOPLE_HOME + 'person.html?id=' + encodeURIComponent(r[0]))) + '" target="_blank" rel="noopener">' + photo + esc(x.n) + ' <small>' + esc(r[4] || '렛츠피플') + ' · 상세 ↗</small></a>';
        });
      })).then(function (out) {
        if (!out.length) return;
        box.querySelector('.rel').innerHTML = out.join(''); box.hidden = false;
      });
    });
  }
  function hydrateOrgs() {
    var box = document.getElementById('relOrgs'); if (!box) return;
    var names = (box.getAttribute('data-names') || '').split('|').filter(Boolean).slice(0, 14);
    if (!names.length) return;
    waitLetsSdk(2500).then(function (sdk) {
      if (!sdk) return;
      Promise.all(names.map(function (n) {
        return sdk.resolve('org', n).then(function (r) { return { n: n, r: r }; }).catch(function () { return { n: n, r: null }; });
      })).then(function (items) {
        var out = items.filter(function (x) { return x.r && x.r.found && x.r.url; }).map(function (x) {
          var sub = x.r.ambiguous ? ('동명 ' + (x.r.candidates ? x.r.candidates.length : 2) + '건 · 렛츠피플 ↗') : '렛츠피플 기관 · 상세 ↗';
          return '<a class="lds-entity" data-kind="org" href="' + esc(x.r.url) + '" target="_blank" rel="noopener">' + esc(x.n) + ' <small>' + esc(sub) + '</small></a>';
        });
        if (!out.length) return;
        box.querySelector('.rel').innerHTML = out.join(''); box.hidden = false;
      });
    });
  }
  function extractLawRefs(it) {
    var txt = [it.title || '', it.lead || ''].concat(arr(it.summary), arr(it.sources).slice(0, 8).map(function (a) { return a && a.title || ''; })).join(' ');
    var refs = [], seen = {};
    function addRef(kind, name) {
      var k = kind + '|' + name;
      if (seen[k] || refs.length >= 12) return;
      seen[k] = 1; refs.push({ kind: kind, name: name });
    }
    var m, precRe = /(?:19|20)\d{2}[가-힣]{1,3}\d{2,6}/g;
    while ((m = precRe.exec(txt)) !== null) addRef('precedent', m[0]);
    var billRe = /[가-힣][가-힣A-Za-z0-9· ]{2,32}(?:일부개정법률안|전부개정법률안|제정법률안|특별법안|개정법률안|법률안)/g;
    while ((m = billRe.exec(txt)) !== null) addRef('bill', m[0].replace(/\s+/g, ' ').trim());
    var stop = { 방법: 1, 기법: 1, 화법: 1, 해법: 1, 수법: 1, 불법: 1, 합법: 1, 적법: 1, 위법: 1, 사법: 1, 입법: 1, 건강법: 1, 일몰법: 1, 개정법: 1, 현행법: 1, 관련법: 1, 특별법: 1, 기본법: 1 };
    var statRe = /[가-힣][가-힣A-Za-z0-9·]{1,24}(?:특별조치법|특례법|특별법|기본법|법률|법)/g;
    while ((m = statRe.exec(txt)) !== null) { if (!stop[m[0]]) addRef('statute', m[0]); }
    return refs;
  }
  function hydrateLaws() {
    var box = document.getElementById('relLaws'); if (!box) return;
    var raw = (box.getAttribute('data-refs') || '').split('|').filter(Boolean).slice(0, 12);
    if (!raw.length) return;
    waitLetsSdk(2500).then(function (sdk) {
      if (!sdk) return;
      Promise.all(raw.map(function (entry) {
        var idx = entry.indexOf(':');
        var kind = idx > 0 ? entry.slice(0, idx) : 'statute', name = idx > 0 ? entry.slice(idx + 1) : entry;
        return sdk.resolve(kind, name).then(function (r) { return { kind: kind, name: name, r: r }; }).catch(function () { return { kind: kind, name: name, r: null }; });
      })).then(function (items) {
        var labelOf = { statute: '법령', precedent: '판례', bill: '의안' };
        var out = items.filter(function (x) { return x.r && x.r.found && x.r.url; }).map(function (x) {
          var sub = (labelOf[x.kind] || '법률') + (x.r.ambiguous ? ' 목록' : ' 원문') + ' · 렛츠로 ↗';
          return '<a class="lds-entity" data-kind="' + esc(x.kind) + '" href="' + esc(x.r.url) + '" target="_blank" rel="noopener">' + esc(x.name) + ' <small>' + esc(sub) + '</small></a>';
        });
        if (!out.length) return;
        box.querySelector('.rel').innerHTML = out.join(''); box.hidden = false;
      });
    });
  }

  var $main = document.getElementById('main');
    var D = null, V = null;
  /* 지난 이슈 심층 조회 상태: 오늘 TOP 10에 없는 id는 data/archive/에서 찾는다. */
  var ARCH = { state: 'idle', issue: null, date: '', id: '' };

  /* ── 유틸 ─────────────────────────────────────────────── */
  var ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return ESC[c]; }); }
  function url(u) { return /^https?:\/\//i.test(u || '') ? esc(u) : '#'; }
  function surl(u) { u = String(u || ''); return /^https?:\/\//i.test(u) || /^(?:img|data|assets)\/[\w\-./%]+$/.test(u) ? esc(u) : '#'; }
  function n(v) { return Number(v || 0).toLocaleString('ko-KR'); }
  function ic(id) { return '<svg class="ic" aria-hidden="true"><use href="#' + id + '"/></svg>'; }
  function arr(v) { return Array.isArray(v) ? v : []; }
  function sentSplit(s) { return String(s || '').split(/(?<=다\.)\s+/).map(function (x) { return x.trim(); }).filter(Boolean); }
  function deckText(it, n, useTimeline) {
    /* 홈 행·리드·상세 머리말에 쓸 요약 문장. 요약이 비면 리드 → (옵션) 최신 타임라인 한 줄 → AI 심층 첫 문장 순으로 메운다.
       요약·리드·심층이 모두 비어도 빈 <p>를 그리지 않기 위해, 호출처는 빈 문자열이면 해당 줄을 생략한다. */
    var s = arr(it.summary);
    if (s.length) return s.slice(0, n || 1).join(' ');
    if (it.lead) return it.lead;
    if (useTimeline) {
      var last = arr(it.timeline).slice(-1)[0];
      if (last) return '최근 ' + hm(last.t) + ' · ' + last.title;
    }
    var deep = it.ai && it.ai.deep;
    if (deep) return sentSplit(deep).slice(0, 1).join(' ');
    return '';
  }

  var KST = { timeZone: 'Asia/Seoul' };
  function hm(iso) {
    var d = new Date(iso); if (isNaN(d)) return '';
    return new Intl.DateTimeFormat('ko-KR', Object.assign({ hour: '2-digit', minute: '2-digit', hour12: false }, KST)).format(d);
  }
  function md(iso) {
    var d = new Date(iso); if (isNaN(d)) return '';
    return new Intl.DateTimeFormat('ko-KR', Object.assign({ month: 'numeric', day: 'numeric' }, KST)).format(d).replace(/\s/g, '');
  }
  function today() {
    return new Intl.DateTimeFormat('en-CA', KST).format(new Date()); /* YYYY-MM-DD (KST) */
  }
  function daysFrom(iso) {
    var a = Date.parse((iso || '').slice(0, 10) + 'T00:00:00+09:00'), b = Date.parse(today() + 'T00:00:00+09:00');
    return isNaN(a) ? null : Math.round((b - a) / 86400000);
  }
  function ago(iso) {
    var d = Date.parse(iso); if (isNaN(d)) return '';
    var m = Math.max(0, Math.round((Date.now() - d) / 60000));
    if (m < 1) return '방금';
    if (m < 60) return m + '분 전';
    if (m < 1440) return Math.floor(m / 60) + '시간 전';
    return Math.floor(m / 1440) + '일 전';
  }
  /* data-format-pure:start — 표시 직전 문구·날짜 정제 (lets docs/DATA_DISPLAY_STANDARD.md §2·§3 · sdk/lets-format.js v1.0.0 이식).
     데이터(today.json)는 건드리지 않고 화면에 내보내기 직전에만 쓴다. */
  var NT_ENTITY = { amp: '&', nbsp: ' ', lt: '<', gt: '>', quot: '"', apos: "'", middot: '·', bull: '·', hellip: '…', ndash: '–', mdash: '—' };
  function ntDecodeEntities(s) {
    for (var pass = 0; pass < 2; pass++) {
      var next = s.replace(/&(#x?[0-9a-fA-F]+|[a-zA-Z]+);/g, function (m, body) {
        var low = body.toLowerCase();
        if (low.charAt(0) === '#') {
          var code = low.charAt(1) === 'x' ? parseInt(low.slice(2), 16) : parseInt(low.slice(1), 10);
          if (!isFinite(code) || code <= 0 || code > 0x10ffff) return m;
          try { return String.fromCodePoint(code); } catch (e) { return m; }
        }
        return Object.prototype.hasOwnProperty.call(NT_ENTITY, low) ? NT_ENTITY[low] : m;
      });
      if (next === s) break;
      s = next;
    }
    return s;
  }
  var NT_MISSING = /^(?:[-–—−./]|없음|미상|미확인|정보\s*없음|n\/?a|na|null|undefined|none|unknown|알\s*수\s*없음|확인\s*(?:불가|필요)|\?{1,2})$/i;
  var NT_TAG = /<\/?(?:br|p|div|span|img|a|b|strong|em|i|u|ul|ol|li|table|thead|tbody|tr|td|th|h[1-6]|font|sup|sub|hr|blockquote|section|article|figure|figcaption)\b[^>]*>/gi;
  /* HTML 엔티티·태그, 위키/마크다운, 제로폭·nbsp, 연속 공백을 정리한 표시용 문자열. 없으면 ''. */
  function cleanText(value, opts) {
    if (value == null) return '';
    var o = opts || {};
    var s = String(value).replace(/[\u200b-\u200f\u2060\ufeff]/g, '').replace(/\u00a0/g, ' ');
    s = s.replace(/<br\s*\/?>/gi, ' ');
    s = ntDecodeEntities(s);
    s = s.replace(NT_TAG, ' ');
    s = s.replace(/\[\[([^\]|]+)\|([^\]]+)\]\]|\[\[([^\]]+)\]\]/g, function (m, a, b, c) { return b || c || a || ''; });
    s = s.replace(/\*\*([^*\n]+)\*\*|__([^_\n]+)__/g, function (m, a, b) { return a || b || ''; });
    s = s.replace(/`([^`\n]+)`/g, '$1');
    s = s.replace(/[\r\n\t]+/g, ' ').replace(/\s+/g, ' ').replace(/^\s+|\s+$/g, '');
    if (o.bullets) s = s.replace(/^[\s*#·•\-–—√✓✔※▶►▷◀◁▲▼■□●○◆◇★☆>]+/, '').replace(/^\s+/, '');
    return NT_MISSING.test(s) ? '' : s;
  }
  /* 날짜 표기(LDS §27 · docs/DATE_FORMAT.md): 표준 2026.12.16 (수) 17:02:21 · 약식 26.12.16 (수) 17:02 · 시각 없음 2026.12.16 (수). 한국 시각.
     값: ISO 문자열 · 'YYYY-MM-DD' · 'YYYY/MM/DD' · 'YYYY.MM.DD' · 'YYYYMMDD' · 'YYYY년 M월 D일' · Date · 밀리초.
     시간대 없는 일시는 한국 시각으로 본다. 시각 없는 날짜(자정 T00:00:00 포함)에 시각을 지어내지 않는다. 해석 못 하면 ''. */
  function fd(v, o) {
    o = o || {};
    if (v == null || v === '') return '';
    var s = String(v).trim(), m, ms = NaN, hasTime = false, dateOnly = false;
    if (v instanceof Date) { ms = v.getTime(); hasTime = !isNaN(ms); }
    else if (typeof v === 'number') { ms = v < 1e11 ? v * 1000 : v; hasTime = isFinite(ms); }
    else if ((m = s.match(/^(\d{4})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\.?$/)) ||
             (m = s.match(/^(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일(?:\s*\(?[일월화수목금토]\)?)?$/)) ||
             (m = s.match(/^(\d{4})(\d{2})(\d{2})$/))) {
      ms = Date.UTC(+m[1], +m[2] - 1, +m[3]) - 9 * 3600000; dateOnly = true;
    } else if (/^\d{4}-\d{2}-\d{2}[T ]00:00:00(?:\.0+)?(?:Z|[+-]\d{2}:?\d{2})?$/.test(s)) {
      ms = Date.parse(s.slice(0, 10) + 'T00:00:00+09:00'); dateOnly = true;   /* 자정 00:00:00 = 날짜만 아는 값 */
    } else if (/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?$/.test(s)) {
      var noTz = !/(?:Z|[+-]\d{2}:?\d{2})$/.test(s);
      ms = Date.parse(noTz ? s.replace(' ', 'T') + '+09:00' : s.replace(' ', 'T')); hasTime = true;
    } else {
      ms = Date.parse(s); hasTime = /[T ]\d{1,2}:\d{2}/.test(s);
    }
    if (isNaN(ms)) return '';
    var k = new Date(ms + 9 * 3600000), p = function (x) { return (x < 10 ? '0' : '') + x; };
    var out = (o.short ? p(k.getUTCFullYear() % 100) : k.getUTCFullYear()) + '.' + p(k.getUTCMonth() + 1) + '.' + p(k.getUTCDate()) + ' (' + '일월화수목금토'.charAt(k.getUTCDay()) + ')';
    var midnight = k.getUTCHours() === 0 && k.getUTCMinutes() === 0 && k.getUTCSeconds() === 0;
    if (!dateOnly && hasTime && o.time !== false && !(midnight && o.time !== true)) out += ' ' + p(k.getUTCHours()) + ':' + p(k.getUTCMinutes()) + (o.short ? '' : ':' + p(k.getUTCSeconds()));
    return out;
  }
  function p2(n) { return ('0' + n).slice(-2); }
  /* data-format-pure:end */
  function escT(v) { return esc(cleanText(v)); }
  function dateKo(s) { return fd(s || today(), { time: false }); }
  function getJSON(path, opt) {
    return fetch(BASE + path, opt || {}).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }
  /* 카드 크기에 맞는 사진 주소: 포털이 이미 제공하는 축소본을 쓴다(원본은 한 장에 1MB까지 있었다). 축소본이 실패하면 원본으로 되돌린다. */
  function fitSrc(u, small) {
    u = String(u || '');
    if (/^https:\/\/t1\.daumcdn\.net\/news\//.test(u)) return 'https://img1.daumcdn.net/thumb/R640x0.fwebp.q80/?fname=' + encodeURIComponent(u);
    if (/^https:\/\/m?imgnews\.pstatic\.net\/image\//.test(u)) return u.replace(/\?.*$/, '') + '?type=' + (small ? 'nf212_140' : 'w647');
    return u;
  }
  function srcAttr(src, small) { var f = fitSrc(src, small); return 'src="' + url(f) + '"' + (f !== src ? ' data-src0="' + url(src) + '"' : ''); }
  function img(src, alt) {
    return '<img data-lds-blur ' + (src ? srcAttr(src) : 'src="' + thumbFallback(alt || '뉴스') + '"') + ' alt="' + esc(alt || '') + '" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-thumb="1" data-press="' + esc(alt || '뉴스') + '">';
  }
  /* 모든 기사 썸네일 + 모든 언론사 좌측 로고/심볼 (LDS §18) */ var PRESS = {}; function pressFile(name) { var n = String(name || '').trim(); if (!n) return null; if (PRESS[n]) return PRESS[n]; if (PRESS[n.toLowerCase()]) return PRESS[n.toLowerCase()]; var clean = n.replace(/^(www\.|m\.)/, '').replace(/\s*(뉴스|신문|일보|닷컴|인터넷신문)$/, '').trim(); if (clean && PRESS[clean]) return PRESS[clean]; return null; } function pressMark(name) { var n = String(name || '').trim(); if (!n) return ''; var f = pressFile(n); var ch = n.replace(/^[\s(\["']/, '').charAt(0) || '?'; var hue = n.split('').reduce(function (a, c) { return a + c.charCodeAt(0); }, 0) % 360; return '<span class="press-mark"><span class="press-logo" aria-hidden="true" style="--ph:' + hue + '"><span class="press-init">' + esc(ch) + '</span>' + (f ? '<img src="' + BASE + 'assets/press/' + esc(f) + '" alt="" loading="lazy" decoding="async" data-press-logo="1">' : '') + '</span><span class="press-name">' + esc(n) + '</span></span>'; } function thumbFallback(label) { var n = String(label || '뉴스').trim() || '뉴스'; var ch = n.replace(/^[\s(\["']/, '').slice(0, 2) || '뉴스'; var hue = n.split('').reduce(function (a, c) { return a + c.charCodeAt(0); }, 0) % 360; var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200" viewBox="0 0 320 200"><rect width="320" height="200" fill="hsl(' + hue + ',55%,88%)"/><circle cx="252" cy="42" r="58" fill="hsl(' + hue + ',60%,72%)" opacity=".65"/><rect x="34" y="38" width="150" height="124" rx="14" fill="#fff" opacity=".92"/><rect x="54" y="60" width="110" height="12" rx="6" fill="hsl(' + hue + ',45%,45%)"/><rect x="54" y="88" width="88" height="10" rx="5" fill="#9aa3ad"/><rect x="54" y="110" width="98" height="10" rx="5" fill="#c2c9d1"/><text x="160" y="178" text-anchor="middle" font-family="sans-serif" font-size="30" font-weight="700" fill="hsl(' + hue + ',45%,32%)">' + esc(ch) + '</text></svg>'; return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg); } function thumb(x, cls) { var src = typeof x === 'string' ? x : ((x && (x.img || x.image)) || ''); var label = (x && x.press) || (x && x.title) || '뉴스'; var lf = src ? null : pressFile(x && x.press); if (lf) return '<span class="art-thumb is-press' + (cls ? ' ' + cls : '') + '"><img src="' + BASE + 'assets/press/' + esc(lf) + '" alt="" loading="lazy" decoding="async" data-thumb="1" data-press="' + esc(label) + '"></span>'; return '<span class="art-thumb' + (cls ? ' ' + cls : '') + '"><img data-lds-blur ' + (src ? srcAttr(src, !cls) : 'src="' + thumbFallback(label) + '"') + ' alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-thumb="1" data-press="' + esc(label) + '"></span>'; } function artRow(x, meta, hot, noPress) { return '<a class="art" href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + thumb(x) + '<span class="art-b"><span class="t">' + escT(x.title) + (hot ? ' ' + hot : '') + '</span><span class="s">' + (noPress ? '' : pressMark(x.press)) + (meta ? ' <span class="art-meta">' + meta + '</span>' : '') + '</span></span></a>'; } function info(text) {
    return '<button type="button" class="lds-info" data-info="' + esc(text) + '" aria-label="안내"></button>';
  }
  /* 화제도: 같은 사건의 기사 수와 서로 다른 언론사 수를 합쳐 센다.
     불꽃은 4겹 패스(fl-o/fl-m/fl-c/fl-w)가 서로 다른 주기로 일렁이고 불씨가 피어오른다(news.css 리얼 불꽃). */
  function hotScore(x) {
    x = x || {};
    var arts = Math.max(0, Number(x.article_count || x.mentions || 0) - (Number(x.syndicated) || 0));
    var presses = arr(x.origins).length || Number(x.press_count || x.presses || 0);
    var rows = arr(x.items).length ? arr(x.items) : arr(x.sources);
    if (!arts && rows.length) arts = rows.length; /* 접힌 전재(folded_wire)는 화제도에 다시 더하지 않는다 */
    if (!presses && rows.length) {
      var seen = {};
      rows.forEach(function (r) { if (r && (r.origin || r.press)) seen[r.origin || r.press] = 1; });
      presses = Object.keys(seen).length;
    }
    if (!arts && arr(x.timeline).length) arts = arr(x.timeline).length;
    return Math.max(1, arts + presses);
  }
  /* 이슈 수치의 단일 기준: 홈 카드가 쓰는 같은 id의 묶음(story_groups)이 있으면 그 수치를, 없으면 이슈 자체 수치를 쓴다.
     홈과 상세의 화제도·언론사·기사 수가 서로 다르게 보이던 문제를 막는다. */
  function issueStat(it) {
    var g = it && it.id ? sgIndex()[it.id] : null;
    return g && g.seed ? { src: g, presses: g.press_count, mentions: g.article_count, grouped: true } : { src: it, presses: it && it.presses, mentions: it && it.mentions, grouped: false };
  }
  function hotMark(x, extra) {
    var score = typeof x === 'number' ? Math.max(1, Math.round(x)) : hotScore(x);
    var lv = score >= 80 ? 4 : score >= 40 ? 3 : score >= 12 ? 2 : score >= 4 ? 1 : 0;
    var tier = lv >= 4 ? 'peak' : lv >= 2 ? 'high' : 'normal';
    var cls = ' flame-' + (tier === 'peak' ? 'peak' : tier === 'high' ? 'high' : 'subtle');
    var sparks = '<i class="flame-sparks" aria-hidden="true"><span></span><span></span><span></span></i>';
    return '<span class="hot-mark ' + tier + ' lv' + lv + (extra ? ' ' + extra : '') + '" data-hot="' + score + '" role="img" aria-label="화제도 ' + score + '">' +
      '<span class="flame-fx' + cls + '" aria-hidden="true"><svg class="ico flame-live" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-flame-f"/></svg>' + sparks + '</span>' +
      '<b class="num">' + n(score) + '</b></span>';
  }
  var HOT_INDEX = null;
  function hotWords(title) {
    return String(title || '').replace(/^\[[^\]]*\]\s*/, '').replace(/[^0-9A-Za-z가-힣]+/g, ' ').trim().split(/\s+/)
      .filter(function (w) { return w.length >= 2; });
  }
  function hotIndex() {
    if (HOT_INDEX) return HOT_INDEX;
    var rows = [];
    function add(x, title) { if (x && title) rows.push({ words: hotWords(title), score: hotScore(x) }); }
    arr(V && V.story_groups && V.story_groups.groups).forEach(function (g) {
      add(g, g.title);
      arr(g.items).forEach(function (x) { add(g, x.title); });
    });
    arr(D && D.issues).forEach(function (it) {
      var st = issueStat(it).src;
      add(st, it.title);
      arr(it.sources).forEach(function (x) { add(st, x.title); });
      arr(it.timeline).forEach(function (x) { add(st, x.title); });
    });
    arr(D && D.more).forEach(function (m) { add(m, m.title); });
    HOT_INDEX = rows;
    return rows;
  }
  /* 묶음 정보가 없는 기사(라이브·추적)는 제목이 겹치는 묶음의 화제도를 쓰고,
     없으면 같은 제목이 다른 언론사에서 반복된 횟수를 센다. */
  function hotForTitle(title, pool) {
    var words = hotWords(title), set = {}, best = 0;
    words.forEach(function (w) { set[w] = 1; });
    hotIndex().forEach(function (r) {
      if (!r.words.length || !words.length) return;
      var hit = 0;
      r.words.forEach(function (w) { if (set[w]) hit++; });
      var ratio = hit / Math.min(r.words.length, words.length);
      if (((hit >= 3 && ratio >= 0.6) || (hit >= 2 && hit === words.length && hit === r.words.length)) && r.score > best) best = r.score;
    });
    if (best) return best;
    var seen = {}, count = 0, norm = words.join(' ');
    arr(pool).forEach(function (x) {
      if (!x || hotWords(x.title).join(' ') !== norm) return;
      count++;
      if (x.press) seen[x.press] = 1;
    });
    return Math.max(1, count + Object.keys(seen).length - (count ? 1 : 0));
  }
  function personType(name) {
    var e = arr(D && D.entities).filter(function (x) { return x.name === name; })[0];
    return e ? e.type : '';
  }

  /* ── 라우팅 ───────────────────────────────────────────── */
  function route() {
    var q = new URLSearchParams(location.search);
    var seg = location.pathname.replace(/\/+$/, '').split('/').filter(Boolean);
    var i = seg.indexOf('news');
    var rest = i >= 0 ? seg.slice(i + 1) : seg.slice(-2);
    var id = q.get('issue') || (rest[0] === 'issue' && rest[1]) || '';
    var gid = q.get('group');
    if (document.documentElement.getAttribute('data-nb-view') === 'me') return { name: 'me' };
    if (q.get('q') != null && !id && !gid) return { name: 'search', q: q.get('q') };
    if (gid && !id) return { name: 'group', id: gid };
    if (id) return { name: 'issue', id: decodeURIComponent(id), tab: (location.hash.match(/^#(flow|press|context|voice)$/) || [])[1] || '' };
    if (rest[0] === 'market') return { name: 'moved', to: 'asset' };
    if (rest[0] === 'persons' || rest[0] === 'person' || rest[0] === 'politicians') return { name: 'moved', to: 'people' };
    if (rest[0] === 'archive' || rest[0] === 'timeline') return { name: 'home' };
    /* 메뉴 3개: 오늘(메인)·분야별·추적. 옛 #/live는 분야별, #/compare는 추적으로 잇는다. */ if (/^#\/(sections|live)$/.test(location.hash)) return { name: 'sections' }; if (/^#\/(track|compare)$/.test(location.hash)) return { name: 'track' };



    return { name: 'home' };
  }


  /* ── 공통 조각 ────────────────────────────────────────── */
  function freshness() {
    /* (i) 표시 규칙: 'N분 전 갱신' 같은 마지막 수집 시각을 화면에 직접 두지 않고
       (i) 뒤에 둔다. (i)는 lets lds-info가 호버·클릭·터치 모두로 연다. */
    var up = D && D.updated, stale = up && (Date.now() - Date.parse(up) > 3 * 3600 * 1000);
    if (!up) return '';
    return '<span class="fresh' + (stale ? ' stale' : '') + '">' +
      info(stale ? '수집이 3시간 넘게 멈췄을 수 있어요. 아래 내용은 마지막으로 모은 기준입니다.' : '약 30분마다 포털·언론사 기사를 새로 모읍니다.') + '</span>';
  }
  function issueHref(id) { return '?issue=' + encodeURIComponent(id); }

  function rowHTML(it) {
    var st = issueStat(it);
    var last = arr(it.timeline).slice(-1)[0] || arr(it.timeline)[0];
    var lastLine = last ? '최근 ' + hm(last.t) + ' ' + pressMark(last.press) + ' · ' + escT(last.title) : '';
    var deck = deckText(it, 1, false);
    return '<a class="row" href="' + issueHref(it.id) + '" data-cat="' + esc(it.category) + '">' +
      '<span class="row-n num" aria-hidden="true">' + it.rank + '</span>' +
      '<span class="row-img">' + img(it.image || (arr(it.gallery)[0] || {}).img || (arr(it.sources).filter(function (x) { return x && x.img; })[0] || {}).img, it.press || it.title) + '</span>' +
      '<span class="row-b"><span class="row-top"><span class="cat">' + esc(it.category) + '</span>' + hotMark(st.src) +
      '<span>언론사 <b class="num">' + n(st.presses) + '</b>곳 · 기사 <b class="num">' + n(st.mentions) + '</b>건</span></span>' +
      '<h3>' + escT(it.title) + '</h3>' +
      (deck ? '<span class="deck">' + esc(cleanText(deck)) + '</span>' : '') +
      (lastLine ? '<span class="last">' + lastLine + '</span>' : '') + '</span></a>';
  }


  
  /* ── 스토리 그룹: 같은 사건 기사를 한 카드로 묶어 분야별로 보여준다 (v4_home.json story_groups) ── */
  var SGX = { src: null, map: {} };
  function sgIndex() {
    var sg = V && V.story_groups;
    if (SGX.src === sg) return SGX.map;
    var m = {}; arr(sg && sg.groups).forEach(function (g) { m[g.id] = g; });
    SGX = { src: sg, map: m };
    return m;
  }
  function sgItems(g) {
    var rows = arr(g.items);
    if (!rows.length) return '';
    return '<details class="sg-more"><summary>대표 기사 ' + rows.length + '건 보기' + (g.folded_wire ? ' <small>(제목이 같은 ' + g.folded_wire + '건은 접음)</small>' : '') + '</summary><ul class="sg-list">' +
      rows.map(function (x) {
        return '<li>' + artRow(x) + '</li>';
      }).join('') + '</ul></details>';
  }
  function sgTitle(g) {
    /* 수집기 이슈에서 온 묶음은 이슈 상세로, 나머지는 대표 기사 원문으로 연결한다. */
    var seedIssue = g.seed && findIssue(g.id);
    return seedIssue ? '<a href="' + issueHref(g.id) + '">' + escT(g.title) + '</a>'
      : '<a href="?group=' + encodeURIComponent(g.id) + '">' + escT(g.title) + '</a>';
  }
  function sgMeta(g) {
    return '<span class="sg-meta">' + hotMark(g) + '<span>언론사 <b class="num">' + n(g.press_count) + '</b>곳 · 기사 <b class="num">' + n(g.article_count) + '</b>건</span>' +
      (g.flags && g.flags.press_release ? '<span class="sg-pr">보도자료로 보임 ' + info('여러 전문지가 거의 같은 제목·사진으로 낸 기사예요. 같은 자료를 받아 쓴 것으로 보여 한 묶음으로 보여드립니다.') + '</span>' : '') + '</span>';
  }
  function sgPhotos(g, max) {
    var ph = groupPhotos(g).slice(0, max || 1);
    if (!ph.length) { var fx = arr(g.items)[0] || {}; return '<div class="sg-ph n1"><figure>' + img('', fx.press || g.title) + (fx.press ? '<figcaption>' + pressMark(fx.press) + '</figcaption>' : '') + '</figure></div>'; }
    return '<div class="sg-ph n' + ph.length + '">' + ph.map(function (p) {
      return '<figure>' + img(p.url, p.press || g.title) + (p.press ? '<figcaption>' + pressMark(p.press) + '</figcaption>' : '') + '</figure>';
    }).join('') + '</div>';
  }
  function sgHero(g) {
    var seed = g.seed && findIssue(g.id);
    return '<div class="lead sg-hero">' + sgPhotos(g, 3) +
      '<div class="lead-body"><span class="badge">오늘 가장 많이 다뤄진 사건 · ' + esc(g.lane_name) + '</span>' +
      '<h2>' + sgTitle(g) + '</h2>' +
      (g.lead ? '<p>' + esc(g.lead) + '</p>' : (seed ? '<p>' + esc(deckText(seed, 3, true)) + '</p>' : '')) +
      sgMeta(g) + sgItems(g) + '</div></div>';
  }
  function sgCard(g) {
    return '<article class="sg-card">' + sgPhotos(g, 1) +
      '<div class="sg-b"><h3>' + sgTitle(g) + '</h3>' + sgMeta(g) + sgItems(g) + '</div></article>';
  }
  /* 오늘의 사진: 묶음 대표 사진만 모아 보여 준다. 누르면 그 묶음 상세로 간다. */
  function sgPhotoFeed() {
    var sg = V && V.story_groups, by = sgIndex();
    var ids = arr(sg && sg.home && sg.home.photos).filter(function (id) { return by[id] && arr(by[id].photos).length; });
    if (ids.length < 3) return '';
    return '<section class="sec" aria-labelledby="h-ph"><div class="sec-h"><h2 id="h-ph">오늘의 사진</h2></div><div class="sg-feed">' +
      ids.slice(0, 5).map(function (id) {
        var g = by[id], p = g.photos[0];
        var seed = g.seed && findIssue(g.id);
        return '<a class="sg-tile" href="' + (seed ? issueHref(g.id) : '?group=' + encodeURIComponent(g.id)) + '"><figure>' + img(p.url, '') + hotMark(g, 'hot-photo') +
          '<figcaption><b>' + escT(g.title) + '</b>' + (p.press ? '<small>' + pressMark(p.press) + '</small>' : '') + '</figcaption></figure></a>';
      }).join('') + '</div></section>';
  }

  /* 묶음 상세(?group=ID): 사진·같은 사건 기사 목록·함께 보기. 수집기 이슈에서 온 묶음은 이슈 상세를 쓴다. */
  function viewGroup(r) {
    var by = sgIndex(), g = by[r.id];
    var back = '<a class="back" href="' + BASE + '">' + ic('i-arrow-left') + ' 오늘의 이슈</a>';
    if (!g) return '<div class="view">' + back + empty('이 묶음은 지금 목록에 없어요', '수집이 갱신되며 사라졌을 수 있어요. 오늘의 이슈에서 다시 찾아 주세요.', '오늘의 이슈로', BASE) + '</div>';
    var rel = arr(g.related).map(function (id) { return by[id]; }).filter(Boolean);
    var rows = arr(g.items);
    return '<div class="view">' + back +
      '<div class="phead"><span class="badge">' + esc(g.lane_name || '기사 묶음') + '</span><h1 style="font-size:var(--fs-2xl)">' + escT(g.title) + '</h1>' + sgMeta(g) + '</div>' +
      '<div class="sg-gphotos">' + sgPhotos(g, 3) + '</div>' +
      (g.lead ? '<p class="deck" style="margin:var(--s-4) 0">' + esc(g.lead) + '</p>' : '') +
      '<section class="sec"><div class="sec-h"><h2>같은 사건을 다룬 기사</h2><small>대표 ' + rows.length + '건 · 원문으로 연결</small></div><ul class="sg-list sg-open">' +
      rows.map(function (x) {
        return '<li>' + artRow(x) + '</li>';
      }).join('') + '</ul></section>' +
      (rel.length ? '<section class="sec"><div class="sec-h"><h2>함께 보기</h2><small>같은 인물·주체를 다룬 다른 사건</small></div><div class="sg-grid">' + rel.map(sgCard).join('') + '</div></section>' : '') +
      '</div>';
  }

  /* 홈 카드 자격: 화제도 4 미만(불꽃 lv0)이면서 썸네일이 없으면 플레이스홀더 카드가 되므로 홈에서 제외한다.
     이미 생성된 데이터에도 적용되도록 화면에서도 거른다(선정 단계는 story_groups.select_home). */
  function sgHomeOk(g) {
    if (hotScore(g) >= 4) return true;
    return groupImg(g) ||
      arr(g.items).some(function (x) { return x && x.img; });
  }
  
  /* 오늘의 키워드: G20 같은 행사·인물·주제가 여러 사건 묶음에 걸쳐 나오면 키워드로 잡아
     관련 기사 묶음을 화제도순으로 보여준다. 그날 데이터에서만 뽑는 결정적 규칙(LLM 없음). */
  var KW_STOP = {};
  ('오늘 어제 내일 기사 속보 단독 종합 영상 인터뷰 사진 포토 기자 뉴스 보도 포착 현장 이후 대한 위해 통해 대해 따르면 밝혔다 말했다 전했다 나타났다 확인 가능 예정 계획 추진 발표 진행 개최 지난 올해 내년 최근 오전 오후 이날 정도 이상 이하 가장 매우 모든 다시 또한 한편 현재 우리 한국 국내 대통령 장관 정부 경찰 검찰 법원 국회 여당 야당 대표 후보 위원장 총리 의원 시장 도지사 검사 판사 변호사 관계자 논란 관련 문제 상황 이번 최대 최고 해외 전국 지역 업계 기업 발언 규탄 여성 남성 공방 아냐 사망 넘어 확대 사고 시간 임명 회동 정세 진전 정권 폭행 구속 수사 조사 재판 선고 판결 혐의 의혹 비판 주장 요구 촉구 반발 항의 집회 시위 방문 참석 회의 회담 모두 내가 사람 협력 연구 허용 각국 고백 공부 올라 전면 다음 먼저 직접 정치 경제 사회 세계 스포츠 건강 문화 연예 환경 과학 TV 아파트 화재 학교 병원 학생 시민 주민 만에 결국 끝내 이어 연속 최초 역대 기록 오히려 드디어 다만 하지만 그러나 또다시 급락 급등 급증 확인 이르면 사실상 사태 가운데 대신 여전히 아직 벌써 이미 계속 처음 앞서 이어서 그대로 곧바로 갑자기 사이 때문 경우 앞으로 지금 모두 함께 이제 ' +
    /* 어느 사건에나 붙는 상태·행위 낱말: 이것만으로는 무슨 일인지 알 수 없어 키워드로 쓰지 않는다 */
    '확정 결혼 이혼 파경 마무리 철회 폐지 취소 중단 재개 시작 종료 종결 통과 부결 거부 거절 포기 합의 반대 찬성 사과 사퇴 사임 취임 임기 지시 지원 공개 비공개 공식 추가 강화 완화 개편 개선 검토 논의 대응 대책 대화 소통 경고 우려 기대 전망 예상 평가 인정 부인 반박 해명 폭로 고발 신고 신청 접수 제안 제출 도입 적용 시행 운영 이용 활용 돌파 상승 하락 인상 인하 감소 증가 규모 최저 최고치 최대치 기준 방식 방안 이유 배경 결과 영향 효과 발견 발생 공격 공급 부상 책임 압박 갈등 충격 눈물 생각 마음 사람들 부부 남편 아내 아들 가족 직원 교수 배우 감독 회장 수석 현직 출신 피해자 피의자 용의자 하루 이틀 시간 시대 가능성 필요 집중 속도 유지 전환 회복 관계 역할 문자 선물 위반 불법 적발 기각 기소 송치 구형 징역 무죄 항소 상고 체포 압수수색 구속영장 살해 흉기 지방 대상 인사 개막 우승 별세 실종 추락 붕괴 선정 발탁').split(' ').forEach(function (w) { KW_STOP[w] = 1; });
  var KW_JOSA = ['에서는', '에서', '으로', '에게', '까지', '부터', '이라고', '라고', '하며', '하고', '에는', '에도', '이다', '이', '가', '은', '는', '을', '를', '의', '에', '로', '와', '과', '도', '만', '들'];
  function kwStem(w) {
    if (/^[A-Za-z0-9]+$/.test(w)) return w.toUpperCase();
    if (/(한반도|독도|제주도|경기도|강원도|인도|제도|속도|강도|온도|태도|지도|국도|고도|농도|만도|미도|건도)$/.test(w)) return w;
    for (var i = 0; i < KW_JOSA.length; i++) {
      var j = KW_JOSA[i];
      if (w.length - j.length >= 2 && w.slice(-j.length) === j) return w.slice(0, -j.length);
    }
    return w;
  }
  function kwTokens(title) {
    var out = {}, m, re = /[가-힣]{2,}|[A-Za-z][A-Za-z0-9]{1,}/g;
    var s = String(title || '').replace(/^\[[^\]]*\]\s*/, '');
    while ((m = re.exec(s))) {
      var w = kwStem(m[0]);
      if (w.length >= 2 && w.length <= 8 && !KW_STOP[w]) out[w] = 1;
    }
    return Object.keys(out);
  }
  /* 키워드는 '명사'만: 수집기가 이슈·기사에서 뽑은 키워드·인물·단어 목록에 있는 말(또는 영문 약어)만 후보로 쓴다.
     '만에'·'결국' 같은 부사·조사형 낱말이 제목에서 잡히는 것을 막는다. */
  function kwAllowed() {
    var a = {};
    function add(w) { w = kwStem(String(w || '')); if (w.length >= 2) a[w] = 1; }
    arr(D && D.issues).forEach(function (i) { arr(i.keywords).forEach(add); arr(i.entities).forEach(add); });
    arr(D && D.more).forEach(function (m) { arr(m.keywords).forEach(add); });
    arr(D && D.entities).forEach(function (e) { add(e && e.name); });
    arr(D && D.words).forEach(function (w) { add(w && w.word); });
    return Object.keys(a).length > 10 ? a : null;
  }
  function kwClusters() {
    var sg = V && V.story_groups;
    if (!sg || !arr(sg.groups).length) return [];
    var hero = sg.home && sg.home.hero, map = {}, OK = kwAllowed();
    arr(sg.groups).forEach(function (g) {
      if (!g || g.id === hero || !sgHomeOk(g)) return;
      var ev = {};
      kwTokens(g.title).forEach(function (w) { if (OK && !OK[w] && !/^[A-Z0-9]+$/.test(w)) return; ev[w] = (ev[w] || 0) + 3; });
      if (g.focus) {
        var f = kwStem(String(g.focus));
        if (f.length >= 2 && !KW_STOP[f]) ev[f] = (ev[f] || 0) + 3;
      }
      arr(g.items).forEach(function (x) {
        kwTokens(x && x.title).forEach(function (w) { if (OK && !OK[w] && !/^[A-Z0-9]+$/.test(w)) return; ev[w] = (ev[w] || 0) + 1; });
      });
      Object.keys(ev).forEach(function (w) {
        if (ev[w] < 3) return;
        var c = map[w] || (map[w] = { word: w, hot: 0, hits: 0, groups: [] });
        c.hot += hotScore(g); c.hits += ev[w]; c.groups.push(g);
      });
    });
    var list = Object.keys(map).map(function (w) { return map[w]; })
      .filter(function (c) { return c.groups.length >= 2; });
    list.forEach(function (c) {
      c.groups.sort(function (a, b) { return hotScore(b) - hotScore(a); });
      /* 화제도순: 관련 묶음의 화제도 합 + 퍼진 정도 + 제목 언급. G20·APEC 같은 행사 키워드는 여러 인물 기사를 하나로 묶는 우산이라 우선한다. */
      c.score = c.hot + 20 * (c.groups.length - 1) + c.hits + (/^(G\d{1,2}|APEC|ASEAN|COP\d*|UN|EU|NATO|WHO|IMF|OECD|CES|MWC|IFA|WTO|IAEA)$/.test(c.word) ? 100 : 0);
    });
    list.sort(function (a, b) { return b.score - a.score || b.hot - a.hot || (a.word < b.word ? -1 : 1); });
    var picked = list.slice(0, 14);
    return picked;
  }
  /* ══ v6 화면(2026-12-16 시안 리뉴얼): 오늘 · 분야별 · 추적 · 검색 · 마이페이지 ══════════════════ */
  var ROOT = '/news/';
  function NB() { return window.NBStore; }
  function artAttr(o) { return esc(JSON.stringify(o)); }
  function siteHref(h) { return ROOT + h; }
  function scrapBtn(o) {
    var on = NB() && NB().isScrap(o.u);
    return '<button type="button" class="scrap" data-scrap="' + artAttr(o) + '" aria-pressed="' + (on ? 'true' : 'false') + '" aria-label="스크랩">' + ic('i-bookmark') + '</button>';
  }
  function pressOf(g) { var p = arr(g.presses)[0]; return (p && p.name) || (arr(g.items)[0] || {}).press || ''; }
  function groupHref(g) { return (g.seed && findIssue(g.id)) ? issueHref(g.id) : '?group=' + encodeURIComponent(g.id); }
  /* 묶음 사진은 '이 사건을 다룬 기사'의 사진만 쓴다: 대표 기사 사진 → 제목 핵심어가 겹치는 기사 사진.
     (묶음 안에 느슨하게 들어온 다른 주제 기사의 사진이 대표가 되던 문제 방지) */
  function tkOverlap(a, b) {
    var wa = hotWords(a), wb = hotWords(b), c = 0;
    wa.forEach(function (x) { if (wb.some(function (y) { return x === y || (x.length >= 3 && y.length >= 3 && (x.indexOf(y) === 0 || y.indexOf(x) === 0)); })) c++; });
    return c;
  }
  function groupPhotos(g) {
    var items = arr(g.items), byImg = {};
    items.forEach(function (x) { if (x && x.img && !byImg[x.img]) byImg[x.img] = x; });
    var out = [], seen = {};
    function add(u, press) { if (u && !seen[u]) { seen[u] = 1; out.push({ url: u, press: press || '' }); } }
    var lead = items.filter(function (x) { return x && x.img && x.title === g.title; })[0];
    if (lead) add(lead.img, lead.press);
    arr(g.photos).filter(function (p) { return p && p.url; }).forEach(function (p) {
      var it = byImg[p.url];
      if (it ? tkOverlap(it.title, g.title) >= 1 : !items.length) add(p.url, p.press);
    });
    items.forEach(function (x) { if (x && x.img && tkOverlap(x.title, g.title) >= 1) add(x.img, x.press); });
    return out;
  }
  function groupImg(g) {
    if (g._gi === undefined) { var p = groupPhotos(g)[0]; g._gi = p ? p.url : ''; }
    return g._gi;
  }
  function groupSummary(g, k) {
    if (g.lead) return g.lead;
    var seed = g.seed && findIssue(g.id);
    return seed ? deckText(seed, k || 2, true) : '';
  }
  function gArt(g) {
    return { u: siteHref(groupHref(g)), t: g.title, p: pressOf(g), i: groupImg(g), c: g.lane_name || '', s: groupSummary(g, 2).slice(0, 150) };
  }
  function dayLine(left, right) {
    return '<span class="sb-date">' + esc(left) + '</span>' + (right ? '<span class="sb-sep" aria-hidden="true"></span>' + right : '');
  }
  /* 같은 날 안의 시각은 '방금·N분 전·N시간 전', 하루 이상 지나면 '26.12.15 (화) 14:20' (LDS §27 약식) */
  function relTime(iso) {
    var ms = Date.parse(iso); if (isNaN(ms)) return '';
    var m = Math.round((Date.now() - ms) / 60000);
    if (m < 1) return '방금'; if (m < 60) return m + '분 전'; if (m < 1440) return Math.floor(m / 60) + '시간 전';
    return fd(iso, { short: true });
  }
  /* 출처(언론사·외 N곳)는 왼쪽에 묶고, 화제도 불꽃과 시각은 같은 줄 오른쪽 끝에 둔다 */
  function pressLine(g) {
    var more = Math.max(0, (g.press_count || 0) - 1);
    return '<span class="pm">' + pressMark(pressOf(g)) + (more ? '<span>외 ' + n(more) + '곳</span>' : '') + '</span>' +
      '<span class="mt">' + hotMark(g, 'hot-sm') + (g.latest ? '<span class="num">' + esc(relTime(g.latest)) + '</span>' : '') + '</span>';
  }
  function allHomeGroups() {
    var sg = V && V.story_groups, by = sgIndex(), seen = {}, out = [];
    arr(sg && sg.home && sg.home.lanes).forEach(function (ln) {
      arr(ln.groups).forEach(function (id) { var g = by[id]; if (g && !seen[id] && sgHomeOk(g)) { seen[id] = 1; out.push(g); } });
    });
    return out;
  }
  function byHotDesc(a, b) { return hotScore(b) - hotScore(a); }

  /* 보도량 추이: 화제도(article_count)와 같은 묶음 기사들의 시각(trend_times)을 센다.
   구 데이터는 이슈 타임라인·출처·대표 기사를 URL로 중복 제거해 쓴다.
   짧은 시간에 몰린 속보는 1시간 구간이 2개뿐이라 '기록 적음'이 되던 것을,
   구간을 줄여(15분부터) 최소 3구간이 보이게 한다. */
function trendSeries(g) {
  var seen = {}, ts = [];
  function add(t, url) { var m = Date.parse(t || ''); if (isNaN(m)) return; var k = url || ('t' + m); if (seen[k]) return; seen[k] = 1; ts.push(m); }
  arr(g.trend_times).forEach(function (t) { add(t); });
  if (ts.length < 3) {
    var it = g.seed && findIssue(g.id);
    arr(it && it.timeline).concat(arr(it && it.sources), arr(g.items)).forEach(function (x) { add(x.t, x.url); });
  }
  ts.sort(function (a, b) { return a - b; });
  if (ts.length < 3) return null;
  var span = ts[ts.length - 1] - ts[0], OFF = 32400000, bucket, unit;
  if (span > 36 * 3600000) { bucket = 86400000; unit = '하루'; }
  else {
    var opts = [[900000, '15분'], [1800000, '30분'], [3600000, '1시간'], [10800000, '3시간'], [21600000, '6시간']], pick = opts[opts.length - 1];
    for (var i = 0; i < opts.length; i++) {
      if (Math.floor((ts[ts.length - 1] + OFF) / opts[i][0]) - Math.floor((ts[0] + OFF) / opts[i][0]) + 1 <= 8) { pick = opts[i]; break; }
    }
    bucket = pick[0]; unit = pick[1];
  }
  var cnt = {};
  ts.forEach(function (m) { var k = Math.floor((m + OFF) / bucket); cnt[k] = (cnt[k] || 0) + 1; });
  var keys = Object.keys(cnt).map(Number).sort(function (a, b) { return a - b; });
  var last = keys[keys.length - 1], first = Math.max(keys[0], last - 7);
  while (last - first < 2) first--;
  var pts = [];
  for (var k = first; k <= last; k++) {
    var iso = new Date(k * bucket).toISOString(), end = new Date((k + 1) * bucket).toISOString();
    pts.push({ v: cnt[k] || 0, l: bucket >= 86400000 ? iso.slice(5, 7) + '.' + iso.slice(8, 10) : iso.slice(11, 16),
      f: fd(k * bucket - OFF, { time: false }) + (bucket >= 86400000 ? '' : ' ' + iso.slice(11, 16) + '~' + end.slice(11, 16)) });
  }
  return { pts: pts, hourly: bucket < 86400000, unit: unit };
}
function trendHTML(g) {
    var ser = trendSeries(g);
    var head = '<div class="h-trend-h"><h3>보도량 추이 ' + info('선택한 이슈를 다룬 기사를 ' + (ser ? ser.unit : '1시간') + ' 단위로 센 값입니다. 수집된 기사 기준이에요.') + '</h3><span class="pill hot"><i class="d"></i>LIVE</span></div><p class="h-trend-t clamp1">' + escT(g.title) + '</p>';
    if (!ser) return head + '<p class="h-trend-n">이 사건은 아직 시간대별 보도 기록이 적어요.</p>';
    var pts = ser.pts, W = 300, H = 112, L = 8, R = 8, T = 10, B = 24, mx = Math.max.apply(null, pts.map(function (p) { return p.v; })) || 1;
    var xy = pts.map(function (p, i) { return [L + i * (W - L - R) / (pts.length - 1), T + (H - T - B) * (1 - p.v / mx)]; });
    var path = xy.map(function (q, i) { return (i ? 'L' : 'M') + q[0].toFixed(1) + ' ' + q[1].toFixed(1); }).join(' ');
    var step = Math.ceil(pts.length / 4), ax = '';
    pts.forEach(function (p, i) { if (i % step === 0 || i === pts.length - 1) ax += '<text class="ax" x="' + xy[i][0].toFixed(1) + '" y="' + (H - 6) + '">' + p.l + '</text>'; });
    var grid = [0, .5, 1].map(function (f) { var y = (T + (H - T - B) * f).toFixed(1); return '<line class="gl" x1="' + L + '" x2="' + (W - R) + '" y1="' + y + '" y2="' + y + '"/>'; }).join('');
    var dots = xy.map(function (q, i) { return '<circle class="pt' + (i === xy.length - 1 ? ' last' : '') + '" style="--i:' + i + '" cx="' + q[0].toFixed(1) + '" cy="' + q[1].toFixed(1) + '" r="' + (i === xy.length - 1 ? 4 : 3) + '"/>'; }).join('');
    var base = (H - B).toFixed(1), area = path + ' L' + xy[xy.length - 1][0].toFixed(1) + ' ' + base + ' L' + xy[0][0].toFixed(1) + ' ' + base + ' Z';
    var bw = (W - L - R) / (pts.length - 1);
    var hit = xy.map(function (q, i) { return '<rect class="hit" data-i="' + i + '" x="' + (q[0] - bw / 2).toFixed(1) + '" y="0" width="' + bw.toFixed(1) + '" height="' + (H - B + 6) + '"/>'; }).join('');
    var peak = 0; pts.forEach(function (p, i) { if (p.v > pts[peak].v) peak = i; });
    var tip = pts.map(function (p, i) {
      var d = i ? p.v - pts[i - 1].v : null;
      return { f: p.f, v: p.v, d: d, pk: i === peak && p.v > 0, x: xy[i][0] / W, y: xy[i][1] / H };
    });
    return head + '<div class="h-tr-w" data-tip="' + esc(JSON.stringify(tip)) + '"><svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + ser.unit + ' 단위 보도량 꺾은선 그래프. 마우스를 올리거나 눌러 시간대별 건수를 볼 수 있어요.">' +
      '<defs><linearGradient id="trg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--c-accent)" stop-opacity=".22"/><stop offset="1" stop-color="var(--c-accent)" stop-opacity="0"/></linearGradient></defs>' +
      grid + '<path class="ar" d="' + area + '"/><path class="ln" pathLength="1" d="' + path + '"/><line class="cx" x1="0" x2="0" y1="' + T + '" y2="' + base + '"/>' + dots + ax + hit + '</svg><div class="h-tip" role="status" aria-live="polite" hidden></div></div>';
  }
  function trTip(w, i) {
    var T = JSON.parse(w.getAttribute('data-tip') || '[]'), t = T[i], tip = w.querySelector('.h-tip'), svg = w.querySelector('svg');
    if (!t) return;
    var dl = t.d == null ? '' : t.d > 0 ? '<em class="up2">▲ ' + t.d + '</em>' : t.d < 0 ? '<em class="dn2">▼ ' + (-t.d) + '</em>' : '<em>변동 없음</em>';
    tip.innerHTML = '<span class="tf">' + esc(t.f) + '</span><b class="num">' + t.v + '<small>건</small></b>' + (t.pk ? '<span class="tk">최다 보도</span>' : '') + dl;
    tip.hidden = false;
    var wr = w.getBoundingClientRect(), sr = svg.getBoundingClientRect(), x = sr.left - wr.left + t.x * sr.width, y = sr.top - wr.top + t.y * sr.height;
    var tw = tip.offsetWidth, left = Math.max(0, Math.min(wr.width - tw, x - tw / 2));
    tip.style.left = left + 'px'; tip.style.top = Math.max(0, y - tip.offsetHeight - 12) + 'px';
    w.style.setProperty('--tx', (t.x * 300).toFixed(1));
    w.setAttribute('data-on', i);
    svg.querySelector('.cx').setAttribute('x1', (t.x * 300).toFixed(1)); svg.querySelector('.cx').setAttribute('x2', (t.x * 300).toFixed(1));
    svg.querySelectorAll('.pt').forEach(function (c, k) { c.classList.toggle('on', k === i); });
  }
  function trOff(w) {
    var tip = w.querySelector('.h-tip'); if (tip) tip.hidden = true; w.removeAttribute('data-on');
    w.querySelectorAll('.pt.on').forEach(function (c) { c.classList.remove('on'); });
  }
  function trAt(e) {
    var h = e.target.closest && e.target.closest('.h-tr-w'); if (!h) return;
    var svg = h.querySelector('svg'), r = svg.getBoundingClientRect(), T = JSON.parse(h.getAttribute('data-tip') || '[]'), fx = (e.clientX - r.left) / r.width, best = 0, bd = 9;
    T.forEach(function (t, i) { var d = Math.abs(t.x - fx); if (d < bd) { bd = d; best = i; } });
    trTip(h, best);
  }
  document.addEventListener('input', function (e) { if (e.target && e.target.id === 'tq') { TA.q = e.target.value; TA.shown = 24; fillThreads(); } });
  /* 모든 그래프·차트 공통 툴팁: data-ctip 요소에 hover/touch 하면 값을 띄운다 */
function chartTip(e) {
  var t = e.target.closest && e.target.closest('[data-ctip]');
  var box = document.getElementById('ctip');
  if (!t) { if (box && e.type === 'pointerdown') box.hidden = true; return; }
  if (!box) { box = document.createElement('div'); box.id = 'ctip'; box.className = 'ctip'; box.setAttribute('role', 'status'); document.body.appendChild(box); }
  box.textContent = t.getAttribute('data-ctip'); box.hidden = false;
  var x = e.clientX || 0, y = e.clientY || 0;
  box.style.left = Math.max(8, Math.min(window.innerWidth - box.offsetWidth - 8, x - box.offsetWidth / 2)) + 'px';
  box.style.top = Math.max(8, y - box.offsetHeight - 14) + 'px';
}
document.addEventListener('pointermove', chartTip);
document.addEventListener('pointerdown', chartTip);
document.addEventListener('pointerout', function (e) { var b = document.getElementById('ctip'); if (b && e.pointerType !== 'touch' && !(e.relatedTarget && e.relatedTarget.closest && e.relatedTarget.closest('[data-ctip]'))) b.hidden = true; });
document.addEventListener('pointermove', trAt);
  document.addEventListener('pointerdown', trAt);
  document.addEventListener('pointerout', function (e) { var h = e.target.closest && e.target.closest('.h-tr-w'); if (h && !(e.relatedTarget && h.contains(e.relatedTarget)) && e.pointerType !== 'touch') trOff(h); });
  document.addEventListener('pointerdown', function (e) { if (e.pointerType === 'touch') document.querySelectorAll('.h-tr-w[data-on]').forEach(function (w) { if (!w.contains(e.target)) trOff(w); }); });

  function hHero(g) {
    var sum = groupSummary(g, 2), art = gArt(g);
    return '<article class="h-hero stl" data-art="' + artAttr(art) + '"><span class="ph">' + img(groupImg(g), g.title) + '</span>' + scrapBtn(art) +
      '<div class="h-hero-b"><span class="h-tag"><i></i>핵심 · 실시간 집중 보도</span><h2>' + sgTitle(g) + '</h2>' +
      (sum ? '<p class="clamp2">' + esc(sum) + '</p>' : '') +
      '<div class="h-chips"><span class="h-chip">' + ic('i-news') + n(g.press_count) + '개 언론사 집중 보도</span><span class="h-chip">관련 기사 <b class="num">' + n(g.article_count) + '</b>건</span>' + hotMark(g, 'hot-chip') +
      (g.latest ? '<span class="h-chip">' + ic('i-trend') + esc(relTime(g.latest)) + ' 보도</span>' : '') + '</div></div></article>';
  }
  var HERO = { list: [] };
  function hBrief(list) {
    if (!list.length) return '';
    return '<section class="h-box" aria-label="이슈 브리핑"><h3>이슈 브리핑</h3>' + list.map(function (g, i) {
      return '<button type="button" class="h-bi" data-hero="' + i + '" aria-pressed="' + (i === 0) + '"><span class="ph">' + img(groupImg(g), g.title) + '</span><span class="bt"><span class="h4 clamp2">' + escT(g.title) + '</span><span class="src">' + pressLine(g) + '</span></span></button>';
    }).join('') + '</section>';
  }
  function hCard(g) {
    var sum = groupSummary(g, 2), art = gArt(g);
    return '<article class="h-c stl" data-art="' + artAttr(art) + '"><span class="ph">' + img(groupImg(g), g.title) + (g.lane_name ? '<span class="h-lab">' + esc(g.lane_name) + '</span>' : '') + scrapBtn(art) + '</span>' +
      '<h3 class="clamp2">' + sgTitle(g) + '</h3>' + (sum ? '<p class="clamp3">' + esc(sum) + '</p>' : '') + '<div class="src">' + pressLine(g) + '</div></article>';
  }
  var KW = { list: [], cards: [] };
  function kwCardsHTML(i) { return arr(KW.cards[i]).map(hCard).join(''); }
  /* 같은 기사가 화면에 두 번 나오지 않도록 쓴 묶음은 used에 적어 둔다(키워드 → 포토 → 심층 순) */
  function hKeywords(used) {
    KW.list = kwClusters(); KW.cards = [];
    if (!KW.list.length) return '';
    var pool = allHomeGroups().sort(byHotDesc), mine = {}, keep = [], cards = [];
    /* 키워드마다 서로 다른 기사: 앞 순위 키워드가 쓴 묶음은 뒤 키워드에서 뺀다. 기사가 2개 미만이면 그 키워드는 접는다. */
    [2, 1].forEach(function (min) {
      KW.list.forEach(function (c) {
        if (keep.length >= 5 || keep.indexOf(c) >= 0 || (min === 1 && keep.length >= 3)) return;
        var gs = c.groups.filter(function (g) { return !used[g.id] && !mine[g.id]; }).slice(0, 3);
        if (gs.length < min) return;
        gs.forEach(function (g) { mine[g.id] = 1; }); keep.push(c); cards.push(gs);
      });
    });
    KW.list = keep; KW.cards = cards;
    if (!KW.list.length) return '';
    Object.keys(mine).forEach(function (id) { used[id] = 1; });
    return '<section class="sec6" aria-labelledby="h-kw"><div class="sec6-h"><h2 id="h-kw">오늘의 핵심 키워드 ' + info('같은 단어가 여러 사건 제목에 걸쳐 나오면 키워드로 묶습니다. 화제도순입니다.') + '</h2></div>' +
      '<div class="h-kws" role="group" aria-label="핵심 키워드">' + KW.list.map(function (c, i) {
        return '<button type="button" class="h-kw" data-kw="' + i + '" aria-pressed="' + (i === 0) + '"><span class="n num">#' + (i + 1) + '</span><span>' + esc(c.word) + '</span></button>';
      }).join('') + '</div><div class="h-cards" id="kwCards">' + kwCardsHTML(0) + '</div></section>';
  }
  function hPhotos(used) {
    var kws = KW.list.map(function (c) { return c.word; });
    var rows = arr(V.story_groups.groups).filter(function (g) { return !used[g.id] && groupImg(g) && !kws.some(function (w) { return g.title.indexOf(w) >= 0; }); }).sort(byHotDesc).slice(0, 10);
    if (rows.length < 4) return '';
    rows.forEach(function (g) { used[g.id] = 1; });
    return '<section class="sec6" aria-labelledby="h-ph"><div class="sec6-h"><h2 id="h-ph">오늘의 포토 저널리즘</h2><div class="h-arrows"><button type="button" data-scroll="-1" aria-label="이전 사진">' + ic('i-chev-l') + '</button><button type="button" data-scroll="1" aria-label="다음 사진">' + ic('i-chev-r') + '</button></div></div>' +
      '<div class="h-ph" id="phRow">' + rows.map(function (g) {
        var art = gArt(g);
        return '<figure class="stl" data-art="' + artAttr(art) + '"><span class="ph">' + img(groupImg(g), g.title) + scrapBtn(art) + '</span><figcaption><h3 class="clamp2">' + sgTitle(g) + '</h3><div class="src">' + pressLine(g) + '</div></figcaption></figure>';
      }).join('') + '</div></section>';
  }
  function hDeepRank(used) {
    var by = sgIndex(), deep = [];
    arr(V.story_groups.home && V.story_groups.home.lanes).forEach(function (ln) {
      var cand = arr(ln.groups).map(function (id) { return by[id]; }).filter(function (x) { return x && sgHomeOk(x) && !used[x.id]; });
      var g = cand.filter(groupImg)[0] || cand[0];
      if (g) { used[g.id] = 1; deep.push(g); }
    });
    deep = deep.slice(0, 6);
    var rank = allHomeGroups().filter(groupImg).sort(byHotDesc).slice(0, 5);
    var s = '<div class="sec6 h-dr"><section aria-labelledby="h-deep"><div class="sec6-h"><h2 id="h-deep">분야별 심층 보도</h2><a class="sec6-more" href="' + ROOT + '#/sections">더보기 ' + ic('i-chev-r') + '</a></div><div class="h-deep">' + deep.map(function (g) {
      var sum = groupSummary(g, 2), art = gArt(g);
      return '<article class="h-di stl" data-art="' + artAttr(art) + '"><div class="bd"><span class="lab">' + esc(g.lane_name) + '</span><h3 class="clamp3">' + sgTitle(g) + '</h3>' + (sum ? '<p class="clamp2">' + esc(sum) + '</p>' : '') + '<div class="src">' + pressLine(g) + '</div></div><span class="ph">' + img(groupImg(g), g.title) + scrapBtn(art) + '</span></article>';
    }).join('') + '</div></section>';
    s += '<aside aria-labelledby="h-rk"><div class="sec6-h"><h2 id="h-rk">실시간 이슈 맵 랭킹</h2></div><div class="h-rk-cap">화제도순 · 가장 많이 다뤄진 사건</div><ol class="h-rk">' + rank.map(function (g, i) {
      return '<li class="stl" data-art="' + artAttr(gArt(g)) + '"><span class="no">' + (i < 9 ? '0' : '') + (i + 1) + '</span><span class="ph">' + img(groupImg(g), g.title) + '</span><div><h4 class="clamp2">' + sgTitle(g) + '</h4><div class="src"><span class="pm">기사 <b class="num">' + n(g.article_count) + '</b>건</span><span class="mt">' + hotMark(g, 'hot-sm') + '</span></div></div></li>';
    }).join('') + '</ol>' +
      '<a class="h-map" href="' + ROOT + '#/track"><svg viewBox="0 0 72 60" aria-hidden="true"><line class="ln" x1="36" y1="30" x2="12" y2="14"/><line class="ln" x1="36" y1="30" x2="60" y2="12"/><line class="ln" x1="36" y1="30" x2="14" y2="48"/><line class="ln" x1="36" y1="30" x2="62" y2="46"/><circle class="nd" cx="12" cy="14" r="6"/><circle class="nd" cx="60" cy="12" r="5"/><circle class="nd" cx="14" cy="48" r="5"/><circle class="nd" cx="62" cy="46" r="6"/><circle class="nd c" cx="36" cy="30" r="9"/></svg><div><b>이슈 맵 탐색</b><span>이어지는 사건이 며칠째 계속되는지 추적 화면에서 한눈에 확인하세요.</span></div></a></aside></div>';
    return s;
  }
  /* 장부 분석: 지난 해 같은 날 가장 널리 보도된 기사 */
  var OTD = { d: null, st: 'idle' };
  function loadOtd() {
    var box = document.getElementById('otdBox'); if (!box) return;
    if (OTD.d) return fillOtd(box);
    if (OTD.st === 'loading') return; OTD.st = 'loading';
    getJSON('data/ledger/analysis/onthisday/' + today().slice(5) + '.json?ts=' + Math.floor(Date.now() / 86400000)).then(function (j) { OTD.d = arr(j); }).catch(function () { OTD.d = []; })
      .then(function () { OTD.st = 'done'; fillOtd(document.getElementById('otdBox')); });
  }
  function fillOtd(box) {
    if (!box) return;
    var t = today(), rows = arr(OTD.d).filter(function (r) { return r[0] < +t.slice(0, 4); }).sort(function (a, b) { return b[0] - a[0]; });
    if (!rows.length) { box.remove(); return; }
    box.innerHTML = '<section class="sec6" aria-labelledby="h-otd"><div class="sec6-h"><h2 id="h-otd">지난 오늘 ' + info('수집해 둔 기사 장부에서, 지난 해 같은 날 여러 언론이 다룬 기사를 골랐습니다.') + '</h2></div><ul class="otd">' +
      rows.slice(0, 8).map(function (r) {
        var href = /^https?:/.test(r[3]) ? r[3] : 'https://search.naver.com/search.naver?where=news&query=' + encodeURIComponent(r[1]);
        return '<li><b class="num">' + (+t.slice(0, 4) - r[0]) + '년 전</b><a href="' + url(href) + '" target="_blank" rel="noopener noreferrer" class="clamp1">' + esc(r[1]) + '</a><span>' + esc(r[2]) + ' · ' + r[0] + '</span></li>';
      }).join('') + '</ul></section>';
  }
  function viewToday() {
    var sg = V && V.story_groups;
    if (!sg || !arr(sg.groups).length || !sg.home) return '<div class="v6">' + empty('오늘의 사건을 모으는 중이에요', '') + '</div>';
    var by = sgIndex(), hero = by[sg.home.hero], all = allHomeGroups();
    if (!hero || !sgHomeOk(hero)) hero = all[0];
    if (!hero) return '<div class="v6">' + empty('오늘의 사건을 모으는 중이에요', '') + '</div>';
    /* 이슈 브리핑 = 히어로 + 화제도 높은 사건 3개(사진·시간대 기록이 있는 것 우선). 누르면 큰 화면과 추이가 함께 바뀐다. */
    var rest = all.filter(function (g) { return g.id !== hero.id && groupImg(g); }).sort(byHotDesc);
    var withSeries = rest.filter(function (g) { return trendSeries(g); });
    HERO.list = [hero].concat(withSeries.concat(rest.filter(function (g) { return withSeries.indexOf(g) < 0; })).slice(0, 3));
    var used = {}, kw = hKeywords(used);
    HERO.list.forEach(function (g) { used[g.id] = 1; });
    var ph = hPhotos(used), dr = hDeepRank(used);
    setTimeout(loadOtd, 0);
    return '<div class="v6"><div class="h-top"><div id="heroBox">' + hHero(hero) + '</div><div class="h-side">' + hBrief(HERO.list) +
      '<section class="h-box h-trend" id="trendBox" aria-label="보도량 추이">' + trendHTML(hero) + '</section></div></div>' + kw + ph + dr + '<div id="otdBox"></div></div>';
  }

  /* ── 분야별 ── */
  var SEC_ORDER = ['주요', '정치', '경제', '사회', '세계', 'IT·과학', '건강', '환경', '문화·연예', '스포츠'];
  var SEC_SEL = '전체', SECALL = [];
  function secData() {
    var raw = (D && D.sections) || {}, out = {}, alias = { '과학': 'IT·과학', '문화': '문화·연예', '연예': '문화·연예' };
    Object.keys(raw).forEach(function (k) {
      var nk = alias[k] || k, list = arr(raw[k]); if (!list.length) return;
      var o = out[nk] || (out[nk] = []), seen = {};
      o.forEach(function (x) { seen[x.title] = 1; });
      list.forEach(function (x) { if (x && x.title && !seen[x.title]) { seen[x.title] = 1; o.push(Object.assign({}, x, { cat: nk })); } });
    });
    /* 사진이 있는 기사를 앞에 둔다(모든 기사에 썸네일을 붙이기 위해) */
    Object.keys(out).forEach(function (k) {
      out[k] = out[k].filter(function (x) { return x.img; }).concat(out[k].filter(function (x) { return !x.img; }));
    });
    SECALL = []; Object.keys(out).forEach(function (k) { SECALL = SECALL.concat(out[k]); });
    return out;
  }
  function secKeys(S) {
    return Object.keys(S).sort(function (a, b) {
      var ia = SEC_ORDER.indexOf(a), ib = SEC_ORDER.indexOf(b); return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
    });
  }
  function itemHot(x) { return Math.max(x.related || 1, hotForTitle(x.title, SECALL)); }
  function sArt(x, cat) { return { u: x.url, t: x.title, p: x.press, i: x.img, c: cat || x.cat || '', s: '' }; }
  function sMeta(x) {
    var t = x.time ? relTime(x.time) : '';
    return '<span class="pm">' + pressMark(x.press) + '</span><span class="mt">' + hotMark(itemHot(x), 'hot-sm') + (t ? '<span class="num">' + esc(t) + '</span>' : '') + '</span>';
  }
  function sLead(x) {
    var hit = arr(V && V.story_groups && V.story_groups.groups).filter(function (g) {
      return g.lead && arr(g.items).some(function (it) { return it.url === x.url || it.title === x.title; });
    })[0];
    return hit ? hit.lead : '';
  }
  function sCard(x, cls, catLabel, body) {
    return '<article class="s-c stl ' + cls + '" data-art="' + artAttr(sArt(x, catLabel)) + '">' + body + '</article>';
  }
  function sLive(x) { var ms = Date.parse(x.time); return !isNaN(ms) && Date.now() - ms < 3 * 3600000 ? '<span class="pill hot"><i class="d"></i>LIVE 업데이트</span>' : ''; }
  function catOfTitle(S, x) {
    if (x.cat && x.cat !== '주요') return x.cat;
    var hit = Object.keys(S).filter(function (k) { return k !== '주요' && S[k].some(function (y) { return y.title === x.title; }); })[0];
    return hit || x.cat || '주요';
  }
  function sThumb(x, cat) { return '<span class="ph">' + img(x.img, x.press) + scrapBtn(sArt(x, cat)) + '</span>'; }
  function sLink(x, tag, cls) { return '<' + tag + ' class="' + cls + '"><a href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + escT(x.title) + '</a></' + tag + '>'; }
  function sSide(x, cat, cls) {
    return sCard(x, cls, cat, '<div class="bd"><span class="cat">' + esc(cat) + '</span>' + sLink(x, 'h3', 'clamp3') + '<div class="src">' + sMeta(x) + '</div></div>' + sThumb(x, cat));
  }
  function sSmall(x, cat) {
    return sCard(x, 's-sm', cat, sThumb(x, cat) + '<div class="bd"><span class="cat">' + esc(cat) + '</span>' + sLink(x, 'h3', 'clamp2') + '<div class="src">' + sMeta(x) + '</div></div>');
  }
  function sBig(x, cat) {
    var sum = sLead(x);
    return sCard(x, 's-big', cat, '<div class="bd"><span class="cat">' + esc(cat) + '</span>' + sLink(x, 'h3', 'clamp3') + (sum ? '<p class="clamp2">' + esc(sum) + '</p>' : '') + '<div class="src">' + sMeta(x) + sLive(x) + '</div></div>' + sThumb(x, cat));
  }
  function sFlash(S) {
    var used = {};
    function take(keys) {
      for (var pass = 0; pass < 2; pass++) for (var i = 0; i < keys.length; i++) {
        var list = arr(S[keys[i]]);
        for (var j = 0; j < list.length; j++) { var x = list[j]; if (used[x.title] || (pass === 0 && !x.img)) continue; used[x.title] = 1; return x; }
      }
      return null;
    }
    var big = take(['주요', '정치']); if (!big) return '';
    var s1 = take(['경제', '정치']), s2 = take(['사회', '세계', '정치']), ph = take(['세계', '정치', '경제']);
    var st = take(['주요', '경제', '정치']), a = take(['IT·과학']), b = take(['문화·연예']), c = take(['스포츠', '건강']);
    var s = '<div class="s-flash">' + sBig(big, catOfTitle(S, big));
    if (s1) s += sSide(s1, catOfTitle(S, s1), 's-side');
    if (s2) s += sSide(s2, catOfTitle(S, s2), 's-side');
    if (ph) { var pc = catOfTitle(S, ph); s += sCard(ph, 's-photo', pc, sThumb(ph, pc) + '<div class="bd"><span class="cat">' + esc(pc) + '</span>' + sLink(ph, 'h3', 'clamp3') + '<div class="src">' + sMeta(ph) + '</div></div>'); }
    if (st) { var tc = catOfTitle(S, st); s += sCard(st, 's-strip', tc, sThumb(st, tc) + '<div class="bd"><small>' + esc(tc) + '</small>' + sLink(st, 'b', 'clamp2') + '</div><span class="mt">' + hotMark(itemHot(st), 'hot-sm') + '</span>' + ic('i-chev-r')); }
    [a, b, c].forEach(function (x) { if (x) s += sSmall(x, catOfTitle(S, x)); });
    return s + '</div>';
  }
  function sRow(x, cat) {
    return '<li class="it stl" data-art="' + artAttr(sArt(x, cat)) + '"><div><h4 class="clamp2"><a href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + escT(x.title) + '</a></h4><div class="src">' + sMeta(x) + '</div></div>' + sThumb(x, cat) + '</li>';
  }
  /* 매트릭스: 분야 카드는 2열. 카드 수가 홀수면 마지막 카드는 가로로 펼쳐 빈칸을 없앤다. */
  function sMatrix(S, keys) {
    var ks = keys.filter(function (k) { return k !== '주요'; });
    if (!ks.length) return '';
    return '<section class="sec6" aria-labelledby="s-mx"><div class="sec6-h"><h2 id="s-mx">분야별 실시간 뉴스 매트릭스</h2></div><div class="s-mx">' + ks.map(function (k, i) {
      var wide = i === ks.length - 1 && ks.length % 2 === 1;
      return '<article class="s-mc' + (wide ? ' span2' : '') + '"><h3>' + esc(k) + '</h3><ul' + (wide ? ' class="s-list"' : '') + '>' + S[k].slice(0, wide ? 6 : 3).map(function (x) { return sRow(x, k); }).join('') + '</ul></article>';
    }).join('') + '</div></section>';
  }
  function sCategory(S, k) {
    var list = S[k] || []; if (!list[0]) return '';
    var s = '<div class="s-flash">' + sBig(list[0], k);
    list.slice(1, 3).forEach(function (x) { s += sSide(x, k, 's-side'); });
    s += '</div>';
    var rest = list.slice(3, 21);
    if (rest.length) s += '<section class="sec6" aria-label="' + esc(k) + ' 기사 더 보기"><div class="sec6-h"><h2>' + esc(k) + ' 실시간 기사</h2></div><div class="s-mc"><ul class="s-list">' + rest.map(function (x) { return sRow(x, k); }).join('') + '</ul></div></section>';
    return s;
  }
  function secBody(sel) {
    var S = secData(), keys = secKeys(S);
    if (!keys.length) return empty('분야별 실시간 기사가 없어요', '');
    if (sel !== '전체' && S[sel]) return sCategory(S, sel);
    return sFlash(S) + sMatrix(S, keys);
  }
  function viewSections() {
    var S = secData(), keys = secKeys(S);
    if (!keys.length) return '<div class="v6"><div class="t-head"><h1>분야별 실시간 기사</h1></div>' + empty('분야별 실시간 기사가 없어요', '') + '</div>';
    if (SEC_SEL !== '전체' && !S[SEC_SEL]) SEC_SEL = '전체';
    return '<div class="v6"><div class="t-head"><h1>분야별 실시간 기사</h1></div><div class="s-chips" role="group" aria-label="분야">' +
      ['전체'].concat(keys).map(function (k) { return '<button type="button" class="s-chip" data-sec="' + esc(k) + '" aria-pressed="' + (k === SEC_SEL) + '">' + esc(k) + '</button>'; }).join('') +
      '</div><div id="secBody">' + secBody(SEC_SEL) + '</div></div>';
  }

  /* ── 추적 ── */
  var TRK_LANE = '';
  function caseState(c) {
    var d = daysFrom(c.last_date);
    if (d == null) return { pill: '', txt: c.last || '', f: '' };
    if (d <= 0) return { pill: 'blue', txt: '오늘 보도', f: 'live' };
    if (d < 7) return { pill: '', txt: d + '일 전 보도', f: '' };
    return { pill: 'warn', txt: d + '일째 조용', f: 'warn' };
  }
  function trailDate(t) { return String(t.date || '').replace(/\s/g, '').replace(/\.$/, ''); }
  /* 원문 주소가 없는 추적 이력은 빈 '#"' 대신 제목 검색 링크로 보낸다(다른 화면과 같은 규칙). */
  function trailHref(t) { return /^https?:\/\//i.test((t && t.url) || '') ? url(t.url) : 'https://search.naver.com/search.naver?where=news&query=' + encodeURIComponent((t && t.title) || ''); }
  /* ── 추적·일정 카드 사진: 기사 보도 사진 → 인물 사진 → 일러스트 ── */
  var ENT = {};
  function personIn(title) {
    var best = ''; Object.keys(ENT).forEach(function (nm) { if (nm.length >= 2 && String(title).indexOf(nm) >= 0 && nm.length > best.length) best = nm; });
    return best;
  }
  function trackPhoto(title, trail) {
    var t = String(title || ''), nm = (/이진우/.test(t) && /리트|만점|로스쿨/.test(t)) ? '' : personIn(t), words = hotWords(t).filter(function (w) { return w.length >= 3; });
    if (nm && ENT[nm]) return { src: ENT[nm], kind: 'person', name: nm };   // 인물이 제목에 있으면 그 인물 사진이 먼저
    var urls = {}; arr(trail).forEach(function (x) { urls[x.url] = 1; });
    var gs = arr(V && V.story_groups && V.story_groups.groups), pick = null;
    gs.forEach(function (g) {                       // 1) 이 추적의 보도 링크가 들어 있는 묶음의 사진
      if (pick) return; var im = groupImg(g);
      if (im && arr(g.items).some(function (x) { return urls[x.url]; })) pick = { src: im, kind: 'news' };
    });
    if (!pick) gs.forEach(function (g) {            // 2) 같은 인물·핵심어가 제목에 들어간 오늘 보도 사진
      if (pick) return; var im = groupImg(g); if (!im) return;
      var hay = g.title + ' ' + arr(g.items).map(function (x) { return x.title; }).join(' ');
      if ((nm && hay.indexOf(nm) >= 0) || (!nm && words.length && words.slice(0, 2).some(function (w) { return hay.indexOf(w) >= 0; }))) pick = { src: im, kind: 'news' };
    });
    if (!pick) {                                     // 2-b) 사건 제목·보도 제목의 긴 핵심어(4자 이상)가 들어간 오늘 보도 사진
      var ws = []; hotWords(t + ' ' + arr(trail).map(function (x) { return x.title; }).join(' ')).forEach(function (w) { if (w.length >= 4 && ws.indexOf(w) < 0) ws.push(w); });
      ws.some(function (w) { return gs.some(function (g) { var im = groupImg(g); if (im && (g.title + ' ' + arr(g.items).map(function (x) { return x.title; }).join(' ')).indexOf(w) >= 0) { pick = { src: im, kind: 'news' }; return true; } return false; }); });
    }
    if (!pick && nm && ENT[nm]) pick = { src: ENT[nm], kind: 'person', name: nm };   // 3) 인물 사진
    return pick;
  }
  var LANE_IC = { announce: 'M4 5v14M4 6h12l-2 3.5L16 13H4', investigate: 'M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.2 15.2 20 20', court: 'M12 4v16M6 20h12M5 8h14M5 8l-2.5 6a3 3 0 0 0 5 0zM19 8l-2.5 6a3 3 0 0 0 5 0z', closed: 'M5 12.5l4.5 4.5L19 7' };
  function laneSteps(lane, lanes) {
    var L = arr(lanes), idx = L.map(function (l) { return l.id; }).indexOf(lane);
    if (L.length < 2 || idx < 0) return '';   // 단계 근거가 없으면 그리지 않는다
    var w = 100 / (L.length - 1);
    return '<svg class="t-steps" viewBox="0 0 220 34" role="img" aria-label="진행 단계: ' + esc((L[idx] || {}).name || '') + '"><line class="bg" x1="12" x2="208" y1="11" y2="11"/><line class="fg" x1="12" x2="' + (12 + 196 * idx / (L.length - 1)).toFixed(1) + '" y1="11" y2="11" style="--len:' + (196 * idx / (L.length - 1)).toFixed(1) + '"/>' +
      L.map(function (l, i) { var x = 12 + 196 * i / (L.length - 1); return '<g data-ctip="' + esc(l.name + (i === idx ? ' · 현재 단계' : '')) + '" class="st' + (i < idx ? ' done' : i === idx ? ' now' : '') + '" style="--i:' + i + '"><circle cx="' + x.toFixed(1) + '" cy="11" r="' + (i === idx ? 6 : 4.5) + '"/>' + (i === idx ? '<circle class="rg" cx="' + x.toFixed(1) + '" cy="11" r="6"/>' : '') + '<text x="' + x.toFixed(1) + '" y="31">' + esc(String(l.name).replace(/·.*/, '')) + '</text></g>'; }).join('') + '</svg>';
  }
  function tPhoto(ph, title, lane) {
    var ico = '<svg class="fb" viewBox="0 0 24 24" aria-hidden="true"><path d="' + (LANE_IC[lane] || LANE_IC.announce) + '"/></svg>';
    if (ph) return '<div class="t-ph' + (ph.kind === 'person' ? ' person' : '') + '">' + ico + '<img data-lds-blur src="' + surl(ph.src) + '" alt="' + esc(ph.kind === 'person' ? ph.name + ' 사진' : '') + '" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.parentNode.classList.add(\'nophoto\');this.remove()"></div>';
    return '<div class="t-ph ph-art"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + (LANE_IC[lane] || LANE_IC.announce) + '"/></svg></div>';
  }
  function caseCard(c) {
    var d = daysFrom(c.start), st = caseState(c), on = followedAny(c).length > 0;
    var tr = arr(c.trail).slice(-3);
    return '<article class="t-case' + (c.auto ? ' auto' : '') + '" data-lane="' + esc(c.lane) + '" data-case="' + esc(c.id) + '"' + (TRK_LANE && c.lane !== TRK_LANE ? ' hidden' : '') + '>' +
      '<button type="button" class="t-follow" data-follow="' + esc(c.id) + '" data-ids="' + esc(idsOf(c).join(' ')) + '" aria-pressed="' + (on ? 'true' : 'false') + '" aria-label="' + escT(c.title) + ' 추적 알림 받기" title="' + (on ? '추적 중 · 누르면 해제' : '추적 알림 받기') + '">' + ic('i-bell') + '</button>' +
      tPhoto(trackPhoto(c.title, c.trail), c.title, c.lane) + '<div class="t-bd">' +
      '<h3>' + escT(c.title) + '</h3><div class="t-age">' + (d != null ? '<b class="num"><span data-count="' + d + '">' + d + '</span>일째</b>' : '') + (st.txt ? '<span class="pill ' + st.pill + '">' + (st.f === 'live' ? '<i class="d"></i>' : '') + esc(st.txt) + '</span>' : '') + '</div>' +
      laneSteps(c.lane, V && V.tracked && V.tracked.lanes) +
      '<ol class="t-tl">' + tr.map(function (t) {
        return '<li data-art="' + artAttr({ u: t.url, t: t.title, p: '', i: '', c: '추적', s: c.title }) + '"><time class="num">' + esc(trailDate(t)) + '</time><a href="' + trailHref(t) + '" target="_blank" rel="noopener noreferrer" class="clamp2">' + escT(t.title) + '</a>' + hotMark(hotForTitle(t.title), 'hot-sm') + '</li>';
      }).join('') + '</ol><div class="t-foot ' + st.f + '"><i></i><span>' + esc(st.txt || '') + (c.start ? ' · 시작 ' + esc(fd(c.start, { short: true })) : '') + '</span></div></div></article>';
  }
  function spanLabel(a, b) {
    var x = Date.parse(a), y = Date.parse(b); if (isNaN(x) || isNaN(y)) return '';
    var d = Math.round((y - x) / 86400000); if (d < 1) return '같은 날';
    if (d < 31) return d + '일 뒤';
    var m = Math.round(d / 30.44), yr = Math.floor(m / 12), mm = m % 12;
    return (yr ? yr + '년 ' : '') + (mm ? mm + '개월 ' : '') + '뒤';
  }
  /* 한 줄 = 한 사안: 왼쪽 '발언·당시 보도' → 가운데 시간 간격 → 오른쪽 '같은 쟁점 이후 보도' */
  function pairSide(x, kind) {
    x = x || {};
    var rel = relLabel(x), headline = String(x.headline || '').trim(), has = /^https?:\/\//i.test(x.url || '');
    var quote = esc(x.quote_html || '').replace(/&lt;em&gt;/g, '<em>').replace(/&lt;\/em&gt;/g, '</em>');
    var hd = headline ? (has ? '<a class="hd" href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + esc(headline) + '</a>' : '<span class="hd">' + esc(headline) + '</span>') : '';
    var q = quote ? '<blockquote class="qt">' + (hd ? quote : (has ? '<a href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + quote + '</a>' : quote)) + '</blockquote>' : '';
    var who = x.press || x.src;
    return '<section class="pside ' + kind + '"><div class="pl"><b>' + (kind === 'then' ? '발언 · 당시 보도' : '같은 쟁점 · 이후 보도') + '</b><span class="num">' + esc(fd(x.iso || x.date || '', { short: true })) + (rel ? ' · ' + esc(rel) : '') + '</span></div>' +
      hd + q + (x.note ? '<p class="nt">' + esc(x.note) + '</p>' : '') +
      (who ? '<div class="bd">' + pressMark(who) + (x.bureau ? '<span class="by">' + esc(x.bureau) + '</span>' : '') + (headline ? hotMark(hotForTitle(headline), 'hot-sm') : '') + '</div>' : '') + '</section>';
  }
  function pairRow(p) {
    var nm = p.subject_type === 'person' ? p.subject : '', av = nm && ENT[nm] ? '<img data-lds-blur class="av" src="' + surl(ENT[nm]) + '" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' : '';
    var ty = { person: '인물', press: '언론사', org: '단체·기관' }[p.subject_type] || '';
    var gap = spanLabel(p.from || (p.old || {}).iso, p.to || (p.new || {}).iso);
    return '<article class="t-row">' +
      '<header class="pr-h">' + av + '<div><h3>' + esc(p.heading) + '</h3>' + (p.role ? '<span class="rl">' + esc(p.role) + '</span>' : '') + '</div>' + (ty ? '<span class="pill">' + ty + '</span>' : '') + (p.issue ? '<span class="pill hot">' + esc(p.issue) + '</span>' : '') + '</header>' +
      '<div class="pr-b">' + pairSide(p.old, 'then') +
      '<div class="pgap" aria-hidden="true"><svg viewBox="0 0 48 24"><path d="M2 12h40M34 4l8 8-8 8"/></svg>' + (gap ? '<span>' + esc(gap) + '</span>' : '') + '</div>' +
      pairSide(p.new, 'now') + '</div>' +
      (p.context ? '<p class="pr-c">' + esc(p.context) + (p.context_url ? ' <a href="' + url(p.context_url) + '" target="_blank" rel="noopener noreferrer">' + esc(p.context_label || '근거 보도') + '</a>' : '') + '</p>' : '') + '</article>';
  }
  function upTitle(u) { return /^https?:/.test(u.url || '') ? '<a href="' + url(u.url) + '" target="_blank" rel="noopener noreferrer">' + escT(u.title) + '</a>' : escT(u.title); }
  function upNote(u) { var x = u.note || (u.press ? u.press + (u.presses > 1 ? ' 등 언론사 ' + u.presses + '곳' : '') + (u.reported ? ' · ' + fd(u.reported, { short: true }) + ' 보도' : '') : ''); return x ? '<small>' + esc(x) + '</small>' : ''; }
  function upPhoto(u) {
    var ph = trackPhoto(u.title, []); if (ph && ph.kind !== 'person') ph = null;   // 낱말만 겹친 다른 기사 사진을 일정 사진으로 쓰지 않는다
    return ph ? '<div class="t-up-ph' + (ph.kind === 'person' ? ' person' : '') + '"><svg class="fb" viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="5" width="16" height="15" rx="2.5"/><path d="M4 10h16M8 3v4M16 3v4"/></svg><img data-lds-blur src="' + surl(ph.src) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.parentNode.classList.add(\'nophoto\');this.remove()"></div>' :
      '<div class="t-up-ph ph-art"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="5" width="16" height="15" rx="2.5"/><path d="M4 10h16M8 3v4M16 3v4"/></svg></div>';
  }
  /* ── 누적 추적(날짜별 아카이브를 이은 사건 줄기) ── */
  var TA = { list: null, cat: '', st: '', q: '', shown: 24, casesShown: 24, state: 'idle' };
  function loadThreads() {
    if (TA.list) { fillThreads(); fillCases(); return; }
    if (TA.state === 'loading') return; TA.state = 'loading';
    getJSON('data/ledger/analysis/track_history.json?ts=' + Math.floor(Date.now() / 3600000)).then(function (h) { TA.hist = h || {}; }).catch(function () { TA.hist = {}; })
      .then(function () { return getJSON('data/v4_tracks.json?ts=' + Math.floor(Date.now() / 1800000)); }).then(function (j) { TA.list = groupThreads(arr(j.threads)); }).catch(function () { TA.list = []; TA.err = 1; })
      .then(function () { TA.state = 'done'; fillThreads(); fillCases(); if (currentRoute.name === 'me') { softRender(); NB().bell(bellCount()); } });
  }
  function taState(t) { var d = daysFrom(t.last); if (d == null) return 'old'; d = -d >= 0 ? d : d; return d <= 3 ? 'live' : d <= 30 ? 'recent' : 'old'; }
  function taPhoto(t) {
    var nm = (/이진우/.test(evText(t)) && /리트|만점|로스쿨/.test(evText(t))) ? '' : (personIn(t.title) || arr(t.ent).filter(function (e) { return ENT[e]; })[0] || '');
    var src = nm && ENT[nm] ? ENT[nm] : t.img, person = !!(nm && ENT[nm]);
    if (!src) return '<div class="t-ph ph-art"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + LANE_IC.announce + '"/></svg></div>';
    return '<div class="t-ph' + (person ? ' person' : '') + '"><svg class="fb" viewBox="0 0 24 24" aria-hidden="true"><path d="' + LANE_IC.announce + '"/></svg><img data-lds-blur src="' + surl(src) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.parentNode.classList.add(\'nophoto\');this.remove()"></div>';
  }
  function taSpark(t) {
    var a = Date.parse(t.start), b = Date.parse(t.last), span = Math.max(1, b - a);
    var dots = arr(t.ev).map(function (e) { var x = 4 + (isNaN(Date.parse(e[0])) ? 0 : (Date.parse(e[0]) - a) / span) * 92; return '<circle class="ta-dot" data-ctip="' + esc(fd(e[0], { short: true }) + ' · ' + e[1]) + '" cx="' + x.toFixed(1) + '" cy="8" r="2.6"><title>' + esc(fd(e[0], { short: true }) + ' · ' + e[1]) + '</title></circle>'; }).join('');
    return '<svg class="ta-sp" viewBox="0 0 100 16" aria-hidden="true" ><line x1="4" x2="96" y1="8" y2="8"/>' + dots + '</svg>';
  }
  /* 장부 분석: 이 사건의 대표 인물·주제가 사건 이전에 보도된 이력(첫 보도 달·연도별 보도량) */
  function taHist(t) {
    var h = TA.hist && TA.hist[t.id]; if (!h || !h.years) return ''; if (['삼성','삼성전자','코스피','유럽','강원','진주','보령','이란','민주당','우크라'].indexOf(h.ent) >= 0) return '';
    var ys = Object.keys(h.years).filter(function (y) { return y <= String(t.start || '9999').slice(0, 4); }), mx = Math.max.apply(null, ys.map(function (y) { return h.years[y]; })) || 1;
    var bars = ys.map(function (y, i) { var v = h.years[y], hh = Math.max(2, Math.round(v / mx * 14)); return '<rect data-ctip="' + y + '년 ' + v + '건" x="' + (i * 7) + '" y="' + (16 - hh) + '" width="5" height="' + hh + '"><title>' + y + '년 ' + v + '건</title></rect>'; }).join('');
    return '<div class="ta-hist"><svg viewBox="0 0 ' + (ys.length * 7) + ' 16" width="' + (ys.length * 7) + '" height="16" aria-hidden="true">' + bars + '</svg><span><b>' + esc(h.ent) + '</b> 보도는 <b class="num">' + esc(String(h.first).replace('-', '.')) + '</b>부터 · 이전 <b class="num">' + n(h.n) + '</b>건</span></div>';
  }
  function taCard(t) {
    var st = taState(t), lab = st === 'live' ? '이어지는 중' : st === 'recent' ? '최근 30일' : '지난 사건';
    var ev = arr(t.ev), last = ev[ev.length - 1] || [], first = last[2] || '';
    var d0 = daysFrom(t.last);
    return '<article class="t-th stl" data-st="' + st + '" data-art="' + artAttr({ u: first, t: t.title, p: last[3] || '', i: t.img || '', c: '추적', s: '' }) + '">' + taPhoto(t) +
      '<div class="t-bd"><div class="ta-m"><span class="pill ' + (st === 'live' ? 'blue' : '') + '">' + (st === 'live' ? '<i class="d"></i>' : '') + lab + '</span>' + (t.cat ? '<span class="ta-c">' + esc(t.cat) + '</span>' : '') + (t.new ? '<span class="ta-c nw">새로 시작</span>' : '') + '</div>' +
      '<h3 class="clamp2">' + (/^https?:/.test(first) ? '<a href="' + url(first) + '" target="_blank" rel="noopener noreferrer">' + escT(t.title) + '</a>' : escT(t.title)) + '</h3>' + taSpark(t) + taHist(t) +
      '<ol class="ta-ev">' + ev.slice(-3).map(function (e) { return '<li><time class="num">' + esc(fd(e[0], { short: true })) + '</time><span class="clamp1">' + esc(e[1]) + '</span></li>'; }).join('') + '</ol>' +
      '<div class="ta-ft"><span class="num">' + esc(fd(t.start, { short: true })) + ' 시작</span><span>보도 <b class="num">' + t.days + '</b>일</span><span>기사 <b class="num">' + n(t.n) + '</b>건</span>' + (t.pr ? '<span>언론사 <b class="num">' + t.pr + '</b>곳</span>' : '') + '</div></div></article>';
  }
  /* 추적 중인 사건 모수: 편집 선정(8건)에 누적 추적 수백 건을 합쳐 보여준다 */
/* 자동으로 묶은 사건의 단계: 사건 제목과 핵심어가 겹치는 보도 가운데 가장 최근 제목에 절차 낱말이 '직접' 적힌 경우만 표시한다.
   근거가 없으면 단계를 비운다. '유야무야·종결'은 자동으로 붙이지 않는다(실존 인물에게 틀린 단계를 단정하던 문제, 2026-12-22). */
var LANE_PROC = [['court', /기소(?!권)|재판(?!소|부|관)|공판|선고|[1-3]심|항소|상고|징역|무죄|유죄|벌금형/], ['investigate', /수사(?!권|관|기관|청|처|본부|반|대)|압수수색|체포|구속|송치|입건|소환|청문회/], ['announce', /발표|공약|추진|예고|발의|지명|착수|출범/]];
function laneOf(title) { var s = String(title || '').replace(/불기소|재판소원/g, ''); for (var i = 0; i < LANE_PROC.length; i++) if (LANE_PROC[i][1].test(s)) return LANE_PROC[i][0]; return ''; }
function inferLane(t) { var core = coreToks(t.title), ev = arr(t.ev); for (var i = ev.length - 1; i >= 0; i--) { var w = coreToks(ev[i][1]), hit = Object.keys(w).filter(function (x) { return core[x]; }).length, l = hit >= 2 ? laneOf(ev[i][1]) : ''; if (l) return l; } return laneOf(t.title); }
function threadCase(t) { return { id: t.id, ids: idsOf(t), title: t.title, lane: inferLane(t), start: t.start, last_date: t.last, auto: true, trail: arr(t.ev).map(function (e) { return { date: fd(e[0], { short: true }), iso: e[0], title: e[1], url: e[2] }; }) }; }
var TOPIC_ORDER = ['정치', '사회', '경제', '세계', '과학', '문화·연예', '스포츠', '기타'];
var TOPIC_RULES = [['정치', /대통령|국회|의원|정당|민주당|국민의힘|탄핵|선거|장관|청문|영부인|대법원장/g], ['경제', /코스피|주가|환율|금리|부동산|아파트|수출|기업|삼성전자|현대차|매출|영업이익/g], ['세계', /미국|중국|일본|러시아|우크라|이스라엘|트럼프|유럽|나토|관세/g], ['과학', /엔비디아|젠슨|GPU|인공지능|반도체|우주|누리호|로켓|로봇/g], ['문화·연예', /배우|가수|영화|드라마|방송|콘서트|아이돌|예능/g], ['스포츠', /축구|야구|농구|올림픽|월드컵|선수|감독|리그/g], ['사회', /수능|교육부|학교|학생|경찰|검찰|법원|재판|화재|사고|병원|리트|로스쿨|만점/g]];
function topicOf(text, cat) { var s = String(text || ''), best = '', bs = 0; TOPIC_RULES.forEach(function (r) { var m = s.match(r[1]), n = m ? m.length : 0; if (n > bs) { bs = n; best = r[0]; } }); if (best) return best; if (['정치', '사회', '경제', '세계', '스포츠'].indexOf(cat) >= 0) return cat; if (cat === '과학' || cat === 'IT') return '과학'; if (cat === '문화' || cat === '연예') return '문화·연예'; return '기타'; }
function coreToks(s) { var stop = { '오늘': 1, '보도': 1, '기자': 1, '뉴스': 1, '관련': 1, '정부': 1, '대통령': 1, '지난': 1, '이번': 1, '올해': 1 }, out = {}, m = String(s || '').match(/[0-9A-Za-z가-힣]{2,}/g) || []; m.forEach(function (w) { w = w.replace(/(으로|에서|에게|까지|부터|은|는|이|가|을|를|에|의|와|과|도|로)$/, ''); if (w.length >= 2 && !stop[w]) out[w] = 1; }); return out; }
function evText(x) { return x.title + ' ' + arr(x.ent).join(' ') + ' ' + arr(x.ev || x.trail).map(function (e) { return Array.isArray(e) ? e[1] : e.title; }).join(' '); }
/* 같은 사건 판정: 같은 원문을 공유하거나, 두 '대표 제목'의 핵심어가 3개 이상·절반 넘게 겹칠 때만.
   (연표 전체·인물 이름까지 섞어 비교하면 조희대 탄핵 카드에 전기료 기사가 붙는다) */
function sameEvent(a, b) { var ua = {}; arr(a.ev || a.trail).forEach(function (e) { var u = Array.isArray(e) ? e[2] : e.url; if (/^https?:/.test(u || '')) ua[u] = 1; }); if (arr(b.ev || b.trail).some(function (e) { return ua[Array.isArray(e) ? e[2] : e.url]; })) return true; var ta = Object.keys(coreToks(a.title)), tb = coreToks(b.title), nb = Object.keys(tb).length, sh = ta.filter(function (w) { return tb[w]; }).length; return sh >= 3 && sh / Math.min(ta.length, nb) >= 0.5; }
function idsOf(x) { return x.ids || [x.id]; }
function followedAny(x) { var f = NB() ? NB().follows() : []; return idsOf(x).filter(function (i) { return f.indexOf(i) >= 0; }); }
function mergeThread(g, t) { g.ids = idsOf(g).concat(idsOf(t)); var seen = {}; g.ev.concat(t.ev).forEach(function (e) { seen[e[0] + '|' + e[1]] = e; }); g.ev = Object.keys(seen).map(function (k) { return seen[k]; }).sort(function (a, b) { return String(a[0]).localeCompare(String(b[0])); }); g.n = (g.n || 0) + (t.n || 0); g.pr = Math.max(g.pr || 0, t.pr || 0); g.start = g.start < t.start ? g.start : t.start; g.last = g.last > t.last ? g.last : t.last; g.days = {}; g.ev.forEach(function (e) { g.days[e[0]] = 1; }); g.days = Object.keys(g.days).length; g.ent = arr(g.ent).concat(arr(t.ent)).filter(function (e, i, a) { return a.indexOf(e) === i; }).slice(0, 5); if (!g.img) g.img = t.img; g.new = !!(g.new && t.new); g.cat = topicOf(evText(g), g.cat); return g; }
function groupThreads(list) { var out = []; arr(list).forEach(function (t) { var g = null; for (var i = 0; i < out.length; i++) { if (sameEvent(out[i], t)) { g = out[i]; break; } } if (g) mergeThread(g, t); else { t.cat = topicOf(evText(t), t.cat); out.push(t); } }); return out; }
function groupedHtml(rows) { return TOPIC_ORDER.map(function (topic) { var rs = rows.filter(function (c) { return (c.topic || topicOf(evText(c), c.cat)) === topic; }); if (!rs.length) return ''; return '<section class="t-topic" aria-label="' + esc(topic) + '"><h3 class="t-topic-h">' + esc(topic) + ' <span class="num">' + rs.length + '건</span></h3><div class="t-cases">' + rs.map(caseCard).join('') + '</div></section>'; }).join(''); }
function allCases() { var out = arr(V && V.tracked && V.tracked.cases).map(function (c) { c.topic = topicOf(evText(c), c.cat); return c; }); arr(TA.list).forEach(function (t) { var tc = threadCase(t); tc.topic = t.cat || topicOf(evText(t), t.cat); tc.ent = t.ent; var hit = null; for (var i = 0; i < out.length; i++) { if (sameEvent(out[i], tc)) { hit = out[i]; break; } } if (!hit) { out.push(tc); return; } hit.ids = idsOf(hit).concat(idsOf(tc).filter(function (i) { return idsOf(hit).indexOf(i) < 0; })); var seen = {}; arr(hit.trail).concat(tc.trail).forEach(function (e) { seen[(e.iso || e.date) + '|' + e.title] = e; }); hit.trail = Object.keys(seen).map(function (k) { return seen[k]; }).sort(function (a, b) { return String(a.iso || a.date).localeCompare(String(b.iso || b.date)); }); if (tc.start && (!hit.start || tc.start < hit.start)) hit.start = tc.start; if (tc.last_date && (!hit.last_date || tc.last_date > hit.last_date)) hit.last_date = tc.last_date; }); return out; }
function fillCases() {
  var box = document.getElementById('cases'); if (!box) return;
  var all = allCases(), rows = TRK_LANE ? all.filter(function (c) { return c.lane === TRK_LANE; }) : all;
  document.querySelectorAll('[data-lane-count]').forEach(function (el) { var id = el.getAttribute('data-lane-count'); el.textContent = n(id ? all.filter(function (c) { return c.lane === id; }).length : all.length); });
  var head = document.getElementById('tCasesCount'); if (head) head.textContent = n(all.length) + '건'; var sub = document.getElementById('tSubCount'); if (sub) sub.textContent = n(all.length);
  box.innerHTML = groupedHtml(rows.slice(0, TA.casesShown)) || '<p class="q-note">조건에 맞는 사건이 없어요.</p>';
  var more = document.getElementById('casesMore');
  if (more) more.innerHTML = rows.length > TA.casesShown ? '<button type="button" class="btn ta-more" data-cmore="1">추적 사건 더 보기 · ' + n(Math.min(24, rows.length - TA.casesShown)) + '건 ↓</button>' : '';
}
function taFilter() {
    var toks = SYN.tokens(TA.q);
    return arr(TA.list).filter(function (t) {
      if (TA.cat && t.cat !== TA.cat) return false;
      if (TA.st && taState(t) !== TA.st) return false;
      if (toks.length && !SYN.all(toks, t.title + ' ' + arr(t.ent).join(' ') + ' ' + arr(t.ev).map(function (e) { return e[1]; }).join(' '))) return false;
      return true;
    });
  }
  function fillThreads() {
    var box = document.getElementById('allTr'); if (!box) return;
    box.removeAttribute('aria-busy');
    var ch = document.getElementById('taChips');
    if (TA.err || !arr(TA.list).length) { box.innerHTML = '<p class="q-note">이어지는 사건을 불러오지 못했어요. 잠시 뒤 다시 열어 주세요.</p>'; return; }
    var rows = taFilter(), cats = TOPIC_ORDER;
    if (ch) ch.innerHTML = '<span class="ta-g ta-g-l">' + [['', '전체']].concat(cats.map(function (c) { return [c, c]; })).map(function (c) { return '<button type="button" class="s-chip" data-tcat="' + c[0] + '" aria-pressed="' + (TA.cat === c[0]) + '">' + c[1] + '</button>'; }).join('') + '</span><span class="ta-g ta-g-r">' +
      [['', '모든 상태'], ['live', '이어지는 중'], ['recent', '최근 30일'], ['old', '지난 사건']].map(function (c) { return '<button type="button" class="s-chip" data-tst="' + c[0] + '" aria-pressed="' + (TA.st === c[0]) + '">' + c[1] + '</button>'; }).join('') + '</span>';
    box.innerHTML = rows.length ? '<p class="ta-sum"><b class="num">' + n(rows.length) + '</b>개 사건</p><div class="ta-grid">' + rows.slice(0, TA.shown).map(taCard).join('') + '</div>' +
      (rows.length > TA.shown ? '<button type="button" class="btn ta-more" data-tmore="1">더 보기 · ' + n(Math.min(24, rows.length - TA.shown)) + '건 ↓</button>' : '') : '<p class="q-note">조건에 맞는 사건이 없어요.</p>';
  }
  function viewTrack() {
    if (!V) return '<div class="v6">' + empty('추적 데이터를 불러오지 못했어요', '') + '</div>';
    var trk = V.tracked, cases = arr(trk && trk.cases), lanes = arr(trk && trk.lanes), story = arr(V.storylines);
    var up = arr(V.upcoming).filter(function (u) { var d = daysFrom(u.date); return d != null && d <= 0; }).sort(function (a, b) { return String(a.date).localeCompare(String(b.date)); });
    var s = '<div class="v6"><div class="t-head"><h1>추적 <small>Issue Tracking</small></h1><p>사회의 주요 현안과 사건의 전개 과정을 실시간으로 추적합니다.</p></div>';
    s += '<div class="t-tabs" role="tablist" aria-label="진행 단계"><button type="button" role="tab" class="t-tab" data-lane="" aria-selected="' + (!TRK_LANE) + '">전체 <span class="c num" data-lane-count="" data-lds-roll>' + cases.length + '</span></button>' +
      lanes.map(function (l) { return '<button type="button" role="tab" class="t-tab" data-lane="' + esc(l.id) + '" aria-selected="' + (TRK_LANE === l.id) + '">' + esc(l.name) + ' <span class="c num" data-lane-count="' + esc(l.id) + '" data-lds-roll>' + l.count + '</span></button>'; }).join('') + '</div>';
    if (up.length) {
      var u0 = up[0], dn = -daysFrom(u0.date);
      s += '<section class="sec6" aria-labelledby="t-up"><div class="sec6-h"><h2 id="t-up">앞으로 일정 ' + info('기사 제목에 날짜가 적힌 재판·국회·정책 일정을 모았습니다. 제목은 보도된 그대로이며, 기일은 바뀔 수 있어요.') + '</h2></div><div class="t-up solo"><div class="t-up-main"><div class="dd"><span class="num">' + esc(fd(u0.date, { short: true })) + '</span>' + (dn > 0 ? '<em class="num">D-' + dn + '</em>' : '<em>오늘</em>') + '</div><div class="t-up-t"><b>' + upTitle(u0) + '</b>' + upNote(u0) + '</div>' + upPhoto(u0) + '</div></div>' +
        (up.length > 1 ? '<ul class="t-upl">' + up.slice(1).map(function (u, i) { var k = -daysFrom(u.date); return '<li' + (i > 5 ? ' class="fold-u" hidden' : '') + '><span class="dt num">' + esc(fd(u.date, { short: true })) + '<em>' + (k > 0 ? 'D-' + k : '오늘') + '</em></span><div><b>' + upTitle(u) + '</b>' + upNote(u) + '</div></li>'; }).join('') + '</ul>' +
          (up.length > 7 ? '<button type="button" class="btn ta-more" data-umore="1">일정 ' + (up.length - 7) + '건 더 보기 ↓</button>' : '') : '') + '</section>';
    }
    s += '<section class="sec6" aria-labelledby="t-cs"><div class="sec6-h"><h2 id="t-cs">추적 중인 사건 <span class="num" id="tCasesCount" data-lds-roll>' + cases.length + '건</span></h2></div><div id="cases">' + groupedHtml(cases.map(function (c) { c.topic = topicOf(evText(c), c.cat); return c; })) + '</div><div id="casesMore"></div></section>';
    s += '<section class="sec6" aria-labelledby="t-al"><div class="sec6-h"><h2 id="t-al">이어지는 사건 모아보기 ' + info('날짜별로 쌓인 보도에서 같은 인물·핵심어로 이어지는 사건을 자동으로 묶었습니다. 보도일이 이틀 이상이거나 이번 주 새로 시작한 사건입니다.') + '</h2></div>' +
      '<div class="ta-bar"><input type="search" id="tq" class="ta-q" placeholder="사건·인물 검색" aria-label="이어지는 사건 검색" maxlength="30" value="' + esc(TA.q) + '"><div class="ta-chips" id="taChips"></div></div><div id="allTr" class="ta-list" data-lds-skeleton="3" aria-busy="true"></div></section>';
    setTimeout(loadThreads, 0);
    var pairs = story.filter(function (x) { return x.kind === 'pair'; });
    if (pairs.length) {
      s += '<section class="sec6" aria-labelledby="t-pr"><div class="sec6-h"><h2 id="t-pr">같은 곳, 다른 보도 ' + info('같은 인물·언론사·단체가 같은 쟁점을 다룬 두 시점의 보도를 나란히 놓았습니다. 판단은 독자의 몫이에요.') + '</h2></div><div class="t-pairs" id="pairs">' +
        pairs.slice(0, 50).map(function (p, i) { return i < 6 ? pairRow(p) : pairRow(p).replace('<article class="t-row"', '<article class="t-row fold-r" hidden'); }).join('') + '</div>' + (pairs.length > 6 ? '<button type="button" class="btn ta-more" data-pmore="1">같은 곳, 다른 보도 더 보기 ↓</button>' : '') + '</section>';
    }
    return s + '</div>';
  }

  /* ── 검색 ── */
  /* 유의어 규칙은 assets/v6/syn.js 한 곳에 있다. EXACT 는 '입력한 말만 찾기' */
  var SYN = window.NBSyn, EXACT = false, EXACT_Q = '';
  function hl(text, toks) {
    var s = String(text || ''), re = SYN.mark(toks); if (!re) return esc(s);
    return s.split(re).map(function (p, i) { return i % 2 ? '<mark>' + esc(p) + '</mark>' : esc(p); }).join('');
  }
  function synNote(toks, raw) {
    var x = toks.filter(function (t) { return t.alts.length; });
    if (EXACT) return SYN.tokens(raw).some(function (t) { return t.alts.length; }) ? '<p class="q-note q-syn">입력한 말만 찾았어요. <button type="button" class="btn q-more" data-adv="syn">비슷한 말도 찾기</button></p>' : '';
    return x.length ? '<p class="q-note q-syn">' + x.map(function (t) { return '‘' + esc(t.t) + '’ → ' + esc(t.alts.slice(0, 4).join(' · ')); }).join(', ') + '도 함께 찾았어요. <button type="button" class="btn q-more" data-adv="syn">입력한 말만 찾기</button></p>' : '';
  }
  function searchPool() {
    var pool = [], seen = {};
    function add(o) { var k = o.title; if (!k || seen[k]) return; seen[k] = 1; pool.push(o); }
    arr(V && V.story_groups && V.story_groups.groups).forEach(function (g) {
      var hay = g.title + ' ' + arr(g.items).map(function (x) { return x.title; }).join(' ') + ' ' + (g.lead || '');
      add({ title: g.title, href: groupHref(g), ext: false, press: pressOf(g), img: groupImg(g), hay: hay, kind: g.lane_name || '묶음', t: g.latest });
    });
    arr(D && D.issues).forEach(function (it) {
      add({ title: it.title, href: issueHref(it.id), ext: false, press: it.press, img: it.image, hay: it.title + ' ' + arr(it.keywords).join(' ') + ' ' + arr(it.summary).join(' '), kind: it.category || '이슈', t: '' });
    });
    var S = secData();
    Object.keys(S).forEach(function (k) { S[k].forEach(function (x) { add({ title: x.title, href: x.url, ext: true, press: x.press, img: x.img, hay: x.title, kind: k, t: x.time }); }); });
    arr(D && D.more).forEach(function (m) { add({ title: m.title, href: m.url, ext: true, press: m.press, img: m.image || m.img, hay: m.title + ' ' + arr(m.keywords).join(' '), kind: '기사', t: '' }); });
    arr(V && V.tracked && V.tracked.cases).forEach(function (c) {
      add({ title: c.title, href: ROOT + '#/track', ext: false, press: '', img: '', hay: c.title + ' ' + arr(c.trail).map(function (t) { return t.title; }).join(' '), kind: '추적', t: c.last_date });
    });
    return pool;
  }
  /* ── 누적 기사 검색(월별 샤드) + 상세검색(서버 전문) ── */
  var PAST = { man: null, shards: {}, state: 'idle', cbs: [], all: false, more: 6, base: 'data/ledger/' };
  var ADV = { open: false, from: '', to: '', press: '', server: false, srv: null };
  var WORKER = 'https://newsboard-sync.pyw213.workers.dev';
  /* 기사 장부(data/ledger, 2005~) 우선, 없으면 예전 색인(data/search). 최근 6개월만 먼저 읽고, 기간을 고르거나 '전체 기간'을 누르면 필요한 달만 더 읽는다. */
  function pastNeed() {
    var ms = arr(PAST.man && PAST.man.months);
    if (PAST.all) return ms;
    if (ADV.from || ADV.to) return ms.filter(function (x) { return (!ADV.from || x.m >= ADV.from) && (!ADV.to || x.m <= ADV.to); });
    return ms.slice(0, PAST.more);
  }
  function loadPast(cb) {
    PAST.cbs.push(cb); if (PAST.state === 'loading') return; PAST.state = 'loading';
    var ts = '?ts=' + Math.floor(Date.now() / 3600000);
    (PAST.man ? Promise.resolve(PAST.man) : getJSON('data/ledger/manifest.json' + ts).then(function (m) { PAST.base = 'data/ledger/'; return m; })
      .catch(function () { PAST.base = 'data/search/'; return getJSON('data/search/manifest.json' + ts); })).then(function (m) {
      PAST.man = m;
      return Promise.all(pastNeed().filter(function (x) { return !PAST.shards[x.m]; }).map(function (x) {
        return getJSON(PAST.base + x.f + ts).then(function (d) { PAST.shards[x.m] = arr(d.items); }).catch(function () { PAST.shards[x.m] = []; });
      }));
    }).catch(function () { PAST.man = null; }).then(function () { PAST.state = 'idle'; var c = PAST.cbs; PAST.cbs = []; c.forEach(function (f) { f(); }); });
  }
  function pastFind(toks, adv) {
    var out = [], months = Object.keys(PAST.shards).sort().reverse();
    adv = adv || {};
    months.forEach(function (m) {
      if (adv.from && m < adv.from) return; if (adv.to && m > adv.to) return;
      PAST.shards[m].forEach(function (x) {
        if (adv.press && String(x.p).toLowerCase().indexOf(adv.press.toLowerCase()) < 0) return;
        if (SYN.all(toks, x.t + ' ' + x.p + ' ' + (x.k || ''))) out.push(x);
      });
    });
    return out;
  }
  function pastRow(x, toks) {
    if (!x.i && !x.u) x = Object.assign({}, x, { u: 'https://search.naver.com/search.naver?where=news&query=' + encodeURIComponent(x.t) });   // 장부에 원문 주소가 없으면 제목 검색 링크
    var href = x.i ? ROOT + '?issue=' + encodeURIComponent(x.i) : x.u, ext = !x.i;
    var link = ext ? ' target="_blank" rel="noopener noreferrer" href="' + url(x.u) + '"' : ' href="' + esc(href) + '"';
    return '<article class="q-it stl rel-pos" data-art="' + artAttr({ u: ext ? x.u : siteHref(href), t: x.t, p: x.p, i: '', c: '지난 기사', s: '' }) + '"><div><span class="pill">' + esc(fd(x.d, { short: true })) + '</span><h3 class="clamp2" style="margin-top:6px"><a' + link + '>' + hl(x.t, toks) + '</a></h3><div class="src"><span class="pm">' + pressMark(x.p) + '</span></div></div></article>';
  }
  function advHTML() {
    var ms = PAST.man ? arr(PAST.man.months).map(function (x) { return x.m; }) : [];
    var opt = function (sel) { return '<option value="">전체</option>' + ms.map(function (m) { return '<option' + (m === sel ? ' selected' : '') + '>' + m + '</option>'; }).join(''); };
    return '<button type="button" class="btn q-advb" data-adv="toggle" aria-expanded="' + ADV.open + '">상세검색</button>' +
      (ADV.open ? '<form class="q-adv" id="advForm"><label>기간 <select name="from">' + opt(ADV.from) + '</select> ~ <select name="to">' + opt(ADV.to) + '</select></label>' +
        '<label>언론사 <input type="text" name="press" value="' + esc(ADV.press) + '" maxlength="20" placeholder="예: 한겨레"></label>' +
        '<label class="chk"><input type="checkbox" name="server"' + (ADV.server ? ' checked' : '') + '> 전문검색 포함 (인물·사건 연표 전체, 서버 조회)</label>' +
        '<button type="submit" class="btn">검색</button></form>' : '');
  }
  function rawQ(toks) { return toks.map(function (t) { return t.t; }).join(' '); }
  function srvRows(toks) {
    var r = ADV.srv; if (!ADV.server) return '';
    if (!r || r.q !== rawQ(toks)) return '<p class="q-note">서버 전문검색 중…</p>';
    if (r.err) return '<p class="q-note">서버 전문검색에 연결하지 못했어요. 잠시 뒤 다시 시도해 주세요.</p>';
    if (!r.items.length) return '<p class="q-note">서버 전문검색(인물·사건 연표)에서는 찾지 못했어요.</p>';
    return '<h2 class="q-sub">인물·사건 연표 전문검색 ' + r.items.length + '건</h2><div class="q-list">' + r.items.map(function (e) {
      var l = e.url ? ' target="_blank" rel="noopener noreferrer" href="' + url(e.url) + '"' : '';
      return '<article class="q-it rel-pos"><div><span class="pill">' + esc(fd(e.d || '', { short: true })) + (e.name ? ' · ' + esc(e.name) : '') + '</span><h3 class="clamp2" style="margin-top:6px">' + (l ? '<a' + l + '>' : '') + hl(e.title, toks) + (l ? '</a>' : '') + '</h3>' + (e.src ? '<div class="src"><span class="pm">' + esc(e.src) + '</span></div>' : '') + '</div></article>';
    }).join('') + '</div>';
  }
  function fetchSrv(toks) {
    var q = rawQ(toks); if (!ADV.server || (ADV.srv && ADV.srv.q === q)) return;
    ADV.srv = null;
    fetch(WORKER + '/archive/search?q=' + encodeURIComponent(q) + '&n=40').then(function (r) { if (!r.ok) throw 0; return r.json(); })
      .then(function (j) { ADV.srv = { q: q, items: arr(j.items) }; }).catch(function () { ADV.srv = { q: q, items: [], err: 1 }; })
      .then(function () { fillPast(); });
  }
  var PASTCTX = null;
  function fillPast() {
    var box = document.getElementById('pastBox'); if (!box || !PASTCTX) return;
    box.removeAttribute('aria-busy');
    var toks = PASTCTX.toks;
    loadPast(function () {
      var res = pastFind(toks, ADV);
      // 최근 6개월에 거의 없으면 한 번만 1년 반까지 넓혀 찾는다(기간을 직접 고른 경우는 그대로)
      if (PAST.man && res.length < 5 && PAST.more < 18 && !PAST.all && !ADV.from && !ADV.to && arr(PAST.man.months).length > PAST.more) { PAST.more = 18; fillPast(); return; }
      var tot = res.length, today = PASTCTX.todayTitles || {};
      res = res.filter(function (x) { return !today[x.t]; });
      var head = '<div class="q-pasth"><h2 class="q-sub">지난 기사 ' + (PAST.man ? n(tot) + '건' : '') + '</h2>' + advHTML() + '</div>';
      var body = !PAST.man ? '<p class="q-note">지난 기사 색인을 불러오지 못했어요.</p>' :
        res.length ? '<div class="q-list">' + res.slice(0, PASTCTX.limit).map(function (x) { return pastRow(x, toks); }).join('') + '</div>' +
          (res.length > PASTCTX.limit ? '<button type="button" class="btn q-more" data-adv="more">더 보기 (' + n(res.length - PASTCTX.limit) + '건 남음)</button>' : '') :
        '<p class="q-note">' + (ADV.from || ADV.to || ADV.press ? '조건에 맞는 지난 기사가 없어요.' : '지난 기사에서도 찾지 못했어요.') + '</p>';
      if (PAST.man && tot < 5) body += '<p class="q-note"><a class="btn q-more" target="_blank" rel="noopener noreferrer" href="https://search.naver.com/search.naver?where=news&amp;query=' + encodeURIComponent(PASTCTX.raw) + '">네이버 뉴스에서 “' + esc(PASTCTX.raw) + '” 찾기</a></p>';
      var ms = arr(PAST.man && PAST.man.months), loaded = Object.keys(PAST.shards).sort(), rng = '';
      if (ms.length) {
        rng = '<p class="q-note">' + (loaded[0] || '') + ' ~ ' + (loaded[loaded.length - 1] || '') + ' 기사 ' + n(loaded.reduce(function (a, m) { return a + PAST.shards[m].length; }, 0)) + '건의 제목·언론사·키워드를 찾았어요.' +
          (loaded.length < ms.length ? ' <button type="button" class="btn q-more" data-adv="all">' + ms[ms.length - 1].m.slice(0, 4) + '년까지 전체 기간 찾기</button>' : '') + '</p>';
      }
      box.innerHTML = head + rng + body + srvRows(toks);
      fetchSrv(toks);
    });
  }
  function viewSearch(q) {
    if (q !== EXACT_Q) { EXACT = false; EXACT_Q = q; }
    var toks = SYN.tokens(q, EXACT);
    PAST.more = 6;
    var head = '<div class="q-head"><h1>' + (toks.length ? '“<em>' + esc(q) + '</em>” 검색 결과' : '검색') + '</h1>';
    if (!toks.length) return '<div class="v6">' + head + '<p>궁금한 사건·인물·키워드를 위 검색창에 입력해 보세요.</p></div></div>';
    var res = searchPool().map(function (o) {
      if (!SYN.all(toks, o.hay)) return null;
      o.sc = SYN.all(toks, o.title) ? 2 : 1; return o;
    }).filter(Boolean).sort(function (a, b) { return b.sc - a.sc || String(b.t).localeCompare(String(a.t)); });
    var total = res.length; res = res.slice(0, 40);
    var tt = {}; res.forEach(function (o) { tt[o.title] = 1; });
    PASTCTX = { toks: toks, raw: String(q || '').trim(), limit: 40, todayTitles: tt };
    head += '<p>' + (total ? '오늘 모은 기사·사건 중 ' + n(total) + '건이 맞아요.' : '오늘 모은 기사에서는 찾지 못했어요.') + ' 아래에서 지난 기사도 함께 찾아요.</p>' + synNote(toks, q) + '</div>';
    var pb = '<section id="pastBox" class="q-past" data-lds-skeleton="3" aria-busy="true"></section>';
    if (!total) return '<div class="v6">' + head + pb + '</div>';
    return '<div class="v6">' + head + '<div class="q-list">' + res.map(function (o) {
      var link = o.ext ? ' target="_blank" rel="noopener noreferrer" href="' + url(o.href) + '"' : ' href="' + esc(o.href) + '"';
      return '<article class="q-it stl rel-pos" data-art="' + artAttr({ u: o.ext ? o.href : siteHref(o.href), t: o.title, p: o.press, i: o.img, c: o.kind, s: '' }) + '"><div><span class="pill blue">' + esc(o.kind) + '</span><h3 class="clamp2" style="margin-top:6px"><a' + link + '>' + hl(o.title, toks) + '</a></h3><div class="src">' + pressMark(o.press) + (o.t ? '<span class="num">' + esc(fd(o.t, { short: true })) + '</span>' : '') + '</div></div><span class="ph">' + img(o.img, o.press) + '</span></article>';
    }).join('') + '</div>' + pb + '</div>';
  }

  /* ── 마이페이지 ── */
  var ME = { kw: '' };
  var DONUT = ['#2450e0', '#5d7ff0', '#f59e42', '#e0432f', '#b0b7c3'];
  function fillKwPast() {
    var box = document.getElementById('kwPast'); if (!box) return;
    box.removeAttribute('aria-busy');
    var w = box.getAttribute('data-kw'), toks = SYN.tokens(w);
    var tt = {}; kwMatch(w).forEach(function (g) { tt[g.title] = 1; });
    loadPast(function () {
      box.removeAttribute('aria-busy');
      if (!PAST.man) { box.innerHTML = '<p class="q-note">지난 기사 색인을 불러오지 못했어요.</p>'; return; }
      var res = pastFind(toks, {}).filter(function (x) { return !tt[x.t]; });
      box.innerHTML = '<h3 class="q-sub">“' + esc(w) + '” 지난 기사 ' + n(res.length) + '건</h3>' +
        (res.length ? '<div class="q-list">' + res.slice(0, 6).map(function (x) { return pastRow(x, toks); }).join('') + '</div><a class="btn q-more" href="' + ROOT + '?q=' + encodeURIComponent(w) + '">지난 기사 모두 보기·상세검색</a>' : '<p class="q-note">지난 기사에서도 찾지 못했어요.</p>');
    });
  }
  function kwMatch(w) {
    var t = SYN.tokens(w); if (!t.length) return [];
    return arr(V && V.story_groups && V.story_groups.groups).filter(function (g) {
      return SYN.all(t, g.title) || arr(g.items).some(function (x) { return SYN.all(t, x.title); });
    }).sort(byHotDesc);
  }
  /* 추적 중인 사건: 편집 선정 사건과, 누적 보도에서 자동으로 이은 사건(TA.list)을 함께 본다 */
  function followedCases() {
    return (TA.list ? allCases() : arr(V && V.tracked && V.tracked.cases)).filter(function (c) { return followedAny(c).length; });
  }
  function needThreads() {      // 자동 사건을 구독했는데 아직 목록이 없으면 불러와야 이름·새 보도를 보일 수 있다
    var ids = {}; arr(V && V.tracked && V.tracked.cases).forEach(function (c) { ids[c.id] = 1; });
    return !TA.list && NB() && NB().follows().some(function (i) { return !ids[i]; });
  }
  function newToday(c) { var d = today(); return arr(c.trail).filter(function (t) { return t.iso === d; }).length || (c.last_today ? 1 : 0); }
  var LATEST = null;              // 오늘 보도가 있는 누적 추적 사건(가벼운 목록)
  function bellCount() {
    if (!NB()) return 0;
    var p = NB().prefs(), k = 0;
    if (p.trackAlert) {
      k += followedCases().filter(newToday).length;
      if (!TA.list && LATEST) NB().follows().forEach(function (i) { if (LATEST.date === today() && LATEST.today[i]) k++; });
    }
    if (p.kwAlert) k += NB().keywords().filter(function (w) { return kwMatch(w).length; }).length;
    return k;
  }
  function ago2(ts) {
    var m = Math.max(0, Math.round((Date.now() - ts) / 60000));
    if (m < 1) return '방금'; if (m < 60) return m + '분 전'; if (m < 1440) return Math.floor(m / 60) + '시간 전';
    return Math.floor(m / 1440) + '일 전';
  }
  function alertCard(c, lanes) {
    var st = caseState(c), idx = lanes.map(function (l) { return l.id; }).indexOf(c.lane), nl = Math.max(1, lanes.length);
    var nw = newToday(c), lane = lanes[idx] || {};
    var f = nw ? '<div class="f new">' + ic('i-flame-f') + '오늘 새 보도 ' + nw + '건 추가</div>' : '<div class="f ok">' + ic('i-check') + esc(st.txt || '업데이트 완료') + '</div>';
    return '<article class="m-al"><span class="pill ' + (nw ? 'hot' : '') + '">' + (nw ? '<i class="d"></i>실시간 정보' : '업데이트') + '</span><h3 class="clamp2"><a href="' + ROOT + '#/track">' + escT(c.title) + '</a></h3>' +
      '<div class="src"><span>' + (lane.name ? '진행 단계 · ' + esc(lane.name) : '') + '</span><span class="num">' + (daysFrom(c.start) != null ? daysFrom(c.start) + '일째' : '') + '</span></div>' +
      (idx < 0 ? '' : '<div class="m-bar" data-ctip="진행 단계 ' + (idx + 1) + '/' + nl + ' · ' + esc(lane.name || '') + '" role="img" aria-label="진행 단계 ' + (idx + 1) + '/' + nl + '"><i style="width:' + (idx / nl * 100).toFixed(1) + '%"></i><i style="width:' + (100 / nl).toFixed(1) + '%"></i></div>') + f + '</article>';
  }
  function donut(items) {
    var tot = items.reduce(function (a, x) { return a + x.v; }, 0), R = 52, C = 2 * Math.PI * R, off = 0;
    var seg = items.map(function (x, i) {
      var len = x.v / tot * C, s = '<circle data-ctip="' + esc(x.k + ' ' + Math.round(x.v / tot * 100) + '% · ' + x.v + '건') + '" cx="70" cy="70" r="' + R + '" fill="none" stroke="' + DONUT[i % DONUT.length] + '" stroke-width="22" stroke-dasharray="' + len.toFixed(2) + ' ' + (C - len).toFixed(2) + '" stroke-dashoffset="' + (-off).toFixed(2) + '" transform="rotate(-90 70 70)"/>';
      off += len; return s;
    }).join('');
    return '<svg viewBox="0 0 140 140" role="img" aria-label="관심 분야 분포 도넛 차트">' + seg + '</svg>';
  }
  function viewMe() {
    var A = window.LetsAuth, user = A && A.user, name = user && (user.name || user.email) || '';
    var follows = followedCases(), scraps = NB().scraps(), reads = NB().reads(), kws = NB().keywords(), prefs = NB().prefs();
    var lanes = arr(V && V.tracked && V.tracked.lanes);
    var todayNew = follows.filter(newToday).length;
    var kwHit = kws.filter(function (w) { return kwMatch(w).length; }).length;
    var note = (prefs.trackAlert && todayNew) ? '오늘 관심 이슈 <b>' + todayNew + '건</b>에 새로운 보도가 있습니다.' :
      (prefs.kwAlert && kwHit) ? '관심 키워드 <b>' + kwHit + '개</b>와 관련된 오늘 보도가 있습니다.' :
        (follows.length || kws.length) ? '오늘은 관심 이슈에 새 보도가 없어요.' : '추적할 사건이나 관심 키워드를 담아 두면 새 보도를 이곳에서 알려드려요.';
    var s = '<div class="v6"><section class="m-prof" aria-label="내 정보"><div class="m-who"><span class="m-av">' + (name ? esc(name.trim().charAt(0).toUpperCase()) : ic('i-user')) + '</span><div><h1>' + (name ? esc(name) + ' 회원님' : '나의 뉴스 대시보드') + '</h1><span class="pill ' + (name ? 'blue' : '') + '">' + (name ? '로그인 회원' : '이 기기에 저장 중') + '</span></div>' +
      (A ? '<button type="button" class="m-edit" data-act="account">' + ic('i-user') + (name ? '수정' : '로그인') + '</button>' : '') + '</div>' +
      '<div class="m-stats"><div class="m-stat"><span>추적 중인 이슈</span><b class="num"><span data-count="' + follows.length + '">' + follows.length + '</span>건</b></div><div class="m-stat"><span>스크랩 기사</span><b class="num"><span data-count="' + scraps.length + '">' + scraps.length + '</span>건</b></div><div class="m-stat"><span>관심 키워드</span><b class="num"><span data-count="' + kws.length + '">' + kws.length + '</span>개</b></div><div class="m-stat"><span>읽은 기사</span><b class="num"><span data-count="' + reads.length + '">' + reads.length + '</span>건</b></div></div>' +
      '<div class="m-note">' + ic('i-bell') + '<span>' + note + '</span></div></section><div id="xpBox"></div>';

    /* 추적 중인 이슈 */
    s += '<section class="sec6" id="alerts" aria-labelledby="m-al"><div class="sec6-h"><h2 id="m-al">내가 추적 중인 이슈 실시간 알림</h2><a class="m-btn" href="' + ROOT + '#/track">추적 관리하기</a></div><div class="m-alerts">';
    if (follows.length) s += follows.slice(0, 6).map(function (c) { return alertCard(c, lanes); }).join('');
    else s += '<div class="m-empty"><b>아직 추적 중인 사건이 없어요</b><span>추적 화면의 사건 카드에서 종 모양 버튼을 누르면 이곳에 담기고, 새 보도가 나올 때 알려드려요.</span><a class="m-btn pri" href="' + ROOT + '#/track">추적 사건 둘러보기</a></div>';
    s += '</div></section>';

    /* 관심 키워드 피드 */
    var sugg = kwClusters().map(function (c) { return c.word; }).filter(function (w) { return kws.indexOf(w) < 0; }).slice(0, 5);
    if (!ME.kw || kws.indexOf(ME.kw) < 0) ME.kw = kws.filter(function (w) { return kwMatch(w).length; })[0] || kws[0] || '';
    s += '<section class="sec6" aria-labelledby="m-kw"><div class="sec6-h"><h2 id="m-kw">나의 관심 키워드 피드</h2></div><div class="m-kws">' + kws.map(function (w) {
      var c = kwMatch(w).length;
      return '<span class="m-kw" role="button" tabindex="0" data-mkw="' + esc(w) + '" aria-pressed="' + (w === ME.kw) + '">#' + esc(w) + ' <span class="n' + (c ? '' : ' z') + ' num">' + c + '</span><button type="button" class="x" data-kwdel="' + esc(w) + '" aria-label="' + esc(w) + ' 삭제">×</button></span>';
    }).join('') + '<form class="m-kwadd" id="kwForm"><input type="text" name="w" maxlength="20" placeholder="키워드 추가" aria-label="관심 키워드 추가" autocomplete="off"><button type="submit">추가</button></form></div>';
    if (!kws.length && sugg.length) s += '<p class="m-guide" style="margin-top:12px">오늘 많이 나온 말: ' + sugg.map(function (w) { return '<button type="button" class="chip" data-kwadd="' + esc(w) + '" style="margin:2px 4px 2px 0">+ ' + esc(w) + '</button>'; }).join('') + '</p>';
    var hits = ME.kw ? kwMatch(ME.kw).slice(0, 2) : [];
    if (hits.length) s += '<div class="m-feed">' + hits.map(function (g) {
      var sum = groupSummary(g, 2), art = gArt(g);
      return '<article class="m-fc stl rel-pos" data-art="' + artAttr(art) + '"><span><span class="pill blue">' + esc(g.lane_name || '이슈') + '</span></span><h3 class="clamp2">' + sgTitle(g) + '</h3>' + (sum ? '<p class="clamp2">' + esc(sum) + '</p>' : '') + '<div class="src">' + pressLine(g) + '</div></article>';
    }).join('') + '</div>';
    else if (kws.length) s += '<p class="m-guide" style="margin-top:14px">“' + esc(ME.kw || kws[0]) + '”이(가) 들어간 오늘 보도는 아직 없어요.</p>';
    if (ME.kw) s += '<div id="kwPast" class="q-past" data-kw="' + esc(ME.kw) + '" data-lds-skeleton="2" aria-busy="true"></div>';
    s += '</section>';

    /* 스크랩 · 읽은 뉴스 분석 */
    var list = scraps.length ? scraps : reads, seenU = {}, mix = scraps.concat(reads).filter(function (x) { if (seenU[x.u]) return false; seenU[x.u] = 1; return true; });
    var cats = {}; mix.forEach(function (x) { var k = x.c || '기타'; cats[k] = (cats[k] || 0) + 1; });
    var ck = Object.keys(cats).sort(function (a, b) { return cats[b] - cats[a]; }), dn = ck.slice(0, 4).map(function (k) { return { k: k, v: cats[k] }; });
    var rest = ck.slice(4).reduce(function (a, k) { return a + cats[k]; }, 0); if (rest) dn.push({ k: '기타', v: rest });
    var tot = mix.length;
    s += '<section class="sec6" aria-labelledby="m-sc"><div class="sec6-h"><h2 id="m-sc">최근 스크랩한 기사 &amp; 읽은 뉴스 분석</h2></div><div class="m-two"><div class="m-box">' +
      (list.length ? list.slice(0, 3).map(function (x) {
        var link = /^https?:/.test(x.u) ? ' target="_blank" rel="noopener noreferrer" href="' + url(x.u) + '"' : ' href="' + esc(x.u) + '"';
        return '<article class="m-sc stl"><span class="ph">' + img(x.i, x.p || x.t) + '</span><div><h3 class="clamp2"><a' + link + '>' + esc(x.t) + '</a></h3>' + (x.s ? '<p class="clamp2">' + esc(x.s) + '</p>' : '') + '<div class="src"><span><b>' + esc(x.c || '기사') + '</b> · ' + (scraps.length ? '스크랩 ' : '읽음 ') + ago2(x.ts) + '</span>' + (x.p ? pressMark(x.p) : '') + hotMark(hotForTitle(x.t), 'hot-sm') + '</div></div>' + (scraps.length ? '<button type="button" class="rm" data-unscrap="' + esc(x.u) + '" aria-label="스크랩 해제">×</button>' : '') + '</article>';
      }).join('') : '<div class="m-empty" style="border:0;padding:22px 0"><b>아직 스크랩한 기사가 없어요</b><span>기사 카드 사진의 북마크 버튼을 누르면 이곳에 모여요. 읽은 기사도 여기에 쌓입니다.</span><a class="m-btn pri" href="' + ROOT + '">오늘의 뉴스 보러 가기</a></div>') +
      '</div><aside class="m-box m-donut"><h3>나의 관심 분야 분포</h3>' +
      (tot ? donut(dn) + '<ul class="m-lg">' + dn.map(function (x, i) { return '<li><i style="background:' + DONUT[i % DONUT.length] + '"></i>' + esc(x.k) + '<b class="num">' + Math.round(x.v / tot * 100) + '%</b></li>'; }).join('') + '</ul><p class="sum">스크랩·읽은 기사 ' + tot + '건 중 ‘' + esc(dn[0].k) + '’ 분야를 가장 많이 봤어요.</p>' :
        '<p class="m-guide" style="padding:18px 0">기사를 읽거나 스크랩하면 관심 분야 분포가 이곳에 그려져요.</p>') + '</aside></div></section>';

    /* 알림 및 설정 */
    function tg(id, icon, label, sub, on) { return '<div class="m-tg">' + ic(icon) + '<label for="' + id + '">' + label + (sub ? '<small>' + sub + '</small>' : '') + '</label><button type="button" class="sw" role="switch" id="' + id + '" data-pref="' + id + '" aria-checked="' + (on ? 'true' : 'false') + '"></button></div>'; }
    s += '<section class="sec6" aria-labelledby="m-set"><div class="sec6-h"><h2 id="m-set">알림 및 설정</h2></div><div class="m-set"><div class="m-set-g">' +
      tg('kwAlert', 'i-bell', '키워드 속보 알림 받기', '관심 키워드가 오늘 보도에 나오면 상단과 벨에 알려요', prefs.kwAlert) +
      tg('weekly', 'i-news', '주간 이슈 요약 뉴스레터', '설정만 저장돼요 · 이메일 발송은 준비 중입니다', prefs.weekly) +
      tg('trackAlert', 'i-hourglass', '이슈 추적 실시간 알림', '추적 중인 사건에 오늘 보도가 있으면 알려요', prefs.trackAlert) +
      tg('daily', 'i-bell', '하루 한 번 요약 알림', '<span id="dailyNote">정오~밤 10시 사이, 새 보도가 있을 때만 한 번 알려요</span>', window.NBAlert && window.NBAlert.isOn()) +
      tg('dark', 'i-moon', '다크 모드 설정', '', NB().theme() === 'dark') + '</div></div>' +
      (A ? '<p class="m-guide"><button type="button" class="chip" data-act="activity">계정·로그인·좋아요 기록 열기</button></p>' : '') + '</section></div>';
    return s;
  }
  var DAILY = { bg: '켜짐 · 닫아 둬도 브라우저가 확인해 하루 한 번 알려요. 확인 시각은 브라우저가 정해요', open: '켜짐 · 이 브라우저에서는 렛츠뉴스를 열어 둔 동안에만 알려요. 크롬에서 앱으로 설치하면 닫아 둬도 받을 수 있어요',
    denied: '브라우저에서 알림이 차단돼 있어요. 주소창 왼쪽의 사이트 설정에서 알림을 허용해 주세요', none: '이 브라우저는 알림을 지원하지 않아요. 아이폰은 홈 화면에 추가한 뒤 켤 수 있어요', off: '' };
  function fillDaily() {
    var A = window.NBAlert, el = document.getElementById('dailyNote'); if (!A || !el) return;
    A.mode().then(function (m) { var e2 = document.getElementById('dailyNote'); if (e2 && DAILY[m]) e2.textContent = DAILY[m]; });
  }
  function searchBox() { var i = document.getElementById('gh-q'); if (i && currentRoute.name === 'search') i.value = currentRoute.q || ''; else if (i && !i.matches(':focus')) i.value = ''; }

  /* 두 시점 카드의 '· 오늘': 생성기(scripts/v4/build_home.py)가 새 시점에 늘 '오늘'을 붙여
     과거 기사까지 오늘 보도처럼 보이던 결함이 있었다. 화면에서 실제 날짜(iso)로 다시 계산하고,
     날짜가 없을 때만 데이터의 rel을 쓴다. */
  function relLabel(x) {
    var days = daysFrom(x && x.iso);
    if (days == null) return (x && x.rel) || '';
    if (days === 0) return '오늘';
    if (days < 0) return 'D-' + (-days);
    if (days === 1) return '어제';
    if (days < 30) return days + '일 전';
    var months = Math.max(1, Math.round(days / 30.44));
    var y = Math.floor(months / 12), mm = months % 12;
    if (y && mm) return y + '년 ' + mm + '개월 전';
    if (y) return y + '년 전';
    return mm + '개월 전';
  }
  function flipSide(x, now) {
    x = x || {};
    var rel = relLabel(x), head = String(x.headline || '').trim();
    /* 제목이 없는 카드(인용 중심 편집 앵커)는 빈 링크로 두지 않고 인용문을 카드 본문으로 보여 준다. */
    var quote = esc(x.quote_html || '').replace(/&lt;em&gt;/g, '<em>').replace(/&lt;\/em&gt;/g, '</em>');
    var hasUrl = /^https?:\/\//i.test(x.url || ''), body;
    if (head) {
      body = '<a href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + esc(head) + ' ' + hotMark(hotForTitle(head), 'hot-sm') + '</a>';
    } else if (quote) {
      var qin = '<span class="quote">' + quote + '</span>' + (x.src ? '<span class="who">' + esc(x.src) + '</span>' : '');
      body = hasUrl ? '<a class="q" href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + qin + '</a>' : '<div class="q">' + qin + '</div>';
    } else if (x.src) {
      body = hasUrl ? '<a href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">' + esc(x.src) + ' 원문 보기</a>' : '<span class="who">' + esc(x.src) + '</span>';
    } else {
      body = hasUrl ? '<a href="' + url(x.url) + '" target="_blank" rel="noopener noreferrer">원문 보기</a>' : '';
    }
    return '<div class="b' + (now ? ' nw' : '') + '">' + thumb({ img: x.img || x.image, press: x.press || x.src, title: head || x.src }) + '<time class="num">' + esc(fd(x.date, { short: true })) + (rel ? ' · ' + esc(rel) : '') + '</time>' + ((x.press || x.src) && head ? pressMark(x.press || x.src) : '') + body + '</div>';
  }

  /* ── 이슈 상세 ────────────────────────────────────────── */
  /* 이슈 찾기: 오늘 TOP 10 → 이슈 밖 목록 → 지난 이슈(아카이브에서 찾은 것) 순. */
  function findIssue(id) {
    return arr(D.issues).filter(function (x) { return x.id === id; })[0] ||
      arr(D.more).filter(function (x) { return x.id === id; })[0] ||
      (ARCH.issue && ARCH.issue.id === id ? ARCH.issue : null);
  }
  function lookupArchiveIssue(id) {
    /* data/archive/index.json의 최근 7일치를 순서대로 뒤져 id를 찾는다.
       build_pages.py가 같은 아카이브에서 정적 OG 페이지를 만들므로, 셸·화면이 함께 산다. */
    return getJSON('data/archive/index.json').then(function (idx) {
      var dates = (Array.isArray(idx) ? idx : []).slice(0, 7), chain = Promise.resolve(null);
      dates.forEach(function (d) {
        chain = chain.then(function (found) {
          if (found) return found;
          return getJSON('data/archive/' + d + '.json').catch(function () { return null; }).then(function (day) {
            var hit = day && arr(day.issues).filter(function (x) { return x.id === id; })[0];
            if (hit) { ARCH.issue = hit; ARCH.date = d; }
            return hit || null;
          });
        });
      });
      return chain;
    }).catch(function () { return null; });
  }
  function relatedIssues(it) {
    /* 같은 분야(+2) · 겹치는 인물·기관(+1개당) 순으로 오늘의 다른 이슈를 고른다. */
    var mine = {};
    arr(it.entities).forEach(function (e) { mine[e] = 1; });
    return arr(D.issues).filter(function (x) { return x.id !== it.id; }).map(function (x) {
      var sc = 0;
      if (x.category && x.category === it.category) sc += 2;
      arr(x.entities).forEach(function (e) { if (mine[e]) sc += 1; });
      return { it: x, sc: sc };
    }).filter(function (x) { return x.sc > 0; }).sort(function (a, b) { return b.sc - a.sc; }).slice(0, 4).map(function (x) { return x.it; });
  }
  function viewIssue(r) {
    var it = findIssue(r.id);
    /* TOP 10 밖 요약만 있는 건(D.more)은 흐름 탭이 없어 요약 화면으로, 아카이브에서 찾은
       지난 이슈는 당일 TOP 이슈였으므로 전체 화면으로 그린다. */
    var fromMore = !!it && arr(D.issues).filter(function (x) { return x.id === it.id; }).length === 0 &&
      arr(D.more).filter(function (x) { return x.id === it.id; }).length > 0;
    if (fromMore) {
      /* 직접 주소로 들어온 more 항목: 요약·흐름이 없어 막다른 화면이 되지 않게
         키워드가 겹치는 오늘의 TOP 이슈를 함께 보여준다. */
      var mkw = arr(it.keywords);
      var relMore = arr(D.issues).filter(function (x) {
        return arr(x.keywords).some(function (k) { return mkw.indexOf(k) >= 0; });
      }).slice(0, 4);
      return '<div class="view"><a class="back" href="' + BASE + '">' + ic('i-arrow-left') + ' 오늘의 이슈</a>' +
        '<div class="state">' + thumb(it, 'art-thumb-lg') + '<span class="badge">요약 정보만 있어요</span><h2>' + escT(it.title) + '</h2><p>' + pressMark(it.press) + ' 외 언론사 ' + n(issueStat(it).presses) + '곳이 ' + n(issueStat(it).mentions) + '건을 보도했습니다. 상세 흐름은 TOP 이슈에 든 사건만 제공합니다.</p>' +
        '<a class="btn" href="' + url(it.url) + '" target="_blank" rel="noopener noreferrer">원문 보기 ' + ic('i-external') + '</a></div>' +
        (relMore.length ? '<section class="sec"><div class="sec-h"><h2>관련된 오늘의 이슈</h2></div><div class="list">' + relMore.map(rowHTML).join('') + '</div></section>' : '') + '</div>';
    }
    if (!it) {
      return '<div class="view"><a class="back" href="' + BASE + '">' + ic('i-arrow-left') + ' 오늘의 이슈</a>' + empty('지나간 이슈이거나 주소가 달라요', '이슈는 매일 새로 묶입니다. 오늘의 이슈에서 다시 찾아보세요.', '오늘의 이슈 보기', BASE) + '</div>';
    }
    document.title = it.title + ' · 렛츠뉴스';
    var st = issueStat(it);
    var s = '<div class="view"><a class="back" href="' + BASE + '">' + ic('i-arrow-left') + ' 오늘의 이슈</a>' +
      '<div class="dhead"><div><span class="badge">#' + it.rank + ' · ' + esc(it.category) + '</span>' + (ARCH.issue && ARCH.issue.id === it.id ? ' <span class="badge">지난 이슈 · ' + esc(fd(ARCH.date)) + '</span>' : '') + '<h1>' + escT(it.title) + '</h1>' +
      '<p>' + esc(cleanText(deckText(it, 1, true))) + '</p>' +
      '<div class="meta">' + hotMark(st.src) + '<span>언론사 <b class="num">' + n(st.presses) + '</b>곳</span><span>기사 <b class="num">' + n(st.mentions) + '</b>건</span>' + freshness() + '</div>' +
      '<div style="margin-top:12px"><a class="btn" style="margin-top:0" href="' + url(it.url) + '" target="_blank" rel="noopener noreferrer">대표 기사 원문 · ' + pressMark(it.press) + ' ' + ic('i-external') + '</a></div></div>' +
      '<div class="dimg">' + img(it.image || (arr(it.gallery)[0] || {}).img || (arr(it.sources).filter(function (x) { return x && x.img; })[0] || {}).img, it.press || it.title) + '</div></div>';
    var g = it.gloss && Object.keys(it.gloss);
    if (g && g.length) s += '<dl class="gloss"><span class="sr-only">쉬운 말 풀이</span>' + g.map(function (k) { return '<div><dt>' + esc(k) + '</dt><dd>' + esc(it.gloss[k]) + '</dd></div>'; }).join('') + '</dl>';
    /* 핵심 사실: 첫 문장은 위 머리말에 있으므로 나머지 요약과 심층 한 줄만 모은다. 없으면 섹션을 만들지 않는다. */
    var summ = arr(it.summary), deep = it.ai && it.ai.deep;
    var facts = summ.slice(1).concat(deep && summ.indexOf(deep) < 0 ? [deep] : []);
    if (facts.length) s += '<section class="sec"><div class="sec-h"><h2>핵심 사실</h2></div><ul class="facts">' + facts.map(function (f) { return '<li>' + esc(f) + '</li>'; }).join('') + '</ul></section>';
    var rows = issueRows(it);
    s += factsHTML(it, rows) + pressDiffHTML(it, rows) + flowHTML(it, rows);
    var gal = arr(it.gallery).slice(0, 8);
    if (gal.length) {
      s += '<section class="sec"><div class="sec-h"><h2>사진으로 보는 이슈</h2><small class="num">' + gal.length + '장</small></div><div class="gal">' +
        gal.map(function (gg) { return '<figure><a href="' + url(gg.url) + '" target="_blank" rel="noopener noreferrer"><span class="gal-img">' + img(gg.img, gg.press || it.title) + '</span></a><figcaption>' + pressMark(gg.press) + '</figcaption></figure>'; }).join('') + '</div></section>';
    }
    var relNames = arr(it.entities).filter(isPersonName);
    if (relNames.length) {
      s += '<section class="sec" id="relPeople" hidden data-cat="' + esc(it.category || '') + '" data-names="' + esc(relNames.join('|')) + '"><div class="sec-h"><h2>관련 인물 ' + info('인물 정보는 렛츠피플의 정적 원장을 그대로 씁니다. 은퇴 ID는 대표 ID로 자동 연결되며, 정확히 한 사람과 맞을 때만 상세로 잇습니다.') + '</h2></div><div class="rel"></div></section>';
    }
    var relOrgNames = arr(it.entities).filter(function (e) { return typeof e === 'string' && e.length >= 2 && (ORG_NAME.test(e) || personType(e) === 'org'); });
    if (relOrgNames.length) {
      s += '<section class="sec" id="relOrgs" hidden data-names="' + esc(relOrgNames.join('|')) + '"><div class="sec-h"><h2>관련 기관·기업 ' + info('기관·기업 정보는 렛츠피플 org 원장 샤드로 연결합니다.') + '</h2></div><div class="rel"></div></section>';
    }
    var relLawRefs = extractLawRefs(it);
    if (relLawRefs.length) {
      s += '<section class="sec" id="relLaws" hidden data-refs="' + esc(relLawRefs.map(function (x) { return x.kind + ':' + x.name; }).join('|')) + '"><div class="sec-h"><h2>관련 법령·판례·의안 ' + info('렛츠로 정적 샤드와 정확히 일치하는 법령·판례·의안만 연결합니다.') + '</h2></div><div class="rel"></div></section>';
    }
    s += '<section class="sec dsec" id="sec-voice"><div class="sec-h"><h2>독자 반응</h2></div>' + voiceHTML(it) + '</section>';
    /* 예전 주소(?tab=context)는 합쳐진 보도 흐름으로 보낸다. */
    /* voice.json(약 380KB)은 '독자 반응'이 화면 가까이 올 때만 받는다 — 첫 화면 대역폭을 쓰지 않는다. */
    setTimeout(function () {
      var vo = document.getElementById('voiceCom');
      if (vo && 'IntersectionObserver' in window) {
        var vio = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { vio.disconnect(); loadVoice(it); } }); }, { rootMargin: '400px 0px' });
        vio.observe(vo);
      } else setTimeout(function () { loadVoice(it); }, 1200);
      if (r.tab) { var el = document.getElementById('sec-' + (r.tab === 'context' ? 'flow' : r.tab)); if (el && el.scrollIntoView) el.scrollIntoView(); }
    }, 0);
    var relIss = relatedIssues(it);
    if (relIss.length) {
      s += '<section class="sec"><div class="sec-h"><h2>관련 이슈</h2><small>같은 분야 · 겹치는 인물</small></div><div class="list">' + relIss.map(rowHTML).join('') + '</div></section>';
    }
    return s + '</div>';
  }
  /* ── 상세의 기사 목록은 하나 ──
     출처·보도 흐름·날짜별 흐름·지난 보도에 흩어져 같은 기사가 되풀이되던 것을 합친다.
     제목의 핵심어가 둘 이상 겹치거나, 인물 이름이 아닌 제목 말 하나와 키워드가 함께 겹치는 기사만 남긴다
     (같은 인물의 다른 사건, 범행 수법만 비슷한 다른 사건이 섞이던 문제). 어느 사건에나 나오는 말은 근거로 세지 않는다. */
  var STORY_GENERIC = /^(\d+대|\d명|흉기|살해|살인|찔러|찌른|징역|구속|송치|구형|선고|재판|검찰|경찰|법원|여성|남성|함께|AI|논란|의혹|단독|속보|종합|발표|공개|추진|최대|확정|\d+)(?:한|된|해|하는|당한)?$/;
  function wordHit(w, base) {
    if (base[w]) return true;
    return Object.keys(base).some(function (b) { return Math.min(b.length, w.length) >= 3 && (b.indexOf(w) === 0 || w.indexOf(b) === 0); });
  }
  function sameStory(it, title) {
    var head = coreToks(it.title), ent = coreToks(arr(it.entities).join(' ')), base = coreToks([it.title].concat(arr(it.entities), arr(it.keywords)).join(' '));
    var hit = Object.keys(coreToks(title)).filter(function (w) { return !STORY_GENERIC.test(w) && wordHit(w, base); });
    var th = hit.filter(function (w) { return wordHit(w, head); });
    return th.length >= 2 || (th.length === 1 && !wordHit(th[0], ent) && hit.length >= 2);
  }
  function titleKey(t) { return String(t || '').replace(/^\s*(\[[^\]]*\]|【[^】]*】|\([^)]*\))\s*/, '').replace(/[^0-9A-Za-z가-힣]+/g, '').toLowerCase().slice(0, 22); }
  function rowDay(x) {
    if (x.t) { var d = new Date(x.t); if (!isNaN(d)) return new Date(d.getTime() + 9 * 3600000).toISOString().slice(0, 10); }
    if (x.date) return String(x.date).slice(0, 10);
    var m = String((x.img_src || '') + ' ' + (x.url || '')).match(/\/(20\d\d)\/?(\d\d)\/?(\d\d)/);
    return m ? m[1] + '-' + m[2] + '-' + m[3] : '';
  }
  function issueRows(it) {
    var by = {}, out = [], all = arr(it.sources).concat(arr(it.timeline));
    arr(it.flow).forEach(function (d) { arr(d.items).forEach(function (x) { all.push(Object.assign({ date: d.date }, x)); }); });
    all = all.concat(arr(it.continuity), arr(it.past));
    /* 확실히 같은 사건인 제목들에 되풀이되는 말을 모아, 표현만 다른 기사(말 셋 이상 겹침)를 한 번 더 받아들인다. */
    var df = {}, ok = {}, seenT = {}, strong = 0;
    all.forEach(function (x) {
      if (!x || seenT[titleKey(x.title)]) return; seenT[titleKey(x.title)] = 1;
      if (!sameStory(it, x.title)) return;
      ok[x.title] = 1; strong++;
      Object.keys(coreToks(x.title)).forEach(function (w) { if (!STORY_GENERIC.test(w)) df[w] = (df[w] || 0) + 1; });
    });
    var min = Math.max(3, Math.ceil(strong * .12));
    function belongs(t) { return ok[t] || sameStory(it, t) || Object.keys(coreToks(t)).filter(function (w) { return df[w] >= min; }).length >= 3; }
    all.forEach(function (x) {
      var k = x && titleKey(x.title); if (!k || !belongs(x.title)) return;
      var im = x.img || x.image || '', g = by[k], day = rowDay(x);
      var relay = /news\.google\.com/.test(x.url || ''), dom = !x.press || /\.[a-z]{2,}\/?$/i.test(x.press);
      if (!g) { by[k] = g = { title: cleanText(x.title), url: x.url, press: x.press, t: x.t || '', day: day, img: im, desc: cleanText(x.desc, { bullets: true }), relay: relay, dom: dom }; out.push(g); return; }
      if (!g.img) g.img = im;
      if (!g.t && x.t) { g.t = x.t; g.day = day; }
      if (!g.day) g.day = day;
      if (!g.desc) g.desc = cleanText(x.desc, { bullets: true });
      /* 언론사 이름과 원문 주소는 늘 같은 기사에서 함께 가져온다. */
      if ((g.dom && !dom) || (g.dom === dom && g.relay && !relay)) { g.press = x.press; g.url = x.url; g.title = x.title; g.relay = relay; g.dom = dom; }
    });
    return out.sort(function (a, b) { return b.day.localeCompare(a.day) || (Date.parse(b.t) || 0) - (Date.parse(a.t) || 0); });
  }
  /* 새로 나온 내용: 먼저 나온 기사 제목·요약에 없던 숫자·절차가 처음 제목에 등장한 기사만 고른다. 문장을 지어내지 않는다. */
  var FACT_NUM = /\d[\d,.]*\s?(?:여\s?)?(?:천|만|억|조)?\s?(?:\d+[천만억]\s?)?(?:명|건|원|달러|%|퍼센트|배|곳|표|톤)|징역\s?\d+년/g;
  /* 절차 낱말은 따옴표 밖에서, 요구·부정·가정이 아닐 때만 센다("취소하라", "철회는 없다"를 사실로 세지 않게). */
  var FACT_ACT = /(?:압수수색|체포|구속영장|구속|송치|입건|소환|기소|구형|선고|무죄|유죄|항소|상고|사퇴|사임|해임|파면|가결|부결|의결|확정)(?!\s?(?:은|는|부터|해야|하라|요구|촉구|가능|검토|설|론|위기|여부|안|전|않|반대|주장|거부|계획|예고))/g;
  function newFacts(it, rows) {
    var norm = function (w) { return w.replace(/[\s,]/g, ''); }, seen = {}, out = [];
    function toks(s) { s = String(s || ''); return arr(s.match(FACT_NUM)).filter(function (w) { return norm(w) !== '100%'; }).map(function (w) { return ['num', norm(w)]; }).concat(arr(s.replace(/["“‘'][^"”’']*["”’']/g, ' ').match(FACT_ACT)).map(function (w) { return ['act', norm(w)]; })); }
    [it.title].concat(arr(it.summary)).forEach(function (s) { toks(s).forEach(function (k) { seen[k[1]] = 1; }); });
    rows.filter(function (x) { return x.t; }).reverse().forEach(function (x) {
      var nw = toks(x.title).filter(function (k) { return !seen[k[1]]; });
      nw.forEach(function (k) { seen[k[1]] = 1; });
      if (nw.length && x.day === rows[0].day) out.push({ x: x, k: nw[0][1] });
    });
    return out.reverse().slice(0, 4);
  }
  function factsHTML(it, rows) {
    var f = newFacts(it, rows); if (!f.length) return '';
    return '<section class="sec dsec" id="sec-new"><div class="sec-h"><h2>새로 나온 내용 ' + info('먼저 나온 기사 제목과 요약에 없던 숫자나 절차가 처음 등장한 기사입니다. 최신순이며, 내용은 각 언론사 원문에서 확인하세요.') + '</h2></div><ul class="nf">' +
      f.map(function (o) { return '<li><span class="pill blue">' + esc(o.k) + '</span><a href="' + url(o.x.url) + '" target="_blank" rel="noopener noreferrer">' + esc(o.x.title) + '</a><span class="nf-s">' + pressMark(o.x.press) + '<time class="num">' + esc(hm(o.x.t)) + '</time></span></li>'; }).join('') + '</ul></section>';
  }
  /* 언론사별 차이: 한 언론사만 제목에 쓴 말이 많은 순으로 고른다. 논조를 판정하지 않고 쓰인 말만 표시한다. */
  function pressDiff(it, rows) {
    var by = {}, list = [], df = {}, used = {}, pick = [];
    rows.forEach(function (x) { if (x.press && !x.dom && !by[x.press] && x.day && x.day === rows[0].day) { by[x.press] = 1; list.push({ x: x, w: Object.keys(coreToks(String(x.title).replace(/\[[^\]]*\]|\([^)]*\)/g, ' '))).filter(function (w) { return !/^\d/.test(w); }) }); } });
    if (list.length < 4) return null;
    function share(w) { return list.filter(function (o) { return o.w.some(function (v) { return v === w || (Math.min(v.length, w.length) >= 2 && (v.indexOf(w) === 0 || w.indexOf(v) === 0)); }); }).length; }
    list.forEach(function (o) { o.w.forEach(function (w) { if (!df[w]) df[w] = share(w); }); });
    var common = Object.keys(df).filter(function (w) { return df[w] >= Math.max(3, list.length * .3); }).sort(function (a, b) { return df[b] - df[a] || a.length - b.length; }).filter(function (w, i, a) { return !a.slice(0, i).some(function (v) { return v.indexOf(w) === 0 || w.indexOf(v) === 0; }); }).slice(0, 4);
    list.forEach(function (o) { o.u = o.w.filter(function (w) { return df[w] === 1; }); });
    list.sort(function (a, b) { return b.u.length - a.u.length; }).forEach(function (o) { if (pick.length < 5 && o.u.length >= 2) pick.push(o); });
    return pick.length >= 2 ? { common: common, pick: pick } : null;
  }
  function markWords(title, words) {
    var h = esc(title);
    words.slice().sort(function (a, b) { return b.length - a.length; }).slice(0, 3).forEach(function (w) { h = h.replace(new RegExp('(^|[^0-9A-Za-z가-힣&#])(' + w + '[가-힣]*)'), '$1<em class="uq">$2</em>'); });
    return h;
  }
  function pressDiffHTML(it, rows) {
    var p = pressDiff(it, rows); if (!p) return '';
    var src = '같은 날 같은 사건을 다룬 제목에서, 다른 언론사는 쓰지 않은 말을 표시했습니다. 원출처 ' + (it.origin || it.press || '') + (it.corrections ? ' · 정정 보도 ' + n(it.corrections) + '건' : '') + '.';
    return '<section class="sec dsec" id="sec-press"><div class="sec-h"><h2>언론사별 차이 ' + info(src) + '</h2></div>' +
      (p.common.length ? '<p class="pd-c">여러 곳이 함께 쓴 말 ' + p.common.map(function (w) { return '<span class="pill">' + esc(w) + '</span>'; }).join('') + '</p>' : '') +
      '<ul class="pd">' + p.pick.map(function (o) { return '<li>' + pressMark(o.x.press) + '<a href="' + url(o.x.url) + '" target="_blank" rel="noopener noreferrer">' + markWords(o.x.title, o.u) + '</a></li>'; }).join('') + '</ul></section>';
  }
  function flowHTML(it, rows) {
    var head = '<section class="sec dsec" id="sec-flow"><div class="sec-h"><h2>보도 흐름 ' + info('이 사건의 기사를 날짜별로 한 번씩만 모았습니다. 같은 제목의 기사는 하나로 합칩니다.') + '</h2></div>';
    var days = [], by = {}, mean = {};
    rows.forEach(function (x) { if (!x.day) return; if (!by[x.day]) { by[x.day] = []; days.push(x.day); } by[x.day].push(x); });
    if (!days.length) return head + empty('보도 흐름이 아직 없어요', '기사가 더 모이면 날짜순으로 이어서 보여드립니다.') + '</section>';
    arr(it.ai && it.ai.flow).forEach(function (f) { if (f && f.date) mean[f.date] = f.meaning; });
    function li(x) { return '<li>' + artRow(x, x.t && hm(x.t) !== '00:00' ? '<time class="num">' + esc(hm(x.t)) + '</time>' : '') + '</li>'; }
    function day(d, i) {
      /* 사진이 있는 기사를 앞에 두되, 앞·뒤 묶음 안에서는 최신순을 지킨다. */
      var cap = i ? 2 : 6, l = by[d], top = l.filter(function (x) { return x.img; }).concat(l.filter(function (x) { return !x.img; })).slice(0, cap);
      var a = l.filter(function (x) { return top.indexOf(x) >= 0; }), b = l.filter(function (x) { return top.indexOf(x) < 0; });
      return '<li><time class="num">' + esc(fd(d, { time: false })) + '</time>' + (mean[d] ? '<p class="fmean">' + esc(cleanText(mean[d])) + '</p>' : '') + '<ul>' + a.map(li).join('') + '</ul>' +
        (b.length ? '<details class="fmore"><summary>이날 기사 ' + n(b.length) + '건 더 보기</summary><ul>' + b.map(li).join('') + '</ul></details>' : '') + '</li>';
    }
    return head + '<ol class="flowdays">' + days.slice(0, 5).map(day).join('') + '</ol>' +
      (days.length > 5 ? '<details class="fmore"><summary>더 지난 보도 보기</summary><ol class="flowdays">' + days.slice(5).map(function (d, i) { return day(d, i + 5); }).join('') + '</ol></details>' : '') + '</section>';
  }

  /* ── 독자 반응: 실제 수집한 네이버 댓글(베스트·성별·연령·공감)과 블로그·카페 민심 ── */
  var VOICE = { d: null, st: 'idle' };
  function cmtLink(u) { return /^https?:/.test(u || '') ? url(u) : '#'; }
  function voiceHTML(it) {
    var o = it.opinion, s2 = '';
    if (o && o.total) {
      var g = o.gender || null, ages = o.ages || {}, ak = Object.keys(ages).filter(function (k) { return ages[k] > 0; });
      var lk = +o.like || 0, dk = +o.dislike || 0, lt = lk + dk;
      s2 += '<h3 class="sub">네이버 댓글 ' + info('네이버 뉴스 댓글을 공감순으로 수집했습니다. 성별·연령은 네이버가 공개한 댓글 작성자 통계이며, 댓글을 쓴 사람의 분포일 뿐 전체 여론이 아닙니다.') + '</h3>' +
        '<div class="kv"><div><b class="num">' + n(o.total) + '</b><span>댓글 수(' + n(o.articles) + '개 기사)</span></div>' +
        (lt ? '<div><b class="num">' + n(lk) + '</b><span>공감 합계</span></div><div><b class="num">' + n(dk) + '</b><span>비공감 합계</span></div>' : '') + '</div>';
      if (g && (g.male != null || g.female != null)) {
        var m = +g.male || 0, f = +g.female || 0;
        s2 += '<h4 class="sub2">성별 참여율</h4><div class="gbar" role="img" aria-label="남성 ' + m + '%, 여성 ' + f + '%"><span class="g-m" data-ctip="남성 ' + m + '%" style="width:' + m + '%"><b class="num">남성 ' + m + '%</b></span><span class="g-f" data-ctip="여성 ' + f + '%" style="width:' + f + '%"><b class="num">여성 ' + f + '%</b></span></div>';
      }
      if (ak.length) s2 += '<h4 class="sub2">연령대별 참여율</h4><div class="bars">' + ak.map(function (k) { return bar(k + '대', ages[k] + '%', ages[k], ''); }).join('') + '</div>';
      var top = arr(o.top).slice(0, 10);
      if (top.length) {
        s2 += '<h4 class="sub2">베스트 댓글 ' + info('공감 수가 많은 순입니다. 원문에서 달린 그대로 옮겼습니다.') + '</h4><ol class="bestc">' + top.map(function (c, i) {
          return '<li><span class="rk num">' + (i + 1) + '</span><p>' + esc(c.text) + '</p><span class="cm"><b class="num lk">공감 ' + n(c.like) + '</b><b class="num dk">비공감 ' + n(c.dislike) + '</b><a href="' + cmtLink(c.src) + '" target="_blank" rel="noopener noreferrer">댓글 원문 ' + ic('i-external') + '</a></span></li>';
        }).join('') + '</ol>';
      }
      if (arr(o.words).length) s2 += '<h4 class="sub2">댓글에 많이 쓰인 말</h4><div class="chips">' + o.words.slice(0, 14).map(function (w) { return '<span class="chip">' + esc(w[0]) + '</span>'; }).join('') + '</div>';
      var st = it.ai && it.ai.opinion && arr(it.ai.opinion.stances);
      if (st && st.length) s2 += '<h4 class="sub2">반응의 갈래 ' + info('댓글을 AI가 묶은 요약입니다. 참고용이며 원문 댓글에서 확인하세요.') + '</h4><div class="bars">' + st.map(function (x) { return bar(x.label, x.share + '%', x.share, x.desc); }).join('') + '</div>';
    } else {
      s2 += empty('아직 모인 댓글이 없어요', '네이버 뉴스에 댓글이 달리면 베스트 댓글과 성별·연령 참여율을 보여드립니다.');
    }
    return s2 + '<div id="voiceCom" data-id="' + esc(it.id) + '"></div>';
  }
  function loadVoice(it) {
    var box = document.getElementById('voiceCom'); if (!box) return;
    if (VOICE.d) return fillVoice(box, it);
    if (VOICE.st === 'loading') return; VOICE.st = 'loading';
    getJSON('data/voice.json?ts=' + Math.floor(Date.now() / 1800000)).then(function (j) { VOICE.d = j || {}; }).catch(function () { VOICE.d = {}; })
      .then(function () { VOICE.st = 'done'; fillVoice(document.getElementById('voiceCom'), it); });
  }
  function fillVoice(box, it) {
    if (!box || box.getAttribute('data-id') !== it.id) return;
    var v = arr(VOICE.d && VOICE.d.issues).filter(function (x) { return x.id === it.id; })[0];
    if (!v || !v.n) { box.remove(); return; }
    var sn = v.sent || {}, pos = +sn.pos || 0, neu = +sn.neu || 0, neg = +sn.neg || 0, tot = pos + neu + neg || 1;
    var PN = { blog: '네이버 블로그', cafe: '네이버 카페', tistory: '티스토리', daumblog: '다음 블로그', daumcafe: '다음 카페' };
    var by = v.by || {};
    var h = '<h3 class="sub" style="margin-top:28px">블로그·카페 민심 ' + info('공개된 블로그·카페 글 ' + n(v.n) + '건에서 말투를 기준으로 긍정·중립·부정을 나눈 결과입니다. 글을 쓴 사람의 입장이 아니라 글의 분위기입니다.') + '</h3>' +
      '<div class="gbar mood" role="img" aria-label="긍정 ' + pos + '%, 중립 ' + neu + '%, 부정 ' + neg + '%"><span class="gp" data-ctip="긍정 ' + pos + '%" style="width:' + (pos / tot * 100) + '%"><b class="num">긍정 ' + pos + '%</b></span><span class="gn" data-ctip="중립 ' + neu + '%" style="width:' + (neu / tot * 100) + '%"><b class="num">중립 ' + neu + '%</b></span><span class="gx" data-ctip="부정 ' + neg + '%" style="width:' + (neg / tot * 100) + '%"><b class="num">부정 ' + neg + '%</b></span></div>' +
      '<div class="chips" style="margin-top:10px">' + Object.keys(by).filter(function (k) { return by[k] > 0; }).map(function (k) { return '<span class="chip">' + esc(PN[k] || k) + ' <small class="num">' + n(by[k]) + '건</small></span>'; }).join('') + '</div>';
    var posts = arr(v.posts).filter(function (p) { return p && p.q && /^https?:/.test(p.url || ''); }).slice(0, 4);
    if (posts.length) h += '<h4 class="sub2">대표 의견 글</h4><ul class="vposts">' + posts.map(function (p) {
      return '<li><q>' + esc(cleanText(p.q, { bullets: true })) + '</q><a href="' + url(p.url) + '" target="_blank" rel="noopener noreferrer">' + esc(PN[p.src] || p.src || '원문') + ' · ' + esc(cleanText(p.title, { bullets: true })) + ' ' + ic('i-external') + '</a></li>';
    }).join('') + '</ul>';
    if (arr(v.words).length) h += '<h4 class="sub2">블로그·카페에서 많이 쓰인 말</h4><div class="chips">' + v.words.filter(function (w) { return !/^https?|^www/i.test(w[0]); }).slice(0, 12).map(function (w) { return '<span class="chip">' + esc(w[0]) + '</span>'; }).join('') + '</div>';
    box.innerHTML = h;
    if (window.LdsInfo && window.LdsInfo.init) window.LdsInfo.init();
  }
  function bar(t, v, pct, desc) {
    return '<div class="bar"><div class="bar-t"><span>' + esc(t) + '</span><span class="num">' + esc(v) + '</span></div><i><b style="width:' + Math.max(2, Math.min(100, Number(pct) || 0)) + '%"></b></i>' + (desc ? '<p>' + esc(desc) + '</p>' : '') + '</div>';
  }

  /* ── 안내 · 상태 ──────────────────────────────────────── */
  function empty(t, p, cta, href) {
    return '<div class="state"><h2>' + esc(t) + '</h2><p>' + esc(p) + '</p>' + (cta ? '<a class="btn" href="' + esc(href) + '">' + esc(cta) + '</a>' : '') + '</div>';
  }
  function viewMoved(r) {
    var asset = r.to === 'asset';
    return '<div class="view"><div class="state"><h2>' + (asset ? '시세는 렛츠에셋에서 봐요' : '인물은 렛츠피플에서 봐요') + '</h2>' +
      '<p>' + (asset ? '렛츠뉴스는 뉴스를 읽고 비교하는 데 집중합니다. 지수·환율·종목은 렛츠에셋에서 확인하세요.' : '렛츠뉴스는 기사 속 인물 정보를 렛츠피플에서 가져다 씁니다. 인물 검색과 관계도는 렛츠피플에서 제공합니다.') + '</p>' +
      '<a class="btn" href="' + (asset ? ASSET : PEOPLE_HOME) + '">' + (asset ? '렛츠에셋 열기' : '렛츠피플 열기') + ' ' + ic('i-external') + '</a>' +
      '<a class="btn" href="' + BASE + '" style="margin-top:0">오늘의 이슈로</a></div></div>';
  }

  /* ── 상호작용 ─────────────────────────────────────────── */
  function softRender() {
    var y = window.scrollY; render(true); window.scrollTo(0, y);
  }
  /* 카드 어디를 눌러도(사진·빈 곳) 제목 링크로 이동. 사진 줄을 끌다 놓은 경우는 제외 */
  var DRAGGED = false;
  document.addEventListener('click', function (e) {
    if (DRAGGED) { DRAGGED = false; e.preventDefault(); e.stopPropagation(); return; }
    if (e.target.closest && e.target.closest('button, a, input, select, label, [role=button]')) return;
    var card = e.target.closest && e.target.closest('.stl');
    var lk = card && card.querySelector('h2 > a, h3 > a, h4 > a, a.tt, b > a');
    if (!lk || e.defaultPrevented) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || lk.target === '_blank') { window.open(lk.href, '_blank', 'noopener'); return; }
    if (spaAnchorHref(lk.getAttribute('href'))) { e.preventDefault(); e.stopPropagation(); spaGo(card, lk.href); return; }
    lk.click();
  }, true);
  /* 가로 줄(포토·카드·칩·탭)의 끌기·관성·양 끝 탄성은 LDS §26(lets/js/lds-hscroll.js)이 맡는다 */
  document.addEventListener('click', function (e) {
    if (!e.defaultPrevented && !e.metaKey && !e.ctrlKey && !e.shiftKey) {
      var spaA = e.target.closest && e.target.closest('a[href]');
      if (spaA && spaA.target !== '_blank' && spaAnchorHref(spaA.getAttribute('href'))) {
        e.preventDefault();
        var spaCard = spaA.closest('.stl, .row, .h-rk li, .q-it, .s-mc li, .t-case, .m-sc') || spaA;
        spaGo(spaCard, spaA.href);
        return;
      }
    }
    var t = e.target.closest && e.target.closest('button, a, [role=button]');
    if (!t) return;
    /* 읽은 기사 기록(이 기기): data-art 카드 안의 링크를 열 때만 */
    if (t.tagName === 'A' && NB()) {
      var host = t.closest('[data-art]');
      if (host) { try { NB().addRead(JSON.parse(host.getAttribute('data-art'))); } catch (x) { /* 무시 */ } }
    }
    /* 메뉴: 오늘(홈) 링크는 같은 문서 안에서 화면만 바꾼다(마이페이지·다른 문서에서는 그대로 이동) */
    if (t.tagName === 'A' && document.documentElement.getAttribute('data-nb-view') !== 'me' && !e.metaKey && !e.ctrlKey && !e.shiftKey &&
        (t.classList.contains('brand') || t.getAttribute('data-menu') === 'today') && t.getAttribute('href') === ROOT) {
      e.preventDefault(); history.pushState(null, '', ROOT); render(); return;
    }
    if (t.matches('[data-scrap]')) {
      e.preventDefault();
      var o; try { o = JSON.parse(t.getAttribute('data-scrap')); } catch (x) { return; }
      var on = NB().toggleScrap(o); t.setAttribute('aria-pressed', on ? 'true' : 'false');
      if (on && window.LDSMotion) {
        var sc = t.closest('.stl, .h-ph figure, .h-rk li, .s-c, .row') || t;
        var scImg = sc.querySelector && sc.querySelector('img');
        window.LDSMotion.heartBurst(t, { target: scImg || sc, size: 112 });
      }
    } else if (t.matches('[data-follow]')) {
      var fid = t.getAttribute('data-follow'), was = followedAny({ id: fid, ids: (t.getAttribute('data-ids') || fid).split(' ') }), fon = !was.length;
      if (fon) NB().toggleFollow(fid); else was.forEach(function (i) { NB().toggleFollow(i); });
      t.setAttribute('aria-pressed', fon ? 'true' : 'false'); t.title = fon ? '추적 중 · 누르면 해제' : '추적 알림 받기';
      if (fon && window.LDSMotion) window.LDSMotion.setButtonDone(t, { resetAfter: 1600 });
      NB().bell(bellCount());
    } else if (t.matches('[data-tcat]')) { TA.cat = t.getAttribute('data-tcat'); TA.shown = 24; fillThreads();
    } else if (t.matches('[data-tst]')) { TA.st = t.getAttribute('data-tst'); TA.shown = 24; fillThreads();
    } else if (t.matches('[data-pmore]')) { document.querySelectorAll('.fold-r').forEach(function (x) { x.hidden = false; x.classList.remove('fold-r'); }); t.remove();
    } else if (t.matches('[data-umore]')) { document.querySelectorAll('.fold-u').forEach(function (x) { x.hidden = false; }); t.remove();
    } else if (t.matches('[data-tmore]')) { TA.shown += 24; fillThreads(); } else if (t.matches('[data-cmore]')) { TA.casesShown += 24; fillCases();
    } else if (t.matches('.t-tab')) {
      TRK_LANE = t.getAttribute('data-lane') || '';
      document.querySelectorAll('.t-tab').forEach(function (b) { b.setAttribute('aria-selected', String(b === t)); });
      TA.casesShown = 24; fillCases();
    } else if (t.matches('.s-chip')) {
      SEC_SEL = t.getAttribute('data-sec');
      document.querySelectorAll('.s-chip').forEach(function (b) { b.setAttribute('aria-pressed', String(b === t)); });
      document.getElementById('secBody').innerHTML = secBody(SEC_SEL);
    } else if (t.matches('.h-kw')) {
      var ki = +t.getAttribute('data-kw');
      document.querySelectorAll('.h-kw').forEach(function (b) { b.setAttribute('aria-pressed', String(b === t)); });
      document.getElementById('kwCards').innerHTML = kwCardsHTML(ki);
    } else if (t.matches('[data-scroll]')) {
      var row = document.getElementById('phRow'); if (row) row.scrollBy({ left: +t.getAttribute('data-scroll') * (row.clientWidth * 0.8), behavior: 'smooth' });
    } else if (t.matches('[data-adv]')) {
      var av = t.getAttribute('data-adv');
      if (av === 'toggle') ADV.open = !ADV.open; else if (av === 'more' && PASTCTX) PASTCTX.limit += 60; else if (av === 'all') PAST.all = true; else if (av === 'syn') { EXACT = !EXACT; softRender(); return; }
      fillPast();
    } else if (t.matches('[data-hero]')) {
      var hg = HERO.list[+t.getAttribute('data-hero')]; if (!hg) return;
      document.querySelectorAll('.h-bi').forEach(function (b) { b.setAttribute('aria-pressed', String(b === t)); });
      document.getElementById('heroBox').innerHTML = hHero(hg);
      document.getElementById('trendBox').innerHTML = trendHTML(hg);
      if (window.LdsInfo && window.LdsInfo.init) window.LdsInfo.init();
    } else if (t.matches('[data-kwdel]')) {
      e.stopPropagation(); NB().removeKeyword(t.getAttribute('data-kwdel')); softRender(); NB().bell(bellCount());
    } else if (t.matches('[data-kwadd]')) {
      NB().addKeyword(t.getAttribute('data-kwadd')); ME.kw = t.getAttribute('data-kwadd'); softRender(); NB().bell(bellCount());
    } else if (t.matches('[data-mkw]')) {
      ME.kw = t.getAttribute('data-mkw'); softRender();
    } else if (t.matches('[data-unscrap]')) {
      var u = t.getAttribute('data-unscrap'), sc = NB().scraps().filter(function (x) { return x.u === u; })[0];
      if (sc) { NB().toggleScrap(sc); softRender(); }
    } else if (t.matches('[data-pref]')) {
      var pk = t.getAttribute('data-pref'), nv = t.getAttribute('aria-checked') !== 'true';
      if (pk === 'daily') {
        if (!window.NBAlert) return;
        (nv ? window.NBAlert.enable() : window.NBAlert.disable()).then(function () { softRender(); });
        return;
      }
      t.setAttribute('aria-checked', String(nv));
      if (pk === 'dark') NB().setTheme(nv ? 'dark' : 'light'); else NB().setPref(pk, nv);
      if (pk !== 'dark') { NB().bell(bellCount()); softRender(); }
    } else if (t.matches('[data-act]')) {
      var A = window.LetsAuth; if (!A) return;
      var act = t.getAttribute('data-act');
      if (act === 'account') A.openPanel && A.openPanel(A.user ? 'account' : 'login');
      else if (act === 'activity') { if (A.openActivity) A.openActivity(); else if (A.openPanel) A.openPanel('activity'); }
    } else if (t.id === 'moreBtn') {
      var ul = document.getElementById('more'), op = ul.classList.toggle('open');
      t.setAttribute('aria-expanded', String(op)); t.textContent = op ? '접기' : (ul.querySelectorAll('.fold').length + '건 더 보기');
    }
  });
  document.addEventListener('submit', function (e) {
    var f = e.target;
    if (f.matches && f.matches('.gh-search')) {
      var inp = f.querySelector('input');
      var qv = (inp.value || '').trim();
      if (document.documentElement.getAttribute('data-nb-view') === 'me' || !$main) return;
      e.preventDefault();
      if (!qv) {
        inp.setAttribute('aria-invalid', 'true');
        if (window.LDSMotion) window.LDSMotion.shake(inp);
        try { inp.focus(); } catch (x) {}
        return;
      }
      inp.removeAttribute('aria-invalid');
      history.pushState(null, '', ROOT + '?q=' + encodeURIComponent(qv)); render();
    } else if (f.id === 'advForm') {
      e.preventDefault();
      ADV.from = f.from.value; ADV.to = f.to.value; ADV.press = (f.press.value || '').trim(); ADV.server = f.server.checked; ADV.srv = null;
      if (ADV.from && ADV.to && ADV.from > ADV.to) { var tmp = ADV.from; ADV.from = ADV.to; ADV.to = tmp; }
      if (PASTCTX) PASTCTX.limit = 40; fillPast();
    } else if (f.id === 'kwForm') {
      e.preventDefault();
      var kin = f.querySelector('input');
      var w = (kin.value || '').trim();
      if (!w) {
        kin.setAttribute('aria-invalid', 'true');
        if (window.LDSMotion) window.LDSMotion.shake(kin);
        return;
      }
      if (NB().addKeyword(w)) { ME.kw = w.replace(/^#/, ''); softRender(); NB().bell(bellCount()); }
      else {
        kin.setAttribute('aria-invalid', 'true');
        if (window.LDSMotion) window.LDSMotion.shake(kin);
      }
    }
  });
  document.addEventListener('keydown', function (e) {
    var t = e.target; if (e.key === 'Enter' && t.matches && t.matches('.m-kw') && !e.target.closest('button')) { ME.kw = t.getAttribute('data-mkw'); softRender(); }
  });
  window.addEventListener('popstate', function () { render(); });
  window.addEventListener('error', function (e) {
    var el = e.target; if (!el || el.tagName !== 'IMG') return; if (el.hasAttribute('data-press-logo')) { el.remove(); return; } if (el.hasAttribute('data-src0')) { var s0 = el.getAttribute('data-src0'); el.removeAttribute('data-src0'); el.src = s0; return; } if (el.hasAttribute('data-thumb') && !el.hasAttribute('data-thumb-fb')) { el.setAttribute('data-thumb-fb', '1'); el.style.visibility = 'visible'; el.src = thumbFallback(el.getAttribute('data-press') || '뉴스'); return; } el.style.visibility = 'hidden';
  }, true);

  /* ── LDS §32: 02 카드→이슈 상세 펼치기, 07 당겨서 새로고침 ── */
  function spaAnchorHref(href) { return /^\?(?:issue|group)=/.test(String(href || '')); }
  function spaGo(card, href) {
    try { history.pushState(null, '', href); } catch (x) { location.href = href; return; }
    var M = window.LDSMotion;
    var run = function () { render(); };
    if (M && M.expandInPlace) M.expandInPlace(card, run, { target: '.dhead, .phead', duration: 280 });
    else run();
  }
  function initPull() {
    var M = window.LDSMotion;
    if (!M || !M.bindPull || document.documentElement.__ldsPullBound) return;
    document.documentElement.setAttribute('data-lds-pull', '72');
    M.bindPull(document.documentElement, {
      content: $main,
      threshold: 72,
      onRefresh: function () { load(); }
    });
  }

  /* ── 렌더 ─────────────────────────────────────────────── */
  var currentRoute = { name: 'home' };
  var TITLES = { sections: '렛츠뉴스 · 분야별', track: '렛츠뉴스 · 추적', me: '마이페이지 · 렛츠뉴스', search: '검색 · 렛츠뉴스' };
  function subBar(r) {
    var date = dateKo(D && D.date), st = (D && D.stats) || {};
    var total = (st.naver || 0) + (st.daum || 0) + (st.rss || 0) + (st.google || 0);
    var up = D && D.updated, stale = up && (Date.now() - Date.parse(up) > 3 * 3600 * 1000);
    var live = '<span class="sb-live' + (stale ? ' off' : '') + '"><i></i>' + (stale ? '수집 지연' : '실시간 LIVE') + '</span>' + freshness();
    var l = '', rt = '';
    if (r.name === 'home') { l = ''; rt = dayLine(date, live); }
    else if (r.name === 'sections') rt = dayLine(date, total ? '<span>기사 <b class="num">' + n(total) + '</b>건 · 언론사 <b class="num">' + n(st.presses) + '</b>곳</span>' : live);
    else if (r.name === 'track') {
      var cs = arr(V && V.tracked && V.tracked.cases), tn = cs.filter(function (c) { return c.last_today; }).length;
      l = dayLine(date, '<span>추적 중인 사건 <b class="num" id="tSubCount" data-lds-roll>' + cs.length + '</b>건' + (tn ? ' · 오늘 보도 <b class="num">' + tn + '</b>건' : '') + '</span>');
    } else if (r.name === 'me') l = dayLine(date, '<span>나의 뉴스 대시보드</span>');
    else l = dayLine(date, '');
    return [l, rt];
  }
  /* 같은 이슈가 ?issue=ID 와 issue/ID/ 두 주소로 열리므로 검색엔진에는 정적 주소 하나로 알린다 */
  function setCanon() {
    var r = currentRoute, l = document.querySelector('link[rel="canonical"]'), h = r.name === 'home' ? '' : r.name === 'issue' ? 'issue/' + encodeURIComponent(r.id) + '/' : null;
    if (h == null) { if (l) l.remove(); return; }
    if (!l) { l = document.createElement('link'); l.rel = 'canonical'; document.head.appendChild(l); }
    l.href = 'https://pyw31337.github.io' + ROOT + h;
  }
  function render(soft) {
    currentRoute = route();
    var rn = currentRoute.name, menu = rn === 'home' ? 'today' : (rn === 'sections' || rn === 'track' || rn === 'me') ? rn : '';
    document.title = TITLES[rn] || '렛츠뉴스 · 오늘';
    setCanon();
    if (NB()) NB().setActive(menu);
    var html;
    if (rn === 'moved') html = viewMoved(currentRoute);
    else if (!D) html = '<div class="state"><h2>오늘의 이슈를 불러오지 못했어요</h2><p>네트워크를 확인하고 다시 시도해 주세요.</p><button type="button" class="btn" id="retry">다시 시도</button></div>';
    else if (rn === 'issue') {
      if (ARCH.id !== currentRoute.id) ARCH = { state: 'idle', issue: null, date: '', id: currentRoute.id };
      if (!findIssue(currentRoute.id) && ARCH.state === 'idle') {
        ARCH.state = 'loading';
        lookupArchiveIssue(currentRoute.id).then(function () {
          ARCH.state = 'done';
          if (currentRoute.name === 'issue') render();
        });
        html = '<div class="view"><a class="back" href="' + BASE + '">' + ic('i-arrow-left') + ' 오늘의 이슈</a>' +
          empty('지난 이슈를 찾는 중이에요', '아카이브에서 해당 이슈를 찾고 있습니다.') + '</div>';
      } else html = viewIssue(currentRoute);
    }
    else if (rn === 'group') { html = viewGroup(currentRoute); var gg = sgIndex()[currentRoute.id]; document.title = (gg ? gg.title + ' · ' : '') + '렛츠뉴스'; }
    else if (rn === 'sections') html = viewSections();
    else if (rn === 'track') html = viewTrack();
    else if (rn === 'search') html = viewSearch(currentRoute.q);
    else if (rn === 'me') html = viewMe();
    else html = viewToday();
    $main.innerHTML = '<div class="wrap">' + html + '</div>';
    if (NB()) {
      var sb = D ? subBar(currentRoute) : ['', ''];
      NB().setSub(sb[0], sb[1]); NB().bell(D ? bellCount() : 0); searchBox();
    }
    if (!soft && rn !== 'issue') window.scrollTo(0, 0);
    if (rn === 'search') fillPast(); else if (rn === 'me') { fillKwPast(); if (needThreads()) loadThreads(); fillDaily(); }
    initPull();
    if (rn === 'issue') { hydratePeople(); hydrateOrgs(); hydrateLaws(); }
    document.dispatchEvent(new Event('lds:rendered'));
    if (window.LdsInfo && window.LdsInfo.init) { try { window.LdsInfo.init(); } catch (x) {} }
    var rb = document.getElementById('retry'); if (rb) rb.onclick = function () { load(rb); };
    if (rn === 'me' && location.hash === '#alerts' && !soft) { var al = document.getElementById('alerts'); if (al) al.scrollIntoView(); }
  }
  window.addEventListener('hashchange', function () {
    var r = route(); if (r.name === 'issue' && currentRoute.name === 'issue') return; render();
  });


  function load(rb) {
    if (rb && window.LDSMotion) window.LDSMotion.setButtonLoading(rb, true);
    $main.innerHTML = '<div class="wrap"><div class="lds-skeleton-group" aria-busy="true" aria-label="불러오는 중"><span class="lds-skeleton lds-skeleton--title"></span><span class="lds-skeleton lds-skeleton--text"></span><span class="lds-skeleton lds-skeleton--text"></span><span class="lds-skeleton lds-skeleton--block"></span></div></div>';
    var bust = '?ts=' + Math.floor(Date.now() / 60000);
    /* index.html 이 <head> 에서 미리 시작해 둔 요청(today_lite·v4_home)이 있으면 그 응답을 쓴다.
       같은 ts 주소로 요청해 중복 다운로드가 없다. 그 요청이 실패하면 아래 기존 경로(today.json 등)로 받는다. */
    var pre = window.__newsPre; window.__newsPre = null;
    if (pre && pre.ts) bust = '?ts=' + pre.ts;
    var liteP = (pre && pre.lite) ? pre.lite : getJSON('data/today_lite.json' + bust, { cache: 'no-store' });
    var homeP = (pre && pre.home) ? pre.home : getJSON('data/v4_home.json' + bust, { cache: 'no-store' });
    Promise.all([
      liteP.catch(function () { return getJSON('data/today.json' + bust, { cache: 'no-store' }).catch(function () { return null; }); }),
      homeP.catch(function () { return null; }), getJSON('assets/press/index.json?v=2').catch(function () { return {}; }),
      getJSON('data/entity_lite.json?ts=' + Math.floor(Date.now() / 86400000)).catch(function () { return {}; })
    ]).then(function (r) {
      D = r[0]; V = r[1]; PRESS = r[2] || {}; ENT = r[3] || {}; render();
      if (needThreads() && currentRoute.name !== 'me') getJSON('data/v4_track_latest.json' + bust).then(function (j) { LATEST = j; NB().bell(bellCount()); }).catch(function () {});
      var A = window.LetsAuth;
      if (A && A.on && !load.bound) { load.bound = true; ['ready', 'auth'].forEach(function (ev) { A.on(ev, function () { if (currentRoute.name === 'me') softRender(); }); }); }
    });
  }
  initPull();
  load();
})();
