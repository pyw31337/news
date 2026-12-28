#!/usr/bin/env python3
"""스토리 그룹: 같은 사건의 기사를 한 장의 카드로 묶고, 주제별로 고르게 골라 낸다.

today.json(수집 결과)만 읽어 결정적으로 계산한다. LLM·네트워크를 쓰지 않는다.

하는 일
  1. 수집 항목 모으기   issues(소스·타임라인) + 구역별 기사(sections) + 더 보기(more)
  2. 같은 사건 묶기     수집기가 만든 이슈 묶음을 씨앗으로, 나머지 기사를 제목 핵심어로 붙이거나 따로 묶는다.
  3. 통신 복제 접기     제목이 사실상 같은 기사는 1건으로 접고 '외 N곳'으로 센다.
  4. 보도자료 감지      같은 말·같은 사진을 업계지 여러 곳이 낸 묶음에 표시하고 순위를 낮춘다.
  5. 대표 사진 고르기   슬레이트·금지 목록·다른 사건에서 재사용된 사진을 빼고, 비슷한 컷은 한 장으로 접는다.
  6. 주제 레인·다양성   레인마다 최소 몇 묶음, 한 인물 반복 상한, 홍보성 소식 감점.

화면에 올리지 않는 것: 점수·가중치·DB 건수. (묶음 안의 '25곳 · 47건'은 사건 자체의 지표다.)

사용
  from story_groups import build_story_groups
  out = build_story_groups(today_doc, major_press=MAJOR_PRESS)
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
HERE = os.path.dirname(os.path.abspath(__file__))
DENYLIST_PATH = os.path.join(HERE, "image_denylist.json")

# ── 규칙 상수 ────────────────────────────────────────────────
WINDOW_HOURS = 72          # 시각이 둘 다 있으면 이 간격 안에서만 같은 사건으로 본다
PRESS_RELEASE_MIN_PRESS = 5
PRESS_RELEASE_TITLE_SIM = 0.45
PER_LANE_MIN = 3           # 레인마다 보이려는 최소 묶음 수(있으면)
PER_LANE_MAX = 6
FOCUS_CAP = 2              # 한 인물·주체가 홈 전체에서 대표로 나오는 횟수 상한
HOME_MIN_HOT = 4              # 화제도(기사+언론사) 하한 — 미만이고 썸네일도 없으면 홈 제외 (프런트 불꽃 lv0 경계)
MAX_PHOTOS = 3
MAX_ITEMS_OUT = 8
FP_SAME = 6                # 이미지 지문 해밍 거리가 이 이하면 같은 컷

SECTION_LANE = {
    "정치": "politics", "경제": "economy", "세계": "world",
    "IT·과학": "tech", "과학": "tech", "건강": "health", "환경": "env",
    "문화": "culture", "연예": "culture", "스포츠": "sports",
}
CATEGORY_LANE = {
    "정치": "politics", "경제": "economy", "세계": "world", "국제": "world", "사회": "society",
    "IT": "tech", "과학": "tech", "IT·과학": "tech", "건강": "health", "환경": "env",
    "문화": "culture", "연예": "culture", "스포츠": "sports",
}
LANES = [
    ("politics", "정치"), ("economy", "경제"), ("society", "사회"), ("world", "세계"),
    ("tech", "IT·과학"), ("sports", "스포츠"), ("health", "건강"), ("culture", "문화·연예"), ("env", "환경"),
]
LANE_NAME = dict(LANES)
SOCIETY_WORDS = ("사고", "사건", "경찰", "화재", "숨져", "구속", "체포", "흉기", "학교", "교통", "재판", "검찰", "범죄", "실종")

# 제목 정리·핵심어
TAG_RE = re.compile(r"\[[^\]]{1,12}\]|\([^)]{1,8}\)|<[^>]{1,8}>|【[^】]{1,12}】|〈[^〉]{1,12}〉")
STOP = set("""
그리고 하지만 그러나 이번 오늘 어제 내일 관련 단독 속보 종합 영상 인터뷰 사진 포토 기자 뉴스 보도 포착 현장
이후 대한 위해 통해 대해 따르면 밝혔다 말했다 전했다 나타났다 확인 가능 예정 계획 추진 발표 진행 개최
지난 올해 내년 최근 오전 오후 이날 정도 이상 이하 가장 매우 모든 다시 또한 한편 현재 우리 한국 국내
""".split())
JOSA = ("에서는", "에서", "으로", "에게", "까지", "부터", "이라고", "라고", "하며", "하고", "에는", "에도",
        "이다", "이", "가", "은", "는", "을", "를", "의", "에", "로", "와", "과", "도", "만", "들")

# 홍보·행사성 소식(보도 가치가 작은 지자체·기관 소식) — 언론사가 적을 때만 감점
LOW_VALUE = re.compile(r"기탁|후원금|성금|봉사|나눔|자치회|골든벨|협약식|위촉|발대식|개관|기념식|시상식|수상|"
                       r"캠페인|간담회|워크숍|업무협약|MOU|개최|열린다|열려")

# 통신·방송 슬레이트가 대표 사진이 되기 쉬운 매체(속보 영상 자막판)
SLATE_PRESS = re.compile(r"(연합뉴스TV|YTN|JTBC|MBN|채널A|TV조선|SBS|KBS|MBC)")

DOMAIN_PRESS = {
    "yna.co.kr": "연합뉴스", "newsis.com": "뉴시스", "mk.co.kr": "매일경제", "hani.co.kr": "한겨레",
    "chosun.com": "조선일보", "joongang.co.kr": "중앙일보", "donga.com": "동아일보", "khan.co.kr": "경향신문",
    "hankyung.com": "한국경제", "segye.com": "세계일보", "munhwa.com": "문화일보", "seoul.co.kr": "서울신문",
    "edaily.co.kr": "이데일리", "fnnews.com": "파이낸셜뉴스", "ajunews.com": "아주경제", "zdnet.co.kr": "지디넷코리아",
    "heraldcorp.com": "헤럴드경제", "biz.heraldcorp.com": "헤럴드경제", "sbs.co.kr": "SBS", "biz.sbs.co.kr": "SBS Biz",
    "ytn.co.kr": "YTN", "news1.kr": "뉴스1", "kmib.co.kr": "국민일보", "etnews.com": "전자신문",
}


# ── 기본 유틸 ────────────────────────────────────────────────
def norm_press(p: str) -> str:
    p = str(p or "").strip()
    if not p:
        return ""
    low = p.lower().replace("www.", "")
    if re.fullmatch(r"[a-z0-9.\-]+\.[a-z]{2,}", low):
        for dom, name in DOMAIN_PRESS.items():
            if low == dom or low.endswith("." + dom):
                return name
        return low  # 모르는 도메인은 그대로(보여 줄 때는 이름이 아니라 도메인)
    return p


def is_domain(p: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9.\-]+\.[a-z]{2,}", str(p or "")))


def parse_time(s):
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(str(s))
    except Exception:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return dt.astimezone(KST)


def clean_title(t: str) -> str:
    t = TAG_RE.sub(" ", str(t or ""))
    t = re.sub(r"[\"'“”‘’…·ㆍ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def nkey(t: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]+", "", clean_title(t).lower())


def stem(tok: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9]+", tok):
        return tok.lower()
    for j in JOSA:
        if tok.endswith(j) and len(tok) - len(j) >= 2:
            return tok[: -len(j)]
    return tok


def tokens(title: str) -> set:
    out = set()
    for t in re.findall(r"[가-힣]{2,}|[A-Za-z][A-Za-z0-9]{1,}", clean_title(title)):
        s = stem(t)
        if len(s) < 2 or s in STOP:
            continue
        out.add(s)
    return out


def strong(tok: str, ents: set) -> bool:
    return tok in ents or len(tok) >= 3


# ── 1. 항목 모으기 ───────────────────────────────────────────
def collect_items(doc: dict) -> list:
    """today.json → 평평한 항목 목록. 같은 URL·같은 제목은 한 번만."""
    rows, seen = [], {}

    def push(title, url, press, t=None, img=None, w=None, h=None, q=None, section="", issue=None, seed=False):
        title = str(title or "").strip()
        if not title:
            return
        key = url or nkey(title)
        if (key, issue) in seen:
            prev = seen[(key, issue)]  # 같은 기사가 소스(시각 없음)·타임라인(시각 있음)에 겹치면 시각을 버리지 않는다
            if prev["t"] is None and parse_time(t):
                prev["t"] = parse_time(t)
            if not prev["img"] and img:
                prev["img"] = img
            return
        row = {"title": title, "url": url or "", "press": norm_press(press), "t": parse_time(t),
               "img": img or "", "w": w, "h": h, "q": q, "section": section, "issue": issue, "seed": seed}
        seen[(key, issue)] = row
        rows.append(row)

    for i in doc.get("issues") or []:
        iid = i.get("id") or f"rank{i.get('rank')}"
        push(i.get("title"), i.get("url"), i.get("press"), None, i.get("image"),
             i.get("image_w"), i.get("image_h"), None, "", iid, True)
        for s in i.get("sources") or []:
            push(s.get("title"), s.get("url"), s.get("press"), s.get("t") or s.get("time"), s.get("img"),
                 s.get("img_w"), s.get("img_h"), s.get("q"), "", iid, True)
        for s in i.get("timeline") or []:
            push(s.get("title"), s.get("url"), s.get("press"), s.get("t"), s.get("img"),
                 None, None, None, "", iid, True)
        for g in i.get("gallery") or []:  # 이미지 후보(기사 제목 없음)는 사진 풀에만 쓴다
            rows.append({"title": "", "url": g.get("url") or "", "press": norm_press(g.get("press")), "t": None,
                         "img": g.get("img") or "", "w": g.get("img_w"), "h": g.get("img_h"), "q": g.get("q"),
                         "section": "", "issue": iid, "seed": True, "photo_only": True})
    for sec, arr in (doc.get("sections") or {}).items():
        for x in arr or []:
            push(x.get("title"), x.get("url"), x.get("press"), x.get("time"), x.get("img"), section=sec)
    for x in doc.get("more") or []:
        push(x.get("title"), x.get("url"), x.get("press"), x.get("t") or x.get("time"), x.get("img"), section="")
    return rows


# ── 2. 묶기 ──────────────────────────────────────────────────
class G:
    """묶음 작업용 객체."""

    def __init__(self, seed_issue=None):
        self.items = []
        self.seed = seed_issue      # 수집기 이슈 dict(있을 때)
        self.core = set()
        self.ents = set()

    def add(self, it):
        self.items.append(it)

    def toks(self):
        c = {}
        n = 0
        for it in self.items:
            if it.get("photo_only"):
                continue
            n += 1
            for t in tokens(it["title"]):
                c[t] = c.get(t, 0) + 1
        return c, max(n, 1)


def _core_of(g: G) -> set:
    c, n = g.toks()
    need = max(1, math.ceil(n * 0.4))
    core = {t for t, k in c.items() if k >= need}
    if g.seed:
        for w in (g.seed.get("keywords") or []):
            core.add(stem(str(w)))
        for w in (g.seed.get("entities") or []):
            core.add(stem(str(w)))
    return {t for t in core if t not in STOP}


def _near(it, g: G) -> bool:
    if it.get("t"):
        ts = [x["t"] for x in g.items if x.get("t")]
        if ts and min(abs((it["t"] - t).total_seconds()) for t in ts) > WINDOW_HOURS * 3600:
            return False
    return True


def _match(T: set, core: set, ents: set) -> bool:
    inter = T & core
    if len(inter) < 2 or not any(strong(t, ents) for t in inter):
        return False
    sim = len(inter) / max(1, min(len(T), len(core)))
    return (len(inter) >= 3 and sim >= 0.4) or sim >= 0.5


def _item_key(x):
    return x.get('url') or nkey(x.get('title', ''))


def _same_event(a, b):
    # 수집기가 같은 사건을 이슈 2개로 만들면 씨앗 묶음도 2개가 되는데, 기존 코드는
    # 씨앗끼리 비교하지 않아 TOP 1·2위에 같은 사건이 나란히 떴다. 공유 기사(같은
    # URL·제목)나 핵심어 겹침으로 이를 잡는다.
    ka = {_item_key(x) for x in a.items if not x.get('photo_only')}
    kb = {_item_key(x) for x in b.items if not x.get('photo_only')}
    shared = ka & kb
    if shared and (len(shared) >= 2 or len(shared) / max(1, min(len(ka), len(kb))) >= 0.34):
        return True
    inter = a.core & b.core
    ents = a.ents | b.ents
    if sum(1 for t in inter if strong(t, ents)) < 3:
        return False
    if len(inter) / max(1, min(len(a.core), len(b.core))) < 0.4:
        return False
    ta = [x['t'] for x in a.items if x.get('t')]
    tb = [x['t'] for x in b.items if x.get('t')]
    if ta and tb and min(abs((x - y).total_seconds()) for x in ta for y in tb) > WINDOW_HOURS * 3600:
        return False
    return True


def _absorb(dst, src):
    seen, items = {}, []
    for x in dst.items + src.items:
        k = ('photo', x.get('img'), x.get('url')) if x.get('photo_only') else _item_key(x)
        if k in seen:
            for f in ('t', 'img'):
                if not seen[k].get(f) and x.get(f):
                    seen[k][f] = x[f]
            continue
        seen[k] = x
        items.append(x)
    dst.items = items
    dst.ents = dst.ents | src.ents
    if src.seed and not dst.seed:
        dst.seed = dict(src.seed)
    elif src.seed:
        big, small = sorted((dst.seed, src.seed), key=lambda s: (s.get('mentions') or 0, s.get('presses') or 0), reverse=True)
        seed = dict(big)
        for f in ('entities', 'keywords'):
            seed[f] = list(dict.fromkeys(list(big.get(f) or []) + list(small.get(f) or [])))
        # 같은 사건의 중복 집계라 합산하지 않는다. 실제 기사·언론사 수는 합집합으로 다시 센다.
        seed['mentions'] = max(big.get('mentions') or 0, small.get('mentions') or 0)
        seed['presses'] = max(big.get('presses') or 0, small.get('presses') or 0)
        dst.seed = seed
    dst.core = _core_of(dst)


def _merge_duplicate_groups(groups):
    # 같은 사건 묶음을 하나로 합친다(씨앗·일반 모두). 합친 뒤 핵심어가 바뀌어
    # 또 합쳐질 수 있으므로 더 이상 합칠 게 없을 때까지 반복한다.
    groups = list(groups)
    changed = True
    while changed:
        changed = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if _same_event(groups[i], groups[j]):
                    _absorb(groups[i], groups[j])
                    del groups[j]
                    changed = True
                    break
            if changed:
                break
    return groups


def group_items(items: list, issues: list) -> list:
    groups, by_issue = [], {}
    for i in issues:
        iid = i.get("id") or f"rank{i.get('rank')}"
        g = G(i)
        by_issue[iid] = g
        groups.append(g)
    free = []
    for it in items:
        if it.get("seed") and it.get("issue") in by_issue:
            by_issue[it["issue"]].add(it)
        else:
            free.append(it)
    for g in groups:
        g.ents = {stem(str(e)) for e in (g.seed.get("entities") or [])} | {stem(str(w)) for w in (g.seed.get("keywords") or [])[:2]}
        g.core = _core_of(g)

    # 더 가까운 씨앗에 먼저 붙인다
    rest = []
    for it in free:
        T = tokens(it["title"])
        best, bs = None, 0.0
        for g in groups:
            if not g.seed or not _near(it, g):
                continue
            inter = T & g.core
            if _match(T, g.core, g.ents) and len(inter) > bs:
                best, bs = g, len(inter)
        if best:
            best.add(it)
        else:
            rest.append(it)

    # 남은 기사끼리는 시각 순으로 훑으며 묶는다(체인 방지: 묶음의 '핵심어'와 비교)
    rest.sort(key=lambda x: (x["t"] or datetime.min.replace(tzinfo=KST)))
    for it in rest:
        T = tokens(it["title"])
        placed = False
        for g in groups:
            if g.seed or not _near(it, g):
                continue
            if _match(T, g.core, g.ents):
                g.add(it)
                g.core = _core_of(g)
                placed = True
                break
        if not placed:
            g = G()
            g.add(it)
            g.core = {t for t in T}
            groups.append(g)
    return _merge_duplicate_groups([g for g in groups if any(not x.get("photo_only") for x in g.items)])


# ── 3~4. 접기·보도자료 ───────────────────────────────────────
def fold_wire(arts: list) -> tuple:
    """제목이 사실상 같은 기사를 하나로 접는다 → (대표 기사들, 접은 수)."""
    seen, out, folded = {}, [], 0
    for a in arts:
        k = nkey(a["title"])
        if k in seen:
            folded += 1
            seen[k]["also"].append(a["press"])
            continue
        a = dict(a, also=[])
        seen[k] = a
        out.append(a)
    return out, folded


def pairwise_title_sim(arts: list) -> float:
    ts = [tokens(a["title"]) for a in arts[:12]]
    sims = []
    for a in range(len(ts)):
        for b in range(a + 1, len(ts)):
            u = ts[a] | ts[b]
            if u:
                sims.append(len(ts[a] & ts[b]) / len(u))
    return sum(sims) / len(sims) if sims else 0.0


def detect_press_release(arts: list, major: set, fps: dict) -> bool:
    presses = {a["press"] for a in arts if a["press"]}
    if len(presses) < PRESS_RELEASE_MIN_PRESS:
        return False
    major_n = sum(1 for p in presses if p in major)
    if major_n / len(presses) > 0.34:  # 주요 언론이 섞여 있으면 보도자료로 단정하지 않는다
        return False
    sim = pairwise_title_sim(arts)
    imgs = [a["img"] for a in arts if a["img"]]
    same_img = 0
    if len(imgs) >= 3:
        keys = [fps.get(u, u) for u in imgs]
        same_img = max(sum(1 for b in keys if _fp_same(a, b)) for a in keys)
    return sim >= PRESS_RELEASE_TITLE_SIM or same_img >= 3


# ── 5. 사진 ──────────────────────────────────────────────────
def dhash(path_or_img, size=8) -> int:
    """9×8 그레이스케일 차이 해시(64비트). Pillow가 있을 때만 쓴다."""
    from PIL import Image
    im = path_or_img if hasattr(path_or_img, "convert") else Image.open(path_or_img)
    im = im.convert("L").resize((size + 1, size))
    px = list(im.getdata())
    bits = 0
    for r in range(size):
        for c in range(size):
            bits = (bits << 1) | (1 if px[r * (size + 1) + c] > px[r * (size + 1) + c + 1] else 0)
    return bits


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def _fp_same(a, b) -> bool:
    if isinstance(a, int) and isinstance(b, int):
        return hamming(a, b) <= FP_SAME
    return a == b


def load_denylist(path=DENYLIST_PATH) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return {"contains": list(d.get("contains") or []), "fingerprints": [int(x, 16) for x in d.get("fingerprints") or []]}
    except Exception:
        return {"contains": [], "fingerprints": []}


def _title_words(t: str) -> set:
    t = re.sub(r"^\[[^\]]*\]\s*", "", t or "")
    return {w for w in re.findall(r"[0-9A-Za-z가-힣]{2,}", t)}


def _title_overlap(a: str, b: str) -> int:
    wa, wb = _title_words(a), _title_words(b)
    n = 0
    for x in wa:
        if any(x == y or (len(x) >= 3 and len(y) >= 3 and (x.startswith(y) or y.startswith(x))) for y in wb):
            n += 1
    return n


def pick_photos(arts: list, deny: dict, fps: dict, reuse: dict, gid: str, lead: str = "") -> list:
    """묶음 대표 사진 최대 3장. 금지·재사용·슬레이트·중복컷을 뺀다.
    대표 기사 제목과 핵심어가 하나도 겹치지 않는 기사의 사진은 쓰지 않고, 대표 기사 사진을 먼저 둔다."""
    cands = []
    for a in arts:
        u = a.get("img")
        if not u:
            continue
        is_lead = bool(lead) and a.get("title") == lead
        if lead and not is_lead and not a.get("photo_only") and _title_overlap(a.get("title", ""), lead) < 1:
            continue
        if any(s in u for s in deny["contains"]):
            continue
        if len(reuse.get(u, ())) > 1:          # 다른 사건 묶음에서도 쓰인 사진 = 범용 이미지
            continue
        fp = fps.get(u)
        if isinstance(fp, int) and any(hamming(fp, d) <= FP_SAME for d in deny["fingerprints"]):
            continue
        if SLATE_PRESS.search(a.get("press", "")) and re.search(r"속보|\[단독\]", a.get("title", "")) and not a.get("photo_only"):
            continue                          # 방송 속보 자막판이 대표 사진이 되지 않게
        w, h = a.get("w") or 0, a.get("h") or 0
        if w and h and (min(w, h) < 300 or max(w, h) / max(1, min(w, h)) > 3):
            continue
        score = (a.get("q") or 0) + (min(w * h, 1920 * 1080) / (1920 * 1080) * 30 if w and h else 10)
        cands.append((score + (1000 if is_lead else 0), a))
    cands.sort(key=lambda x: -x[0])
    out, kept_fp = [], []
    for _, a in cands:
        fp = fps.get(a["img"])
        if any(a["img"] == o["url"] for o in out):
            continue
        if isinstance(fp, int) and any(isinstance(k, int) and hamming(fp, k) <= FP_SAME for k in kept_fp):
            continue                          # 비슷한 컷은 접는다
        out.append({"url": a["img"], "press": a["press"]})
        if isinstance(fp, int):
            kept_fp.append(fp)
        if len(out) == MAX_PHOTOS:
            break
    return out


# ── 6. 레인·점수 ─────────────────────────────────────────────
def lane_of(g: G, arts: list) -> str:
    if g.seed:
        lane = CATEGORY_LANE.get(str(g.seed.get("category") or ""))
        if lane:
            return lane
    votes = {}
    for a in arts:
        lane = SECTION_LANE.get(a.get("section"))
        if lane:
            votes[lane] = votes.get(lane, 0) + 1
    if votes:
        return sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    text = " ".join(a["title"] for a in arts[:5])
    if any(w in text for w in SOCIETY_WORDS):
        return "society"
    return ""


def score_group(n_press: int, n_art: int, n_major: int, flags: dict, newest_h: float, title: str) -> float:
    s = n_press * 3.0 + min(n_art, 20) * 1.0 + n_major * 2.0 + max(0.0, 12 - newest_h) * 0.5
    if flags.get("press_release"):
        s *= 0.3
    if n_press < 5 and LOW_VALUE.search(title):
        s *= 0.5
    return round(s, 2)


# 인물·기관이 아닌 일반어(동사 활용·추상명사·행정 일반어)는 '같은 주체' 판단에서 뺀다.
FOCUS_STOP = set("""
안에서 끝내고 강렬하게 뒷걸음 재설정 선진입 마인드 가이드라인 경쟁력 글로벌 솔루션 발표회 대기록 사상자 안전대책
공급난 공급망 기술주 공무원 보건의료 건강검진 관광환경 기후영향 기후재난 동시개봉 과감히 굳건한 들고나온 내일이라
시스템 프로그램 서비스 플랫폼 프로젝트 이번주 다음주 지난주 사업 정책 대책 방안 논란 의혹 기자회견 국정감사
""".split())
FOCUS_SUFFIX = re.compile(r"(하게|하고|하며|하는|하다|히|에서|으로|까지|부터|라며|이라|인데|였다|했다|된다|한다|난|계획|기부|지원단|중심도시)$")


def _focus_ok(t: str) -> bool:
    if t in FOCUS_STOP or FOCUS_SUFFIX.search(t):
        return False
    if re.fullmatch(r"[가-힣]{3,}", t) and t.endswith("서"):   # 평창서(=평창에서)처럼 조사가 붙은 지명
        return False
    if re.fullmatch(r"[가-힣]+", t) and not 2 <= len(t) <= 6:
        return False
    return True


def focus_token(arts: list, ents: set) -> str:
    """묶음이 '누구/어디'를 다루는지. 수집기 개체명이 있으면 그것을, 없으면 제목 둘 이상에 나온 짧은 명사만 쓴다."""
    for e in ents:                       # 수집기가 준 순서(중요도순)를 그대로 쓴다
        if e and len(e) >= 2 and _focus_ok(e) and not re.fullmatch(r"[a-z]{1,3}", e):
            return e
    c = {}
    for a in arts[:6]:
        for t in tokens(a["title"]):
            if len(t) >= 2 and _focus_ok(t):
                c[t] = c.get(t, 0) + 1
    c = {t: k for t, k in c.items() if k >= 2}
    if not c:
        return ""
    return sorted(c.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))[0][0]


# ── 조립 ─────────────────────────────────────────────────────
def build_story_groups(doc: dict, major_press=None, fp=None, denylist=None, now=None, extra_photos=None) -> dict:
    major = set(major_press or [])
    deny = denylist if denylist is not None else load_denylist()
    fps = fp or {}
    now = now or parse_time(doc.get("updated")) or datetime.now(KST)

    items = collect_items(doc)
    groups = group_items(items, doc.get("issues") or [])

    # 다른 사건에서도 쓰인 사진 찾기(범용 이미지)
    reuse = {}
    for gi, g in enumerate(groups):
        for it in g.items:
            if it.get("img"):
                reuse.setdefault(it["img"], set()).add(gi)

    out_groups = []
    for gi, g in enumerate(groups):
        arts_all = [x for x in g.items if not x.get("photo_only")]
        arts_all.sort(key=lambda x: (x["t"] or datetime.min.replace(tzinfo=KST)))
        arts, folded = fold_wire(arts_all)
        presses = []
        for a in arts_all:
            if a["press"] and a["press"] not in presses:
                presses.append(a["press"])
        named = [p for p in presses if not is_domain(p)]
        n_press = len(presses)
        if g.seed and g.seed.get("presses"):
            n_press = max(n_press, int(g.seed.get("presses") or 0))
        n_art = len(arts_all)
        if g.seed and g.seed.get("mentions"):
            n_art = max(n_art, int(g.seed.get("mentions") or 0))
        lead = (g.seed or {}).get("title") or max(arts, key=lambda a: (a["press"] in major, -len(a["title"])))["title"]
        lead_art = next((a for a in arts if a["title"] == lead), arts[0])
        flags = {"press_release": detect_press_release(arts_all, major, fps)}
        ts = [a["t"] for a in arts_all if a["t"]]
        newest_h = (now - max(ts)).total_seconds() / 3600 if ts else 24.0
        n_major = sum(1 for p in presses if p in major)
        lane = lane_of(g, arts_all)
        gid = (g.seed or {}).get("id") or "g" + hashlib.sha1(nkey(lead).encode()).hexdigest()[:10]
        photos = pick_photos(arts_all + [x for x in g.items if x.get("photo_only")], deny, fps, reuse, gid, lead)
        if not photos and extra_photos and extra_photos.get(gid):
            ep = extra_photos[gid]                 # story_photos.py가 검색→og:image로 따로 확보한 사진
            if not any(k and k in ep.get("url", "") for k in deny.get("contains", [])):
                photos = [{"url": ep["url"], "press": ep.get("press", "")}]
        ents = [stem(str(e)) for e in ((g.seed or {}).get("entities") or [])]
        out_groups.append({
            "id": gid,
            "title": lead,
            "url": lead_art.get("url", ""),
            "lane": lane,
            "lane_name": LANE_NAME.get(lane, ""),
            "press_count": n_press,
            "article_count": n_art,
            "folded_wire": folded,
            "presses": [{"name": p} for p in (named or presses)[:6]],
            "first": (min(ts).isoformat() if ts else ""),
            "latest": (max(ts).isoformat() if ts else ""),
            # 보도량 추이용: 화제도(article_count)와 같은 묶음 기사들의 시각 전부(대표 8건만으로는 어긋난다)
            "trend_times": [t.isoformat() for t in sorted(ts)],
            "photos": photos,
            "lead": ((g.seed or {}).get("lead") or "")[:200],
            "flags": flags,
            "tracked": False,
            "items": [{"title": a["title"], "url": a["url"], "press": a["press"],
                       "t": a["t"].isoformat() if a["t"] else "", "also": a.get("also", []), "img": a.get("img") or ""}
                      for a in arts[:MAX_ITEMS_OUT]],
            "score": score_group(n_press, n_art, n_major, flags, newest_h, lead),
            "focus": focus_token(arts_all, ents),
            "seed": bool(g.seed),
        })

    # 같은 인물·주체를 다룬 다른 묶음은 '함께 보기'로 잇는다(합치지 않는다)
    by_focus = {}
    for og in out_groups:
        if og["focus"]:
            by_focus.setdefault(og["focus"], []).append(og["id"])
    for og in out_groups:
        og["related"] = [i for i in by_focus.get(og["focus"], []) if i != og["id"]][:3]

    out_groups.sort(key=lambda g: (-g["score"], g["id"]))
    home = select_home(out_groups)
    stats = {
        "input": len([i for i in items if not i.get("photo_only")]),
        "groups": len(out_groups),
        "folded": sum(g["folded_wire"] for g in out_groups),
        "press_release": sum(1 for g in out_groups if g["flags"]["press_release"]),
        "with_photo": sum(1 for g in out_groups if g["photos"]),
    }
    warnings = []
    for lid, name in LANES:
        have = sum(len(x["groups"]) for x in home["lanes"] if x["id"] == lid)
        if 0 < have < PER_LANE_MIN:
            warnings.append(f"레인 ‘{name}’ 묶음 {have}개(최소 {PER_LANE_MIN}개 미달)")
    warnings += quality_warnings(out_groups, home)
    return {"groups": out_groups, "home": home, "stats": stats, "warnings": warnings}


def quality_warnings(groups: list, home: dict) -> list:
    """홈 품질 점검(결정적). 화면에 숫자로 내지 않고 빌드 경고로만 남긴다."""
    by = {g["id"]: g for g in groups}
    shown = [by[i] for ln in home["lanes"] for i in ln["groups"] if i in by]
    if home["hero"] and home["hero"] in by:
        shown.append(by[home["hero"]])
    w = []
    if not home["hero"]:
        w.append("스토리 그룹: 사진 있는 히어로 후보가 없음")
    if shown:
        share = sum(1 for g in shown if g["photos"]) / len(shown)
        if share < 0.5:
            w.append(f"스토리 그룹: 홈 묶음 중 사진 있는 비율 {share:.0%}(50% 미만)")
        pr = sum(1 for g in shown if g["flags"]["press_release"])
        if pr > max(2, len(shown) // 5):
            w.append(f"스토리 그룹: 보도자료 묶음이 홈에 {pr}개 — 분류 점검 필요")
        one = sum(1 for g in shown if g["article_count"] <= 1)
        if one > len(shown) // 3:
            w.append(f"스토리 그룹: 기사 1건짜리 묶음이 홈에 {one}개")
    bad = sorted({g["focus"] for g in shown if g["focus"] and not _focus_ok(g["focus"])})
    if bad:
        w.append("스토리 그룹: 주체로 부적합한 말 " + ", ".join(bad[:5]))
    return w


def home_eligible(g: dict) -> bool:
    """홈 카드 자격: 화제도가 낮고(HOME_MIN_HOT 미만) 썸네일도 없으면 플레이스홀더 카드라 제외한다.

    썸네일은 화면(sgPhotos)이 쓰는 기준과 같다 — 묶음 사진 또는 대표 기사 이미지.
    화제도가 낮아도 썸네일이 있거나, 썸네일이 없어도 화제도가 높으면 남긴다.
    """
    hot = int(g.get("article_count") or 0) + int(g.get("press_count") or 0)
    if hot >= HOME_MIN_HOT:
        return True
    if any(p.get("url") for p in g.get("photos") or []):
        return True
    return any(x.get("img") for x in g.get("items") or [])


def select_home(groups: list, per_lane_min=PER_LANE_MIN, per_lane_max=PER_LANE_MAX, focus_cap=FOCUS_CAP) -> dict:
    """히어로 1개 + 주제 레인. 한 묶음은 홈 어디에서든 한 번만, 같은 인물은 focus_cap번까지."""
    used, focus_n = set(), {}

    def ok(g):
        if g["id"] in used:
            return False
        if not home_eligible(g):
            return False
        f = g["focus"]
        return not (f and focus_n.get(f, 0) >= focus_cap)

    def take(g):
        used.add(g["id"])
        if g["focus"]:
            focus_n[g["focus"]] = focus_n.get(g["focus"], 0) + 1

    hero = next((g for g in groups if g["photos"] and not g["flags"]["press_release"] and ok(g)), None)
    if hero:
        take(hero)
    lanes = []
    for lid, name in LANES:
        pool = [g for g in groups if g["lane"] == lid and g["id"] not in used]
        picks = []
        for g in pool:
            if len(picks) >= per_lane_max:
                break
            if g["flags"]["press_release"] and len(picks) >= 1:
                continue                       # 보도자료는 레인 맨 위를 차지하지 못한다
            if ok(g):
                picks.append(g)
                take(g)
        if picks:
            lanes.append({"id": lid, "name": name, "groups": [g["id"] for g in picks]})
    photo_ids = [g["id"] for g in groups if g["photos"] and g["id"] in used and (not hero or g["id"] != hero["id"])][:6]
    return {"hero": hero["id"] if hero else "", "lanes": lanes, "photos": photo_ids}


if __name__ == "__main__":  # 수동 점검: python3 scripts/v4/story_groups.py path/to/today.json
    import sys
    doc = json.load(open(sys.argv[1], encoding="utf-8"))
    res = build_story_groups(doc)
    print(json.dumps(res["stats"], ensure_ascii=False))
    for g in res["groups"][:15]:
        print(f"{g['score']:6.1f} [{g['lane_name'] or '-'}] {g['press_count']}곳 {g['article_count']}건 "
              f"{'보도자료 ' if g['flags']['press_release'] else ''}사진{len(g['photos'])} · {g['title'][:44]}")
