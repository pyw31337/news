/* 렛츠뉴스 평문 원장 링크화 — lets SDK v2.0.0 (정적 샤드 전용 · D1 미사용)
   - 인물(person)·기관(org) → 렛츠피플 (은퇴 ID 리다이렉트 자동 추적)
   - 법령(statute)·판례(precedent)·의안(bill) → 렛츠로 (샤드 미구축·0건은 평문 유지)
   - SDK v2.0.0(lets PR #150) 준수: 인라인 텍스트 요소(<span> 등)만 링크로 승격한다. */
(function () {
  'use strict';

  var SDK = 'https://pyw31337.github.io/lets-sdk/sdk/lets-entity.js?v=20261231-redirects1';
  var SKIP_SELECTOR = 'a,button,script,style,noscript,code,pre,input,textarea,select,svg,[data-lets-entity],[data-lets-bound],[data-plain-checked],[data-plain-pending]';
  var INLINE_TAGS = { SPAN: 1, EM: 1, STRONG: 1, B: 1, I: 1, MARK: 1, SMALL: 1, ABBR: 1, CITE: 1, Q: 1, S: 1, SUB: 1, SUP: 1, TIME: 1, U: 1, VAR: 1 };

  var SELECTOR_RULES = [
    ['[data-person],.person-name,.author-name', 'person'],
    ['[data-org],.org-name,.company-name', 'org'],
    ['[data-statute],.statute-name,.law-name', 'statute'],
    ['[data-precedent],.precedent-name', 'precedent'],
    ['[data-bill],.bill-name', 'bill']
  ];

  var CORE_ORGS = [
    'SK하이닉스', '현대자동차', '삼성전자', 'LG전자', '네이버', '카카오',
    '헌법재판소', '대통령실', '대법원', '국회', '한국은행', '한국개발연구원',
    '헤럴드경제', '한겨레', '경향신문', '조선일보', '중앙일보', '동아일보',
    '한국경제', '매일경제', '파이낸셜뉴스', '연합뉴스', '뉴시스', 'SBS', 'KBS', 'MBC', 'YTN'
  ];

  var STATUTE_RE = /([가-힣][가-힣A-Za-z0-9·]{1,24}(?:특별조치법|특례법|특별법|기본법|법률|법))/g;
  var STATUTE_STOP = {
    방법: 1, 기법: 1, 화법: 1, 해법: 1, 수법: 1, 전법: 1, 비법: 1, 문법: 1, 어법: 1, 용법: 1,
    작법: 1, 요법: 1, 처법: 1, 불법: 1, 합법: 1, 적법: 1, 위법: 1, 사법: 1, 입법: 1, 건강법: 1,
    공부법: 1, 투자법: 1, 관리법: 1, 사용법: 1, 활용법: 1, 대응법: 1, 해결법: 1, 예방법: 1, 치료법: 1,
    일몰법: 1, 개정법: 1, 현행법: 1, 관련법: 1, 해당법: 1, 상위법: 1, 하위법: 1, 국내법: 1, 국제법: 1,
    특별법: 1, 기본법: 1
  };
  var PRECEDENT_RE = /((?:19|20)\d{2}[가-힣]{1,3}\d{2,6})/g;
  var BILL_RE = /([가-힣][가-힣A-Za-z0-9· ]{2,32}(?:일부개정법률안|전부개정법률안|제정법률안|특별법안|개정법률안|법률안))/g;

  var resolvedCache = Object.create(null);
  var dynamicOrgs = CORE_ORGS.slice();
  var knownMap = Object.create(null);
  var knownFallbacks = Object.create(null);
  var titledState = Object.create(null);
  var running = false;
  var timer = null;

  function isInlineOnly(el) {
    if (!el || el.nodeType !== 1) return false;
    if (!INLINE_TAGS[String(el.tagName || '').toUpperCase()]) return false;
    for (var i = 0; i < el.childNodes.length; i++) {
      var ch = el.childNodes[i];
      if (ch.nodeType === 1 && !INLINE_TAGS[String(ch.tagName || '').toUpperCase()]) return false;
    }
    return true;
  }

  function resolveEntity(kind, name) {
    var key = kind + '|' + name;
    if (resolvedCache[key]) return resolvedCache[key];
    if (!window.LetsEntity || typeof window.LetsEntity.resolve !== 'function') {
      return Promise.resolve({ found: false, ambiguous: false, url: null });
    }
    resolvedCache[key] = window.LetsEntity.resolve(kind, name).catch(function () {
      return { found: false, ambiguous: false, url: null };
    });
    return resolvedCache[key];
  }

  function upgradeSpan(span, kind, name) {
    resolveEntity(kind, name).then(function (res) {
      var fallback = knownFallbacks[kind + '|' + name];
      if (fallback && res && res.found) res = Object.assign({}, res, { ambiguous: true, url: fallback });
      if (!span.isConnected) return;
      if (!res || !res.found || !res.url) {
        span.removeAttribute('data-plain-pending');
        span.setAttribute('data-plain-checked', '1');
        return;
      }
      if (!isInlineOnly(span) || span.closest('a,button')) return;
      var a = document.createElement('a');
      a.className = 'lds-entity';
      a.href = res.url;
      a.target = '_blank';
      a.rel = 'noopener';
      a.setAttribute('data-kind', kind);
      a.setAttribute('data-entity', kind);
      a.setAttribute('data-lets-bound', '1');
      if (res.ambiguous) a.setAttribute('data-ambiguous', '1');
      var owner = (kind === 'person' || kind === 'org') ? '렛츠피플' : '렛츠로';
      a.title = owner + '에서 보기 (새 탭)';
      a.textContent = span.textContent;
      if (span.parentNode) span.parentNode.replaceChild(a, span);
    });
  }

  function wrapMatchInTextNode(node, idx, len, kind, name) {
    var span = document.createElement('span');
    span.setAttribute('data-plain-pending', kind);
    span.setAttribute('data-name', name);
    span.setAttribute('data-plain-checked', '1');
    span.textContent = node.nodeValue.slice(idx, idx + len);
    var after = node.splitText(idx);
    after.nodeValue = after.nodeValue.slice(len);
    if (node.parentNode) node.parentNode.insertBefore(span, after);
    upgradeSpan(span, kind, name);
    return after;
  }

  function scanSelectors(root) {
    SELECTOR_RULES.forEach(function (rule) {
      root.querySelectorAll(rule[0]).forEach(function (el) {
        if (el.getAttribute('data-lets-bound') || el.getAttribute('data-plain-checked') || el.closest('a,button')) return;
        var kind = rule[1];
        var attrName = el.getAttribute('data-' + kind) || el.getAttribute('data-name') || '';
        var text = (attrName || el.textContent || '').trim();
        if (!text || text.length < 2 || text.length > 80) return;
        el.setAttribute('data-plain-checked', '1');
        if (isInlineOnly(el)) {
          el.setAttribute('data-plain-pending', kind);
          el.setAttribute('data-name', text);
          upgradeSpan(el, kind, text);
          return;
        }
        // SDK v2.0.0: 블록 요소 자체를 바꾸지 않고, 내부 텍스트 노드만 인라인 <span>으로 감싼다.
        for (var i = 0; i < el.childNodes.length; i++) {
          var ch = el.childNodes[i];
          if (ch.nodeType === 3 && ch.nodeValue && ch.nodeValue.trim() === text) {
            var idx = ch.nodeValue.indexOf(text);
            if (idx >= 0) {
              wrapMatchInTextNode(ch, idx, text.length, kind, text);
              break;
            }
          }
        }
      });
    });
  }

  function collectTextNodes(root) {
    var nodes = [];
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      var node = walker.currentNode;
      if (!node.nodeValue || node.nodeValue.trim().length < 2) continue;
      var parent = node.parentElement;
      if (!parent || parent.closest(SKIP_SELECTOR)) continue;
      nodes.push(node);
      if (nodes.length >= 250) break;
    }
    return nodes;
  }

  function validBoundary(text, idx, len, kind) {
    var before = idx > 0 ? text.charAt(idx - 1) : '';
    if (before && /[가-힣A-Za-z0-9]/.test(before)) return false;
    var rest = text.slice(idx + len);
    if (!rest || !/^[가-힣A-Za-z0-9]/.test(rest)) return true;
    if (/^(?:은|는|이|가|을|를|의|에게|에서는|에서|에도|에|으로|로|와|과|도|만|까지|부터|처럼|보다|이나|나|이며|이고|이라는|라고|이란|란|측|씨)(?=$|[^가-힣])/.test(rest)) return true;
    return kind === 'statute' && /^(?:상|위반|개정|폐지)/.test(rest);
  }

  function scanKnownTerms(root) {
    var nodes = collectTextNodes(root);
    var termMap = Object.assign(Object.create(null), knownMap);
    var discovered = [];
    nodes.forEach(function (node) {
      var re = /(?:^|[^가-힣A-Za-z0-9])([가-힣]{2,4})\s+(?:대통령|국무총리|총리|장관|차관|의원|대법원장|대법관|후보|대표|위원장|회장|교수|감독|선수|작가|변호사)(?=$|[^가-힣]|은|는|이|가|을|를|의|과|와|도|에)/g;
      var m;
      while ((m = re.exec(node.nodeValue || '')) !== null) {
        var name = m[1];
        if (!termMap[name] && discovered.indexOf(name) < 0 && discovered.length < 80) discovered.push(name);
      }
    });
    discovered.forEach(function (name) {
      var state = titledState[name];
      if (state === 1) termMap[name] = 'person';
      else if (state === undefined && window.LetsEntity) {
        titledState[name] = 0;
        resolveEntity('person', name).then(function (res) {
          titledState[name] = res && res.found && res.url ? 1 : -1;
          if (titledState[name] === 1) schedule();
        });
      }
    });
    var names = Object.keys(termMap).sort(function (a, b) { return b.length - a.length; });
    if (!names.length) return;
    var special = '.*+?^|{}()[]' + String.fromCharCode(36) + String.fromCharCode(92);
    var re = new RegExp(names.map(function (name) {
      return Array.from(name).map(function (ch) {
        return special.indexOf(ch) >= 0 ? String.fromCharCode(92) + ch : ch;
      }).join('');
    }).join('|'), 'g');
    var counts = Object.create(null);
    nodes.forEach(function (node) {
      var current = node;
      while (current && current.isConnected && current.nodeValue) {
        var text = current.nodeValue, m, kind = null;
        re.lastIndex = 0;
        while ((m = re.exec(text)) !== null) {
          var candidateKind = termMap[m[0]];
          if ((counts[m[0]] || 0) < 6 && validBoundary(text, m.index, m[0].length, candidateKind)) {
            kind = candidateKind;
            break;
          }
        }
        if (!kind || !m) break;
        counts[m[0]] = (counts[m[0]] || 0) + 1;
        current = wrapMatchInTextNode(current, m.index, m[0].length, kind, m[0]);
      }
    });
  }

  function scanTextMentions(root) {
    scanKnownTerms(root);
    var nodes = collectTextNodes(root);
    var linkedPerTerm = Object.create(null);

    function tryLinkRegex(re, kind, filterFn) {
      for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        if (!node.isConnected || !node.nodeValue) continue;
        re.lastIndex = 0;
        var m = re.exec(node.nodeValue);
        if (!m) continue;
        var term = m[1].trim();
        if (filterFn && !filterFn(term)) continue;
        var key = kind + '|' + term;
        if ((linkedPerTerm[key] || 0) >= 8) continue;
        linkedPerTerm[key] = (linkedPerTerm[key] || 0) + 1;
        wrapMatchInTextNode(node, m.index, m[1].length, kind, term);
      }
    }

    // 1. 법령·판례·의안 (렛츠로 정적 샤드 — 샤드 미구축·미수록이면 평문 유지)
    tryLinkRegex(PRECEDENT_RE, 'precedent');
    tryLinkRegex(BILL_RE, 'bill', function (t) { return t.length >= 5; });
    tryLinkRegex(STATUTE_RE, 'statute', function (t) { return t.length >= 3 && !STATUTE_STOP[t]; });

    // 2. 기관·기업·언론사 (렛츠피플 org 정적 샤드 + 은퇴 ID 리다이렉트)
    for (var j = 0; j < dynamicOrgs.length; j++) {
      var orgName = dynamicOrgs[j];
      if (!orgName || orgName.length < 2) continue;
      var count = 0;
      for (var k = 0; k < nodes.length && count < 6; k++) {
        var n = nodes[k];
        if (!n.isConnected || !n.nodeValue) continue;
        var idx = n.nodeValue.indexOf(orgName);
        if (idx < 0) continue;
        count++;
        wrapMatchInTextNode(n, idx, orgName.length, 'org', orgName);
      }
    }
  }

  function run() {
    if (running || !document.body) return;
    running = true;
    try {
      var scope = document.getElementById('main') || document.body;
      scanSelectors(scope);
      scanTextMentions(scope);
      // 이미 data-lets-entity + data-id가 붙은 인라인 요소는 SDK v2.0.0 bind로 승격
      if (window.LetsEntity && typeof window.LetsEntity.bind === 'function') {
        window.LetsEntity.bind(scope);
      }
    } finally {
      running = false;
    }
  }

  function schedule() {
    if (timer) clearTimeout(timer);
    timer = setTimeout(run, 180);
  }

  function loadPreResolvedOrgs() {
    var baseMeta = document.querySelector('meta[name="nb-base"]');
    var base = baseMeta && baseMeta.getAttribute('content') ? baseMeta.getAttribute('content').replace(/\/?$/, '/') : './';
    fetch(base + 'data/ledger_links.json', { cache: 'default' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (doc) {
        if (!doc || !doc.kinds) return;
        // 발행된 인물·법령·판례·의안 이름으로 본문의 평문을 연결한다.
        ['person', 'statute', 'precedent', 'bill'].forEach(function (kind) {
          var entries = doc.kinds[kind] || {};
          Object.keys(entries).forEach(function (key) {
            var entry = entries[key];
            if (!entry || !entry.name || entry.name.length < 2 || !entry.url) return;
            if (!knownMap[entry.name]) knownMap[entry.name] = kind;
            if (kind === 'person' && entry.ambiguous) knownFallbacks[kind + '|' + entry.name] = entry.url;
          });
        });
        if (!doc.kinds.org) { schedule(); return; }
        var seen = Object.create(null);
        dynamicOrgs.forEach(function (x) { seen[x] = 1; });
        Object.keys(doc.kinds.org).forEach(function (k) {
          var nm = doc.kinds.org[k] && doc.kinds.org[k].name;
          if (nm && nm.length >= 2 && !seen[nm]) { seen[nm] = 1; dynamicOrgs.push(nm); }
        });
        dynamicOrgs.sort(function (a, b) { return b.length - a.length; });
        schedule();
      })
      .catch(function () {});
  }

  function loadSdk() {
    if (window.LetsEntity) { schedule(); return; }
    var existing = document.querySelector('script[src*="lets-entity.js"]');
    if (existing) { existing.addEventListener('load', schedule, { once: true }); return; }
    var s = document.createElement('script');
    s.src = SDK;
    s.defer = true;
    s.onload = schedule;
    document.head.appendChild(s);
  }

  function start() {
    loadSdk();
    loadPreResolvedOrgs();
    if (typeof MutationObserver === 'function' && document.body) {
      var mo = new MutationObserver(function () { schedule(); });
      mo.observe(document.body, { childList: true, subtree: true });
      setTimeout(function () { mo.disconnect(); }, 20000);
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
