/* 렛츠뉴스 — 검색 유의어. 화면(news.js)과 알림(sw.js)이 같은 규칙을 쓴다.
   뜻이 같은 말만 묶는다(비슷하지만 다른 기관·개념, 예: 검찰↔공소청, 금리↔기준금리는 묶지 않는다).
   제목은 짧은 말·한자를 자주 쓰므로, 유의어는 다른 낱말 속에 우연히 들어간 경우(신한은행 속 '한은', 유가족 속 '유가')를 거른다. */
(function (root) {
  'use strict';
  var GROUPS = [
    ['전기요금', '전기료', '전깃값', '전기세'], ['가스요금', '가스비', '가스료'], ['수도요금', '수도료', '수돗값'], ['난방비', '난방요금'],
    ['건강보험료', '건보료'], ['국민건강보험', '건강보험', '건보'], ['집값', '아파트값', '주택가격', '주택 가격', '아파트 가격'],
    ['주택담보대출', '주담대'], ['종합부동산세', '종부세'], ['양도소득세', '양도세'], ['전세사기', '전세 사기'], ['재건축초과이익환수', '재초환'],
    ['기름값', '휘발윳값', '휘발유값', '국제유가', '유가'], ['소비자물가', '소비자 물가', '물가'], ['월급', '급여', '임금'], ['실업급여', '구직급여'],
    ['최저임금', '최저 임금', '최저시급'], ['출산율', '출생률', '합계출산율'], ['저출산', '저출생'], ['육아휴직', '육아 휴직'],
    ['인하', '내린다', '낮춘다', '낮춰'], ['인상', '올린다', '오른다'], ['폐지', '없앤다', '없애'], ['사망', '숨져', '숨진', '숨졌다'],
    ['국민의힘', '국힘'], ['더불어민주당', '민주당'], ['헌법재판소', '헌재'], ['한국은행', '한은'], ['연방준비제도', '연준', 'fed'],
    ['금융통화위원회', '금통위'], ['금융감독원', '금감원'], ['공정거래위원회', '공정위'], ['중앙선거관리위원회', '선거관리위원회', '선관위'],
    ['특별검사', '특검'], ['중대범죄수사청', '중수청'], ['고위공직자범죄수사처', '공수처'], ['국가정보원', '국정원'], ['경찰청 국가수사본부', '국가수사본부', '국수본'],
    ['대학수학능력시험', '수능'], ['의대증원', '의대 증원', '의대정원', '의대 정원'], ['전국민주노동조합총연맹', '민주노총'], ['노동조합', '노조'],
    ['삼성전자', '삼전'], ['sk하이닉스', '하이닉스', '하닉'], ['인공지능', 'ai'], ['가상화폐', '가상자산', '암호화폐'], ['비트코인', 'btc'],
    ['우크라이나', '우크라'], ['미국', '美'], ['중국', '中'], ['일본', '日'], ['북한', '北'], ['유럽연합', 'eu'],
    ['인플루엔자', '독감'], ['코로나19', '코로나'], ['폭우', '호우', '집중호우'], ['폭설', '대설'], ['음주운전', '만취운전', '음주 운전'],
    ['스마트폰', '휴대폰', '휴대전화'], ['전기차', '전기자동차'], ['자동차보험료', '차보험료', '자동차 보험료'], ['실손보험', '실손의료보험', '실비보험']
  ];
  var MAP = {}, LONG = 0;
  GROUPS.forEach(function (g) { g.forEach(function (w) { MAP[w] = g; LONG = Math.max(LONG, w.length); }); });
  var AFTER = { '유가': '(?!족|증권|공|치|읍)', '中': '(?!企|高|장년)', '日': '(?!常)', '급여': '(?!화)', '건보': '(?!료)', 'ai': '(?![a-z])', 'eu': '(?![a-z])', 'fed': '(?![a-z])', 'btc': '(?![a-z])' };
  function reEsc(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
  function pat(w) {
    var short = w.length <= 2 || /^[a-z]+$/.test(w);
    return (short ? (/[a-z]/.test(w) ? '(?<![a-z])' : '(?<![가-힣0-9])') : '') + reEsc(w) + (AFTER[w] || '');
  }
  /* 앞 글자 확인(lookbehind)을 모르는 오래된 브라우저에서는 그 조건만 뺀다 */
  function rx(src, f) { try { return new RegExp(src, f); } catch (e) { return new RegExp(src.replace(/\(\?<!\[[^\]]*\]\)/g, ''), f); } }
  var JOSA = /(?:으로|에서|에게|까지|부터|이|가|은|는|을|를|의|에|도|와|과|로)$/;
  function groupOf(t) { return MAP[t] || (JOSA.test(t) && MAP[t.replace(JOSA, '')]) || null; }
  /* 검색어 → 토큰 배열. '전기 요금'처럼 띄어 쓴 말은 유의어 목록에 있으면 붙인다. */
  function tokens(q, exact) {
    var a = String(q || '').toLowerCase().replace(/^#/, '').split(/\s+/).filter(Boolean).slice(0, 6), out = [];
    for (var i = 0; i < a.length; i++) {
      if (!exact && i + 1 < a.length && !MAP[a[i]] && groupOf(a[i] + a[i + 1])) { out.push(a[i] + a[i + 1]); i++; } else out.push(a[i]);
    }
    return out.slice(0, 5).map(function (t) {
      var g = exact ? null : groupOf(t), alts = g ? g.filter(function (w) { return w !== t; }) : [];
      return { t: t, alts: alts, re: alts.length ? rx(alts.map(pat).join('|'), '') : null };
    });
  }
  function hit(tok, low) { return low.indexOf(tok.t) >= 0 || !!(tok.re && tok.re.test(low)); }
  function all(toks, text) { var h = String(text || '').toLowerCase(); for (var i = 0; i < toks.length; i++) if (!hit(toks[i], h)) return false; return true; }
  /* 강조 표시용 정규식 */
  function mark(toks) { return toks.length ? rx('(' + toks.map(function (x) { return [reEsc(x.t)].concat(x.alts.map(pat)).join('|'); }).join('|') + ')', 'gi') : null; }
  root.NBSyn = { tokens: tokens, all: all, mark: mark, groups: GROUPS };
})(typeof self !== 'undefined' ? self : this);
