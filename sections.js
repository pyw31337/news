/* 렛츠뉴스 v2 section pages share the canonical Lets family primitives. */
document.querySelectorAll('.main-nav').forEach(nav=>{if(nav.querySelectorAll('a').length!==4){nav.innerHTML='<a href="/news/">이슈</a><a href="/news/#/compare">비교</a><a href="/news/#/track">추적</a><a href="/news/v2/live/">라이브</a>'}});
(() => { const link = document.createElement('link'); link.rel = 'stylesheet'; link.href = '../title.css?v=1'; document.head.appendChild(link); })();
(() => { const link = document.createElement('link'); link.rel = 'stylesheet'; link.href = '../gutters.css?v=2'; document.head.appendChild(link); })();
(() => { const main = document.querySelector('main.page'); if (main) { main.style.setProperty('padding-left', 'clamp(20px,4.4vw,64px)', 'important'); main.style.setProperty('padding-right', 'clamp(20px,4.4vw,64px)', 'important'); } })();
(() => {
  const cssHref = 'https://pyw31337.github.io/lets-sdk/css/lets-design-system.css?v=1.1.0';
  if (!document.querySelector(`link[href^="${cssHref.split('?')[0]}"]`)) {
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = cssHref;
    document.head.appendChild(link);
  }
  const scriptSrc = 'https://pyw31337.github.io/lets-sdk/js/lets-design-system.js?v=1.1.0';
  const ready = window.LDS ? Promise.resolve(window.LDS) : new Promise(resolve => {
    const script = document.createElement('script');
    script.src = scriptSrc;
    script.defer = true;
    script.onload = () => resolve(window.LDS);
    script.onerror = () => resolve(null);
    document.head.appendChild(script);
  });
  ready.then(lds => {
    lds?.init?.();
    if ('serviceWorker' in navigator) navigator.serviceWorker.register('../sw.js').catch(() => {});
  });
})();

(() => {
  const $ = (s,r=document) => r.querySelector(s), esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  /* (i) 정보 마크 — 목록 기준 시각 같은 안내는 화면에 직접 쓰지 않고 (i) 뒤 툴팁에 둔다.
     hover / click / touch 모두로 열리고, 바깥 클릭·Esc로 닫힌다. 숨김 지연 150ms.
     news 공용 말풍선(tip.js)과 같은 짙은 말풍선. #app이 다시 그려져도 document 위임이라 유지된다. */
  const INFO_CSS = ".info-mark-wrap{position:relative;display:inline-flex}.info-mark{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;min-width:16px;border-radius:50%;border:1px solid #d8d8d8;background:#f7f7f5;color:#64748b;font-size:12px;font-weight:700;font-style:italic;font-family:Georgia,'Times New Roman',serif;line-height:1;cursor:pointer;padding:0}.info-mark:hover,.info-mark:focus-visible{border-color:#334155;color:#0f172a}.info-tip{position:absolute;top:calc(100% + 8px);right:0;z-index:60;width:max-content;max-width:min(280px,calc(100vw - 32px));padding:10px 14px;border-radius:12px;background:rgba(25,31,40,.96);color:#fff;font-size:13px;line-height:1.45;box-shadow:0 12px 28px rgba(0,0,0,.3);white-space:normal;text-align:left}.info-tip[hidden]{display:none}";
  function infoMark(tip) {
    return '<span class="info-mark-wrap"><button type="button" class="info-mark" aria-label="목록 기준 안내" aria-expanded="false">i</button>' +
      '<span class="info-tip" role="tooltip" hidden>' + esc(tip) + '</span></span>';
  }
  (function ensureInfoMarkAssets() {
    if (document.getElementById('info-mark-css')) return;
    const st = document.createElement('style');
    st.id = 'info-mark-css';
    st.textContent = INFO_CSS;
    document.head.appendChild(st);
    const HIDE_MS = 150;
    let hideTimer = null, pinned = null;
    const markOf = t => (t && t.closest) ? t.closest('.info-mark') : null;
    const tipOf = m => (m && m.parentElement) ? m.parentElement.querySelector('.info-tip') : null;
    function show(m) {
      const tip = tipOf(m);
      if (!tip) return;
      if (pinned && pinned !== m) hideNow(pinned);
      clearTimeout(hideTimer);
      tip.hidden = false;
      m.setAttribute('aria-expanded', 'true');
    }
    function hide(m) {
      const tip = tipOf(m);
      if (!tip) return;
      clearTimeout(hideTimer);
      hideTimer = setTimeout(function () {
        if (pinned === m) return;
        tip.hidden = true;
        m.setAttribute('aria-expanded', 'false');
      }, HIDE_MS);
    }
    function hideNow(m) {
      const tip = tipOf(m);
      if (!tip) return;
      clearTimeout(hideTimer);
      if (pinned === m) pinned = null;
      tip.hidden = true;
      m.setAttribute('aria-expanded', 'false');
    }
    document.addEventListener('mouseover', e => { const m = markOf(e.target); if (m) show(m); });
    document.addEventListener('mouseout', e => { const m = markOf(e.target); if (m && !m.contains(e.relatedTarget)) hide(m); });
    document.addEventListener('focusin', e => { const m = markOf(e.target); if (m) show(m); });
    document.addEventListener('focusout', e => { const m = markOf(e.target); if (m) hide(m); });
    document.addEventListener('click', e => {
      const m = markOf(e.target);
      if (m) {
        const tip = tipOf(m);
        if (tip && !tip.hidden && pinned === m) { hideNow(m); return; }
        pinned = m;
        show(m);
        return;
      }
      if (pinned) hideNow(pinned);
    });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && pinned) hideNow(pinned); });
  })();
  const day = s => { /* LDS §27 · docs/DATE_FORMAT.md — 2026.12.30 (수) */ if(!s)return ''; const raw=String(s).trim(); const t=new Date(raw.length<=10?raw+'T00:00:00+09:00':raw); if(Number.isNaN(t.getTime()))return raw.slice(0,10).replaceAll('-','.'); const k=new Date(t.getTime()+9*3600000), p=n=>(n<10?'0':'')+n; return k.getUTCFullYear()+'.'+p(k.getUTCMonth()+1)+'.'+p(k.getUTCDate())+' ('+'일월화수목금토'[k.getUTCDay()]+')'; };
  const root='../../', dataRoot=location.protocol==='file:'?'https://pyw31337.github.io/news/data/':'../../data/';
  let DATA=null, MODE='';
  const img = (u, section, press) => { if (u) return ` style="background-image:url('${esc(u)}')"`; const label = String(section || 'NEWS').slice(0,8); const source = String(press || '렛츠뉴스').slice(0,10); const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200"><rect width="320" height="200" fill="#e9edf7"/><path d="M0 160L92 92l54 42 54-66 120 92v40H0z" fill="#c8d4f2"/><circle cx="244" cy="54" r="24" fill="#fff" opacity=".75"/><text x="20" y="34" font-family="Arial,sans-serif" font-size="15" font-weight="700" fill="#2450e0">${label}</text><text x="20" y="181" font-family="Arial,sans-serif" font-size="11" fill="#3d424c">${source}</text></svg>`; return ` style="background-image:url('data:image/svg+xml,${encodeURIComponent(svg)}')"`; };
  const link = x => x.url || x.ourl || '#';
  function header(){document.querySelectorAll('[data-region]').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('[data-region]').forEach(x=>x.classList.toggle('is-on',x===b));if(DATA){const d=b.dataset.region==='kr'?DATA.kr:DATA.global;MODE==='live'?live(d):reports(d);}}));}
  function live(D){
    const sections=Object.entries(D.sections||{}).filter(([k])=>k!=='주요');
    const dstr = day(D.updated||D.date);
    const listTip = dstr ? '목록 기준: ' + dstr : '목록 기준일을 확인할 수 없습니다.';
    $('#app').innerHTML=`<div class="title"><div><div class="eyebrow">LIVE NEWS</div><h1>라이브 ${infoMark(listTip)}</h1></div></div><div class="filters"><button class="is-on" data-filter="all">전체</button>${sections.map(([k])=>`<button data-filter="${esc(k)}">${esc(k)}</button>`).join('')}</div>${sections.map(([name,list])=>`<section class="sector" data-sector="${esc(name)}"><div class="sector-head"><h2>${esc(name)}</h2><small>상위 ${Math.min(10,list.length)}건</small></div><div class="article-grid">${(list||[]).slice(0,10).map(x=>`<a class="article" href="${esc(link(x))}" target="_blank" rel="noopener"><span class="thumb"${img(x.img||x.image,name,x.press)}></span><span><b>${esc(x.title)}</b><small>${esc(x.press||'')} · ${esc(day(x.time||x.t))}</small></span></a>`).join('')}</div></section>`).join('')}`;
    document.querySelectorAll('[data-filter]').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('[data-filter]').forEach(x=>x.classList.toggle('is-on',x===b)); const f=b.dataset.filter; document.querySelectorAll('[data-sector]').forEach(s=>s.hidden=f!=='all'&&s.dataset.sector!==f);}));
  }
  function months(a,b){if(!a||!b)return 0;const x=new Date(a),y=new Date(b);return Math.max(0,(y.getFullYear()-x.getFullYear())*12+y.getMonth()-x.getMonth());}
  function reports(D){
    const themes=(D.issues||[]).map(i=>{const flow=(i.flow||[]).filter(x=>x.date&&x.items?.length).sort((a,b)=>String(a.date).localeCompare(String(b.date)));const first=flow[0]?.date||i.first,last=flow.at(-1)?.date||D.date;return {...i,flow,first,last,span:months(first,last)}}).filter(i=>i.flow.length>=2).sort((a,b)=>b.span-a.span||b.flow.length-a.flow.length);
    $('#app').innerHTML=`<div class="title"><div><div class="eyebrow">LONG-RUN REPORTS</div><h1>보도</h1></div></div><div class="filters"><button class="is-on" data-min="0">전체</button><button data-min="6">6개월 이상</button><button data-min="12">1년 이상</button><button data-min="36">3년 이상</button></div><div class="report-themes">${themes.slice(0,24).map(i=>`<article class="theme" data-span="${i.span}"><div class="theme-head"><h2>${esc(i.title)}</h2><span class="period">${esc(day(i.first))}–${esc(day(i.last))}</span></div><p>${esc((i.lead||i.summary?.[0]||'시간순으로 이어지는 보도와 쟁점을 묶어 보여드립니다.').slice(0,180))}</p><div class="theme-flow">${i.flow.slice(-4).map(x=>{const it=x.items?.[0]||{};return `<a class="theme-step" href="${esc(link(it))}" target="_blank" rel="noopener"><i></i><b>${esc(day(x.date))}</b><small>${esc((it.title||'관련 보도').slice(0,42))}</small></a>`}).join('')}</div><a class="more" href="${root}issue/${esc(i.id)}">전체 흐름과 원문 보기 →</a></article>`).join('')}</div>`;
    document.querySelectorAll('[data-min]').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('[data-min]').forEach(x=>x.classList.toggle('is-on',x===b));const n=Number(b.dataset.min);document.querySelectorAll('.theme').forEach(x=>x.hidden=Number(x.dataset.span)<n);}));
  }
  header();
  Promise.all([fetch(`${dataRoot}today_lite.json`,{cache:'no-cache'}).then(r=>{if(!r.ok)throw 0;return r.json();}).catch(()=>fetch(`${dataRoot}today.json`,{cache:'no-cache'}).then(r=>r.json())),fetch(`${dataRoot}global.json`,{cache:'no-cache'}).then(r=>r.json()).catch(()=>({}))]).then(([D,G])=>{DATA={kr:D,global:G};MODE=location.pathname.includes('/live/')?'live':'reports';MODE==='live'?live(D):reports(D);}).catch(()=>{$('#app').innerHTML='<div class="empty">데이터를 불러오지 못했습니다. 잠시 후 다시 열어 주세요.</div>';});
})();
