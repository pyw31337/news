#!/usr/bin/env python3
"""언론사·단체 '말 바꾸기' 원천 수집기 — 쟁점 × 시기 × 언론사로 과거 기사까지 모은다.

왜 필요한가
- 홈·아카이브의 '말 바꾸기'가 편집 앵커(사람이 올린 표본)만 남고 자동 생성이 0건이었다.
  원인은 수집 범위였다: 하루치 상위 이슈 10건 남짓만 쌓이므로 같은 언론사가 같은 쟁점을
  두 시점에 다룬 기사를 찾을 수 없다.
- 이 수집기는 쟁점 사전(ISSUES) × 언론사·단체 × 시기 창을 네이버 뉴스 검색에 넣어
  2022년까지 거슬러 올라가 제목·발행일·원문 URL·본문(첫 문단)을 모은다.

원칙
- 실제로 검색된 기사만 담는다. 없는 기사·URL·인용을 만들지 않는다.
- 본문은 원문 페이지에서 읽은 문장만 쓴다(요약을 지어내지 않는다).
- 한 번에 조금씩, 실패하면 그 지점부터 다시(멱등). 실행이 중간에 끊겨도 손실이 없다.

사용
  python3 scripts/v4/stance_collect.py --out data/stance_pool.json --backfill   # 초기 대량 백필
  python3 scripts/v4/stance_collect.py --out data/stance_pool.json --daily      # 매일 증분
  python3 scripts/v4/stance_collect.py --out data/stance_pool.json --stats
"""
from __future__ import annotations

import argparse
import email.utils
import hashlib
import html
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/122.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.7",
}
NAVER_REF = "https://news.naver.com/"

# ── 쟁점 사전 ────────────────────────────────────────────────
# id: 아카이브 필터에 그대로 쓰는 이름. queries: 검색창에 넣는 말(그대로 AND).
ISSUES = [
    {"id": "jongbuse", "name": "종부세", "queries": ["종부세", "종부세 폐지", "종부세 개편", "종부세 완화"],
     "keys": ["종부세", "종합부동산세"]},
    {"id": "fx", "name": "환율", "queries": ["원달러 환율", "환율 급등", "환율 1400", "환율 방어", "원화 약세"],
     "keys": ["환율", "원·달러", "원달러", "원화"]},
    {"id": "rate", "name": "금리", "queries": ["기준금리", "기준금리 인상", "기준금리 동결"],
     "keys": ["기준금리", "금통위", "금융통화위원회"]},
    {"id": "housing", "name": "부동산·집값", "queries": ["집값", "부동산 시장", "집값 상승", "집값 하락", "아파트값"],
     "keys": ["집값", "부동산", "아파트값", "공시가격", "전셋값"]},
    {"id": "loan", "name": "대출규제", "queries": ["주택담보대출 규제", "가계대출 규제", "DSR 규제", "대출 한도"],
     "keys": ["대출규제", "DSR", "주택담보대출", "가계대출", "LTV"]},
    {"id": "inflation", "name": "물가", "queries": ["소비자물가", "소비자물가 상승", "물가 둔화"],
     "keys": ["물가", "소비자물가"]},
    {"id": "minwage", "name": "최저임금", "queries": ["최저임금", "최저임금 인상", "최저임금 업종별"],
     "keys": ["최저임금"]},
    {"id": "inheritance", "name": "상속세", "queries": ["상속세", "상속세 개편", "가업상속공제"],
     "keys": ["상속세", "증여세"]},
    {"id": "pension", "name": "국민연금", "queries": ["국민연금 개혁", "국민연금", "국민연금 재정", "국민연금 보험료율"],
     "keys": ["국민연금"]},
    {"id": "health", "name": "건강보험료", "queries": ["건강보험료", "건강보험료 인상", "건강보험 재정"],
     "keys": ["건강보험료", "건강보험"]},
    {"id": "debt", "name": "가계부채", "queries": ["가계부채", "가계부채 관리", "가계대출 증가"],
     "keys": ["가계부채", "가계신용"]},
    {"id": "nuclear", "name": "원전·에너지", "queries": ["원전", "전기요금", "원전 확대", "전기요금 인상"],
     "keys": ["원전", "원자력", "전기요금", "에너지"]},
    {"id": "workhours", "name": "근로시간", "queries": ["주 52시간", "근로시간", "주 52시간 예외", "근로시간 유연화"],
     "keys": ["52시간", "근로시간", "선택근로"]},
    {"id": "medical", "name": "의료·의대정원", "queries": ["의대 정원", "의대 정원 확대", "전공의"],
     "keys": ["의대", "의료", "전공의"]},
    {"id": "semiconductor", "name": "반도체·산업", "queries": ["반도체 수출", "반도체 지원", "반도체 수출통제", "반도체 투자"],
     "keys": ["반도체", "수출", "공장"]},
]

# 단체·기관: 이름이 기사에 그대로 드러나는 것만.
ORG_QUERIES = [
    {"org": "한국은행", "issue": "rate", "queries": ["한국은행 기준금리"]},
    {"org": "한국개발연구원(KDI)", "issue": "rate", "queries": ["KDI 경제전망"]},
    {"org": "한국개발연구원(KDI)", "issue": "housing", "queries": ["KDI 부동산"]},
    {"org": "한국경제인협회", "issue": "semiconductor", "queries": ["한국경제인협회"]},
    {"org": "전국경제인연합회", "issue": "tax", "queries": ["전국경제인연합회"]},
    {"org": "대한상공회의소", "issue": "workhours", "queries": ["대한상공회의소"]},
    {"org": "경제정의실천시민연합", "issue": "jongbuse", "queries": ["경실련 종부세"]},
    {"org": "참여연대", "issue": "tax", "queries": ["참여연대 세제"]},
    {"org": "민주노총", "issue": "workhours", "queries": ["민주노총 근로시간"]},
    {"org": "대한의사협회", "issue": "medical", "queries": ["대한의사협회"]},
    {"org": "IMF", "issue": "fx", "queries": ["IMF 환율"]},
    {"org": "국제통화기금(IMF)", "issue": "housing", "queries": ["IMF 한국 부동산"]},
    {"org": "OECD", "issue": "pension", "queries": ["OECD 연금"]},
    {"org": "한국조세재정연구원", "issue": "inheritance", "queries": ["한국조세재정연구원 상속세"]},
]

# 화면에 이름을 그대로 쓸 언론사(수집 대상). 여기 없으면 후보에서 빼 필터를 좁힌다.
MAJOR_PRESS = [
    "조선일보", "중앙일보", "동아일보", "한겨레", "경향신문", "국민일보", "문화일보", "한국일보",
    "서울신문", "세계일보", "매일경제", "한국경제", "서울경제", "헤럴드경제", "연합뉴스",
    "뉴시스", "뉴스1", "머니투데이", "이데일리", "아시아경제", "파이낸셜뉴스", "조선비즈",
    "한겨레21", "오마이뉴스", "프레시안", "KBS 뉴스", "MBC 뉴스", "SBS 뉴스", "YTN", "JTBC",
    "채널A", "TV조선", "연합뉴스TV", "한국경제TV", "이투데이", "데일리안", "노컷뉴스",
]
# 검색 결과의 언론사 표기를 화면 표기로 정규화
PRESS_ALIAS = {
    "KBS 뉴스": "KBS", "MBC 뉴스": "MBC", "SBS 뉴스": "SBS", "SBS": "SBS",
    "연합뉴스TV": "연합뉴스TV", "한국경제TV": "한국경제TV", "YTN": "YTN",
    "조선비즈": "조선비즈", "헤럴드경제": "헤럴드경제", "매일경제": "매일경제",
    "한국경제": "한국경제", "경향신문": "경향신문", "한겨레": "한겨레",
    "조선일보": "조선일보", "중앙일보": "중앙일보", "동아일보": "동아일보",
    "국민일보": "국민일보", "문화일보": "문화일보", "한국일보": "한국일보",
    "서울신문": "서울신문", "세계일보": "세계일보", "서울경제": "서울경제",
    "연합뉴스": "연합뉴스", "뉴시스": "뉴시스", "뉴스1": "뉴스1",
    "머니투데이": "머니투데이", "이데일리": "이데일리", "아시아경제": "아시아경제",
    "파이낸셜뉴스": "파이낸셜뉴스", "오마이뉴스": "오마이뉴스", "프레시안": "프레시안",
    "JTBC": "JTBC", "채널A": "채널A", "TV조선": "TV조선", "이투데이": "이투데이",
    "데일리안": "데일리안", "노컷뉴스": "노컷뉴스", "한겨레21": "한겨레21",
}

POOL_VERSION = 2
MAX_ITEMS = 9000          # 풀 상한(오래된 것부터 정리)
BODY_CHARS = 900          # 본문 앞부분만 보관(문장 추출에 충분)


# ── 유틸 ─────────────────────────────────────────────────────
def now_iso():
    return datetime.now(KST).isoformat(timespec="seconds")


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def strip_tags(s):
    s = re.sub(r"<script.*?</script>", " ", str(s or ""), flags=re.S)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S)
    s = re.sub(r"<br\s*/?>", " ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def norm(s):
    return re.sub(r"[^0-9a-z가-힣]+", "", str(s or "").lower())


def item_id(press, day, title):
    h = hashlib.sha1(f"{press}|{day}|{norm(title)[:80]}".encode("utf-8")).hexdigest()[:14]
    return f"s{h}"


def org_aliases(name):
    """'한국개발연구원(KDI)' → {'한국개발연구원', 'KDI'} — 기사 제목에 이 이름이 있어야 단체 기사로 본다."""
    s = str(name or "")
    out = {s.strip(), re.sub(r"\(.*?\)", "", s).strip()}
    out |= {x.strip() for x in re.findall(r"\(([^)]+)\)", s)}
    return {x for x in out if len(x) >= 2}


def press_name(raw):
    p = re.sub(r"\s+", " ", str(raw or "")).strip()
    return PRESS_ALIAS.get(p, p if p in PRESS_ALIAS else "")


def http_get(url, timeout=25, referer=None, tries=3):
    h = dict(UA)
    if referer:
        h["Referer"] = referer
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as ex:  # 일시적 타임아웃·연결 끊김은 다시 시도한다
            last = ex
            time.sleep(1.2 + i * 1.5)
    if last:
        raise last
    return ""


# ── 네이버 뉴스 검색 ─────────────────────────────────────────
def naver_search_url(query, ds, de, start=1):
    nso = "so:r,p:from%s%s%s" % (ds[:4], ds[5:7], ds[8:10]) + "to%s%s%s" % (de[:4], de[5:7], de[8:10])
    return ("https://search.naver.com/search.naver?where=news&query=" + urllib.parse.quote(query) +
            "&sort=0&nso=" + urllib.parse.quote(nso) + "&start=%d" % start)


REL_TIME = re.compile(r"(\d+)\s*(분|시간|일|주|개월|년)\s*전")


def day_from_text(text, today=None):
    """'2024.06.30.' 또는 '3시간 전' → YYYY-MM-DD."""
    m = re.search(r"(\d{4})\.(\d{2})\.(\d{2})\.?", text or "")
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = REL_TIME.search(text or "")
    if m:
        n, unit = int(m.group(1)), m.group(2)
        today = today or date.today()
        delta = {"분": 0, "시간": 0, "일": n, "주": n * 7, "개월": n * 30, "년": n * 365}[unit]
        return (today - timedelta(days=delta)).isoformat()
    return ""


def parse_naver_page(raw, issue_id, query, org=None, today=None):
    """검색 결과 HTML → 기사 후보 목록(제목·언론사·발행일·원문·네이버뉴스 URL·스니펫).

    네이버 검색은 항목마다 [제목·스니펫] 블록과 [언론사·날짜·링크] 블록을 두는데,
    두 블록의 순서가 화면·시점에 따라 바뀐다. 그래서 제목 위치를 기준으로
    '앞 1500자 ~ 다음 제목' 구간 안에서 제목에 가장 가까운 프로필 블록을 그 항목의 것으로 본다.
    """
    out = []
    tits = []
    for m in re.finditer(r'data-heatmap-target="\.tit"', raw):
        pos = m.start()
        if re.search(r'sds-comps-text-type-headline1">', raw[pos:pos + 2500]):
            tits.append(pos)
    profs = [m.start() for m in re.finditer(r"sds-comps-profile-info-title-text", raw)]
    # 같은 기사인 [프로필(언론사·날짜)]과 [제목]을 이어 붙인다. 화면에 따라 프로필이
    # 제목 앞에 오기도(2024년형) 뒤에 오기도(2026년형) 하므로, 이웃한 것끼리 짝을 짓는다.
    ev = sorted([(p, "T") for p in tits] + [(p, "P") for p in profs])
    pair = {}
    used = set()
    for i, (p, k) in enumerate(ev):
        if k != "P":
            continue
        for j in (i + 1, i - 1):
            if 0 <= j < len(ev) and ev[j][1] == "T" and ev[j][0] not in pair and ev[j][0] not in used:
                if abs(ev[j][0] - p) < 6000:
                    pair[ev[j][0]] = p
                    used.add(p)
                    break
    seen = set()
    for pos in tits:
        p = pair.get(pos)
        if not p:
            continue
        nxt = [x for x in profs if x > p]
        seg = raw[p:min(nxt[0] if nxt else p + 3000, p + 3000)]
        pm = re.search(r'sds-comps-profile-info-title-text">.*?<span[^>]*>(.*?)</span>', seg, re.S)
        press = press_name(strip_tags(pm.group(1)) if pm else "")
        day = day_from_text(strip_tags(seg), today)
        lo = max(0, min(p, pos) - 200)
        hi = max(p, pos) + 5200
        region = raw[lo:hi]
        nm = re.search(r"(https://n\.news\.naver\.com/(?:mnews/)?article/\d+/\d+)", region)
        naver = nm.group(1) if nm else ""
        k = raw.rfind("<a ", 0, pos)
        href = ""
        if k > 0:
            hm = re.search(r'href="([^"]+)"', raw[k:pos])
            href = html.unescape(hm.group(1)) if hm else ""
        hm2 = re.search(r'sds-comps-text-type-headline1">(.*?)</span>', raw[pos:pos + 2500], re.S)
        title = strip_tags(hm2.group(1)) if hm2 else ""
        bm = re.search(r'sds-comps-text-type-body1">(.*?)</span>', raw[pos:pos + 6000], re.S)
        snippet = strip_tags(bm.group(1)) if bm else ""
        if not title or not day:
            continue
        key = (press, norm(title)[:70])
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "id": item_id(press, day, title), "issue": issue_id, "query": query,
            "press": press, "date": day, "title": title, "url": href or naver,
            "naver_url": naver, "snippet": snippet[:260], "org": org or "",
        })
    return out


def fetch_body(item, budget_sleep=0.8):
    """원문 본문 첫 부분을 읽는다. 네이버뉴스 페이지가 있으면 거기서(형식이 일정)."""
    urls = []
    if item.get("naver_url"):
        urls.append((item["naver_url"], NAVER_REF))
    if item.get("url"):
        urls.append((item["url"], None))
    for u, ref in urls:
        if not u.startswith("http"):
            continue
        try:
            raw = http_get(u, timeout=12, referer=ref, tries=1)
        except Exception:
            continue
        body, bureau, stamp = "", "", ""
        # 본문 영역만: 네이버뉴스는 dic_area, 언론사 페이지는 저작권 표시 앞 문단만
        m = re.search(r'id="dic_area"[^>]*>(.*?)</div>', raw, re.S)
        if m:
            body = strip_tags(m.group(1))
        if not body:
            cut = len(raw)
            for mark in ("무단전재", "무단 전재", "ⓒ", "저작권자"):
                k = raw.find(mark)
                if k > 500:
                    cut = min(cut, k)
            head = raw[:cut]
            paras = [strip_tags(x) for x in re.findall(r"<p[^>]*>(.*?)</p>", head, re.S)]
            body = " ".join([c for c in paras if len(c) >= 80][:8])
        junk = ("기사의 섹션 정보는", "이 콘텐츠의 저작권은", "서비스안내 오류신고", "무단 이용")
        if any(j in body for j in junk) or len(body) < 120:
            continue
        img = re.search(r'class="_ARTICLE_DATE_TIME"[^>]*data-date-time="([^"]+)"', raw)
        if img:
            stamp = img.group(1).replace(" ", "T")
        bm = re.search(r'id="_JOURNALIST_CARD"[^>]*>(.*?)</div>', raw, re.S) or \
            re.search(r'class="byline[^"]*"[^>]*>(.*?)</(?:div|span)>', raw, re.S)
        if bm:
            bureau = strip_tags(bm.group(1))[:40]
        if not bureau:
            bm2 = re.search(r"([가-힣]{2,4})\s*기자\s*(?:=|·|\s)", body[:260])
            if bm2:
                bureau = bm2.group(1) + " 기자"
        time.sleep(budget_sleep)
        return body[:BODY_CHARS], bureau, stamp
    return "", "", ""


# ── 창(시기) 계획 ────────────────────────────────────────────
def half_year_windows(first_year=2022, today=None):
    today = today or date.today()
    wins = []
    for y in range(first_year, today.year + 1):
        for m0, m1 in ((1, 6), (7, 12)):
            ds, de = date(y, m0, 1), date(y, m1, 28 if m1 == 12 else 30)
            if ds > today:
                continue
            if de > today:
                de = today
            if (de - ds).days < 20:
                continue
            wins.append((ds.isoformat(), de.isoformat()))
    return wins


def recent_window(today=None, days=21):
    today = today or date.today()
    return ((today - timedelta(days=days)).isoformat(), today.isoformat())


def monthly_windows(first_year=2022, today=None, step_months=6):
    """증분용: 최근 몇 해를 6개월 폭으로 한 칸씩 옮겨 가며 과거를 다시 훑는다."""
    today = today or date.today()
    out = []
    cur = date(first_year, 1, 1)
    while cur < today:
        nxt = date(cur.year + (cur.month + step_months - 1) // 12,
                   (cur.month + step_months - 1) % 12 + 1, 1) - timedelta(days=1)
        if nxt > today:
            nxt = today
        out.append((cur.isoformat(), nxt.isoformat()))
        cur = nxt + timedelta(days=1)
    return out


# ── 풀 관리 ─────────────────────────────────────────────────
def load_pool(path):
    p = load_json(path, None)
    if not isinstance(p, dict) or p.get("version") != POOL_VERSION:
        p = {"version": POOL_VERSION, "updated": now_iso(), "items": [], "progress": {}, "runs": []}
    p.setdefault("items", [])
    p.setdefault("progress", {})
    p.setdefault("runs", [])
    return p


def pool_add(pool, items, body_sleep=0.8, want_body=True, cap_per_group=2, body_limit=5, lookup_title=False):
    """새 항목만 풀에 넣는다. 같은 (언론사·쟁점·연도)에 본문을 몇 건까지만 받아 속도를 지킨다."""
    have = {it["id"] for it in pool["items"]}
    by_url = {it.get("url") for it in pool["items"] if it.get("url")}
    groups = {}
    for it in pool["items"]:
        if it.get("body"):
            g = (it["subject_type"], it["subject"], it["issue"], it["date"][:4])
            groups[g] = groups.get(g, 0) + 1
    added = 0
    fetched = 0
    for it in items:
        if it["id"] in have or (it.get("url") and it["url"] in by_url):
            continue
        subject_type = "org" if it.get("org") else "press"
        subject = it["org"] or it["press"]
        if subject_type == "press" and not subject:
            continue  # 주요 언론사로 확인되지 않은 결과는 쓰지 않는다
        if subject_type == "org" and not any(a and a in it["title"] for a in org_aliases(it["org"])):
            continue  # 검색어만 스쳤을 뿐 그 단체를 다룬 기사가 아니면 뺀다
        rec = {
            "id": it["id"], "issue": it["issue"], "subject_type": subject_type,
            "subject": subject, "press": it["press"] or it.get("org", ""),
            "date": it["date"], "title": it["title"], "url": it.get("url") or it.get("naver_url") or "",
            "naver_url": it.get("naver_url") or "", "snippet": "",
            "body": "", "bureau": "", "stamp": "",
        }
        g = (subject_type, subject, it["issue"], it["date"][:4])
        if want_body and fetched < body_limit and groups.get(g, 0) < cap_per_group:
            if lookup_title and not it.get("naver_url"):
                nu = naver_lookup(it.get("title") or "", it.get("press") or "")
                if nu:
                    it["naver_url"] = nu
                    time.sleep(0.4)
            body, bureau, stamp = fetch_body(it, budget_sleep=body_sleep)
            fetched += 1
            if body:
                rec["body"], rec["bureau"], rec["stamp"] = body, bureau, stamp
                groups[g] = groups.get(g, 0) + 1
        pool["items"].append(rec)
        have.add(rec["id"])
        if rec["url"]:
            by_url.add(rec["url"])
        added += 1
    return added


def pool_trim(pool, max_items=MAX_ITEMS):
    if len(pool["items"]) <= max_items:
        return 0
    # 본문 없는 항목 → 오래된 항목 순으로 정리(본문 있는 최근 기록을 남긴다)
    items = sorted(pool["items"], key=lambda r: (1 if r.get("body") else 0, r.get("date", "")))
    drop = len(items) - max_items
    pool["items"] = sorted(items[drop:], key=lambda r: r.get("date", ""))
    return drop


def plan_pair_bodies(pool, today=None, max_pairs=220):
    """제목 단계에서 '같은 사안을 다르게 쓴' 후보 짝을 골라, 그 두 기사의 본문만 받는다.

    본문 읽기는 느리므로, 수집 전략을 '많이'가 아니라 '비교할 짝부터'로 잡는다.
    """
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import stance
    except Exception as ex:
        print(f"[pool] 짝 후보 계산 불가: {ex}")
        return []
    by_id = {it["id"]: it for it in (pool.get("items") or [])}
    cands = stance.title_pair_candidates(pool.get("items") or [], today)
    picks, seen = [], set()
    for c in cands:
        if len(picks) >= max_pairs * 2:
            break
        for side in ("old", "new"):
            rid = c[side].get("id")
            it = by_id.get(rid)
            if not it or it.get("body") or rid in seen:
                continue
            seen.add(rid)
            picks.append(it)
    return picks


def fetch_bodies(pool, picks, deadline, body_sleep=0.5, log=print, save=None, limit=0, lookup_title=False):
    """고른 기사들의 본문만 받아 풀에 채운다."""
    n = 0
    for it in picks:
        if time.time() > deadline or (limit and n >= limit):
            log("[pool] 본문 수집 예산 도달")
            break
        if it.get("body"):
            continue
        if lookup_title and not it.get("naver_url"):
            nu = naver_lookup(it.get("title") or "", it.get("press") or "")
            if nu:
                it["naver_url"] = nu
                time.sleep(0.4)
        body, bureau, stamp = fetch_body(it, budget_sleep=body_sleep)
        it["body"], it["bureau"], it["stamp"] = body, bureau, stamp
        n += 1
        log(f"[pool] 본문 {it.get('subject')} {it.get('date')} · {len(body)}자")
        if save and n % 5 == 0:
            save(pool)
    if save:
        save(pool)
    return n


def gnews_search(query, ds, de, issue_id, org=None, today=None):
    """구글 뉴스 RSS 검색 — 네이버가 막힐 때(해외 IP·한도) 쓰는 보조 길.

    제목·언론사·날짜·링크는 받지만 본문은 없다(카드는 '제목 대조'로 표시된다).
    """
    q = f"{query} after:{ds} before:{de}"
    url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=ko&gl=KR&ceid=KR:ko"
    try:
        raw = http_get(url, timeout=20, tries=2)
    except Exception:
        return []
    out = []
    for it in re.findall(r"<item>(.*?)</item>", raw, re.S)[:20]:
        title = html.unescape((re.search(r"<title>(.*?)</title>", it, re.S) or [0, ""])[1])
        src = html.unescape((re.search(r"<source[^>]*>(.*?)</source>", it) or [0, ""])[1])
        link = html.unescape((re.search(r"<link>(.*?)</link>", it) or [0, ""])[1])
        pd = (re.search(r"<pubDate>(.*?)</pubDate>", it) or [0, ""])[1]
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3]
        try:
            day = email.utils.parsedate_to_datetime(pd).astimezone(KST).date().isoformat()
        except Exception:
            continue
        press = press_name(src)
        if not title or not day:
            continue
        if org:
            if not any(a in title for a in org_aliases(org)):
                continue
        elif not press:
            continue
        out.append({"id": item_id(press or org, day, title), "issue": issue_id, "query": query,
                    "press": press or "", "date": day, "title": title, "url": link,
                    "naver_url": "", "snippet": "", "org": org or ""})
    return out


def naver_lookup(title, press):
    """제목으로 네이버 뉴스 기사 주소를 찾는다(구글 뉴스에서 온 기사의 본문을 읽기 위해)."""
    if not title:
        return ""
    try:
        raw = http_get(naver_search_url('"%s"' % title[:60], (date.today() - timedelta(days=365 * 6)).isoformat(),
                                        date.today().isoformat()), timeout=15, tries=1)
    except Exception:
        return ""
    for m in re.finditer(r"https://n\.news\.naver\.com/(?:mnews/)?article/(\d+)/(\d+)", raw):
        u = m.group(0)
        # 같은 제목의 기사가 맞는지 한 번 더 확인한다
        seg = raw[max(0, m.start() - 2500):m.start() + 300]
        if norm(title)[:24] in norm(strip_tags(seg)):
            return u
    return ""


def resolve_gnews(link):
    """구글 뉴스 링크 → 언론사 원문 주소.

    구글 뉴스는 중계 페이지에서 batchexecute로 원문을 내려 준다(브라우저 없이 된다).
    실패하면 빈 문자열 — 화면에는 구글 뉴스 링크를 그대로 둔다(열리긴 하므로).
    """
    if "news.google.com" not in (link or ""):
        return link or ""
    try:
        aid = link.split("/articles/")[1].split("?")[0]
        raw = http_get(link, timeout=15, tries=1)
        sg = re.search(r'data-n-a-sg="([^"]+)"', raw)
        ts = re.search(r'data-n-a-ts="([^"]+)"', raw)
        if not (sg and ts):
            return ""
        payload = ('[[["Fbv4je","[\\"garturlreq\\",[[\\"ko\\",\\"KR\\",'
                   '[\\"FINANCE_TOP_INDICES\\",\\"WEB_TEST_1_0_0\\"],null,null,1,1,'
                   '\\"KR:ko\\",null,180,null,null,null,null,null,0,null,null,'
                   '[1608992183,723341000]],\\"ko\\",\\"KR\\",1,[2,3,4,8],1,0,'
                   '\\"655000234\\",0,0,null,0],\\"%s\\",%s,\\"%s\\"]",null,"generic"]]]'
                   % (aid, ts.group(1), sg.group(1)))
        body = urllib.parse.urlencode({"f.req": payload}).encode()
        req = urllib.request.Request(
            "https://news.google.com/_/DotsSplashUi/data/batchexecute", data=body,
            headers=dict(UA, **{"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"}))
        res = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "ignore")
        m = re.search(r'https?://(?!news\.google)[^\\"\s]+', res)
        return m.group(0) if m else ""
    except Exception:
        return ""


def task_key(query, ds, de, org=""):
    return f"{org}|{query}|{ds}|{de}"


def run_tasks(pool, tasks, deadline, body_sleep=0.8, pages=1, log=print, save=None, save_every=1,
              body_limit=5, gnews_only=False):
    """tasks: [(issue_id, query, ds, de, org)] — 하루/회차 예산(deadline)까지만 처리, 진행은 풀에 기록.

    중간에 끊겨도(shell 시간 제한·러너 취소) 손실이 없도록 save_every건마다 풀을 저장한다.
    """
    done = 0
    for issue_id, query, ds, de, org in tasks:
        if time.time() > deadline:
            log("[pool] 시간 예산 도달 — 다음 회차에 이어서")
            break
        key = task_key(query, ds, de, org)
        if key in pool["progress"] and pages <= pool["progress"][key].get("pages", 0):
            continue
        got = []
        via = "naver"
        try:
            for pg in ([] if gnews_only else range(pages)):
                raw = http_get(naver_search_url(query, ds, de, start=1 + pg * 10), timeout=25, tries=2)
                if "sds-comps" not in raw:
                    log(f"[pool] 검색 응답 이상(차단 가능): {query} {ds}")
                    break
                got += parse_naver_page(raw, issue_id, query, org=org)
                time.sleep(0.6)
        except Exception as ex:
            log(f"[pool] 네이버 검색 실패 {query} {ds}: {ex}")
        if not got:
            # 네이버가 막혔거나 결과가 없으면 구글 뉴스로 같은 질의를 돌린다(본문 없이 제목만).
            got = gnews_search(query, ds, de, issue_id, org=org)
            via = "gnews" if got else "none"
            if got:
                log(f"[pool] 구글뉴스 대체 {query} {ds}~{de} · {len(got)}건")
        if via == "none":
            pool["progress"][key] = {"pages": 0, "at": now_iso(), "found": 0, "added": 0, "via": "none"}
            continue
        added = pool_add(pool, got, body_sleep=body_sleep, body_limit=body_limit)
        pool["progress"][key] = {"pages": pages, "at": now_iso(), "found": len(got), "added": added, "via": via}
        done += 1
        log(f"[pool] {query} {ds}~{de} · 발견 {len(got)} · 추가 {added}")
        if save and done % save_every == 0:
            pool["updated"] = now_iso()
            save(pool)
    if save:
        pool["updated"] = now_iso()
        save(pool)
    return done


def plan_body_fetch(pool, today=None, per_group=3, max_groups=140):
    """본문을 받을 기사만 골라낸다 — 같은 (주체·쟁점) 안에서 날짜가 가장 넓게 퍼진 2~3건.

    검색(제목·날짜·링크)은 빠르고, 본문 읽기는 느리다. 그래서 두 단계로 나눠
    '비교할 만한 짝'에만 본문을 받는다.
    """
    today = today or date.today()
    groups = {}
    for it in pool.get("items") or []:
        if not it.get("date"):
            continue
        try:
            d = date.fromisoformat(str(it["date"])[:10])
        except Exception:
            continue
        if d > today:
            continue
        key = (it.get("subject_type"), it.get("subject"), it.get("issue"))
        groups.setdefault(key, []).append((d, it))
    # 최근에 쓴 것부터: 두 시점 이상 있고, 본문 있는 기록이 적은 그룹을 우선
    ranked = []
    for key, rows in groups.items():
        rows.sort(key=lambda x: x[0])
        dates = sorted({d for d, _ in rows})
        if len(dates) < 2:
            continue
        span = (dates[-1] - dates[0]).days
        if span < MIN_GAP_HINT:
            continue
        with_body = sum(1 for _, it in rows if it.get("body"))
        ranked.append((with_body, -span, -dates[-1].toordinal(), key, rows))
    ranked.sort()
    picks = []
    for with_body, _neg_span, _n, key, rows in ranked[:max_groups]:
        have = [(d, it) for d, it in rows if it.get("body")]
        if len(have) >= 2:
            continue
        # 날짜가 고르게 퍼진 것: 첫·끝·중간
        idx = sorted({0, len(rows) - 1, len(rows) // 2})
        chosen = [rows[i] for i in idx]
        for d, it in chosen:
            if not it.get("body"):
                picks.append(it)
    return picks


MIN_GAP_HINT = 45


# ── CLI ─────────────────────────────────────────────────────
def stats(pool):
    items = pool.get("items") or []
    press = sum(1 for r in items if r.get("subject_type") == "press")
    org = sum(1 for r in items if r.get("subject_type") == "org")
    body = sum(1 for r in items if r.get("body"))
    issues = {}
    for r in items:
        issues[r["issue"]] = issues.get(r["issue"], 0) + 1
    days = sorted({r["date"] for r in items})
    print(f"[pool] 기사 {len(items)}건 · 언론사 {press} · 단체 {org} · 본문 {body}")
    if days:
        print(f"[pool] 기간 {days[0]} ~ {days[-1]}")
    print("[pool] 쟁점:", ", ".join(f"{k} {v}" for k, v in sorted(issues.items(), key=lambda x: -x[1])))
    return 0


def plan_backfill(today, per_issue_pages=2):
    tasks = []
    wins = half_year_windows(2022, today)
    for issue in ISSUES:
        for q in issue["queries"]:
            for ds, de in wins:
                tasks.append((issue["id"], q, ds, de, ""))
    for oq in ORG_QUERIES:
        for q in oq["queries"]:
            for ds, de in wins:
                tasks.append((oq["issue"], q, ds, de, oq["org"]))
    # 최근 2년은 분기 단위로 더 촘촘히 — 같은 언론사의 '그사이 달라진 말'을 잡기 위해
    quarters = []
    y, m = today.year - 2, 1
    while date(y, m, 1) <= today:
        ds = date(y, m, 1)
        de = (date(y + (m + 2) // 12, (m + 2) % 12 + 1, 1) - timedelta(days=1))
        if de > today:
            de = today
        if (de - ds).days >= 20:
            quarters.append((ds.isoformat(), de.isoformat()))
        m += 3
        if m > 12:
            y, m = y + 1, m - 12
    for issue in ISSUES:
        for ds, de in quarters:
            tasks.append((issue["id"], issue["queries"][0], ds, de, ""))
    return tasks


def plan_daily(pool, today, issues_per_day=2, orgs_per_day=1):
    """매일: 최근 3주 + 과거 한 칸(돌아가며) → 풀이 계속 두꺼워진다."""
    day_no = today.toordinal()
    tasks = []
    rds, rde = recent_window(today, 21)
    picks = [ISSUES[(day_no + i) % len(ISSUES)] for i in range(issues_per_day)]
    for issue in picks:
        for q in issue["queries"][:2]:
            tasks.append((issue["id"], q, rds, rde, ""))
    picks_org = [ORG_QUERIES[(day_no + i) % len(ORG_QUERIES)] for i in range(orgs_per_day)]
    for oq in picks_org:
        for q in oq["queries"][:1]:
            tasks.append((oq["issue"], q, rds, rde, oq["org"]))
    # 과거 한 칸(6개월 폭) — 하루에 쟁점 하나만 거슬러 올라간다
    old = monthly_windows(2022, today, step_months=6)
    idx = (day_no * 3) % max(1, len(old))
    ds, de = old[idx]
    for i in range(2):
        issue = ISSUES[(day_no * 3 + i) % len(ISSUES)]
        for q in issue["queries"][:1]:
            tasks.append((issue["id"], q, ds, de, ""))
    return tasks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("data", "stance_pool.json"))
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--daily", action="store_true")
    ap.add_argument("--bodies", action="store_true", help="본문만 따로 받는 단계")
    ap.add_argument("--pair-bodies", action="store_true", help="제목 단계 후보 짝의 본문만 받는다")
    ap.add_argument("--no-lookup", action="store_true", help="본문 수집 때 네이버 제목검색을 쓰지 않는다")
    ap.add_argument("--resolve-links", action="store_true", help="구글 뉴스 중계 링크를 언론사 원문 주소로 바꾼다")
    ap.add_argument("--groups", type=int, default=140, help="--bodies에서 볼 (주체·쟁점) 그룹 수")
    ap.add_argument("--fetch-limit", type=int, default=0, help="--bodies에서 이번에 받을 최대 건수(0=무제한)")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--merge", nargs="*", metavar="PART", help="여러 조각 풀을 하나로 합친다")
    ap.add_argument("--shard", default="", help="i/n — 백필 작업을 나눠 여러 프로세스로 돌릴 때")
    ap.add_argument("--seconds", type=int, default=240, help="이번 실행에 쓸 시간(초)")
    ap.add_argument("--pages", type=int, default=1, help="검색 결과 페이지 수(10건/쪽)")
    ap.add_argument("--sleep", type=float, default=0.6)
    ap.add_argument("--gnews-only", action="store_true", help="네이버를 건너뛰고 구글 뉴스만 쓴다(차단·해외 IP 때)")
    ap.add_argument("--body-limit", type=int, default=5, help="한 검색어당 본문을 받을 최대 건수")
    a = ap.parse_args()

    pool = load_pool(a.out)
    if a.stats:
        return stats(pool)
    if a.merge:
        for part in a.merge:
            sub = load_pool(part)
            by_id = {it["id"]: it for it in pool["items"]}
            for it in sub["items"]:
                cur = by_id.get(it["id"])
                if cur is None:
                    by_id[it["id"]] = it
                elif not cur.get("body") and it.get("body"):
                    cur.update({k: v for k, v in it.items() if v})
            pool["items"] = list(by_id.values())
            for k, v in (sub.get("progress") or {}).items():
                pool["progress"].setdefault(k, v)
        pool["items"].sort(key=lambda r: r.get("date", ""))
        pool_trim(pool)
        pool["updated"] = now_iso()
        write_json(a.out, pool)
        return stats(pool)

    today = date.today()
    deadline = time.time() + max(30, a.seconds)
    if a.resolve_links:
        todo = sorted([it for it in pool["items"] if "news.google.com" in (it.get("url") or "")],
                      key=lambda r: r.get("date", ""), reverse=True)[:a.fetch_limit or None]
        print(f"[pool] 원문 주소 변환 대상 {len(todo)}건")
        n = 0
        for it in todo:
            if time.time() > deadline:
                break
            real = resolve_gnews(it["url"])
            n += 1
            if real:
                it["gnews_url"] = it.get("gnews_url") or it["url"]
                it["url"] = real
            if n % 5 == 0:
                write_json(a.out, pool)
        write_json(a.out, pool)
        print(f"[pool] {n}건 확인 · 원문 주소 확보 {sum(1 for it in todo if it.get('gnews_url'))}건")
        return stats(pool)
    if a.bodies or a.pair_bodies:
        if a.pair_bodies:
            picks = plan_pair_bodies(pool, today, max_pairs=a.groups)
        else:
            picks = plan_body_fetch(pool, today, max_groups=a.groups)
        if a.shard:
            i, n = (int(x) for x in a.shard.split("/"))
            picks = [p for k, p in enumerate(picks) if k % n == i]
        print(f"[pool] 본문 대기 {len(picks)}건")
        n = fetch_bodies(pool, picks, deadline, body_sleep=a.sleep, limit=a.fetch_limit,
                         lookup_title=not a.no_lookup, save=lambda p: write_json(a.out, p))
        pool["updated"] = now_iso()
        write_json(a.out, pool)
        print(f"[pool] 본문 {n}건 받음")
        return stats(pool)
    if a.backfill:
        tasks = plan_backfill(today)
        # 이미 한 창은 다시 검색하지 않는다
        tasks = [t for t in tasks if task_key(t[1], t[2], t[3], t[4]) not in pool["progress"]]
        random.shuffle(tasks)
        if a.shard:
            i, n = (int(x) for x in a.shard.split("/"))
            tasks = [t for k, t in enumerate(tasks) if k % n == i]
        print(f"[pool] 백필 대기 작업 {len(tasks)}개")
    elif a.daily:
        tasks = plan_daily(pool, today)
        print(f"[pool] 오늘 작업 {len(tasks)}개")
    else:
        ap.error("--backfill · --daily · --bodies · --stats 중 하나가 필요합니다")

    run_tasks(pool, tasks, deadline, body_sleep=a.sleep, pages=a.pages, body_limit=a.body_limit,
              gnews_only=a.gnews_only, save=lambda p: write_json(a.out, p))
    dropped = pool_trim(pool)
    pool["updated"] = now_iso()
    pool["runs"].append({"at": now_iso(), "mode": "backfill" if a.backfill else "daily",
                         "items": len(pool["items"]), "dropped": dropped})
    pool["runs"] = pool["runs"][-40:]
    write_json(a.out, pool)
    stats(pool)
    return 0


if __name__ == "__main__":
    sys.exit(main())
