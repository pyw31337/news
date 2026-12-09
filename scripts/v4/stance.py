#!/usr/bin/env python3
"""언론사·단체 '바뀐 말' 자동 추출 — 제목 대조 + 본문 대조 두 갈래.

1) detect_from_pool  — 수집된 기사 풀(stance_collect.py)에서 같은 주체(언론사·단체)가
   같은 쟁점을 시기별로 다르게 쓴 두 기사를 찾아, **실제 본문 문장**을 나란히 놓는다.
2) detect_stance_stories — 제목만으로 거칠게 훑는 예비 후보(품이 모자랄 때 보충용).

원칙
- 판단하지 않는다. 논조 변화를 단정하지 않고, 본문에 실제로 쓰인 문장·날짜·링크만 남긴다.
- 지어내지 않는다. 수집된 기사 레코드에 있는 제목·본문 문장만 쓴다.
- LLM을 쓰지 않는다. 전부 결정적 규칙(쟁점 사전 + 평가어·방향어 사전 + 주제어 겹침).

검수용 실행: python3 scripts/v4/stance.py data/archive --today 2026-12-08
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import date

# 쟁점 사전 — 화면의 '쟁점' 필터와 자동 추출이 같은 이름을 쓴다.
ISSUES = [
    {"id": "fx", "name": "환율", "keys": ["환율", "원·달러", "원달러", "원화 가치", "원화 강세", "원화 약세"]},
    {"id": "jongbuse", "name": "종부세", "keys": ["종부세", "종합부동산세"]},
    {"id": "housing", "name": "부동산·집값", "keys": ["집값", "부동산", "아파트값", "공시가격", "전셋값"]},
    {"id": "rate", "name": "금리", "keys": ["기준금리", "금통위", "금융통화위원회"]},
    {"id": "minwage", "name": "최저임금", "keys": ["최저임금"]},
    {"id": "inheritance", "name": "상속세", "keys": ["상속세", "증여세"]},
    {"id": "inflation", "name": "물가", "keys": ["물가", "소비자물가"]},
    {"id": "debt", "name": "가계부채", "keys": ["가계부채", "가계대출"]},
    {"id": "workhours", "name": "근로시간", "keys": ["주 52시간", "주52시간", "근로시간"]},
    {"id": "medical", "name": "의료·의대정원", "keys": ["의대 정원", "의대정원", "의료공백"]},
    {"id": "pension", "name": "국민연금", "keys": ["국민연금"]},
]

# 평가어 — 제목에 '어떤 판단을 담은 말'이 실제로 달라졌는지만 본다.
EVAL = re.compile(
    r"위기|폭등|폭락|급등|급락|반토막|폭탄|부담|절규|한숨|울상|비상|축하|환호|환영|기대|개선|악화|"
    r"우려|경고|논란|실패|성공|성과|타격|혼란|불안|위험|최악|부진|갈등|반발|비판|옹호|확산|진정|둔화|회복|호조|"
    r"호소|분노|눈물|고통|불만|촉구|요구|비난|퇴보|후퇴|합의|충돌|역설|모순|과도|과소"
)
DIRECTION = re.compile(r"인상|인하|상향|하향|확대|축소|완화|강화|긴축|동결|상승|하락|급등|급락")
# 서로 반대인 말 — 두 기사가 같은 사안을 반대로 쓴 가장 분명한 신호.
ANTONYMS = [("인상", "인하"), ("상향", "하향"), ("확대", "축소"), ("완화", "강화"),
            ("상승", "하락"), ("급등", "급락"), ("동결", "인상"), ("동결", "인하"),
            ("폐지", "유지"), ("인상", "동결"), ("인하", "동결")]


def _opposed(a_words, b_words):
    """a·b의 방향어가 실제로 반대방향인가 — 한쪽에 두 방향이 다 있으면 반대가 아니다."""
    for x, y in ANTONYMS:
        if (x in a_words and y in b_words and y not in a_words and x not in b_words):
            return True
        if (y in a_words and x in b_words and x not in a_words and y not in b_words):
            return True
    return False
# 평가의 방향(호의 ↔ 비판). 제목이 같은 사안을 반대 방향으로 평가했는지 보는 데만 쓴다.
POS = re.compile(r"축하|환호|환영|기대|개선|회복|호조|성과|성공|안심|안도")
NEG = re.compile(r"위기|폭등|폭락|급등|급락|반토막|폭탄|부담|절규|한숨|울상|비상|우려|경고|논란|실패|타격|혼란|불안|위험|최악|부진|갈등|반발|비판|호소|분노|눈물|고통|불만|비난|퇴보|후퇴")
# 시세·증시 일일 기사는 '입장'이 아니라 '오늘의 숫자'이므로 후보에서 뺀다.
BLOCK = re.compile(r"증시|코스피|코스닥|나스닥|주가|시세|비트코인|환전|종목|상한가|하한가|공모주|IPO|시황")
STOP = set("""
그리고 하지만 그러나 이번 오늘 어제 내일 관련 단독 속보 종합 영상 인터뷰 사진 기자 뉴스 보도
대통령 정부 국회 여당 야당 민주당 국민의힘 장관 후보자 위원장 대표 의원 시장 지사
전국 최대 첫 또 결국 논란 의혹 확산 반응 입장 발언 주장 가능 전망 무엇 무슨 어떻게
그때 이후 현재 지금 우리 다시 여전히 대해 통한 위한 대한 이란 그런 이런
""".split())

# 이름이 제목에 그대로 드러나는 단체·기관만 후보로 삼는다(추정 금지).
ORGS = [
    "한국은행", "금융통화위원회", "기획재정부", "재정경제부", "금융위원회", "금융감독원", "공정거래위원회",
    "한국개발연구원", "KDI", "한국조세재정연구원", "산업연구원",
    "무디스", "피치", "S&P", "IMF", "국제통화기금", "OECD", "경제협력개발기구",
    "한국경영자총협회", "경총", "대한상공회의소", "전국경제인연합회", "한국경제인협회",
    "민주노총", "전국민주노동조합총연맹", "한국노총", "한국노동조합총연맹",
    "소상공인연합회", "대한의사협회", "대한전공의협의회", "참여연대", "경제정의실천시민연합", "경실련",
    "한국부동산원", "대한건설협회", "금통위",
]

MAJOR_PRESS = [
    "한겨레", "경향신문", "조선일보", "중앙일보", "동아일보", "국민일보", "문화일보", "한국일보",
    "서울신문", "세계일보", "한국경제", "매일경제", "서울경제", "헤럴드경제", "연합뉴스", "뉴시스",
    "뉴스1", "오마이뉴스", "머니투데이", "이데일리", "노컷뉴스", "프레시안", "미디어오늘",
    "아시아경제", "파이낸셜뉴스", "SBS", "KBS", "MBC", "JTBC", "YTN", "채널A", "TV조선", "조선비즈",
]

COLUMN = re.compile(r"시론|칼럼|기고|[가-힣]{2,4}의 (이코노믹스|시선|눈)|기자수첩|취재수첩|오피니언|논객|사설\]|\[여명\]|\[마켓인\]")
COUNTRY = re.compile(r"미국|연준|Fed|일본|중국|브라질|유럽|ECB|영국|인도|캐나다|호주|터키|아르헨티나|러시아|대만|美 |日 |中 |英 |獨 |佛 ")

MIN_GAP_DAYS = 45  # 같은 이름의 두 보도가 이만큼 떨어져 있어야 '시점 차이'로 본다

# 수집 데이터의 press 필드는 언론사 이름일 때도, 도메인일 때도 있다(biz.heraldcorp.com 등).
DOMAIN_PRESS = [
    ("heraldcorp", "헤럴드경제"), ("heraldk", "헤럴드경제"), ("chosunbiz", "조선비즈"),
    ("chosun", "조선일보"), ("hankyung", "한국경제"), ("mk.co.kr", "매일경제"),
    ("yna.co.kr", "연합뉴스"), ("hani.co.kr", "한겨레"), ("khan.co.kr", "경향신문"),
    ("joongang", "중앙일보"), ("joins", "중앙일보"), ("donga", "동아일보"),
    ("seoul.co.kr", "서울신문"), ("kmib", "국민일보"), ("munhwa", "문화일보"),
    ("hankookilbo", "한국일보"), ("segye", "세계일보"), ("fnnews", "파이낸셜뉴스"),
    ("edaily", "이데일리"), ("mt.co.kr", "머니투데이"), ("news1.kr", "뉴스1"),
    ("newsis", "뉴시스"), ("nocutnews", "노컷뉴스"), ("ohmynews", "오마이뉴스"),
    ("pressian", "프레시안"), ("mediatoday", "미디어오늘"), ("mediaus", "미디어스"),
    ("asiae", "아시아경제"), ("sedaily", "서울경제"), ("etoday", "이투데이"),
    ("einfomax", "연합인포맥스"), ("ajunews", "아주경제"), ("newdaily", "뉴데일리"),
    ("sbs", "SBS"), ("kbs", "KBS"), ("imbc", "MBC"), ("jtbc", "JTBC"),
    ("ytn", "YTN"), ("mbn", "MBN"), ("tvchosun", "TV조선"), ("ichannela", "채널A"),
]


def press_name(raw):
    """수집 레코드의 press(이름 또는 도메인)를 화면에 쓸 언론사 이름으로."""
    p = (raw or "").strip()
    if not p:
        return ""
    if p in MAJOR_PRESS:
        return p
    low = p.lower().replace("https://", "").replace("http://", "").replace("www.", "")
    for token, name in DOMAIN_PRESS:
        if token in low:
            return name
    return ""


def issue_of(text):
    for issue in ISSUES:
        for k in issue["keys"]:
            if k in (text or ""):
                return issue
    return None


def _issues_of(it):
    """한 제목이 여러 쟁점에 걸칠 수 있다(예: 집값 + 종부세). 걸리는 쟁점을 모두 돌려준다."""
    text = it.get("title") or ""
    hits = [i for i in ISSUES if any(k in text for k in i["keys"])]
    if hits:
        return hits
    extra = " ".join(list(it.get("keywords") or []) + list(it.get("entities") or []))
    return [i for i in ISSUES if any(k in extra and k in text for k in i["keys"])]


def _slug(s):
    return re.sub(r"[^0-9a-z가-힣]+", "", (s or "").lower())


def _evals(title):
    return _hits(EVAL, title)


def _polarity(title):
    """제목의 평가 방향: 호의(+) / 비판(−) / 0.

    '개선되지 못한', '회복이 지연된'처럼 부정된 평가어는 평가로 세지 않는다.
    """
    pos, neg = len(_hits(POS, title)), len(_hits(NEG, title))
    return (pos > neg) - (pos < neg)


def _tokens(title):
    return {t for t in re.findall(r"[가-힣]{2,}", title or "") if t not in STOP}


# 평가어 뒤에 오는 부정·유보 표현 — '개선되지 못한', '회복이 지연된'은 개선이 아니다.
NEGATED = re.compile(r"\s?(?:지\s?않|되지|못하|못한|못해|않|아니|지연|둔화|부진|미미|불구|어렵)")


def _hits(pattern, text):
    """평가어 중 실제로 그 뜻으로 쓰인 것만 — 바로 뒤가 부정·유보면 빼다."""
    text = text or ""
    out = set()
    for m in pattern.finditer(text):
        if NEGATED.search(text[m.end():m.end() + 14]):
            continue
        out.add(m.group(0))
    return out


def _topic_tokens(title, issue, names=()):
    """쟁점 이름·단체 이름을 뺀 '주제어'. 두 제목이 이 말을 공유해야 같은 사안으로 본다."""
    drop = [k for k in list(issue["keys"]) + list(names) if k]
    out = set()
    for t in _tokens(title):
        if t in drop:
            continue
        if any(len(k) >= 2 and (t in k or k in t) for k in drop):
            continue
        out.add(t)
    return out


def _share(a, b):
    """조사가 붙은 같은 말(‘집값이’ vs ‘집값’)도 같은 주제어로 본다."""
    for x in a:
        for y in b:
            if x == y or (len(x) >= 2 and len(y) >= 2 and (x in y or y in x)):
                return True
    return False


def _usable(it):
    return bool(it.get("title")) and not BLOCK.search(it["title"])


def detect_stance_stories(items, today=None, limit_press=2, limit_org=1, min_gap=MIN_GAP_DAYS, min_confidence="high"):
    """수집 아이템에서 (언론사|단체) × 쟁점 별 2시점 후보를 만든다.

    후보가 되려면
      · 같은 이름(언론사·단체)이 같은 쟁점을 다룬 두 보도이고
      · 두 제목이 주제어를 하나 이상 공유하거나(단체는 반대 방향어만으로도 가능),
      · 두 제목의 평가어 집합이 다르며
      · 시세·증시 일일 기사가 아니고 날짜가 min_gap일 이상 떨어져 있을 것.

    confidence
      · high — 쟁점 이름 밖의 주제어를 공유(같은 사안)했거나, 같은 단체의 방향어가 반대.
      · mid  — 쟁점 이름만 공유(같은 분야의 다른 사안일 수 있음). 기본은 화면에 올리지 않는다.
    조건을 못 넘으면 후보를 만들지 않는다(없는 말 바꾸기를 지어내지 않는다).
    """
    buckets = {}
    for it in items:
        dt = it.get("date")
        if not dt or not _usable(it):
            continue
        issues = _issues_of(it)
        if not issues:
            continue
        ev = _evals(it["title"])
        press = press_name(it.get("press"))
        orgs = [o for o in ORGS if o in it["title"]][:1]
        for issue in issues:
            if press and ev:
                buckets.setdefault(("press", press, issue["id"]), []).append((it, issue))
            for org in orgs:
                # 단체는 '기준금리 인상 ↔ 인하'처럼 방향어만으로도 같은 사안을 비교할 수 있어
                # 평가어를 요구하지 않는다.
                buckets.setdefault(("org", org, issue["id"]), []).append((it, issue))

    out = []
    for (kind, name, _iid), hits in buckets.items():
        hits.sort(key=lambda h: (h[0]["date"], h[0].get("rank", 99)))
        uniq = []
        for h in hits:  # 같은 제목의 재게시·중복은 하나로
            if not uniq or _slug(uniq[-1][0]["title"]) != _slug(h[0]["title"]):
                uniq.append(h)
        if len(uniq) < 2:
            continue
        old, new = uniq[0], uniq[-1]
        if (new[0]["date"] - old[0]["date"]).days < min_gap:
            continue
        t_old, t_new = old[0]["title"], new[0]["title"]
        issue = new[1]
        names = (name,) if kind == "org" else ()
        shared = _share(_topic_tokens(t_old, issue, names), _topic_tokens(t_new, issue, names))
        dir_old, dir_new = set(DIRECTION.findall(t_old)), set(DIRECTION.findall(t_new))
        opposite_dir = bool(dir_old and dir_new and not (dir_old & dir_new))
        same_issue_word = any(k in t_old and k in t_new for k in issue["keys"])
        if not shared and not same_issue_word:
            continue
        if not opposite_dir and _evals(t_old) == _evals(t_new):
            continue
        if kind == "org" and not opposite_dir and not shared:
            continue
        p_old, p_new = _polarity(t_old), _polarity(t_new)
        polar_flip = p_old * p_new == -1
        same_sub, _why = _subissue(t_old, t_new, issue, names)
        # 하위 사안이 어긋난 짝은 화면(high)에 올리지 않고 검수용(mid)으로만 남긴다.
        confidence = ("high" if same_sub and (shared or opposite_dir or (kind == "press" and polar_flip))
                      else "mid")
        if min_confidence == "high" and confidence != "high":
            continue

        def side(h):
            return {
                "date": h[0]["date"].isoformat(),
                "src_icon": "news",
                "src": name if kind == "press" else (h[0].get("press") or name),
                "headline": h[0]["title"],
                "quote": "",
                "note": "",
                "url": h[0].get("url") or "",
            }

        out.append({
            "id": f"auto-{kind}-{_slug(name)}-{issue['id']}",
            "kind": "pair",
            "auto": True,
            "basis": "title",
            "confidence": confidence,
            "subject_type": "press" if kind == "press" else "org",
            "subject": name,
            "issue": issue["name"],
            "role": "언론사" if kind == "press" else "단체·기관",
            "heading": f"{name} · {issue['name']}",
            "context": "",
            "old": side(old),
            "new": side(new),
        })

    press_rows = sorted([r for r in out if r["subject_type"] == "press"], key=lambda r: r["new"]["date"], reverse=True)
    org_rows = sorted([r for r in out if r["subject_type"] == "org"], key=lambda r: r["new"]["date"], reverse=True)
    return press_rows[:limit_press] + org_rows[:limit_org]


# ── 본문 대조(수집 풀) ──────────────────────────────────────
SENT_SPLIT = re.compile(r"(?<=[.!?。])\s+|\n+")
BODY_MIN = 120


def _issue_table():
    """수집기(stance_collect)의 쟁점 사전을 단일 기준으로 쓰고, 없으면 자체 사전으로 돌아간다."""
    table = {}
    try:
        from stance_collect import ISSUES as POOL_ISSUES  # 같은 폴더
    except Exception:
        POOL_ISSUES = ISSUES
    for it in POOL_ISSUES:
        table[it["id"]] = {"id": it["id"], "name": it.get("name") or it["id"], "keys": list(it["keys"])}
    for it in ISSUES:
        table.setdefault(it["id"], {"id": it["id"], "name": it["name"], "keys": list(it["keys"])})
    return table


def _sentences(text):
    out = []
    for s in SENT_SPLIT.split(text or ""):
        s = s.strip()
        if 20 <= len(s) <= 400:
            out.append(s)
    return out


SENT_END = re.compile(r"(다|요|죠|니다|습니다)[\.\?\!\”\"\']?$")


def _stance_sentence(body, keys):
    """본문에서 쟁점을 다룬 문장 하나를 고른다(평가어·방향어가 있는 문장 우선).

    제목·소제목이 줄줄이 붙은 덩어리(문장 끝이 없는 것)는 인용으로 쓰지 않는다.
    """
    cand = [s for s in _sentences(body) if any(k in s for k in keys) and SENT_END.search(s)]
    if not cand:
        return ""
    cand.sort(key=lambda s: -(len(EVAL.findall(s)) * 2 + len(DIRECTION.findall(s))))
    s = cand[0]
    return s if len(s) >= 25 else ""


def _words(text):
    return _hits(EVAL, text) | set(DIRECTION.findall(text or ""))


def _flagged(sentence, words):
    """고른 문장 안에서 실제로 달라진 말에만 <em>을 붙인다(문장은 그대로)."""
    out = escape_html(sentence)
    for w in sorted(words, key=len, reverse=True):
        out = out.replace(escape_html(w), f"<em>{escape_html(w)}</em>", 1)
    return out


def escape_html(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


# 쟁점 이름이 아닌데 어디에나 붙는 말 — '같은 사안'을 판정할 때는 세지 않는다.
GENERIC = set("""
경기 경제 정부 국회 시장 기업 대출 금리 세금 세제 발표 전망 증가 감소 상승 하락 확대 축소
개선 악화 우려 기대 부담 논란 정책 제도 개편 방안 지원 규제 투자 수출 수입 소비 물가 성장
고용 노동 근로 시간 임금 임금체계 가격 주택 집값 부동산 은행 정부여당 야당 대통령 장관
위원회 보고서 연구 결과 분석 대책 대응 상황 문제 지적 요구 주장 입장 발언 관계자 당국
올해 내년 지난해 작년 최근 이번 우리 국내 전체 일부 대부분 관련 내용 수준 규모
""".split())


def _distinctive(text, keys, names=()):
    """'같은 사안'을 가리려는 말: 쟁점 이름 그 자체·주체 이름·흔한 말을 뺀 구체 명사.

    '상속세'는 빼지만 '상속세법', '종부세율'처럼 그 위에 붙은 말은 남긴다(사안을 특정하는 말).
    """
    stop = set(STOP) | GENERIC | set(keys)
    for nm in names or ():
        stop |= _org_aliases(nm)
    out = set()
    for t in re.findall(r"[가-힣]{2,}|[A-Za-z]{3,}|\d[\d,.억만천조%]*[가-힣]*", text or ""):
        if t in stop or len(t) < 2:
            continue
        out.add(t)
    return out


def _same_topic(x, y):
    """같은 말인가 — 완전 일치, 또는 4자 이상 겹치는 접두 관계('가업상속공제'↔'가업상속')."""
    if x == y:
        return True
    if len(x) >= 4 and len(y) >= 4 and (x.startswith(y) or y.startswith(x)):
        return True
    return False


# ── 하위 사안(같은 쟁점 안의 다른 사건) 걸러내기 ─────────────────────
# 쟁점 이름만 같고 실제로는 다른 사안을 다룬 두 기사(예: 한겨레 근로시간 =
# 헌재 판결 ↔ KDI 제언, 연합뉴스 물가 = 전국 최고가격제 ↔ 충북 지역 물가,
# 중앙일보 최저임금 = 대통령 발언 ↔ 소상공인 영향)를 제목 단계에서 걸러낸다.
# 규칙은 결정적이다 — 두 제목이 '쟁점 밖의 구체 명사(고유명사·수치·정책명)'를
# 실제로 나눠 가져야 같은 하위 사안으로 보고, 아니면 같은 지표를 정면으로
# 반대로 쓴 경우(동결↔인상)만 남긴다.
PARTICLES = tuple(sorted("""
은 는 이 가 을 를 의 에 게 로 서 도 와 과 만 부터 까지 에는 에서 으로 로는
라는 이라는 라도 에도 에서는 이라며 라며 이라고 라고 데 대한 위해 통해 위한
이란 그런 이런 듯 이나 나 며 지만 면서 어서 아서
""".split(), key=len, reverse=True))
VERB_END = re.compile(r"(?:한다|된다|이다|있다|없다|같다|많다|다|요|며|지만|면서|어서|아서)$")
# 지역·범위가 한쪽에만 있으면 전국 지표와 지역 지표를 나란히 놓는 오매칭이 된다.
# '경기'는 '경기 침체'와 겹치므로 도(道) 이름으로만 본다.
SCOPE_REGION = re.compile(r"서울|부산|대구|인천|광주|대전|울산|세종|경기도|강원도|충북|충남|전북|전남|경북|경남|제주|수도권")
# 이름이 드러나는 기관 — 서로 다른 기관이면 같은 쟁점이라도 다른 사건이다(헌재 ↔ KDI).
INSTITUTION = re.compile(
    r"헌법재판소|헌재|대법원|법원|국회|정부|기획재정부|재정경제부|금융위원회|금융위|금융감독원|금감원|"
    r"공정거래위원회|공정위|한국은행|한은|금통위|통계청|고용노동부|보건복지부|국토교통부|"
    r"산업통상자원부|교육부|국세청|검찰|경찰청")
INSTITUTION_ALIAS = {"헌재": "헌법재판소", "한은": "한국은행", "금통위": "한국은행",
                     "금융위": "금융위원회", "금감원": "금융감독원", "공정위": "공정거래위원회"}
ORG_ALIAS = {"KDI": "한국개발연구원", "IMF": "국제통화기금", "OECD": "경제협력개발기구",
             "경제협력개발기구(OECD)": "경제협력개발기구", "국제통화기금(IMF)": "국제통화기금"}
# 여러 기사에 늘 붙는 이해관계자 말 — '같은 사안'의 근거로 세지 않는다.
STAKEHOLDER = set("""
소상공인 자영업자 직장가입자 가입자 가계 기업 업체 노동자 근로자 소비자 국민 서민 청년
중산층 투자자 주주 세입자 임차인 집주인 대상자들 관계자 전문가들
""".split())
# '…' 뒤 부연까지 방향으로 읽지 않게, 다른 수치의 효과·전망 꼬리는 _dirs가 걸러낸다.
NUM_NOISE = re.compile(r"\d+[년월일분기개월주]?$")
TIME_WORD = set("만에 이달 지난달 올해 내년 최근 지난해 작년 오늘 내일 어제".split())
# '0.6%p 하락 효과'처럼 다른 수치의 효과를 말하는 방향어는 그 지표의 움직임이 아니다.
EFFECT_TAIL = re.compile(r"\s?(효과|탈피|반사|기대|전망)")


def _dirs(text):
    """방향어 중 그 지표 자체의 움직임을 말한 것만 — 뒤가 '효과·전망'이면 빼다."""
    text = text or ""
    out = set()
    for m in DIRECTION.finditer(text):
        if EFFECT_TAIL.match(text[m.end():m.end() + 4]):
            continue
        out.add(m.group(0))
    return out


def _stem(t):
    """조사가 붙은 말을 같은 말로 — '경기가' → '경기', '부진에' → '부진'."""
    for p in PARTICLES:
        if len(t) - len(p) >= 2 and t.endswith(p):
            return t[:-len(p)]
    return t


def _particle(word, kind):
    """받침에 맞는 조사 — '경향신문이 / 한겨레가', '근로시간을 / 금리를'."""
    ch = (word or "").strip()[-1:] or ""
    if not ("가" <= ch <= "힣"):
        return "가" if kind == "이가" else "를"
    has_batchim = (ord(ch) - 0xAC00) % 28 != 0
    if kind == "이가":
        return "이" if has_batchim else "가"
    return "을" if has_batchim else "를"


def _anchors(text, issue, names=()):
    """'하위 사안'을 특정하는 말 — 쟁점 이름·평가어·방향어·이해관계자·기간을 뺀 구체 명사."""
    keys = list(issue.get("keys") or [])
    out = set()
    for raw in _distinctive(text, keys, names):
        # 쟁점 이름이 붙은 변형(52시간제·건강보험료율·소비자물가)은 쟁점 그 자체다.
        if any(len(k) >= 2 and k in raw for k in keys):
            continue
        if any(len(raw) >= 3 and raw in k for k in keys):
            continue
        t = _stem(raw)
        if len(t) < 2 or VERB_END.search(t):
            continue
        if t in GENERIC or t in STOP or t in STAKEHOLDER or t in TIME_WORD:
            continue
        if EVAL.fullmatch(t) or DIRECTION.fullmatch(t):
            continue
        if NUM_NOISE.fullmatch(t):
            continue
        out.add(t)
    return out


def _actors(text):
    """제목에 이름이 드러난 기관 — 표기 차이(한은/한국은행·KDI/한국개발연구원)는 합친다."""
    text = text or ""
    out = {INSTITUTION_ALIAS.get(m, m) for m in INSTITUTION.findall(text)}
    for name in ORGS:
        if name in text:
            out.add(ORG_ALIAS.get(name, re.sub(r"\(.*?\)", "", name)))
    return {a for a in out if a}


def _subissue(t_old, t_new, issue, names=(), s_old="", s_new=""):
    """두 기사가 같은 쟁점 안의 '같은 하위 사안'인가. (통과 여부, 근거)

    통과
      · anchor — 쟁점 밖의 구체 명사(고유명사·정책명·수치)를 실제로 나눠 가짐
      · indicator — 같은 지표를 정면으로 반대로 씀(동결↔인상)
      · indicator-polarity — 같은 지표를 한쪽은 호의·다른 쪽은 비판으로 씀
    탈락
      · actor — 서로 다른 기관을 주어로 씀(헌재 판결 ↔ KDI 제언)
      · scope — 지역·범위가 한쪽에만 있음(전국 물가 ↔ 충북 물가)
      · no-anchor — 쟁점 이름만 같고 구체 명사가 겹치지 않음(다른 하위 사안)
    """
    a_all, b_all = f"{t_old} {s_old}".strip(), f"{t_new} {s_new}".strip()
    act_a, act_b = _actors(t_old), _actors(t_new)
    if act_a and act_b and not (act_a & act_b):
        return False, "actor"
    A, B = _anchors(a_all, issue, names), _anchors(b_all, issue, names)
    shared = set()
    for x in A:
        for y in B:
            if _same_topic(x, y):
                shared.add(min((x, y), key=len))
    reg_a, reg_b = set(SCOPE_REGION.findall(t_old or "")), set(SCOPE_REGION.findall(t_new or ""))
    if reg_a ^ reg_b and not any(len(x) >= 4 for x in shared):
        return False, "scope"
    if shared:
        return True, "anchor"
    keys = list(issue.get("keys") or [])
    if (any(k in (t_old or "") for k in keys) and any(k in (t_new or "") for k in keys)
            and _opposed(_dirs(t_old), _dirs(t_new))):
        return True, "indicator"
    # 같은 지표를 한쪽은 호의·다른 쪽은 비판으로 쓴 경우(집값 폭등 축하 ↔ 집값 폭락 절규)
    if (any(k in (t_old or "") for k in keys) and any(k in (t_new or "") for k in keys)
            and _polarity(t_old) * _polarity(t_new) == -1):
        return True, "indicator-polarity"
    return False, "no-anchor"


def _pair_score(a, b, issue, today):
    """두 기사가 '같은 쟁점을 다르게 쓴' 정도를 점수로만 매긴다(판단은 화면이 하지 않는다)."""
    keys = issue["keys"]
    t_old, t_new = a["title"], b["title"]
    s_old, s_new = a.get("_sent") or "", b.get("_sent") or ""
    if not s_old or not s_new:
        return 0.0
    # 같은 사안인지: 제목과 본문에서 쟁점 밖의 구체적인 말을 나눠 가져야 한다
    d_old_t = _distinctive(t_old + " " + s_old, keys)
    d_new_t = _distinctive(t_new + " " + s_new, keys)
    shared = set()
    for x in d_old_t:
        for y in d_new_t:
            if _same_topic(x, y):
                shared.add(min((x, y), key=len))
    same_issue_word = (any(k in t_old and k in t_new for k in keys)
                       or (any(k in s_old for k in keys) and any(k in s_new for k in keys)))
    if not shared:
        return 0.0
    if not (len(shared) >= 2 or any(len(x) >= 4 for x in shared)):
        return 0.0
    if not same_issue_word:
        return 0.0
    w_old, w_new = _words(s_old), _words(s_new)
    d_old = set(DIRECTION.findall(t_old + s_old))
    d_new = set(DIRECTION.findall(t_new + s_new))
    p_old, p_new = _polarity(s_old), _polarity(s_new)
    score = 0.0
    if d_old and d_new and not (d_old & d_new):
        score += 3
    if p_old * p_new == -1:
        score += 3
    if bool(w_old) ^ bool(w_new):
        score += 1.5
    if _polarity(t_old) * _polarity(t_new) == -1:
        score += 1
    score += 1 + 0.5 * min(2, len(shared) - 1)
    gap = (b["d"] - a["d"]).days
    if gap >= 365:
        score += 0.5
    return score


def _pick_summary(w_old, s_old, p_old, w_new, s_new, p_new):
    """양쪽 본문에 실제로 등장한 말 중, 서로 겹치지 않는 대표어 한 쌍."""
    def first(cands, text):
        """제목·문장 앞쪽에 나온 말을 고른다(같은 길이면 긴 말) — 실행할 때마다 달라지지 않게."""
        def key(w):
            i = (text or "").find(w)
            return (i if i >= 0 else 10 ** 6, -len(w), w)
        return sorted(cands, key=key)[0]

    def take(words, dirs, text, prefer_neg):
        if not words:
            return first(dirs, text) if dirs else ""
        neg = [w for w in words if NEG.search(w)]
        pos = [w for w in words if POS.search(w)]
        pick = (neg or pos) if prefer_neg else (pos or neg)
        if pick:
            return first(pick, text)
        if dirs:
            return first(dirs, text)
        return first(words, text)

    d_old = set(DIRECTION.findall(s_old)) - set(DIRECTION.findall(s_new))
    d_new = set(DIRECTION.findall(s_new)) - set(DIRECTION.findall(s_old))
    # 방향어가 한쪽에 하나씩이고 서로 반대면 그것이 바뀐 말이다(동결→인상, 완화→강화).
    if len(d_old) == 1 and len(d_new) == 1 and _opposed(d_old, d_new):
        return f"“{next(iter(d_old))}” → “{next(iter(d_new))}”"
    x = take(w_old - w_new, d_old, s_old, p_old < 0)
    y = take(w_new - w_old, d_new, s_new, p_new < 0)
    if not x or not y or x == y:
        return ""
    return f"“{x}” → “{y}”"


def _org_aliases(name):
    """'한국개발연구원(KDI)' → ['한국개발연구원', 'KDI']"""
    out = {str(name or "").strip()}
    for m in re.findall(r"([^()\s]+)", str(name or "")):
        if len(m) >= 2:
            out.add(m)
    out.add(re.sub(r"\(.*?\)", "", str(name or "")).strip())
    return {x for x in out if x}


def title_pair_candidates(items, today=None, min_gap=None, min_gap_days=None):
    """제목만 보고 '같은 사안을 다르게 쓴' 가능성이 높은 (주체·쟁점) 짝을 고른다.

    본문을 읽을 가치가 있는 순서로 돌려준다 — 수집기가 본문을 받을 때,
    분석기가 본문으로 재검증할 때 같은 규칙을 쓴다.
    """
    today = today or date.today()
    gap_days = min_gap if min_gap is not None else (min_gap_days or MIN_GAP_DAYS)
    table = _issue_table()
    groups = {}
    for it in items or []:
        t = it.get("title") or ""
        if not t or not it.get("date"):
            continue
        if BLOCK.search(t):
            continue  # 시세·증시 일일 기사는 '입장'이 아니라 '오늘의 숫자'다
        issue = table.get(it.get("issue") or "")
        if not issue or not any(k in t for k in issue["keys"]):
            continue
        try:
            d = date.fromisoformat(str(it["date"])[:10])
        except Exception:
            continue
        if d > today:
            continue
        rec = dict(it)
        rec["d"] = d
        groups.setdefault((it.get("subject_type") or "press", it.get("subject") or "", issue["id"]), []).append(rec)

    out = []
    for (kind, subject, iid), rows in groups.items():
        if not subject:
            continue
        issue = table[iid]
        rows.sort(key=lambda r: r["d"])
        uniq, seen = [], set()
        for r in rows:
            k = _slug(r["title"])[:60]
            if k in seen:
                continue
            seen.add(k)
            uniq.append(r)
        best = None
        for i in range(len(uniq)):
            for j in range(i + 1, len(uniq)):
                a, b = uniq[i], uniq[j]
                if (b["d"] - a["d"]).days < gap_days:
                    continue
                sc = _title_score(a["title"], b["title"], issue, b["d"], a["d"], subject)
                if sc <= 0:
                    continue
                if best is None or (sc, b["d"].toordinal()) > (best[0], best[2]["d"].toordinal()):
                    best = (sc, a, b)
        if not best:
            continue
        out.append({"kind": kind, "subject": subject, "issue": iid, "issue_name": issue["name"],
                    "score": round(best[0], 1), "old": best[1], "new": best[2]})
    out.sort(key=lambda c: (-c["score"], c["new"]["d"]), reverse=False)
    out.sort(key=lambda c: (-c["score"], c["new"]["d"]))
    return out


def _title_score(t_old, t_new, issue, d_new, d_old, subject=""):
    """제목 두 장 — 같은 사안인가(구체 명사 공유) + 말이 달라졌는가(방향·평가)."""
    keys = issue["keys"]
    if not (any(k in t_old for k in keys) and any(k in t_new for k in keys)):
        return 0.0
    if COLUMN.search(t_old) or COLUMN.search(t_new):
        return 0.0  # 칼럼·기고는 필자의 주장이지 그 신문의 보도가 아니다
    if set(COUNTRY.findall(t_old)) != set(COUNTRY.findall(t_new)):
        return 0.0  # 미국 금리와 일본 금리를 나란히 놓는 식의 혼동을 막는다
    same_sub, _why = _subissue(t_old, t_new, issue, (subject,))
    if not same_sub:
        return 0.0  # 같은 쟁점의 다른 하위 사안은 짝으로 만들지 않는다
    shared = set()
    for x in _distinctive(t_old, keys, (subject,)):
        for y in _distinctive(t_new, keys, (subject,)):
            if _same_topic(x, y):
                shared.add(min((x, y), key=len))
    if not (len(shared) >= 2 or any(len(x) >= 3 for x in shared)):
        return 0.0
    dw_old, dw_new = set(DIRECTION.findall(t_old)), set(DIRECTION.findall(t_new))
    p_old, p_new = _polarity(t_old), _polarity(t_new)
    e_old, e_new = _evals(t_old), _evals(t_new)
    score = 0.0
    if _opposed(dw_old, dw_new):
        score += 3
    if p_old * p_new == -1:
        score += 3
    elif e_old and e_new and not (e_old & e_new):
        score += 2
    elif bool(e_old) ^ bool(e_new):
        score += 1
    score += 0.5 * min(3, len(shared))
    try:
        if (d_new - d_old).days >= 365:
            score += 0.5
    except Exception:
        pass
    return score


def detect_from_pool(items, today=None, min_gap=None, min_score=3.0, max_cases=24,
                     limit_per_press=3, limit_per_org=2, require_body=False):
    """수집 풀에서 (언론사|단체) × 쟁점별로 '본문이 실제로 달라진' 두 시점을 골라 카드로 만든다.

    1) 제목 단계에서 같은 사안을 다르게 쓴 짝을 고르고(title_pair_candidates),
    2) 그 두 기사의 **본문**에서 쟁점을 다룬 문장을 꺼내 말이 실제로 달랐는지 다시 확인한다.
    돌려주는 카드는 build_home.build_pair가 그대로 받는 모양이고 basis="body"·auto=True다.
    """
    today = today or date.today()
    table = _issue_table()
    by_id = {it.get("id"): it for it in (items or [])}
    cands = title_pair_candidates(items, today, min_gap)
    cases = []
    for c in cands:
        issue = table.get(c["issue"])
        if not issue:
            continue
        a, b = c["old"], c["new"]
        bodies = (a.get("body") or "", b.get("body") or "")
        have_body = all(len(x) >= BODY_MIN for x in bodies)
        if require_body and not have_body:
            continue
        # 본문이 있으면 본문 문장으로, 없으면 제목으로 확인한다(화면 배지로 구분한다).
        s_old = (_stance_sentence(bodies[0], issue["keys"]) if have_body else "") or a["title"]
        s_new = (_stance_sentence(bodies[1], issue["keys"]) if have_body else "") or b["title"]
        if not s_old or not s_new:
            continue
        # 같은 쟁점 안의 다른 하위 사안(헌재 판결 ↔ KDI 제언, 전국 물가 ↔ 충북 물가)은 버린다.
        same_sub, why = _subissue(a["title"], b["title"], issue,
                                  (c["subject"],) if c["kind"] == "org" else (),
                                  s_old if have_body else "", s_new if have_body else "")
        if not same_sub:
            continue
        if c["kind"] == "org":
            al = _org_aliases(c["subject"])
            if not any(x in s_old or x in a["title"] or x in bodies[0][:200] for x in al):
                continue
            if not any(x in s_new or x in b["title"] or x in bodies[1][:200] for x in al):
                continue
        w_old, w_new = _words(s_old), _words(s_new)
        dw_old = set(DIRECTION.findall(a["title"] + s_old))
        dw_new = set(DIRECTION.findall(b["title"] + s_new))
        p_old, p_new = _polarity(s_old), _polarity(s_new)
        score = c["score"]
        e_old, e_new = _evals(s_old), _evals(s_new)
        flipped_dir = _opposed(dw_old, dw_new)
        flipped_pol = p_old * p_new == -1
        # 본문 문장에서 '달라진 말'이 실제로 확인돼야 싣는다(같은 말을 반복한 두 기사는 빼고).
        changed_words = (flipped_dir or flipped_pol
                         or (bool(e_old) and bool(e_new) and not (e_old & e_new))
                         or (bool(e_old) != bool(e_new) and len(s_old) > 40 and len(s_new) > 40))
        if not changed_words:
            continue
        if flipped_dir:
            score += 2
        if flipped_pol:
            score += 2
        w_old_only = (w_old - w_new) | (dw_old - dw_new)
        w_new_only = (w_new - w_old) | (dw_new - dw_old)

        def side(r, sent, only):
            return {
                "date": r["date"][:10],
                "src_icon": "news",
                "src": r.get("press") if c["kind"] == "press" else (r.get("press") or c["subject"]),
                "bureau": r.get("bureau") or "",
                "headline": r["title"],
                "quote": sent if have_body else "",
                "quote_html": _flagged(sent, only) if have_body else "",
                "note": "",
                "url": r.get("url") or "",
            }

        d_old, d_new = a["d"] if isinstance(a.get("d"), date) else date.fromisoformat(a["date"][:10]), \
            b["d"] if isinstance(b.get("d"), date) else date.fromisoformat(b["date"][:10])
        months = max(0, (d_new.year - d_old.year) * 12 + (d_new.month - d_old.month))
        if months >= 12 and months % 12 == 0:
            span = f"{months // 12}년"
        elif months >= 12:
            span = f"{months // 12}년 {months % 12}개월"
        else:
            span = f"{max(1, months)}개월"
        who = "언론사" if c["kind"] == "press" else "단체·기관"
        who_s = f"{c['subject']}{_particle(c['subject'], '이가')}"
        iss_s = f"{issue['name']}{_particle(issue['name'], '을를')}"
        if have_body:
            context = (f"{who_s} {iss_s} 다룬 {d_old.isoformat()}·{d_new.isoformat()} 기사입니다. "
                       f"{span} 사이 두 기사 본문에서 {iss_s} 다룬 문장을 그대로 옮겼고, "
                       f"방향어·평가어가 달라 자동으로 골랐습니다({who}·본문 대조).")
        else:
            context = (f"{who_s} {iss_s} 다룬 {d_old.isoformat()}·{d_new.isoformat()} 기사입니다. "
                       f"{span} 사이 같은 쟁점을 다룬 두 제목을 그대로 놓았고, 방향어·평가어가 달라 "
                       f"자동으로 골랐습니다({who}·제목 대조, 본문은 원문에서 확인).")
        cases.append({
            "id": f"auto-{c['kind']}-{_slug(c['subject'])}-{c['issue']}",
            "kind": "pair", "auto": True, "basis": "body" if have_body else "title",
            "confidence": "high" if have_body else "mid",
            "subject_type": "press" if c["kind"] == "press" else "org",
            "subject": c["subject"], "issue": issue["name"],
            "role": "", "heading": f"{c['subject']} · {issue['name']}",
            # 요약(‘A’ → ‘B’)은 방향·평가가 실제로 달라졌을 때만 붙인다(기계적 대비 금지).
            "context": context,
            "summary": (_pick_summary(w_old, s_old, p_old, w_new, s_new, p_new)
                        if (flipped_dir or flipped_pol
                            or (e_old and e_new and not (e_old & e_new))) else ""),
            "score": round(score, 1),
            "old": side(a, s_old, w_old_only), "new": side(b, s_new, w_new_only),
        })

    # 본문으로 확인한 카드를 먼저, 그 다음 점수·최근 순.
    cases.sort(key=lambda x: (-(1 if x["basis"] == "body" else 0), -x["score"], x["new"]["date"]))
    out, press_n, org_n = [], {}, {}
    for x in cases:
        if x["score"] < min_score:
            continue
        if x["subject_type"] == "press":
            if press_n.get(x["subject"], 0) >= limit_per_press:
                continue
            press_n[x["subject"]] = press_n.get(x["subject"], 0) + 1
        else:
            if org_n.get(x["subject"], 0) >= limit_per_org:
                continue
            org_n[x["subject"]] = org_n.get(x["subject"], 0) + 1
        out.append(x)
        if len(out) >= max_cases:
            break
    return out


def _cli():
    """검수용: data/archive의 날짜 파일을 읽어 후보를 모두 보여 준다."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_home as B  # noqa: E402

    adir = sys.argv[1] if len(sys.argv) > 1 else "data/archive"
    day = None
    if "--today" in sys.argv:
        day = date.fromisoformat(sys.argv[sys.argv.index("--today") + 1])
    days = B.load_archive(adir, 400, day)
    if not days:
        print("archive 없음:", adir)
        return 1
    today = day or days[-1][0]
    items = B.archive_items(days)
    rows = detect_stance_stories(items, today, limit_press=20, limit_org=20)
    print(f"[stance] 기사 {len(items)}건 · 후보 {len(rows)}건")
    for r in rows:
        print(f"  {r['subject_type']:5} {r['subject']} · {r['issue']}: {r['old']['date']} → {r['new']['date']}")
        print(f"      {r['old']['headline'][:90]}")
        print(f"      {r['new']['headline'][:90]}")
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
