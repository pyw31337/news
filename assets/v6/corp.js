/* 렛츠뉴스 — 기업명 앞에 로고를 항상 함께 보여준다(LDS 회사명·심볼 병기 규칙).
   화면이 그려진 뒤 본문 글자에서 기업명을 찾아 앞에 작은 로고를 넣는다. 한 문단·제목·링크 안에서는 회사마다 처음 한 번만.
   이름과 로고 목록: assets/corp/logos.json (scripts/corp_logos.py 가 만든다). 로고가 없으면 첫 글자 원. */
(function (root) {
  'use strict';
  var JOSA = '은|는|이|가|을|를|의|와|과|도|에|에서|에게|에는|에도|엔|로|으로|만|측|서|선|까지|부터|보다|처럼|나|이나|라|이라|라는|이라는|랑|이랑|발|판|간|및|등';
  function build(names) {
    var list = Object.keys(names).sort(function (a, b) { return b.length - a.length; }).map(function (n) { return n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/ /g, '\\s?'); });
    /* 앞에 글자·숫자가 붙거나 뒤에 다른 낱말이 이어지면(메타버스, 애플리케이션) 회사 이름이 아니다 */
    return new RegExp('(^|[^0-9A-Za-z가-힣&])(' + list.join('|') + ')(?=$|[^0-9A-Za-z가-힣]|(?:' + JOSA + ')(?:$|[^0-9A-Za-z가-힣]))', 'g');
  }
  /* [[시작 위치, 이름], …] — seen 에 있는 이름은 건너뛴다 */
  function find(text, re, seen) {
    var out = [], m; re.lastIndex = 0;
    while ((m = re.exec(text))) {
      var n = m[2].replace(/\s/g, '');
      if (!seen[n]) { seen[n] = 1; out.push([m.index + m[1].length, m[2]]); }
    }
    return out;
  }
  if (typeof module !== 'undefined') { module.exports = { build: build, find: find }; return; }

  var BASE = '/news/assets/corp/', doc = root.document, re, names, busy = false;
  var SKIP = 'script,style,textarea,input,select,option,svg,canvas,code,time,.corp-logo,.press-mark,.press-tooltip,.sr-only,#gh,#gf,[data-corp="off"]';
  var BLOCK = 'p,h1,h2,h3,h4,h5,li,td,th,dd,dt,figcaption,blockquote,summary,a,button';
  function mark(name) {
    var v = names[name] || names[name.replace(/\s/g, '')] || [], s;
    if (v[0]) { s = doc.createElement('img'); s.src = BASE + v[0]; s.alt = ''; s.loading = 'lazy'; s.decoding = 'async'; s.style.aspectRatio = v[1]; s.className = 'corp-logo'; }
    else { s = doc.createElement('span'); s.className = 'corp-logo corp-logo--init'; s.setAttribute('data-ch', name.charAt(0)); s.setAttribute('aria-hidden', 'true'); }
    return s;
  }
  /* 이름 바로 왼쪽에 이미 로고·사진이 있으면(목록·표의 배지) 겹쳐 붙이지 않는다 */
  function hasBadge(t) {
    var el = t.parentElement, i, p, r, tr, im, k;
    if (/\S/.test(t.data.slice(0, t.data.search(re)))) return false;
    tr = doc.createRange(); tr.selectNodeContents(t); r = tr.getBoundingClientRect();
    if (!r.width) return false;
    for (i = 0; i < 4 && el; i++, el = el.parentElement) {
      p = el.querySelectorAll('img,svg,[class*="logo"],[class*="av"],[class*="sym"],[class*="badge"]');
      if (p.length > 12) return false;
      for (k = 0; k < p.length; k++) {
        im = p[k].getBoundingClientRect();
        if (im.width && im.width <= 72 && im.right <= r.left + 2 && r.left - im.right < 28 && im.top < r.bottom && im.bottom > r.top) return true;
      }
    }
    return false;
  }
  function scan(rootEl) {
    var w = doc.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT), list = [], n;
    while ((n = w.nextNode())) if (n.data.length > 1 && n.parentElement && !n.parentElement.closest(SKIP)) list.push(n);
    list.forEach(function (t) {
      var box = t.parentElement.closest(BLOCK) || t.parentElement, seen = {};
      box.querySelectorAll('.corp-logo[data-n]').forEach(function (x) { seen[x.getAttribute('data-n')] = 1; });
      re.lastIndex = 0; if (!re.test(t.data)) return; re.lastIndex = 0; if (hasBadge(t)) return;
      find(t.data, re, seen).reverse().forEach(function (h) {
        var at = t.splitText(h[0]), el = mark(h[1]);
        el.setAttribute('data-n', h[1].replace(/\s/g, ''));
        at.parentNode.insertBefore(el, at);
      });
    });
  }
  function run() { busy = false; var m = doc.querySelector('main') || doc.body; if (m) scan(m); }
  function later() { if (busy) return; busy = true; (root.requestIdleCallback || function (f) { setTimeout(f, 80); })(run, { timeout: 600 }); }
  function start() {
    var css = doc.createElement('style');
    css.textContent = '.corp-logo{display:inline-block;height:1.05em;width:auto;max-width:3.4em;object-fit:contain;vertical-align:-.16em;margin:0 .28em 0 0;padding:.08em .14em;box-sizing:border-box;background:#fff;border-radius:.2em}' +
      '.corp-logo--init{width:1.05em;padding:0;border-radius:50%;background:#475569;color:#fff;text-align:center}.corp-logo--init::before{content:attr(data-ch);display:block;font-size:.62em;line-height:1.7;font-weight:700}';
    doc.head.appendChild(css);
    fetch(BASE + 'logos.json').then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); }).then(function (j) {
      names = j; re = build(j); run();
      new MutationObserver(later).observe(doc.querySelector('main') || doc.body, { childList: true, subtree: true });
    }).catch(function () { /* 목록을 못 받으면 글자만 보인다 */ });
  }
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', start); else start();
})(typeof window === 'undefined' ? globalThis : window);
