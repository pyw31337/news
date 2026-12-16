#!/usr/bin/env python3
"""관련 기사 매칭 공통 규칙.

인물 이름 하나만 겹치거나 '여성'·'민주당'처럼 흔한 말 하나가 겹쳤다는 이유로
다른 사건의 기사를 '지난 맥락·흐름'에 섞지 않는다.

- GENERIC: 어느 사건에나 붙는 말(정당·직함·성별·일반 명사). 매칭 근거에서 뺀다.
- shared_terms(): 두 기사(이슈)가 실제로 나눠 가진 인물(엔티티)과 사건 고유 주제어.
- past_relevant(): 과거 기사 채택 여부. 고유 주제어를 최소 1개 나눠 가져야 한다
  (인물 이름만 같은 다른 사건, 흔한 말만 겹치는 사건은 탈락).
"""
import re

GENERIC = {
    "ai", "뉴스", "기사", "논란", "관련", "오늘", "어제", "내일", "최근", "현재", "정부", "한국",
    "사람", "이슈", "사건", "사고", "보도", "속보", "종합", "단독", "영상", "포토", "인터뷰",
    "사진", "기자", "대통령", "국회", "여당", "야당", "민주당", "국민의힘", "국힘", "장관",
    "후보자", "후보", "위원장", "대표", "의원", "시장", "지사", "전국", "최대", "첫", "또",
    "결국", "확산", "반응", "입장", "발언", "주장", "가능", "전망", "여성", "남성", "국민",
    "검찰", "경찰", "법원", "재판", "선거", "정치", "경제", "사회", "세계", "문화", "연예",
    "스포츠", "날씨", "오전", "오후", "오늘날씨", "내일날씨", "밝혀", "말해", "예정", "진행",
    "누구", "질문", "설명", "확인", "문제", "상황", "결과", "영향", "대응", "마련", "검토",
    "연인", "시기", "연예인", "화제", "인기", "논의", "내년", "올해", "작년", "지난해",
    "이번", "당시", "이달", "올해", "예비",
}

_WORD = re.compile(r"[0-9A-Za-z가-힣]{2,}")


def _low(x):
    return str(x or "").strip().lower()


_JOSA = ("에서는", "에서", "으로", "에게", "까지", "부터", "이라고", "라고", "하며", "하고",
         "에는", "에도", "이다", "이", "가", "은", "는", "을", "를", "의", "에", "로", "와", "과", "도", "만", "들")


def is_generic(word):
    w = _low(word)
    if not w or w in GENERIC:
        return True
    if re.fullmatch(r"\d{1,2}(?:월|일)", w):
        return True
    base = w
    for j in _JOSA:
        if w.endswith(j) and len(w) - len(j) >= 2:
            base = w[:-len(j)]
            break
    return base != w and (base in GENERIC or bool(re.fullmatch(r"\d{1,2}(?:월|일)", base)))


def shared_terms(issue_entities, issue_keywords, past_entities, past_keywords):
    """(공유 인물, 공유 주제어) — 주제어는 흔한 말과 인물 이름을 뺀 사건 고유어만."""
    ie = {_low(e) for e in (issue_entities or []) if _low(e)}
    pe = {_low(e) for e in (past_entities or []) if _low(e)}
    ik = {_low(k) for k in (issue_keywords or []) if _low(k)}
    pk = {_low(k) for k in (past_keywords or []) if _low(k)}
    shared_ent = [e for e in (issue_entities or []) if _low(e) in pe and not is_generic(e)]
    names = (ie | pe) | {_low(e) for e in (issue_entities or [])} | {_low(e) for e in (past_entities or [])}
    shared_kw = [k for k in (issue_keywords or [])
                 if _low(k) in pk and not is_generic(k) and _low(k) not in names]
    # 같은 표현이 여러 번 들어가도 한 번만
    shared_ent = list(dict.fromkeys(shared_ent))
    shared_kw = list(dict.fromkeys(shared_kw))
    return shared_ent, shared_kw


def past_relevant(issue_entities, issue_keywords, past_entities, past_keywords):
    """과거 기사를 '지난 맥락'으로 채택할 근거가 있는가.

    인물·정당 이름만 겹치는 과거 기사(리한나 총격 ↔ 한동훈 폭행, 홍준표 발언 ↔ 한동훈 폭행)와
    '여성' 같은 흔한 말만 겹치는 기사를 막는다.
    """
    se, sk = shared_terms(issue_entities, issue_keywords, past_entities, past_keywords)
    if not sk:
        return False
    if se:
        return True
    return len(sk) >= 2


def strong_text_match(text, issue_entities, issue_keywords):
    """제목·본문 한 덩어리가 이 이슈와 실제로 관련 있는가(흐름 필터용).

    - 고유 인물/기관(엔티티)이 본문에 있고, 그 이름을 뺀 고유 주제어도 하나 이상 → 관련
    - 고유 주제어가 둘 이상 → 관련
    """
    t = _low(text)
    if not t:
        return False
    ents = [e for e, l in ((e, _low(e)) for e in (issue_entities or [])) if l and not is_generic(e)]
    names = {_low(e) for e in (issue_entities or []) if _low(e)}
    hits = {_low(k) for k in (issue_keywords or []) if _low(k) and not is_generic(k) and _low(k) not in names and _low(k) in t}
    if any(_low(e) in t for e in ents) and hits:
        return True
    return len(hits) >= 2


def text_terms(issue, title=""):
    """이슈의 고유 주제어 집합(흔한 말·1글자 제외). enrich.filter_semantic_flow·event_quality 공용."""
    raw = list(issue.get("keywords") or []) + list(issue.get("entities") or [])
    raw += _WORD.findall(str(issue.get("title") or ""))
    raw += _WORD.findall(str(title or ""))
    return {_low(x) for x in raw if len(_low(x)) >= 2 and not is_generic(x)}
