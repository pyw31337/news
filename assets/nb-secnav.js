/* 렛츠뉴스 섹션 페이지(아카이브·인물·취향·인물 상세·404) 모바일 공통 셸
   ≤767px: 상단 헤더는 '렛츠뉴스 … 검색 마이페이지' 한 줄, 상단 메뉴 대신
   홈과 같은 하단 메뉴(오늘·분야별·추적·법률)를 둔다. ≥768px 데스크톱은 건드리지 않는다. */
(function () {
  var ROOT = '/news/';
  // 홈 하단 메뉴(assets/v6/shell.js 의 MENU·ICON)와 같은 항목·그림이다. 한쪽을 바꾸면 함께 바꾼다(tests/test_issue_detail_and_speed.py 가 대조한다)
  var ITEMS = [
    ['오늘', ROOT, '<path d="M4 5h12v15H6a2 2 0 0 1-2-2z"/><path d="M16 9h2a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2"/><path d="M7 9h6M7 12.5h6M7 16h4"/>'],
    ['분야별', ROOT + '#/sections', '<circle cx="12" cy="12" r="2.4"/><path d="M7.8 7.8a6 6 0 0 0 0 8.4M16.2 7.8a6 6 0 0 1 0 8.4M4.9 4.9a10 10 0 0 0 0 14.2M19.1 4.9a10 10 0 0 1 0 14.2"/>'],
    ['추적', ROOT + '#/track', '<path d="M7 3.5h10M7 20.5h10"/><path d="M8 3.5v2.2c0 2.6 4 3.8 4 6.3 0-2.5 4-3.7 4-6.3V3.5"/><path d="M8 20.5v-2.2c0-2.6 4-3.8 4-6.3 0 2.5 4 3.7 4 6.3v2.2"/>'],
    ['법률', ROOT + 'lawcases/', '<path d="M12 3.5v17M7.5 20.5h9"/><path d="M5 8.5h14"/><path d="M5 8.5 2.6 15h4.8z"/><path d="M19 8.5 16.6 15h4.8z"/>']
  ];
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

    var bar = document.createElement('nav');
    bar.className = 'nb-bnav';
    bar.setAttribute('aria-label', '하단 메뉴');
    bar.innerHTML = ITEMS.map(function (m) {
      return '<a href="' + m[1] + '"><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + m[2] + '</svg>' +
        '<span>' + m[0] + '</span></a>';
    }).join('');
    document.body.appendChild(bar);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
