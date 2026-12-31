#!/usr/bin/env python3
"""뉴스보드 v4 홈 데이터 빌더.

수집 파이프라인이 매 회차 만드는 today.json과 data 브랜치의 archive를 읽어
_site/data/v4_home.json 을 만든다. 화면(v4.js)은 이 파일만 읽고,
상대 시간(N일째·N년 N개월 전·D-3)은 브라우저에서 날짜로 다시 계산한다.

원칙
- 수집 데이터로 계산할 수 있는 것(추적 일수, 조용한 날, 시세 번역, 제목 대조)은 계산한다.
- 원문 대조가 필요한 것(말 바꾸기 원문, 본문 ●○ 표)만 scripts/v4/editorial.json에 둔다.
- LLM을 쓰지 않는다(Gemini 402로 호출 불가). 전부 결정적 규칙.

사용: python scripts/v4/build_home.py _site
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


def _dow(d):
    """요일 한 글자를 괄호로 — LDS §27 날짜 표기."""
    return "(" + "월화수목금토일"[d.weekday()] + ")"


def _kfmt(d):
    """2026.12.16 (수) 17:02:21 (한국 시각, LDS §27). 시간대 없는 값은 한국 시각으로 본다."""
    d = d.replace(tzinfo=KST) if d.tzinfo is None else d.astimezone(KST)
    return d.strftime("%Y.%m.%d") + " " + _dow(d) + " " + d.strftime("%H:%M:%S")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EDITORIAL = os.environ.get("V4_EDITORIAL") or os.path.join(ROOT, "scripts", "v4", "editorial.json")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from stance import detect_stance_stories  # 언론사·단체 '바뀐 말' 자동 후보(제목)
    from stance import ISSUES as STANCE_ISSUES
except Exception:  # 단독 실행·구버전 환경에서도 홈 생성은 계속된다.
    detect_stance_stories = None
    STANCE_ISSUES = []
try:
    from stance import detect_from_pool as detect_pool_stance  # 본문 대조(수집 풀)
except Exception:
    detect_pool_stance = None

# 수집기가 쟁점×시기×언론사로 모아 둔 기사 풀(제목·날짜·원문·본문 첫머리).
# 워크플로에서는 data 브랜치가 저장소 루트의 data/ 에 있고, 배포본에는 data/ 에 함께 실린다.
STANCE_POOL = (os.environ.get("V4_STANCE_POOL")
               or os.path.join(ROOT, "data", "stance_pool.json"))

HOME_PAIRS = 4   # 홈에 바로 그리는 대조 카드 수(나머지는 아카이브로)
HOME_QUOTA = {"press": 2, "org": 1, "person": 1}  # 주체별로 골고루 보여 준다
MAX_STORY = 40   # v4_home.json에 실어 아카이브에 넘기는 말바꾸기 카드 상한(자동 생성분 포함)

LANES = [
    {"id": "announce", "name": "발표·공약", "icon": "mega"},
    {"id": "investigate", "name": "수사·청문", "icon": "search"},
    {"id": "court", "name": "재판·제재", "icon": "gavel"},
    {"id": "closed", "name": "유야무야·종결", "icon": "mute"},
]
STAGE_ICON = {"announce": "mega", "investigate": "search", "court": "gavel", "closed": "mute"}

MAJOR_PRESS = [
    "한겨레", "경향신문", "조선일보", "중앙일보", "동아일보", "국민일보", "문화일보", "한국일보",
    "서울신문", "세계일보", "한국경제", "매일경제", "서울경제", "헤럴드경제", "연합뉴스", "뉴시스",
    "뉴스1", "오마이뉴스", "머니투데이", "이데일리", "노컷뉴스", "프레시안", "미디어오늘",
    "아시아경제", "파이낸셜뉴스", "SBS", "KBS", "MBC", "JTBC", "YTN", "채널A", "TV조선",
]

FLIP_MARKERS = re.compile(r"말\s*바꾸|말바꾸|번복|앞뒤|모순|거짓말|입장 바꿔|입장 번복")
STOP = set("""
그리고 하지만 그러나 이번 오늘 어제 내일 관련 단독 속보 종합 영상 인터뷰 사진 기자 뉴스 보도
대통령 정부 국회 여당 야당 민주당 국민의힘 장관 후보자 위원장 대표 의원 시장 지사
전국 최대 첫 또 결국 논란 의혹 확산 반응 입장 발언 주장 가능 전망
""".split())


# ── 기본 유틸 ────────────────────────────────────────────────
def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def d(s):
    """'2026-12-07' / ISO datetime → date"""
    if not s:
        return None
    try:
        return date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def esc(s):
    return (
        str(s if s is not None else "")
        .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        .replace('"', "&quot;").replace("'", "&#39;")
    )


def one_line(s, n=120):
    t = re.sub(r"\s+", " ", str(s or "")).strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def months_between(a, b):
    return (b.year - a.year) * 12 + (b.month - a.month) - (1 if b.day < a.day else 0)


def add_months(a, n):
    y = a.year + (a.month - 1 + n) // 12
    m = (a.month - 1 + n) % 12 + 1
    day = min(a.day, [31, 29 if y % 4 == 0 and (y % 100 != 0 or y % 400 == 0) else 28,
                      31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1])
    return date(y, m, day)


def elapsed_text(a, b):
    """a→b 경과: 8년 8개월 / 1년 8개월 / 8개월 / 12일"""
    if not a or not b:
        return ""
    m = months_between(a, b)
    if m <= 0:
        return f"{(b - a).days}일"
    y, mm = divmod(m, 12)
    if y and mm:
        return f"{y}년 {mm}개월"
    if y:
        return f"{y}년"
    return f"{mm}개월"


def ym_date(dt):
    """2018. 03. 형태(일 단위는 quotes에서만)"""
    return f"{dt.year}. {dt.month:02d}." if dt else ""


def short_date(dt, with_year=False):
    if not dt:
        return ""
    return f"{dt.year}. {dt.month:02d}. {dt.day:02d}." if with_year else f"{dt.month:02d}. {dt.day:02d}."


def pct_between(start, end, when):
    total = months_between(start, end)
    if total <= 0:
        return 0.0
    return round(100 * months_between(start, when) / total, 2)


# ── 데이터 모으기 ────────────────────────────────────────────
def load_archive(archive_dir, days=45, today=None):
    """최근 days일치 archive 파일을 날짜 오름차순으로."""
    if not archive_dir or not os.path.isdir(archive_dir):
        return []
    names = []
    for fn in os.listdir(archive_dir):
        if not fn.endswith(".json"):
            continue
        dt = d(fn[:-5])
        if not dt:
            continue
        if today and not (today - timedelta(days=days) <= dt <= today):
            continue
        names.append((dt, os.path.join(archive_dir, fn)))
    names.sort()
    out = []
    for dt, path in names:
        rec = load_json(path, {}) or {}
        out.append((dt, rec))
    return out


def issue_items(today_doc, today):
    """오늘 문서에서 (날짜, 제목, url, press, entities, keywords) 아이템을 만든다."""
    items = []

    def push(dt, title, url="", press="", ents=None, kws=None, rank=99):
        if not title:
            return
        items.append({
            "date": dt, "title": one_line(title, 200), "url": url or "", "press": press or "",
            "entities": [str(e) for e in (ents or []) if e],
            "keywords": [str(k) for k in (kws or []) if k], "rank": rank,
        })

    for i in today_doc.get("issues", []):
        push(today, i.get("title"), i.get("url"), i.get("press"), i.get("entities"), i.get("keywords"), i.get("rank", 99))
        for c in i.get("continuity") or []:
            push(d(c.get("date")), c.get("title"), c.get("url"), c.get("press"), i.get("entities"), i.get("keywords"), i.get("rank", 99))
        for s in i.get("sources") or []:
            push(today, s.get("title"), s.get("url"), s.get("press"), i.get("entities"), i.get("keywords"), i.get("rank", 99))
        for p in i.get("past") or []:
            push(d(p.get("date")), p.get("title"), p.get("url"), p.get("press") or "", p.get("entities"), p.get("keywords"), i.get("rank", 99))
    for m in today_doc.get("more") or []:
        push(today, m.get("title"), m.get("url"), m.get("press"), m.get("keywords"), m.get("keywords"), 50)
    return items


def archive_items(archive):
    out = []
    for dt, rec in archive:
        for i in rec.get("issues", []) or []:
            if not i.get("title"):
                continue
            out.append({
                "date": d(i.get("date")) or dt, "title": one_line(i.get("title"), 200),
                "url": i.get("url") or "", "press": i.get("press") or "",
                "entities": [str(e) for e in (i.get("entities") or []) if e],
                "keywords": [str(k) for k in (i.get("keywords") or []) if k],
                "rank": i.get("rank", 99),
            })
    return out


# ── 말 바꾸기 ────────────────────────────────────────────────
def build_gantt(st, today, num):
    stmts = sorted(st.get("statements", []), key=lambda s: s.get("date", ""))
    axis_start = d(st["axis"]["start"])
    axis_end = d(st["axis"]["end"])
    rows = []
    gap = st.get("gap") or {}
    gap_done = False
    for s in stmts:
        dt = d(s["date"])
        if gap and not gap_done and gap.get("from") and dt and dt > d(gap["from"]):
            rows.append({
                "gap": True, "date": f"{d(gap['from']).year}. {d(gap['from']).month:02d}. →",
                "label": gap.get("label", "공백"),
                "bar": {"left": pct_between(axis_start, axis_end, d(gap["from"])),
                        "width": round(pct_between(axis_start, axis_end, d(gap["to"])) - pct_between(axis_start, axis_end, d(gap["from"])), 2)},
            })
            gap_done = True
        rows.append({
            "gap": False, "date": ym_date(dt), "label": s.get("label") or one_line(s.get("quote_html", s.get("quote", "")), 40),
            "tone": s.get("tone", "ok"), "now": bool(s.get("now")),
            "left": pct_between(axis_start, axis_end, dt),
        })
    if gap and not gap_done:
        rows.append({
            "gap": True, "date": f"{d(gap['from']).year}. {d(gap['from']).month:02d}. →", "label": gap.get("label", "공백"),
            "bar": {"left": pct_between(axis_start, axis_end, d(gap["from"])),
                    "width": round(pct_between(axis_start, axis_end, d(gap["to"])) - pct_between(axis_start, axis_end, d(gap["from"])), 2)},
        })

    ticks = []
    year = axis_start.year
    last_year = axis_end.year if (axis_end.month, axis_end.day) > (1, 1) else axis_end.year - 1
    while year <= last_year:
        ticks.append({"year": year, "left": pct_between(axis_start, axis_end, date(year, 1, 1))})
        year += 1

    quotes = []
    for s in stmts:
        src = s.get("source") or {}
        quotes.append({
            "date": short_date(d(s["date"]), True) if s.get("date") else "",
            "who": s.get("who", ""),
            "quote_html": s.get("quote") or esc(s.get("label", "")),
            "source_label": src.get("label", ""),
            "source_url": src.get("url", ""),
        })
    for b in st.get("beyond") or []:
        quotes.append({
            "date": short_date(d(b["date"]), True), "who": b.get("who", ""),
            "quote_html": b.get("quote", ""), "source_label": (b.get("source") or {}).get("label", ""),
            "source_url": (b.get("source") or {}).get("url", ""),
        })

    steps = []
    for s in stmts:
        steps.append({
            "date": ym_date(d(s["date"])), "iso": s.get("date", ""),
            "label": s.get("step") or s.get("tone", ""),
            "src": s.get("src", ""),
            "now": bool(s.get("now")),
        })

    first, last = d(stmts[0]["date"]), d(stmts[-1]["date"])
    kpis = []
    if st.get("changed"):
        kpis.append({"label": "말 바뀐 횟수", "value": st["changed"]["value"], "unit": "회", "sub": st["changed"].get("sub", "")})
    kpis.append({"label": "경과", "value": elapsed_text(first, today), "unit": "", "sub": f"{short_date(first, True)} → {short_date(today, True)}",
                 "from": first.isoformat() if first else ""})
    if st.get("next") and d(st["next"]["date"]) and d(st["next"]["date"]) >= today:
        n = d(st["next"]["date"])
        kpis.append({"label": st["next"].get("label", "예정"), "value": f"D-{(n - today).days}", "unit": "",
                     "sub": st["next"].get("sub", ""), "date": n.isoformat()})
    return {
        "kind": "gantt", "id": st["id"], "heading": strip_no(st.get("heading", "")),
        "subject_type": st.get("subject_type") or "person",
        "subject": st.get("subject") or "", "issue": st.get("issue") or "",
        "role": st.get("role") or "",
        "axis": ticks, "rows": rows, "quotes": quotes, "steps": steps, "kpis": kpis,
        "next_date": st.get("next", {}).get("date"),
    }


def strip_no(s):
    """'① 한준호 · 조종사 시험' → '한준호 · 조종사 시험' (주체별 필터와 순서가 생기면서 번호는 뺀다)"""
    return re.sub(r"^[\s①-⑳0-9.]+", "", str(s or "")).strip()


def pair_rel(dt, today):
    """두 시점 카드의 상대 시간 표기. 새 시점이라도 실제 날짜가 오늘이 아니면 '오늘'을 쓰지 않는다
    (편집 앵커의 새 시점 날짜가 지나면 '오늘'이 고정으로 붙던 결함)."""
    if not dt:
        return ""
    days = (today - dt).days
    if days == 0:
        return "오늘"
    if days < 0:
        return f"D-{-days}"
    return f"{elapsed_text(dt, today)} 전"


def build_pair(st, today):
    def side(side, is_now):
        dt = d(side["date"])
        return {
            "date": short_date(dt, True), "iso": dt.isoformat(), "rel": pair_rel(dt, today),
            "src_icon": side.get("src_icon", "quote"), "src": side.get("src", ""),
            "headline": side.get("headline", ""), "bureau": side.get("bureau", ""),
            "quote_html": side.get("quote", ""), "note": side.get("note", ""),
            "url": side.get("url", ""), "elapsed": elapsed_text(dt, d(st["new"]["date"])),
        }
    return {
        "kind": "pair", "id": st["id"], "heading": strip_no(st.get("heading", "")),
        "subject_type": st.get("subject_type") or "person",
        "subject": st.get("subject") or "", "issue": st.get("issue") or "",
        "role": st.get("role") or "",
        "context": st.get("context") or "", "context_url": st.get("context_url") or "",
        "context_label": st.get("context_label") or "",
        "summary": st.get("summary") or "",
        "auto": bool(st.get("auto")), "basis": st.get("basis") or ("title" if st.get("auto") else "editorial"),
        "from": st.get("old", {}).get("date", ""), "to": st.get("new", {}).get("date", ""),
        "old": side(st["old"], False), "new": side(st["new"], True),
    }


def write_stance_queue(data_dir, today, cands):
    """검수용 후보 원장 — 화면에 올리지 않은 후보(mid)까지 날짜별로 남겨 둔다.
    수집 데이터가 쌓일수록 후보도 늘어나므로, 편집 앵커로 승격할지 여기서 본다.
    (없는 후보를 만들지 않는다. 이 파일은 발견된 제목·날짜·링크만 담는다.)"""
    path = os.path.join(data_dir, "v4_stance_candidates.json")
    prev = load_json(path, {}) or {}
    rows = {r["id"]: r for r in (prev.get("candidates") or []) if r.get("id")}
    for c in cands or []:
        if c.get("id"):
            rows[c["id"]] = c
    out = {
        "updated": datetime.now(KST).isoformat(timespec="seconds"),
        "date": today.isoformat(),
        "counts": {"all": len(rows), "high": sum(1 for r in rows.values() if r.get("confidence") == "high")},
        "candidates": sorted(rows.values(), key=lambda r: r.get("new", {}).get("date", ""), reverse=True)[:80],
    }
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    except Exception as ex:
        print(f"[v4] 후보 원장 쓰기 실패: {ex}", file=sys.stderr)


def detect_flip_stories(items, today, limit=2):
    """최근 기사 제목에서 '말 바꾸기'로 보도된 인물을 찾아 2시점 대조로 만든다.
    같은 인물이 서로 다른 날 인용된 진술이 있어야 한다(추정 금지)."""
    quoted = re.compile(r"[“\"'‘]([^”\"'’]{4,90})[”\"'’]")
    by_entity = {}
    for it in items:
        title = it["title"]
        if not FLIP_MARKERS.search(title):
            continue
        ent = None
        for e in it.get("entities") or []:
            if len(e) >= 2 and re.search(r"(씨|대표|장관|의원|후보|총장|시장|지사|위원장|대통령|목사|교수|변호사|기자)$", e) is None and e in title:
                ent = e
                break
        if not ent:
            # 제목 앞머리에서 인물처럼 보이는 2~4글자 고유명사
            m = re.match(r"^[\"'“]?([가-힣]{2,4})\s", title)
            if not m:
                continue
            ent = m.group(1)
        qs = quoted.findall(title)
        if not qs:
            continue
        by_entity.setdefault(ent, []).append((it, qs))

    out = []
    for ent, hits in by_entity.items():
        hits.sort(key=lambda h: (h[0]["date"], -h[0]["rank"]))
        if not hits:
            continue
        newest = hits[-1]
        if (today - newest[0]["date"]).days > 20:
            continue
        # 같은 인물의 다른 날 진술 찾기
        older = [h for h in hits[:-1] if (newest[0]["date"] - h[0]["date"]).days >= 3]
        if not older:
            continue
        old = older[0]
        out.append({
            "id": "auto-" + re.sub(r"\W", "", ent),
            "kind": "pair", "auto": True,
            "subject_type": "person", "subject": ent,
            "heading": f"{ent} · 제목에 드러난 말 바꾸기",
            "entity": ent,
            "old": {"date": old[0]["date"].isoformat(), "src_icon": "news", "src": old[0]["press"] or "보도",
                    "quote": f"“{esc(old[1][0])}”", "note": one_line(old[0]["title"], 90),
                    "url": old[0]["url"]},
            "new": {"date": newest[0]["date"].isoformat(), "src_icon": "news", "src": newest[0]["press"] or "보도",
                    "quote": f"“{esc(newest[1][-1])}”", "note": one_line(newest[0]["title"], 90),
                    "url": newest[0]["url"]},
        })
    out.sort(key=lambda s: s["new"]["date"], reverse=True)
    return out[:limit]


# ── 끝까지 추적 ──────────────────────────────────────────────
LANE_RULES = [
    ("court", r"재판|선고|법원|판결|구속|기소|징계|제재|고발|소송|상고|항소|1심|2심"),
    ("investigate", r"수사|청문|검찰|경찰|조사|압수|체포|영장|송치|중수청|특검"),
    ("announce", r"발표|공약|추진|계획|투자|예고|지명|임명|출마|협약|MOU"),
    ("closed", r"철회|종결|무혐의|불송치|백지화|중단|취소|사과|사퇴"),
]


def infer_lane(text):
    for lane, pat in LANE_RULES:
        if re.search(pat, text or ""):
            return lane
    return "announce"


def matches_case(case, it):
    tokens = [t for t in case.get("match", []) if t]
    if not tokens:
        return False
    hay = " ".join([it.get("title", "")] + list(it.get("entities") or []) + list(it.get("keywords") or []))
    if tokens[0] not in hay:
        return False
    if len(tokens) == 1:
        return True
    return any(t in hay for t in tokens[1:])


def case_age(start, today):
    days = (today - start).days
    if days < 60:
        return str(days), "일째"
    months = max(1, round(days / 30.44))
    return str(months), "개월째"


# 자동 편입 사건용 단계 근거: 제목에 절차 낱말이 직접 적힌 경우만(news.js::LANE_PROC 와 같은 규칙).
AUTO_LANE = [
    ("court", r"기소(?!권)|재판(?!소|부|관)|공판|선고|[1-3]심|항소|상고|징역|무죄|유죄|벌금형"),
    ("investigate", r"수사(?!권|관|기관|청|처|본부|반|대)|압수수색|체포|구속|송치|입건|소환|청문회"),
    ("announce", r"발표|공약|추진|예고|발의|지명|착수|출범"),
]


def auto_lane(titles):
    """최근 보도 제목부터 보며 단계를 정한다. 근거가 없으면 빈 값(화면은 단계를 그리지 않는다).
    '유야무야·종결'은 자동으로 붙이지 않는다 — 진행 중인 사건·실존 인물을 단정하지 않기 위해서다."""
    for t in reversed([x for x in titles if x]):
        t = re.sub(r"불기소|재판소원", "", t)
        for lane, pat in AUTO_LANE:
            if re.search(pat, t):
                return lane
    return ""


CONT_GENERIC = set("대통령 정부 국회 검찰 경찰 법원 교수 의원 장관 대표 여성 남성 혐의 의혹 논란 발표 추진".split())


def same_story(issue, title):
    """지난 보도가 정말 이 사건의 앞선 보도인지: 제목·인물·키워드에서 서로 다른 말이 2개 이상 겹쳐야 한다."""
    def tk(s):
        return {re.sub(r"(에서|으로|에게|은|는|이|가|을|를|의|에|로|와|과|도)$", "", w) if len(w) > 2 else w
                for w in re.findall(r"[0-9A-Za-z가-힣]{2,}", str(s or ""))}
    a = tk(" ".join([issue.get("title", "")] + [str(x) for x in (issue.get("entities") or []) + (issue.get("keywords") or [])]))
    return len((a & tk(title)) - CONT_GENERIC) >= 2


def issue_level(today_doc, today):
    out = []
    for i in today_doc.get("issues", []) or []:
        cont = [c for c in (i.get("continuity") or []) if d(c.get("date")) and same_story(i, c.get("title"))]
        cont.sort(key=lambda c: c["date"])
        out.append({
            "date": today, "title": i.get("title", ""), "url": i.get("url", ""),
            "press": i.get("press", ""), "entities": i.get("entities") or [],
            "keywords": i.get("keywords") or [], "rank": i.get("rank", 99),
            "lead": i.get("lead") or (i.get("summary")[0] if isinstance(i.get("summary"), list) and i.get("summary") else i.get("summary") or ""),
            "cont": cont, "cont_len": len(cont), "category": i.get("category", ""),
        })
    return out


def build_cases(seed_cases, items, today, issue_items_=None, target=300):  # 편집 선정 8건에 묶지 않는다 — 자동 편입으로 수백 건까지
    cases = []
    used_ids = set()
    for c in seed_cases:
        start = d(c["start"])
        if not start:
            continue
        trail = [dict(t) for t in c.get("trail", []) if d(t.get("date"))]
        trail.sort(key=lambda t: t["date"])
        dates = {t["date"] for t in trail}
        new_event = None
        for it in sorted(items, key=lambda x: (x["date"], -(x.get("rank") or 99))):
            if it["date"] <= today and matches_case(c, it):
                key = it["date"].isoformat()
                if key in dates:
                    continue
                # 시작일 이전 기사는 이 사건의 추적 대상이 아니다
                if it["date"] < start:
                    continue
                trail.append({"date": key, "title": one_line(it["title"], 90), "url": it["url"]})
                dates.add(key)
                new_event = it
        trail.sort(key=lambda t: t["date"])
        if len(trail) > 3:
            trail = [trail[0]] + trail[-2:]
        last = d(trail[-1]["date"]) if trail else start
        gap = (today - last).days if last else 0
        status = c.get("status", "")
        if new_event and d(new_event["date"]) > d(c["trail"][-1]["date"]):
            status = "최근 보도 — " + one_line(new_event["title"], 110)
        cases.append({
            "id": c["id"], "title": c["title"], "lane": c["lane"], "last_date": last.isoformat() if last else "",
            "age": case_age(start, today)[0], "age_unit": case_age(start, today)[1],
            "last": ("오늘 보도" if gap == 0 else f"{gap}일 전 보도" if gap <= 3 else f"{gap}일째 조용"),
            "last_today": gap == 0, "last_quiet": gap >= 4,
            "trail": [{"date": short_date(d(t["date"])), "iso": str(t["date"])[:10], "title": t["title"], "url": t.get("url", "")} for t in trail],
            "status": status, "start": start.isoformat(),
        })
        used_ids.add(c["id"])

    # 새 사건: 연속 보도가 길고 여러 언론사가 다룬 이슈를 자동 편입
    if len(cases) < target:
        for i in sorted(issue_items_ or [], key=lambda x: (x.get("rank") or 99)):
            if len(cases) >= target:
                break
            if i["cont_len"] < 3:
                continue   # 연속 보도가 짧은 단발 이슈는 추적 대상이 아니다
            if i.get("category") in ("연예", "스포츠", "문화"):
                continue   # 공적 사건만 추적한다
            cid = "a-" + re.sub(r"\W", "", i["title"])[:16]
            if cid in used_ids:
                continue
            recent = [c for c in i["cont"] if d(c["date"]) and d(c["date"]) >= today - timedelta(days=120)]
            start = d(recent[0]["date"]) if recent else today
            trail = (recent[:1] + recent[-2:] if len(recent) > 2 else recent) + [{"date": today.isoformat(), "title": i["title"], "url": i["url"]}]
            seen_dates, clean = set(), []
            for t in trail:
                k = str(t["date"])[:10]
                if k in seen_dates:
                    clean[-1] = {"date": k, "title": one_line(t.get("title", ""), 90), "url": t.get("url", "")}
                else:
                    seen_dates.add(k)
                    clean.append({"date": k, "title": one_line(t.get("title", ""), 90), "url": t.get("url", "")})
            cases.append({
                "id": cid, "title": one_line(i["title"], 46), "lane": auto_lane([c.get("title", "") for c in recent[-2:]] + [i["title"]]), "last_date": today.isoformat(),
                "age": case_age(start, today)[0], "age_unit": case_age(start, today)[1],
                "last": "오늘 보도", "last_today": True, "last_quiet": False,
                "trail": [{"date": short_date(d(t["date"])), "iso": str(t["date"])[:10], "title": t["title"], "url": t["url"]} for t in clean[-3:]],
                "status": "가장 최근 보도 — " + one_line(i["title"], 110), "start": start.isoformat(),
            })
            used_ids.add(cid)

    # 레인 순서대로, 레인 안에서는 최근 보도순
    ordered = []
    for lane in [l["id"] for l in LANES] + [""]:   # 단계 근거가 없는 자동 사건은 맨 뒤
        part = [c for c in cases if c["lane"] == lane]
        part.sort(key=lambda c: c.get("last_date", ""), reverse=True)
        ordered.extend(part)
    return ordered


TRAIL_STOP = set("그리고 하지만 그러나 이번 오늘 어제 내일 관련 단독 속보 종합 인터뷰 사진 영상 기자 뉴스 보도".split())


def _trail_tokens(s):
    return {w for w in re.findall(r"[0-9A-Za-z가-힣]{2,}", str(s or "")) if w not in TRAIL_STOP}


def _trail_match(title, cand):
    nt = re.sub(r"[^0-9a-z가-힣]+", "", str(title or "").lower())
    nc = re.sub(r"[^0-9a-z가-힣]+", "", str(cand or "").lower())
    if len(nt) >= 8 and nc and (nt[:12] in nc or nc[:12] in nt):
        return True
    T, C = _trail_tokens(title), _trail_tokens(cand)
    if len(T) < 2 or not C:
        return False
    hit = len(T & C)
    return hit >= 2 and hit / len(T) >= 0.75


def _archive_rows(path):
    """하루치 아카이브 파일에서 (제목, url) 목록을 꺼낸다. 편집 앵커의 짧은 이력 문구를 원문 기사와 잇는 데만 쓴다."""
    rec = load_json(path, {}) or {}
    out = []

    def walk(x):
        if isinstance(x, dict):
            if x.get("title") and x.get("url") and str(x.get("url")).startswith("http"):
                out.append((x.get("title"), x.get("url")))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(rec.get("issues") or [])
    walk(rec.get("more") or [])
    return out


def fill_trail_urls(cases, items, archive_dir=None):
    """추적 이력(trail)의 빈 원문 url을 오늘 문서·과거 아카이브에서 같은 기사 제목으로 찾아 채운다.
    끝내 못 찾은 항목은 화면(news.js::trailHref)이 제목 검색 링크로 연결한다(빈 '#' 금지)."""
    pool = [(it.get("title"), it.get("url")) for it in items if it.get("url") and it.get("title")]
    seen_pool = {u for _, u in pool}
    files = {}
    for c in cases or []:
        for t in c.get("trail") or []:
            if re.match(r"^https?://", t.get("url") or ""):
                continue
            found = ""
            for title, u in pool:
                if _trail_match(t.get("title"), title):
                    found = u
                    break
            if not found and archive_dir:
                iso = (t.get("iso") or "")[:10]
                dt0 = d(iso)
                if dt0:
                    for k in (0, -1, 1, -2, 2):
                        fp = os.path.join(archive_dir, (dt0 + timedelta(days=k)).isoformat() + ".json")
                        if fp not in files:
                            files[fp] = _archive_rows(fp) if os.path.exists(fp) else []
                        for title, u in files[fp]:
                            if _trail_match(t.get("title"), title):
                                found = u
                                break
                        if found:
                            break
            if found:
                t["url"] = found
                if found not in seen_pool:
                    pool.append((t.get("title"), found))
                    seen_pool.add(found)
    return cases


# ── 프레임 대조 ──────────────────────────────────────────────
def nkey(s):
    """비교용 키: 공백·구두점 제거(같은 카드가 두 번 실리지 않게)."""
    return re.sub(r"[^0-9a-z가-힣]+", "", str(s or "").lower())


def norm_press(p):
    p = str(p or "").strip()
    for m in MAJOR_PRESS:
        if p == m or p.startswith(m) or p.replace(" ", "") == m.replace(" ", ""):
            return m
    return p


def tokens_of(title):
    out = []
    for t in re.findall(r"[가-힣]{2,}|[A-Za-z]{2,}", title or ""):
        if t in STOP or len(t) < 2:
            continue
        if re.search(r"(하는|드는|되는|스러운|로운|했던|였던|한다|된다)$", t):
            continue
        if t not in out:
            out.append(t)
    return out


def auto_frames(today_doc, today):
    best = None
    for i in today_doc.get("issues", []) or []:
        presses = {}
        for s in i.get("sources") or []:
            p = norm_press(s.get("press"))
            if p in MAJOR_PRESS and p not in presses:
                presses[p] = s
        if len(presses) < 3:
            continue
        heads = [s.get("title", "") for p, s in presses.items()][:6]
        toks = [set(tokens_of(h)) for h in heads]
        pairs = [(a, b) for n, a in enumerate(toks) for b in toks[n + 1:]]
        jac = sum(len(a & b) / max(1, len(a | b)) for a, b in pairs) / max(1, len(pairs))
        score = len(presses) * 1000 + (1 - jac) * 400 + (i.get("presses") or 0)
        if not best or score > best[0]:
            best = (score, i, presses)
    if not best:
        return None
    _, issue, presses = best
    chosen = [p for p in MAJOR_PRESS if p in presses][:4]
    if len(chosen) < 4:
        chosen += [p for p in presses if p not in chosen][: 4 - len(chosen)]
    heads = []
    for p in chosen:
        s = presses[p]
        heads.append({"press": p, "headline": one_line(s.get("title"), 120), "url": s.get("url", ""), "time": ""})
    own = {h["press"]: set(tokens_of(h["headline"])) for h in heads}
    all_count = {}
    for p, toks in own.items():
        for t in toks:
            all_count[t] = all_count.get(t, 0) + 1
    rows = sorted([t for t, n in all_count.items() if n >= 2], key=lambda t: -all_count[t])[:5]
    for h in heads:
        toks = own[h["press"]]
        others = set()
        for p, tt in own.items():
            if p != h["press"]:
                others |= tt
        h["plus"] = [t for t in tokens_of(h["headline"]) if t not in others][:2]
        h["minus"] = [t for t in rows if t not in toks][:2]
    table = [{"issue": t, "yes": [1 if t in own[h["press"]] else 0 for h in heads]} for t in rows]
    return {
        "date": today.isoformat(), "auto": True,
        "issue_title": one_line(issue.get("title"), 160),
        "presses": heads,
        "table": table,
        "table_note": "같은 날 각 언론사가 올린 기사 제목을 자동 대조한 결과입니다. ●는 그 신문 제목에 있는 말, ○는 없습니다. 본문 강조점은 각 원문에서 확인하세요.",
        "verdict": frame_verdict(heads),
        "other_title": "같은 날, 다른 사건",
        "other": [],
    }


def josa(word, with_batchim, without):
    if not word:
        return ""
    last = word[-1]
    has = (ord(last) - 0xAC00) % 28 != 0 if 0xAC00 <= ord(last) <= 0xD7A3 else False
    return with_batchim if has else without


def frame_verdict(heads):
    marks = []
    for h in heads:
        if h.get("plus"):
            marks.append(f"{h['press']} ‘{h['plus'][0]}’")
    if len(marks) < 2:
        return ("네 신문이 같은 발표를 거의 같은 말로 전했습니다. 이 사건은 제목만으로는 프레임 차이가 드러나지 않습니다 — "
                "본문의 취재 범위를 원문에서 확인하세요.")
    first = marks[0]
    rest = ", ".join(marks[1:])
    return (f"같은 사건인데 제목에 고른 말이 다릅니다. {first}, {rest}. "
            "한 편만 읽으면 나머지 신문이 앞세운 쟁점을 놓칩니다.")


def build_frames(seed_frames, today_doc, today):
    for f in seed_frames or []:
        if d(f.get("date")) == today:
            fr = dict(f)
            fr["auto"] = False
            return fr
    auto = auto_frames(today_doc, today)
    if auto:
        others = []
        for i in (today_doc.get("issues") or [])[:6]:
            if not i.get("sources"):
                continue
            s = next((x for x in i["sources"] if norm_press(x.get("press")) in MAJOR_PRESS), i["sources"][0])
            others.append({"press": norm_press(s.get("press")), "date": today.isoformat(),
                           "headline": one_line(s.get("title"), 110),
                           "note": f"{i.get('category', '')} · {one_line(i.get('title'), 40)}",
                           "url": s.get("url", "")})
            if len(others) == 3:
                break
        auto["other"] = others
    return auto


# ── 내 생활 번역 ─────────────────────────────────────────────
def market_by_name(markets):
    return {m.get("name"): m for m in markets or [] if m.get("name")}


def spark_path(series):
    vals = [float(v) for v in (series or []) if isinstance(v, (int, float))]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1
    pts = []
    for n, v in enumerate(vals):
        x = 100 * n / (len(vals) - 1)
        y = 32 - 30 * (v - lo) / span
        pts.append(f"{x:.1f},{y:.1f}")
    return "M" + " L".join(pts)


def krw(n):
    return f"{int(round(n)):,}"


def pct_sign(rate):
    t = str(rate or "").replace("-", "−")
    return t if t.startswith(("−", "+")) else "+" + t


def build_money(today_doc, today, seed_money, items, issue_items_=None):
    mk = market_by_name(today_doc.get("market"))
    picks = [
        ("KOSPI", "코스피"), ("KOSDAQ", "코스닥"), ("미국 USD", "달러/원"),
        ("WTI 원유", "WTI 원유"), ("미국 10년물 금리", "미 10년물"), ("비트코인", "비트코인"),
    ]
    ticks = []
    for key, label in picks:
        m = mk.get(key)
        if not m:
            continue
        rate = str(m.get("rate", "0"))
        ticks.append({
            "name": label, "value": m.get("price", ""),
            "rate": pct_sign(rate) + "%",
            "dir": "up" if not rate.startswith("-") else "down",
            "path": spark_path(m.get("series")),
        })

    cards = []
    usd = mk.get("미국 USD")
    if usd:
        diff = float(str(usd.get("diff", "0")).replace(",", "")) if usd.get("diff") not in (None, "") else 0
        cards.append({
            "tag": "환율", "icon": "won", "num": usd.get("price", ""), "unit": "원",
            "delta": f"어제보다 {abs(diff):,.2f}원 {'↓' if diff < 0 else '↑'}",
            "dir": "down" if diff < 0 else "up",
            "mean": f"100달러를 바꾸면 {krw(float(str(usd.get('price', '0')).replace(',', '')) * 100)}원. "
                    f"오늘 하루 원화가 {'조금 강해져' if diff < 0 else '약해져'} 해외 결제·여행 경비의 원화 부담이 {'소폭 줄었습니다' if diff < 0 else '조금 늘었습니다'}.",
            "where": "여행 · 유학 · 해외결제",
        })
    oil = mk.get("WTI 원유")
    if oil:
        rate = float(oil.get("rate", 0))
        cards.append({
            "tag": "유가", "icon": "droplet", "num": oil.get("price", ""), "unit": "달러",
            "delta": f"하루 {'+' if rate >= 0 else '−'}{abs(rate):.2f}%",
            "dir": "up" if rate >= 0 else "down",
            "mean": f"국제 유가가 {'올랐습니다' if rate >= 0 else '내렸습니다'}. 원유는 통상 몇 주 늦게 주유소 가격에 반영됩니다. "
                    f"지금 {'오름세' if rate >= 0 else '내림세'}가 이어지면 다음 달 주유·배송비가 {'조금 무거워집니다' if rate >= 0 else '조금 가벼워집니다'}.",
            "where": "주유소 · 택배 · 항공",
        })
    kospi, kosdaq = mk.get("KOSPI"), mk.get("KOSDAQ")
    if kospi:
        rate = float(kospi.get("rate", 0))
        top = []
        for s in (today_doc.get("stocks") or [])[:2]:
            top.append(f"{s.get('name')} {float(s.get('rate', 0)):+.2f}%")
        cards.append({
            "tag": "증시", "icon": "chart", "num": kospi.get("price", ""), "unit": "",
            "delta": pct_sign(kospi.get("rate")) + "%", "dir": "up" if rate >= 0 else "down",
            "mean": "연금·ETF에 담긴 국내 주식의 하루 성적. "
                    + (f"코스닥은 {kosdaq.get('price')}({pct_sign(kosdaq.get('rate'))}%). " if kosdaq else "")
                    + (", ".join(top) + "로 대형주가 " + ("버텼습니다." if rate < 0 else "올랐습니다.") if top else ""),
            "where": "연금 · ETF · 주식",
        })
    bond = mk.get("미국 10년물 금리")
    if bond:
        rate = float(bond.get("rate", 0))
        cards.append({
            "tag": "금리", "icon": "percent", "num": bond.get("price", ""), "unit": "%",
            "delta": f"전일 대비 {pct_sign(bond.get('rate'))}%", "dir": "up" if rate >= 0 else "down",
            "mean": f"미국 장기금리 {bond.get('price')}%. 변동금리 주담대의 상단을 밀어 올리는 압력이고, "
                    f"반대로 예금·채권 금리에는 {'우호적' if rate < 0 else '부담'}입니다.",
            "where": "주담대 · 예금 · 채권",
        })
    btc = mk.get("비트코인")
    if btc:
        rate = float(btc.get("rate", 0))
        series = [float(v) for v in btc.get("series") or [] if isinstance(v, (int, float))]
        low = min(series) if series else None
        cards.append({
            "tag": "코인", "icon": "coin", "num": btc.get("price", ""), "unit": "달러",
            "delta": f"하루 {'+' if rate >= 0 else '−'}{abs(rate):.2f}%", "dir": "up" if rate >= 0 else "down",
            "mean": (f"최근 저점 {krw(low)}달러까지 밀렸다가 되돌렸습니다. " if low else "")
                    + f"하루 {abs(rate):.1f}%대 출렁임. 코인 가격은 생활 물가와 달리 하루에도 크게 흔들립니다.",
            "where": "코인 · 관련 ETF",
        })
    basket = None
    if seed_money and d(seed_money.get("date")) == today:
        basket = seed_money.get("basket")
    if not basket:
        pat = re.compile(r"([\d,]+(?:\.\d+)?)\s*(ha|톤|%|억원|만원|원)")
        for i in (today_doc.get("issues") or [])[:8]:
            text = " ".join([i.get("title", "")] + (i.get("summary") if isinstance(i.get("summary"), list) else [i.get("summary") or ""]))
            if not re.search(r"물가|가격|농가|우박|폭염|한파|작황|수확|출하|시세|장바구니", text):
                continue
            m = pat.search(text)
            if not m:
                continue
            basket = {
                "num": m.group(1), "unit": m.group(2), "delta": one_line(i.get("title"), 22),
                "mean": one_line(" ".join(i.get("summary") if isinstance(i.get("summary"), list) else [i.get("summary") or ""]), 150),
                "where": "장바구니 · 겨울 채소",
            }
            break
    if basket:
        cards.append({
            "tag": "장바구니", "icon": "basket", "num": basket.get("num", ""), "unit": basket.get("unit", ""),
            "delta": basket.get("delta", ""), "dir": "down",
            "mean": basket.get("mean", ""), "where": basket.get("where", ""),
        })

    industry = None
    if seed_money and d(seed_money.get("date")) == today and seed_money.get("industry"):
        ind = dict(seed_money["industry"])
        ind["title_html"] = ind.pop("title", ind.get("title_html", ""))
        st = next((s for s in today_doc.get("stocks") or [] if s.get("name") == ind.get("stock")), None)
        if st:
            ind["quote"] = f"주가는 {st.get('price')}원({float(st.get('rate', 0)):+.1f}%)."
        industry = ind
    else:
        aliases = {"LG엔솔": "LG에너지솔루션", "삼전": "삼성전자", "하이닉스": "SK하이닉스", "현대차": "현대차",
                   "네이버": "NAVER", "카카오": "카카오", "셀트리온": "셀트리온", "한화에어로": "한화에어로스페이스"}
        pool = sorted(issue_items_, key=lambda x: (x.get("rank") or 99)) + sorted(items, key=lambda x: (x.get("rank") or 99))
        for it in pool:
            title = it["title"]
            for alias in sorted(aliases, key=len, reverse=True):
                full = aliases[alias]
                if alias in title:
                    st = next((s for s in today_doc.get("stocks") or [] if s.get("name") == full), None)
                    industry = {
                        "stock": full, "alias": alias,
                        "title_html": f"{esc(alias)}<br>{esc(one_line(title.split('…')[0], 30))}",
                        "body": one_line(it.get("lead") or title, 160),
                        "quote": f"주가는 {st.get('price')}원({float(st.get('rate', 0)):+.1f}%)." if st else "",
                        "where": "관련 ETF · 협력사 납기 · 생산 일정",
                        "source": {"label": f"{it['press']} · {one_line(title, 30)}", "url": it["url"]},
                    }
                    break
            if industry:
                break
    if industry and industry.get("quote") and industry["quote"] not in industry.get("body", ""):
        industry["body"] = (industry.get("body", "").rstrip() + " " + industry["quote"]).strip()
    return ticks, cards, industry


# ── 예정 일정 ────────────────────────────────────────────────
EVENT_WORDS = re.compile(r"청문회|선고|공판|표결|개최|발표|재판|출시|시행|개막|협상|정상회담|인터뷰")
DATE_PATTERNS = [
    (re.compile(r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일"), "ymd"),
    (re.compile(r"(\d{1,2})월\s*(\d{1,2})일"), "md"),
    (re.compile(r"(?<!\d)(\d{1,2})일\s*(청문회|의총|표결|선고|공판|회의|발표|재판|출시|개막|시행|토론회|본회의)"), "day"),
]


def next_month_day(today, day):
    for add in (0, 1, 2):
        y = today.year + (today.month - 1 + add) // 12
        m = (today.month - 1 + add) % 12 + 1
        try:
            dt = date(y, m, day)
        except ValueError:
            continue
        if dt >= today:
            return dt
    return None


def build_events(seed_events, today_doc, today):
    out = []
    seen = set()
    for e in seed_events or []:
        dt = d(e.get("date"))
        if dt and dt >= today and dt.isoformat() not in seen:
            out.append({"date": dt.isoformat(), "title": e.get("title", ""), "note": e.get("note", "")})
            seen.add(dt.isoformat())
    for i in (today_doc.get("issues") or [])[:10]:
        texts = [i.get("title", "")]
        texts += i.get("summary") if isinstance(i.get("summary"), list) else [i.get("summary") or ""]
        for text in texts:
            if not text or not EVENT_WORDS.search(text):
                continue
            for pat, kind in DATE_PATTERNS:
                for m in pat.finditer(text):
                    if kind == "ymd":
                        y, mo, dd = int(m.group(1)), int(m.group(2)), int(m.group(3))
                        dt = date(y, mo, dd) if 1 <= mo <= 12 and 1 <= dd <= 31 else None
                    elif kind == "day":
                        dt = next_month_day(today, int(m.group(1)))
                        if not dt:
                            continue
                    else:
                        mo, dd = int(m.group(1)), int(m.group(2))
                        if not (1 <= mo <= 12 and 1 <= dd <= 31):
                            continue
                        dt = date(today.year, mo, dd)
                        if dt < today:
                            dt = date(today.year + 1, mo, dd)
                    if not dt or not (today <= dt <= today + timedelta(days=120)):
                        continue
                    key = dt.isoformat()
                    if key in seen:
                        continue
                    # 사건 이름: 날짜 앞 4~10글자
                    head = text[:m.start()].strip(" ,·…\"'“”")
                    words = head.split()
                    name = " ".join(words[-3:]) if words else one_line(i.get("title"), 30)
                    if kind == "day":
                        name = f"{m.group(1)}일 {m.group(2)}"
                    out.append({"date": key, "title": one_line(name, 40), "note": one_line(i.get("title"), 60)})
                    seen.add(key)
                    break
                if len(out) >= 3:
                    break
            if len(out) >= 3:
                break
        if len(out) >= 3:
            break
    out.sort(key=lambda e: e["date"])
    return out[:3]


# ── 히어로 ───────────────────────────────────────────────────
def build_hero(stories, gantt, today_doc, today, kpis):
    if gantt and gantt.get("steps"):
        st = stories["gantt"]
        meta = [m for m in st.get("meta", []) if not m.get("date") or (d(m["date"]) and d(m["date"]) >= today)]
        return {
            "role_icon": "briefcase", "role": st.get("role", ""),
            "title": st.get("title", []), "line": st.get("line", ""),
            "meta": meta,
            "photo": st.get("photo"),
            "kpis": gantt["kpis"] + ([kpis] if kpis else []),
        }
    issues = today_doc.get("issues") or []
    if not issues:
        return None
    i = issues[0]
    sm = i.get("summary")
    lead = one_line(" ".join(sm) if isinstance(sm, list) else (sm or i.get("lead") or ""), 160)
    title = one_line(i.get("title"), 60)
    first, second = "", ""
    for sep in ("…", "···", "“", "\"", "·"):
        pos = title.find(sep)
        if 8 <= pos <= len(title) - 8:
            first, second = title[:pos].strip(), title[pos:].strip()
            break
    if not second:
        words, acc = title.split(), []
        for w in words:
            acc.append(w)
            if len(" ".join(acc)) >= len(title) / 2:
                break
        first, second = " ".join(acc), " ".join(words[len(acc):])
    if not second:
        first, second = title, ""
    return {
        "role_icon": "news",
        "role": f"{i.get('entities', [''])[0]} · {i.get('category', '')}",
        "title": [first, second], "line": lead,
        "meta": [{"icon": "news", "lead": "오늘의 이슈", "strong": f"{i.get('press', '')}", "tail": ""}],
        "photo": {"src": i.get("image", ""), "alt": one_line(i.get("title"), 80), "caption": f"{i.get('press', '')} · {short_date(today, True)}"},
        "kpis": kpis,
    }


# ── 소스 푸터 ────────────────────────────────────────────────
def build_sources(storylines, frames, cases, industry):
    flip, frame, follow = [], [], []
    for s in storylines:
        if s["kind"] == "gantt":
            for q in s["quotes"]:
                if q.get("source_url") and q.get("source_label"):
                    flip.append({"label": f"{q['source_label'].replace(' 보도', '')} · {q['who']} ({q['date'][5:] if q['date'] else ''})", "url": q["source_url"]})
        else:
            for side in (s["old"], s["new"]):
                if side.get("url"):
                    flip.append({"label": f"{side['src']} · {side['date']} ({side['rel']})", "url": side["url"]})
    if frames:
        for p in frames.get("presses", []):
            if p.get("url"):
                frame.append({"label": f"{p['press']} · {one_line(p['headline'], 40)}", "url": p["url"]})
        for o in frames.get("other", []) or []:
            if o.get("url"):
                frame.append({"label": f"{o['press']} · {one_line(o['headline'], 40)}", "url": o["url"]})
    for c in cases:
        for t in reversed(c.get("trail", [])):
            if t.get("url"):
                follow.append({"label": f"{c['title']} · {one_line(t['title'], 40)} ({t['date']})", "url": t["url"]})
                break
    if industry and (industry.get("source") or {}).get("url"):
        follow.append({"label": industry["source"]["label"], "url": industry["source"]["url"]})

    def dedup(rows, n=7):
        seen, out = set(), []
        for r in rows:
            if r["url"] in seen:
                continue
            seen.add(r["url"])
            out.append(r)
            if len(out) >= n:
                break
        return out

    return {"flip": dedup(flip), "frames": dedup(frame), "follow": dedup(follow)}


# ── main ─────────────────────────────────────────────────────
def main():
    site = sys.argv[1] if len(sys.argv) > 1 else "_site"
    data_dir = os.path.join(site, "data")
    today_path = os.path.join(data_dir, "today.json")
    today_doc = load_json(today_path, None)
    if not today_doc:
        print(f"[v4] today.json 없음: {today_path}", file=sys.stderr)
        return 1

    updated = today_doc.get("updated") or ""
    try:
        now = datetime.fromisoformat(updated)
        if now.tzinfo is None:
            now = now.replace(tzinfo=KST)
        now = now.astimezone(KST)
    except Exception:
        now = datetime.now(KST)
    today = now.date()

    ed = load_json(EDITORIAL, {}) or {}
    archive = load_archive(os.path.join(data_dir, "archive"), 45, today)
    items = issue_items(today_doc, today) + archive_items(archive)

    # 말 바꾸기: 편집 앵커 → 자동 추출로 보충
    stories = {"gantt": None, "pairs": []}
    seed_gantt, seed_pairs = None, []
    for st in ed.get("storylines", []):
        until = d(st.get("until"))
        if until and today > until:
            continue
        if st.get("kind") == "gantt":
            seed_gantt = st
        else:
            seed_pairs.append(st)
    if seed_gantt:
        stories["gantt"] = build_gantt(seed_gantt, today, 0)
    seed_pairs.sort(key=lambda p: (int(p.get("weight") or 50), str((p.get("new") or {}).get("date") or "")), reverse=True)
    built_pairs = [build_pair(p, today) for p in seed_pairs]
    have = (1 if stories["gantt"] else 0) + len(built_pairs)
    # 언론사·단체 후보: ① 수집 풀의 본문 대조(자동) → ② 제목만 훑은 예비 후보
    pool_state = {"updated": "", "items": 0, "auto": 0}
    if detect_pool_stance and have < MAX_STORY:
        try:
            pool = load_json(STANCE_POOL, {}) or {}
            pool_items = pool.get("items") or []
            pool_state["updated"] = str(pool.get("updated") or "")
            pool_state["items"] = len(pool_items)
            if pool_items:
                cases = detect_pool_stance(pool_items, today, max_cases=MAX_STORY - have,
                                           limit_per_press=4, limit_per_org=3)
                known = {p.get("id") for p in built_pairs}
                # 편집 앵커가 이미 다룬 주체·쟁점은 자동 카드로 겹쳐 싣지 않는다(같은 카드 두 장 방지)
                seeded = {(p.get("subject_type"), nkey(p.get("subject")), nkey(p.get("issue")))
                          for p in built_pairs}
                auto = [c for c in cases if c.get("id") not in known
                        and (c.get("subject_type"), nkey(c.get("subject")), nkey(c.get("issue"))) not in seeded]
                for c in auto:
                    built_pairs.append(build_pair(c, today))
                have += len(auto)
                pool_state["auto"] = len(auto)
                print(f"[v4] 본문 대조 자동 후보 {len(auto)}건 (풀 {len(pool_items)}건"
                      f" · 풀 갱신 {str(pool.get('updated'))[:16]})")
            else:
                print(f"[v4] 수집 풀 없음: {STANCE_POOL}")
        except Exception as ex:
            print(f"[v4] 본문 대조 후보 추출 실패: {ex}", file=sys.stderr)
    if detect_stance_stories and have < MAX_STORY:
        try:
            # 언론사·단체의 입장 변화는 분기·연 단위로 드러나므로 더 긴 기간을 본다(수집된 날짜 파일만).
            long_items = items + archive_items(load_archive(os.path.join(data_dir, "archive"), 400, today))
            cands = detect_stance_stories(long_items, today, limit_press=8, limit_org=4, min_confidence="mid")
            write_stance_queue(data_dir, today, cands)
            for auto in [c for c in cands if c.get("confidence") == "high"][:3]:
                built_pairs.append(build_pair(auto, today))
        except Exception as ex:
            print(f"[v4] 언론사·단체 후보 추출 실패: {ex}", file=sys.stderr)
    # 인물 자동 후보(기존 규칙) — 전체 건수가 아니라 '인물' 스토리라인이 부족할 때 보충한다.
    # (언론사·기관 자동 카드가 많아져도 인물 스토리라인이 0건으로 떨어지지 않게 한다.)
    need = 3 - have
    def _person_count():
        g = 1 if (stories["gantt"] and (stories["gantt"].get("subject_type") or "person") == "person") else 0
        return g + sum(1 for p in built_pairs if (p.get("subject_type") or "person") == "person")

    need_person = max(0, 3 - _person_count())
    if need_person > 0:
        known_ids = {p.get("id") for p in built_pairs}
        for auto in detect_flip_stories(items, today, limit=need_person):
            if auto.get("id") not in known_ids:
                built_pairs.append(build_pair(auto, today))
                known_ids.add(auto.get("id"))
    # 자동 추출로도 인물 스토리라인이 비면, 오늘 기사에 여전히 등장하거나 최근 편집 앵커인 인물 카드로 보충한다.
    need_person = max(0, 3 - _person_count())
    if need_person > 0:
        known_ids = {p.get("id") for p in built_pairs}
        today_blob = " ".join(
            [str(it.get("title") or "") + " " + " ".join(it.get("entities") or []) for it in (today_doc.get("issues") or [])]
            + [str(e.get("name") or "") for e in (today_doc.get("entities") or []) if isinstance(e, dict)]
        )
        expired_people = [
            st for st in ed.get("storylines", [])
            if (st.get("subject_type") or "person") == "person"
            and st.get("kind") == "pair"
            and st.get("id") not in known_ids
        ]
        expired_people.sort(
            key=lambda st: (
                1 if (st.get("subject") and str(st.get("subject")) in today_blob) else 0,
                str((st.get("new") or {}).get("date") or ""),
            ),
            reverse=True,
        )
        for st in expired_people[:need_person]:
            built_pairs.append(build_pair(st, today))
            known_ids.add(st.get("id"))
    built_pairs = built_pairs[:MAX_STORY]
    # 홈에는 주체 유형별로 골고루 싣고, 나머지는 아카이브로 넘긴다.
    # 같은 유형 안에서는 '자동 본문 대조'를 먼저 한 장 보이고 편집 앵커를 번갈아 채운다
    # — 매일 새로 뽑힌 사례가 홈에 실제로 보이게 하기 위해서다(오늘 5건이 모두 표본이면 안 된다).
    picked = []
    for stype, n in HOME_QUOTA.items():
        rows = [p for p in built_pairs if (p.get("subject_type") or "person") == stype and p not in picked]
        autos = [p for p in rows if p.get("auto")]      # 자동 카드(본문 확인분이 앞)
        seeds = [p for p in rows if not p.get("auto")]  # 편집 앵커
        order = []
        while len(order) < len(rows):
            if autos:
                order.append(autos.pop(0))
            if seeds:
                order.append(seeds.pop(0))
        picked += order[:n]
    home_pairs = [p for p in built_pairs if any(p is q for q in picked)]
    rest_pairs = [p for p in built_pairs if not any(p is q for q in picked)]
    built_pairs = home_pairs + rest_pairs
    for i, p in enumerate(built_pairs):
        p["home"] = i < len(home_pairs)
    if stories["gantt"]:
        stories["gantt"]["home"] = True
    stories["pairs"] = built_pairs
    storylines_out = ([stories["gantt"]] if stories["gantt"] else []) + built_pairs
    shown_flip = (1 if stories["gantt"] else 0) + len([p for p in built_pairs if p.get("home")])

    issues = issue_level(today_doc, today)
    cases = build_cases(ed.get("cases", []), items, today, issues)
    fill_trail_urls(cases, items, os.path.join(data_dir, "archive"))
    lane_counts = {l["id"]: sum(1 for c in cases if c["lane"] == l["id"]) for l in LANES}
    quiet = sum(1 for c in cases if c["last_quiet"])
    within3 = sum(1 for c in cases if not c["last_quiet"])
    tracked_kpi = {
        "label": "추적 사건", "value": str(len(cases)), "unit": "건",
        "sub": f"3일 내 보도 {within3}건 · 조용 {quiet}건",
    }
    tracked = {
        "count": len(cases),
        "lanes": [dict(l, count=lane_counts[l["id"]]) for l in LANES],
        "cases": cases,
    }

    frames = build_frames(ed.get("frames", []), today_doc, today)
    if frames:
        for p in frames["presses"]:
            p.setdefault("date", frames.get("date", today.isoformat()))
    hero = build_hero({"gantt": seed_gantt}, stories["gantt"], today_doc, today, tracked_kpi)
    steps = stories["gantt"]["steps"] if stories["gantt"] else []

    ticks, money_cards, industry = build_money(today_doc, today, ed.get("money", {}), items, issues)
    events = build_events(ed.get("events", []), today_doc, today)
    sources = build_sources(storylines_out, frames, cases, industry)

    mk = market_by_name(today_doc.get("market"))
    market_at = (mk.get("KOSPI") or {}).get("at", "")
    try:
        market_at_s = _kfmt(datetime.fromisoformat(market_at)) if market_at else ""
    except Exception:
        market_at_s = ""
    foot = {
        "date": today.strftime("%Y.%m.%d") + " " + _dow(today),
        "fine": f"시세 {market_at_s} · 기준 {_kfmt(now)} · 상대 시간은 화면에서 다시 계산 · 기사 링크는 각 언론사 원문",
    }

    money_count = len(money_cards)
    out = {
        "built_at": now.isoformat(),
        "date": today.isoformat(),
        "issue_count": len(today_doc.get("issues") or []),
        "hero": hero,
        "steps": steps,
        "storylines": storylines_out,
        "frames": frames,
        "tracked": tracked,
        "upcoming": events,
        "ticks": ticks,
        "money": money_cards,
        "industry": industry,
        "sources": sources,
        "foot": foot,
        "counts": {
            "flip": shown_flip,
            "flip_all": len(storylines_out),
            "pairs": shown_flip - (1 if stories["gantt"] else 0),
            "press": sum(1 for s in storylines_out if s.get("subject_type") == "press"),
            "org": sum(1 for s in storylines_out if s.get("subject_type") == "org"),
            "person": sum(1 for s in storylines_out if (s.get("subject_type") or "person") == "person"),
            "presses": len(frames["presses"]) if frames else 0,
            "tracked": len(cases),
            "money": money_count,
        },
        "warnings": [],
    }
    if not hero:
        out["warnings"].append("히어로 데이터 없음")
    if not frames:
        out["warnings"].append("프레임 대조 후보 없음(주요 언론사 3곳 이상 보도 이슈 없음)")
    if not ticks:
        out["warnings"].append("시세 데이터 없음")
    if need > 0 and len(built_pairs) < need:
        out["warnings"].append("말 바꾸기 자동 후보 부족(편집 앵커 만료)")
    # 수집이 멈추면 화면이 표본만 남는다 — 조용히 멈추지 않게 매 빌드마다 확인한다.
    if not pool_state["items"]:
        out["warnings"].append(f"말 바꾸기 수집 풀 없음({STANCE_POOL}) — 자동 생성 중단")
    else:
        try:
            age = (datetime.now(KST).date() - datetime.fromisoformat(pool_state["updated"]).date()).days
        except Exception:
            age = -1
        if age > 3:
            out["warnings"].append(f"말 바꾸기 수집 풀 {age}일째 갱신 없음 — 수집 중단 확인 필요")
    # 스토리 그룹: 같은 사건 기사를 한 카드로 묶는다(LLM 없이 결정적). 실패해도 홈 빌드는 계속한다.
    try:
        import story_groups
        sg = story_groups.build_story_groups(today_doc, major_press=set(MAJOR_PRESS), extra_photos=(load_json(os.path.join(data_dir, "story_photos.json"), {}) or {}).get("ok"))
        out["story_groups"] = {"groups": sg["groups"][:100], "home": sg["home"]}
        out["warnings"].extend(sg["warnings"])
    except Exception as e:  # noqa: BLE001
        out["warnings"].append(f"스토리 그룹 생성 실패: {type(e).__name__}")
    issues_on = sorted({s.get("issue") for s in storylines_out if s.get("issue")})
    out["issues"] = issues_on

    os.makedirs(data_dir, exist_ok=True)
    out_path = os.path.join(data_dir, "v4_home.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"[v4] {out_path} · {now:%Y-%m-%d %H:%M} · 이슈 {out['issue_count']} · 말바꾸기 {out['counts']['flip']} · 추적 {out['counts']['tracked']} · 생활 {money_count} · 경고 {len(out['warnings'])}")
    for w in out["warnings"]:
        print("  [warn]", w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
