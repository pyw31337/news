"""사진이 없는 스토리 그룹에 대표 사진을 붙인다 — 허용된 경로만 쓴다.

경로: ① 네이버 뉴스 검색 API(이미 쓰는 키·월 한도 공유)로 그룹 제목을 검색 → ② 제목이 충분히 닮은 기사의 주소를
얻고 → ③ 그 기사 페이지의 og:image(공개 링크 미리보기 메타)를 읽는다. 페이지 읽기는 scripts/og_backfill.py의
robots.txt 준수·같은 사이트 1.5초 간격 규칙을 그대로 쓴다. Google News 중계 주소를 풀어 쓰지 않는다.

로컬 우선: 결과는 data/story_photos.json에 먼저 저장하고(성공 ok, 실패 skip은 7일 뒤 재시도), 화면 빌드는 이 파일만 읽는다.
한도: 실행당 STORY_PHOTO_BUDGET건(기본 8)·네이버 일/월 상한(data/db/naver_usage.json 공유). 한도·오류는 조용히 멈추고 다음 회차에 이어간다.
LLM 없음. 사용: python3 scripts/v4/story_photos.py data [--max N]"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import story_groups as S  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
BASE = "https://naverapihub.apigw.ntruss.com/search/v1/"
MIN_SIM = 0.5            # 그룹 제목과 검색 결과 제목의 어휘 겹침(자카드) 하한
SKIP_DAYS = 7
CLEAN = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()  # noqa: E731


def title_sim(a: str, b: str) -> float:
    ta, tb = S.tokens(a), S.tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def pick_result(group_title: str, results: list):
    """검색 결과 중 같은 사건으로 보이는 기사 하나(제목이 가장 닮은 것, MIN_SIM 이상). 네이버 주소 우선."""
    best, bs = None, 0.0
    for r in results or []:
        t = CLEAN(r.get("title"))
        link = r.get("link") or r.get("originallink") or ""
        if not link.startswith("http"):
            continue
        sc = title_sim(group_title, t) + (0.01 if "naver.com" in link else 0)
        if sc > bs:
            best, bs = {"title": t, "link": link, "origin": r.get("originallink") or ""}, sc
    return best if best and title_sim(group_title, best["title"]) >= MIN_SIM else None


def naver_search(query: str, usage_path="data/db/naver_usage.json", n=10):
    """네이버 뉴스 검색. 키·한도가 없으면 None(조용히 건너뜀). 사용량은 naver.py와 같은 파일에 더한다."""
    cid, sec = os.environ.get("NAVER_CLIENT_ID", ""), os.environ.get("NAVER_CLIENT_SECRET", "")
    if not (cid and sec):
        return None
    now = dt.datetime.now(KST)
    m, d = now.strftime("%Y-%m"), now.strftime("%Y-%m-%d")
    try:
        use = json.load(open(usage_path))
    except Exception:
        use = {}
    use.setdefault("month", {})
    use.setdefault("day", {})
    month_cap = min(int(os.environ.get("NAVER_MONTH_CAP") or 280000), 299000)
    day_cap = int(os.environ.get("NAVER_DAY_CAP") or 9000)
    if use["month"].get(m, 0) >= month_cap or use["day"].get(d, 0) >= day_cap:
        return None
    use["month"][m] = use["month"].get(m, 0) + 1
    use["day"][d] = use["day"].get(d, 0) + 1
    os.makedirs(os.path.dirname(usage_path), exist_ok=True)
    json.dump(use, open(usage_path, "w"))
    url = BASE + "news?" + urllib.parse.urlencode({"query": query[:60], "display": n, "sort": "sim"})
    req = urllib.request.Request(url, headers={"X-NCP-APIGW-API-KEY-ID": cid, "X-NCP-APIGW-API-KEY": sec})
    try:
        return json.load(urllib.request.urlopen(req, timeout=15)).get("items") or []
    except Exception:
        return None


def page_image(link: str):
    import og_backfill  # scripts/og_backfill.py — robots.txt·호스트별 간격 규칙 포함
    try:
        img, why, _ = og_backfill.og_image(link)
    except Exception:
        return None
    return img


def load_cache(path):
    try:
        c = json.load(open(path, encoding="utf-8"))
    except Exception:
        c = {}
    c.setdefault("ok", {})
    c.setdefault("skip", {})
    return c


def run(data_dir, budget, search=naver_search, og=page_image, today=None, deny=None):
    today = today or dt.datetime.now(KST).date()
    deny = deny if deny is not None else S.load_denylist()
    doc = json.load(open(os.path.join(data_dir, "today.json"), encoding="utf-8"))
    res = S.build_story_groups(doc, denylist=deny)     # extra_photos 없이: 사진 없는 그룹을 찾는다
    byid = {g["id"]: g for g in res["groups"]}
    order = ([res["home"]["hero"]] if res["home"]["hero"] else []) + [i for ln in res["home"]["lanes"] for i in ln["groups"]]
    path = os.path.join(data_dir, "story_photos.json")
    cache = load_cache(path)
    stat = {"tried": 0, "ok": 0, "no_match": 0, "no_image": 0, "stopped": ""}
    for gid in order:
        g = byid.get(gid)
        if not g or g["photos"] or gid in cache["ok"]:
            continue
        last = cache["skip"].get(gid)
        if last and (today - dt.date.fromisoformat(last)).days < SKIP_DAYS:
            continue
        if stat["tried"] >= budget:
            stat["stopped"] = "budget"
            break
        stat["tried"] += 1
        results = search(g["title"])
        if results is None:
            stat["stopped"] = "search"      # 키 없음·한도·네트워크 오류 — 조용히 멈추고 다음 회차에
            break
        hit = pick_result(g["title"], results)
        img = og(hit["link"]) if hit else None
        if img and any(k and k in img for k in deny.get("contains", [])):
            img = None
        if img:
            press = S.norm_press(urllib.parse.urlsplit(hit["origin"] or hit["link"]).netloc)
            cache["ok"][gid] = {"url": img, "press": press, "link": hit["link"], "title": hit["title"], "at": str(today)}
            stat["ok"] += 1
        else:
            cache["skip"][gid] = str(today)
            stat["no_match" if not hit else "no_image"] += 1
    json.dump(cache, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return stat


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--max", type=int, default=int(os.environ.get("STORY_PHOTO_BUDGET") or 8))
    a = ap.parse_args()
    print("[story_photos]", json.dumps(run(a.data, a.max), ensure_ascii=False))
