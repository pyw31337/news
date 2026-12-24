"""사진이 없는 스토리 그룹에 대표 사진을 붙인다 — 허용된 경로만 쓴다.

경로: ① 네이버 뉴스 검색 API(이미 쓰는 키·월 한도 공유)로 그룹 제목을 검색 → ② 제목이 충분히 닮은 기사의 주소를
얻고 → ③ 그 기사 페이지의 og:image(공개 링크 미리보기 메타)를 읽는다. 페이지 읽기는 scripts/og_backfill.py의
robots.txt 준수·같은 사이트 1.5초 간격 규칙을 그대로 쓴다. Google News 중계 주소를 풀어 쓰지 않는다.

저장(뉴스 썸네일 서빙본 예외, RULE #74 예외·2026-12-24 승인): 받은 사진은 EXIF 방향을 바로잡고 긴 변 720px·WebP 품질 82·200KB 상한으로 줄여, 내용 SHA-256 이름
(img/story/<앞2자>/<sha256>.webp)으로 R2에 올린다(scripts/media_r2.put, GitHub Actions OIDC). 같은 사진은 같은 이름이라 중복되지 않는다.
화면은 R2 주소(<워커>/m/<키>)를 쓰고, 올리지 못한 사진은 원본 주소로 임시 표시했다가 다음 회차에 다시 올린다.

로컬 우선: 결과는 data/story_photos.json에 먼저 저장하고(성공 ok, 실패 skip은 1일 뒤 재시도(구버전 skip 기록은 버리고 즉시 재시도)), 화면 빌드는 이 파일만 읽는다.
한도: 실행당 STORY_PHOTO_BUDGET건(기본 120, 홈 밖 묶음까지 전부·가장 많이 보도된 묶음 먼저)·네이버 일/월 상한(data/db/naver_usage.json 공유). 한도·오류는 조용히 멈추고 다음 회차에 이어간다.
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
import story_groups as S; from img_spec import MAX_SIDE as SPEC_MAX_SIDE, QUALITY as SPEC_QUALITY, encode_webp  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
BASE = "https://naverapihub.apigw.ntruss.com/search/v1/"
MIN_SIM = 0.5            # 그룹 제목과 검색 결과 제목의 어휘 겹침(자카드) 하한
SKIP_DAYS = 1; SEARCH_DISPLAY = 30; OG_TRIES = 6  # 실패 재시도 1일·검색 후보·원문 og 시도 확대
CLEAN = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()  # noqa: E731


def title_sim(a: str, b: str) -> float:
    ta, tb = S.tokens(a), S.tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def pick_results(group_title: str, results: list):
    """같은 사건으로 보이는 검색 결과를 순위대로(MIN_SIM 이상). OG는 언론사 원문(originallink)에서 읽는다 — 네이버 기사 페이지는 robots.txt가 전면 차단이라 og:image를 읽을 수 없어, 네이버 주소를 우선하면 거의 전부 실패했다."""
    ranked = []
    for r in results or []:
        t = CLEAN(r.get("title"))
        origin = r.get("originallink") or ""; link = origin or r.get("link") or ""
        if not link.startswith("http"):
            continue
        sc = title_sim(group_title, t); score = sc + (0.02 if origin and "naver.com" not in origin else -0.02 if "naver.com" in link else 0)
        if sc >= MIN_SIM:
            ranked.append((score, {"title": t, "link": link, "origin": origin or link}))
    ranked.sort(key=lambda x: -x[0]); return [h for _, h in ranked]


def naver_search(query: str, usage_path="data/db/naver_usage.json", n=SEARCH_DISPLAY):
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


MAX_SIDE, QUALITY, MAX_BYTES = SPEC_MAX_SIDE, SPEC_QUALITY, 8 * 1024 * 1024  # MAX_BYTES는 원본 내려받기 상한


def to_webp(blob: bytes):
    """방향 보정 → 서빙본 규격(긴 변 720px·q82·200KB 상한, 초과 시 단계 하향). 너무 작은 이미지(아이콘·로고)는 거부한다."""
    import io
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(blob)) as im:
        im.load()
        im = ImageOps.exif_transpose(im).convert("RGB")
    if min(im.size) < 200:
        raise ValueError("small")
    return encode_webp(im, method=6)
    # (encode_webp가 긴 변·품질·용량 상한을 적용)
    #
    #


def blob_key(webp_bytes: bytes) -> str:
    import hashlib
    h = hashlib.sha256(webp_bytes).hexdigest()
    return "img/story/%s/%s.webp" % (h[:2], h)


def fetch_image(url: str):
    import og_backfill
    try:
        if not og_backfill.allowed(url):
            return None
        body, _ = og_backfill.get(url, MAX_BYTES)
        return body
    except Exception:
        return None


def default_put(key: str, body: bytes) -> bool:
    """GitHub Actions(OIDC)에서만 올린다. 그 밖(로컬·키 없음)은 False — 원본 주소로 임시 표시된다."""
    if not (os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL") and os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")):
        return False
    try:
        import media_r2
        return bool(media_r2.put(key, body))
    except BaseException:  # media_r2.token()이 SystemExit를 낼 수 있다
        return False


def r2_url(key: str) -> str:
    return os.environ.get("NB_WORKER", "https://newsboard-sync.pyw213.workers.dev") + "/m/" + key


def store(src_url: str, fetch=fetch_image, encode=to_webp, put=default_put):
    """원본 사진 → 표준 WebP → R2. (화면용 주소, 키 또는 '', 올림 여부). 받기·변환 실패는 None."""
    from image_hires import upgrade_candidates
    body = size = None
    for cand in upgrade_candidates(src_url):  # 원본·큰 후보부터, 실패하면 원래 주소
        raw = fetch(cand)
        if not raw:
            continue
        try:
            got, got_size = encode(raw)
        except Exception:
            continue
        if not size or max(got_size) > max(size):
            body, size = got, got_size
        if max(size) >= MAX_SIDE:
            break
    if not body:
        return None
    key = blob_key(body)
    if put(key, body):
        return r2_url(key), key, True
    return src_url, key, False


def load_cache(path):
    try:
        c = json.load(open(path, encoding="utf-8"))
    except Exception:
        c = {}
    c.setdefault("ok", {})
    c.setdefault("skip", {}); c.update(skip={}, v=3) if c.get("v") != 3 else None  # 수집 범위를 넓힌 뒤라 옛 실패 기록은 버리고 다시 시도한다
    return c


def target_order(groups, home):
    home_ids = ([home.get("hero")] if home.get("hero") else []) + [i for ln in home.get("lanes") or [] for i in ln.get("groups") or []]
    byid = {g["id"]: g for g in groups}
    rank = lambda g: (-(g.get("article_count") or len(g.get("items") or [])), -(g.get("press_count") or len(g.get("presses") or [])), -(g.get("score") or 0))
    order, seen = [], set()
    push = lambda gid: (seen.add(gid), order.append(gid)) if gid in byid and gid not in seen else None
    if groups: push(min(groups, key=rank)["id"])  # 가장 많이 보도된 기사 모음 먼저
    for gid in sorted((i for i in home_ids if i in byid), key=lambda i: rank(byid[i])): push(gid)
    for g in sorted(groups, key=rank): push(g["id"])
    return order


def run(data_dir, budget, search=naver_search, og=page_image, today=None, deny=None, fetch=fetch_image, encode=to_webp, put=default_put):
    today = today or dt.datetime.now(KST).date()
    deny = deny if deny is not None else S.load_denylist()
    doc = json.load(open(os.path.join(data_dir, "today.json"), encoding="utf-8"))
    res = S.build_story_groups(doc, denylist=deny)     # extra_photos 없이: 사진 없는 그룹을 찾는다
    byid = {g["id"]: g for g in res["groups"]}
    order = target_order(res["groups"], res["home"])
    path = os.path.join(data_dir, "story_photos.json")
    cache = load_cache(path)
    stat = {"tried": 0, "ok": 0, "no_match": 0, "no_image": 0, "uploaded": 0, "retried": 0, "skipped": 0, "stopped": ""}
    # 지난 회차에 올리지 못한 사진부터 다시 올린다(검색 호출 없음).
    for gid, e in list(cache["ok"].items()):
        if e.get("r2") or not e.get("src") or stat["retried"] >= budget:
            continue
        stat["retried"] += 1
        got = store(e["src"], fetch, encode, put)
        if got and got[2]:
            e.update({"url": got[0], "key": got[1], "r2": True})
            stat["uploaded"] += 1
    for gid in order:
        g = byid.get(gid)
        if not g or g["photos"] or gid in cache["ok"]:
            continue
        last = cache["skip"].get(gid)
        if last and (today - dt.date.fromisoformat(last)).days < SKIP_DAYS:
            stat["skipped"] += 1
            continue
        if stat["tried"] >= budget:
            stat["stopped"] = "budget"
            break
        stat["tried"] += 1; json.dump(cache, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))  # 시간 초과로 끊겨도 앞 그룹 결과는 남긴다
        img = None; own = {x.get("url"): x.get("press") or "" for x in (g.get("items") or [])}; own.setdefault(g.get("url"), ""); hit = next(({"title": g["title"], "link": u, "origin": u, "press": pr} for u, pr in own.items() if u and "news.google.com" not in u and "naver.com" not in u and (img := og(u))), None); img = img if hit else None; queries = [g["title"]] + [x["title"] for x in g.get("items") or [] if x.get("title") and x["title"] != g["title"]]; queries = queries[:3]; hits = []; seen_links = set()  # 그룹·기사 제목으로 검색 범위를 넓힌다
        for q in ([] if img else queries):
            results = search(q)
            if results is None:
                stat["stopped"] = "search"; break
            new = [c for c in pick_results(q, results) if c["link"] not in seen_links]
            seen_links.update(c["link"] for c in new); hits += new
            cand_hit = next((cand for cand in new[:OG_TRIES] if (img := og(cand["link"]))), None)
            if img:
                hit = cand_hit; break
        hit = hit or (hits[0] if hits else None)
        if stat["stopped"] == "search" and not img:
            break
        
        if img and any(k and k in img for k in deny.get("contains", [])):
            img = None
        if img:
            press = hit.get("press") or S.norm_press(urllib.parse.urlsplit(hit["origin"] or hit["link"]).netloc)
            got = store(img, fetch, encode, put)
            if got:
                cache["ok"][gid] = {"url": got[0], "src": img, "key": got[1], "r2": got[2], "press": press,
                                    "link": hit["link"], "title": hit["title"], "at": str(today)}
                stat["ok"] += 1
                stat["uploaded"] += 1 if got[2] else 0
            else:
                cache["skip"][gid] = str(today)
                stat["no_image"] += 1
        else:
            cache["skip"][gid] = str(today)
            stat["no_match" if not hit else "no_image"] += 1
    json.dump(cache, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return stat


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--max", type=int, default=int(os.environ.get("STORY_PHOTO_BUDGET") or 120))
    a = ap.parse_args()
    print("[story_photos]", json.dumps(run(a.data, a.max), ensure_ascii=False))
