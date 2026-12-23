/* 렛츠뉴스 섹션 페이지(아카이브·인물·취향·인물 상세·404) 모바일 공통 셸
   ≤767px: 상단 헤더는 '렛츠뉴스 … 검색 마이페이지' 한 줄, 상단 메뉴(타임라인·마켓·인물·취향·아카이브)는
   하단 고정 메뉴로 옮긴다. ≥768px 데스크톱은 건드리지 않는다. */
(function () {
  var ROOT = '/news/';
  var ITEMS = [
    ['timeline', '타임라인', ROOT + 'timeline/', '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.2V12l3.2 1.9"/>'],
    ['market', '마켓', ROOT + 'market/', '<path d="M4 19V5"/><path d="M4 19h16"/><path d="m7 15 4-4 3 3 5-6"/>'],
    ['persons', '인물', ROOT + 'persons/', '<circle cx="9" cy="8.5" r="3.3"/><path d="M3.2 19.5c1.2-3.2 3.3-4.8 5.8-4.8s4.6 1.6 5.8 4.8"/><path d="M15.5 5.6a3.2 3.2 0 0 1 0 5.9"/><path d="M17.6 14.9c1.6.6 2.7 2.1 3.4 4.6"/>'],
    ['taste', '취향', ROOT + 'taste/', '<path d="M12 20s-7.2-4.4-7.2-9.4A4 4 0 0 1 12 8.2a4 4 0 0 1 7.2 2.4C19.2 15.6 12 20 12 20Z"/>'],
    ['archive', '아카이브', ROOT + 'archive/', '<rect x="3.5" y="4" width="17" height="4.5" rx="1.2"/><path d="M5 8.5V19a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8.5"/><path d="M10 12.5h4"/>']
  ];
  function activeKey() {
    var p = location.pathname.replace(/^\/news\/?/, '/');
    if (/^\/archive(\/|$)/.test(p)) return 'archive';
    if (/^\/taste(\.html|\/|$)/.test(p)) return 'taste';
    if (/^\/(persons|person|e)(\/|$)/.test(p)) return 'persons';
    if (/^\/timeline(\/|$)/.test(p)) return 'timeline';
    if (/^\/market(\/|$)/.test(p)) return 'market';
    return '';
  }
  function init() {
    var header = document.querySelector('header.top');
    if (!header || document.querySelector('.nb-bnav')) return;
    var nav = header.querySelector('nav');
    if (!nav) return;
    document.body.classList.add('nb-secshell');

    // 메뉴 안에 있던 안내 ⓘ 버튼은 헤더의 브랜드 바로 오른쪽으로 옮겨 메뉴와 함께 사라지지 않게 한다.
    // 데스크톱에서는 원래 자리(메뉴 안)를 그대로 두고, 모바일에서만 브랜드 오른쪽으로 옮긴다.
    var info = nav.querySelector('.lds-info');
    var brand = header.querySelector('.brand');
    if (info && brand) {
      var anchor = document.createComment('nb-sec-info');
      info.parentNode.insertBefore(anchor, info);
      var holder = document.createElement('span');
      holder.className = 'nb-sec-info';
      brand.insertAdjacentElement('afterend', holder);
      var mq = window.matchMedia('(max-width:767px)');
      var place = function () {
        if (mq.matches) holder.appendChild(info);
        else anchor.parentNode.insertBefore(info, anchor.nextSibling);
      };
      place();
      if (mq.addEventListener) mq.addEventListener('change', place); else mq.addListener(place);
    }

    // 검색·마이페이지 버튼이 없는 페이지에는 같은 모양의 아이콘 링크를 채운다.
    if (!header.querySelector('[data-lets-account], .lauth-slot, .nb-sec-tools')) {
      var tools = document.createElement('div');
      tools.className = 'nb-sec-tools';
      tools.innerHTML =
        '<a class="nb-sec-ib" href="' + ROOT + '?q=" aria-label="검색" title="검색"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20.5 20.5-4.2-4.2"/></svg></a>' +
        '<a class="nb-sec-ib" href="' + ROOT + 'me.html" aria-label="마이페이지" title="마이페이지"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 12.7a4.7 4.7 0 1 0 0-9.4 4.7 4.7 0 0 0 0 9.4Z"/><path d="M3.2 20.6c1.9-4 5.1-6 8.8-6s6.9 2 8.8 6"/></svg></a>';
      (header.querySelector('.top-in') || header).appendChild(tools);
    }

    var on = activeKey();
    var bar = document.createElement('nav');
    bar.className = 'nb-bnav';
    bar.setAttribute('aria-label', '하단 메뉴');
    bar.innerHTML = ITEMS.map(function (m) {
      var cur = m[0] === on;
      return '<a href="' + m[2] + '"' + (cur ? ' class="on" aria-current="page"' : '') + '>' +
        '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + m[3] + '</svg>' +
        '<span>' + m[1] + '</span></a>';
    }).join('');
    document.body.appendChild(bar);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
