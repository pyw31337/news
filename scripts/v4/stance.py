#!/usr/bin/env python3
"""언론사·단체 '바뀐 말' 자동 후보 추출.

같은 언론사(또는 이름이 확인되는 단체)가 **같은 쟁점**을 다룬 두 보도를
시간 간격을 두고 찾아, 두 제목을 그대로 나란히 놓을 후보로 만든다.

원칙
- 판단하지 않는다. 논조 변화를 단정하지 않고, 제목에 실제로 쓰인 말과 날짜·링크만 남긴다.
- 지어내지 않는다. 수집된 기사 레코드(today/archive)에 있는 제목만 쓴다.
- 시세·증시 일일 기사는 '입장'이 아니라 '오늘의 숫자'이므로 후보에서 뺀다.
- LLM을 쓰지 않는다. 전부 결정적 규칙(쟁점 사전 + 평가어 사전 + 주제어 겹침).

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
    {"id": "rate", "name": "금리", "keys": ["기준금리", "금리"]},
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
DIRECTION = re.compile(r"인상|인하|상향|하향|확대|축소|완화|긴축|동결")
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
    return set(EVAL.findall(title or ""))


def _polarity(title):
    """제목의 평가 방향: 호의(+) / 비판(−) / 0."""
    pos, neg = len(POS.findall(title or "")), len(NEG.findall(title or ""))
    return (pos > neg) - (pos < neg)


def _tokens(title):
    return {t for t in re.findall(r"[가-힣]{2,}", title or "") if t not in STOP}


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
        confidence = "high" if (shared or opposite_dir or (kind == "press" and polar_flip)) else "mid"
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
