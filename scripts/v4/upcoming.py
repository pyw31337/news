#!/usr/bin/env python3
"""앞으로 일정: 이미 모은 기사 제목에 적힌 미래 날짜만 뽑는다. LLM·외부 호출 없음.

쓰는 자료는 기사 장부(news_ledger/n/YYYY-MM.json — 제목·언론사·날짜)와 오늘 데이터(today.json)뿐이다.
지키는 것
- 날짜는 기사가 나온 날을 기준으로 읽는다. '22일'처럼 달이 없는 날짜는 보도일보다 뒤일 때만 같은 달로 본다
  (지난 일을 다음 달 일정으로 옮기지 않는다).
- 제목은 기사에 쓰인 그대로 싣고 원문을 잇는다. 일정 이름을 새로 짓지 않는다.
- 일정 낱말(선고·표결·시행…)이 날짜 바로 뒤에 있어야 한다. 이미 끝난 일·전망·연기·요구는 뺀다.
- 재판·국회·선거·외교와 제도 '시행'은 기일이 정해진 일이라 한 곳만 보도해도 싣고(언론사를 밝힌다),
  나머지는 서로 다른 언론사 2곳 이상이 같은 날짜로 보도해야 싣는다.
- 같은 일정이 뒤에 연기·취소됐다는 보도가 있으면 뺀다.

사용: python3 scripts/v4/upcoming.py <_site> [--ledger news_ledger/n]
"""
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
LOOKBACK_MONTHS = 4      # 석 달 전에 잡힌 선고기일도 잇는다
HORIZON = 120            # 넉 달 뒤까지
LIMIT = 16
PER_DAY = 3

# 누구에게나 의미가 있는 공적 일정. 지역 행사·세일·출시 홍보는 넣지 않는다.
KINDS = [
    ("재판", r"선고|공판|결심|영장심사|영장실질심사|구속심사|첫 재판|재판 시작|변론|증인신문|심문기일|판결|결론"),
    ("국회", r"본회의|표결|청문회|의원총회|의총|국정조사|국정감사|시정연설|전당대회"),
    ("정책", r"시행|발효|접수|신청|지급|폐지|금통위|금융통화위원회|FOMC|기준금리 결정|국무회의"),
    ("외교", r"정상회담|방한|방미|방중|방일|순방|특사단|고위급 회담"),
    ("집회", r"총파업|파업|총궐기|법관회의|시국대회|학생총회|집회"),
    ("선거", r"선거|투표|사전투표|경선"),
    ("시험", r"수능|원서접수|필기시험|합격자 발표|성적 (?:통지|발표)"),
    ("문화", r"개봉|개막|폐막|발사|개통"),
]
KIND_RE = [(k, re.compile(v)) for k, v in KINDS]
WORD_RE = re.compile("|".join("(?:%s)" % v for _, v in KINDS))

# 일정이 아니라 지난 일·전망·바람을 말하는 제목
DROP = re.compile(r"연기|취소|무산|불발|철회|보류|미뤄|해야|하라|촉구|요구|가능성|전망|관측|예상|할까|될까|하나\?|되나|"
                  r"\[부고\]|\[인사\]|\[동정\]|\[오래 전|오늘의 운세|N년 전|년 전 오늘|주년|출연|콘서트|팬미팅|앨범|컴백|특가|할인|"
                  r"고시 시행|오늘의 역사|역사 속|1심서|열렸|마쳤|끝났|했다|됐다|마감|성료|종료")
TIDY = re.compile(r"\[(?:속보|단독|이슈|종합)\]\s*|\((?:종합\d?|속보)\)\s*$|\s*\[세상&\]\s*$")
MOVED = re.compile(r"(?:%s)[^…·]{0,8}?(?:연기|취소|무산|불발|변경|미뤄|앞당)" % WORD_RE.pattern)   # '선고 연기'처럼 일정 자체가 바뀐 보도
SOLO = {"재판", "국회", "선거", "외교"}      # 한 언론사 보도만으로도 싣는 갈래
SPLIT = re.compile(r"\s*(?:…|\.\.\.?|‥|\|)\s*")

MD = r"(?P<{0}m>1[0-2]|[1-9])월\s?(?P<{0}d>3[01]|[12]\d|[1-9])일"
DATE_RES = [
    ("ymd", re.compile(r"(?P<y>20\d\d)년\s?" + MD.format("a"))),
    ("next_y", re.compile(r"(?:내년|새해)\s?" + MD.format("b"))),
    ("md", re.compile(r"(?<![\d.])" + MD.format("c"))),
    ("next_m", re.compile(r"(?:내달|다음\s?달)\s?(?P<nd>3[01]|[12]\d|[1-9])일")),
    ("tomorrow", re.compile(r"(?<![가-힣])내일(?!로|의|은|을|도)")),
    ("day", re.compile(r"(?<![\d월.,∼~\-–])(?<!월 )(?P<dd>3[01]|[12]\d|[1-9])일(?!째|간|\s?만에|\s?전|\s?후|\s?뒤|\s?연속|\s?차|\s?앞|\s?이내|\s?안에|\s?내\b|\s?남|\s?이후|\s?이전|\s?까지)")),
]


def _d(y, m, dd):
    try:
        return date(y, m, dd)
    except ValueError:
        return None


def read_date(text, pub):
    """제목에서 보도일(pub) 뒤의 날짜 하나. (날짜, 날짜 표현이 끝난 자리) 또는 None."""
    for kind, rx in DATE_RES:
        for m in rx.finditer(text):
            if kind == "ymd":
                dt = _d(int(m["y"]), int(m["am"]), int(m["ad"]))
            elif kind == "next_y":
                dt = _d(pub.year + 1, int(m["bm"]), int(m["bd"]))
            elif kind == "md":
                dt = _d(pub.year, int(m["cm"]), int(m["cd"]))
                if dt and dt < pub:            # 12월 기사 속 '1월 6일'만 이듬해로 본다. 그 밖은 지난 일이다
                    dt = _d(pub.year + 1, int(m["cm"]), int(m["cd"]))
                    if dt and (dt - pub).days > 75:
                        dt = None
            elif kind == "next_m":
                y, mo = (pub.year + 1, 1) if pub.month == 12 else (pub.year, pub.month + 1)
                dt = _d(y, mo, int(m["nd"]))
            elif kind == "tomorrow":
                dt = pub + timedelta(days=1)
            else:
                dt = _d(pub.year, pub.month, int(m["dd"]))
            if dt and dt > pub:
                return dt, m.start(), m.end()
        if rx.search(text) and kind != "day":  # 뚜렷한 날짜가 지난 날이면 다른 숫자를 일정으로 읽지 않는다
            return None
    return None


def parse(title, pub):
    """기사 제목 → {date, kind} 또는 None. 날짜와 일정 낱말이 같은 토막에 있고 가까워야 한다."""
    if DROP.search(title):
        return None
    for seg in SPLIT.split(title):
        r = read_date(seg, pub)
        if not r:
            continue
        dt, a, b = r
        w = WORD_RE.search(seg, b)
        if w and w.start() - b <= 22:
            word = w.group(0)
        else:                                  # '선고 28일', '1심 선고 내년 2월 10일'
            back = [x for x in WORD_RE.finditer(seg, 0, a)]
            if not back or a - back[-1].end() > 4:
                continue
            word = back[-1].group(0)
        kind = next(k for k, rx in KIND_RE if rx.fullmatch(word) or rx.search(word))
        return {"date": dt, "kind": kind, "word": word}
    return None


STOP = set("오는 내년 내달 다음달 내일 오늘 속보 단독 종합 관련 대한 위해 이번 전국 정부 국회 한국 서울 대통령 "
           "첫 최종 1심 2심 항소심 선고 공판 시행 개최 발표 결정 시작 예정 추진 본회의 표결 재판 개막 개봉".split())
JOSA = re.compile(r"(?:에서|으로|에게|까지|부터|이나|은|는|이|가|을|를|의|에|도|와|과|로|서)$")


def words(title):
    out = set()
    for w in re.findall(r"[가-힣A-Za-z]{2,}", title):
        w2 = JOSA.sub("", w)
        w = w2 if len(w2) >= 2 else w
        if w not in STOP:
            out.add(w)
    return out


def _press(p):
    return re.sub(r"\s+", "", str(p or "")).lower()


def collect(rows, today):
    """rows: (제목, 언론사, 보도일 date, 주소). 같은 날짜·겹치는 말로 묶어 일정 목록을 만든다."""
    found, seen, moved = [], set(), []
    for title, press, pub, link in rows:
        title = re.sub(r"\s+", " ", str(title or "")).strip()
        if not title or not pub or pub > today or (title, press) in seen:
            continue
        seen.add((title, press))
        if MOVED.search(title):
            moved.append((pub, words(title)))
        r = parse(title, pub)
        if not r or not (today <= r["date"] <= today + timedelta(days=HORIZON)):
            continue
        found.append(dict(r, title=title, press=press or "", pub=pub, url=link or "", w=words(title)))
    groups = []
    for x in sorted(found, key=lambda x: (x["date"], x["pub"], x["title"])):
        for g in groups:
            if g[0]["date"] == x["date"] and any(
                    len(x["w"] & y["w"]) >= (1 if x["word"] == y["word"] else 2) for y in g):
                g.append(x)
                break
        else:
            groups.append([x])
    out = []
    for g in groups:
        presses = {_press(x["press"]) for x in g if x["press"]}
        if len(presses) < 2 and not (g[0]["kind"] in SOLO or g[0]["word"] == "시행"):
            continue
        last, core = max(x["pub"] for x in g), set.union(*(x["w"] for x in g))
        if any(pub >= last and len(w & core) >= 3 for pub, w in moved):
            continue
        # 대표 제목: 다른 기사와 말이 가장 많이 겹치고, 짧고, 원문 주소가 있는 최근 기사
        best = max(g, key=lambda x: (sum(len(x["w"] & y["w"]) for y in g if y is not x) / len(g),
                                     "내일" not in x["title"], bool(x["url"]), x["pub"], -len(x["title"])))
        link = best["url"] or next((x["url"] for x in reversed(g) if x["url"]), "")
        out.append({"date": best["date"].isoformat(), "title": TIDY.sub("", best["title"]).strip(), "kind": best["kind"],
                    "press": best["press"], "url": link if link == best["url"] else "",
                    "reported": best["pub"].isoformat(), "presses": len(presses)})
    return out


def pick(events, seeds, today):
    """편집 앵커를 먼저 두고, 많이 보도된 순으로 하루 PER_DAY 건·전체 LIMIT 건까지."""
    out, per = [], {}
    for e in seeds:
        try:
            dt = date.fromisoformat(str(e.get("date"))[:10])
        except ValueError:
            continue
        if dt >= today and e.get("title"):
            out.append(dict(e))
            per[e["date"]] = per.get(e["date"], 0) + 1
    for e in sorted(events, key=lambda e: (-e["presses"], e["date"])):
        if len(out) >= LIMIT:
            break
        if per.get(e["date"], 0) >= PER_DAY:
            continue
        if any(o["date"] == e["date"] and len(words(o["title"]) & words(e["title"])) >= (2 if o.get("presses") else 1) for o in out):
            continue
        per[e["date"]] = per.get(e["date"], 0) + 1
        out.append(e)
    out.sort(key=lambda e: (e["date"], -e.get("presses", 99)))
    return out


def _load(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _pub(v):
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def rows_from(site, ledger, today):
    y, m = today.year, today.month
    for _ in range(LOOKBACK_MONTHS):
        doc = _load(os.path.join(ledger, "%04d-%02d.json" % (y, m))) or {}
        for x in doc.get("items") or []:
            yield x.get("t"), x.get("p"), _pub(x.get("d")), x.get("u")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    doc = _load(os.path.join(site, "data", "today.json")) or {}
    stack = [doc]
    while stack:                               # 이슈·인물·묶음 어디에 있든 날짜가 붙은 기사 제목이면 읽는다
        x = stack.pop()
        if isinstance(x, list):
            stack.extend(x)
        elif isinstance(x, dict):
            when = x.get("t") or x.get("time") or x.get("date")
            if isinstance(x.get("title"), str) and isinstance(when, str) and _pub(when):
                yield x["title"], x.get("press") or x.get("source") or "", _pub(when), x.get("url") or x.get("link")
            stack.extend(v for v in x.values() if isinstance(v, (list, dict)))


def build(site, ledger, today=None):
    today = today or datetime.now(KST).date()
    path = os.path.join(site, "data", "v4_home.json")
    v4 = _load(path)
    if not isinstance(v4, dict):
        return None
    seeds = [e for e in v4.get("upcoming") or [] if not e.get("presses")]
    v4["upcoming"] = pick(collect(rows_from(site, ledger, today), today), seeds, today)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(v4, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
    return v4["upcoming"]


if __name__ == "__main__":
    a = sys.argv[1:]
    led = a[a.index("--ledger") + 1] if "--ledger" in a else os.path.join(os.getcwd(), "news_ledger", "n")
    r = build(a[0], led)
    print("[upcoming] v4_home.json 없음" if r is None else "[upcoming] 앞으로 일정 %d건" % len(r))
