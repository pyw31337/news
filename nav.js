// v2 canonical navigation: keep legacy pages out of the v2 shell.
document.querySelectorAll('.main-nav').forEach(nav => {
  const here = location.pathname;
  const live = here.includes('/live/');
  nav.innerHTML = `<a href="/news/">이슈</a><a href="/news/#/compare">비교</a><a href="/news/#/track">추적</a><a href="/news/v2/live/" class="${live ? 'is-on' : ''}">라이브</a>`;
});

// Ensure head-tools exist with SVG icons on all v2 subpages
document.querySelectorAll('.head-in').forEach(headIn => {
  if (!headIn.querySelector('.head-tools')) {
    const tools = document.createElement('div');
    tools.className = 'head-tools';
    tools.innerHTML = `
      <a class="tool" href="/news/v2/#search" title="검색" aria-label="검색">
        <svg class="icon"><use href="#i-search"></use></svg>
      </a>
      <a class="tool" href="/news/login/" title="로그인" aria-label="로그인">
        <svg class="icon"><use href="#i-user"></use></svg>
      </a>
    `;
    headIn.appendChild(tools);
  }
});

