// 평문 링크화: 정확 1건 상세, 동명 검색, 모호 평문(SDK 규칙)
(function(){
 var SDK='https://pyw31337.github.io/lets/sdk/lets-entity.js?v=20261230';
 var RULES=[['[data-person],.person-name,.author-name','person'],['[data-org],.org-name,.company-name','org'],['.entity-tag,.keyword-tag','news_entity']];
 var NAMES={org:['SK하이닉스','현대자동차','삼성전자','LG전자','네이버','카카오','헌법재판소','대통령실','대법원','국회']};
 function mark(){
  RULES.forEach(function(r){document.querySelectorAll(r[0]).forEach(function(el){if(el.dataset.letsEntity||el.closest('a'))return;var n=(el.getAttribute('data-person')||el.getAttribute('data-org')||el.textContent||'').trim();if(n&&n.length<=80){el.dataset.letsEntity=r[1];el.dataset.name=n;}});});
  Object.keys(NAMES).forEach(function(kind){NAMES[kind].forEach(function(name){var walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);var nodes=[];while(walker.nextNode()){var node=walker.currentNode;if(node.nodeValue&&node.nodeValue.indexOf(name)>=0&&!node.parentElement.closest('a,button,script,style,[data-lets-entity]'))nodes.push(node);}nodes.slice(0,30).forEach(function(node){var i=node.nodeValue.indexOf(name);var span=document.createElement('span');span.dataset.letsEntity=kind;span.dataset.name=name;span.textContent=name;var after=node.splitText(i);after.nodeValue=after.nodeValue.slice(name.length);node.parentNode.insertBefore(span,after);});});});
  if(window.LetsEntity)window.LetsEntity.enhance(document);
 }
 function load(){if(window.LetsEntity){mark();return;}var s=document.createElement('script');s.src=SDK;s.defer=true;s.onload=mark;document.head.appendChild(s);}
 var mo=new MutationObserver(function(){mark();});
 function start(){load();mark();mo.observe(document.body,{childList:true,subtree:true});setTimeout(function(){mo.disconnect();},15000);}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();
