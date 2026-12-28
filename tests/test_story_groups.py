"""스토리 그룹 검사. 실행: python3 tests/test_story_groups.py (표준 스크립트 방식, test_stance.py와 같음)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "v4"))
import story_groups as S  # noqa: E402

FX = os.path.join(ROOT, "tests", "fixtures")
DOC = json.load(open(os.path.join(FX, "today_story_sample.json"), encoding="utf-8"))
RES = S.build_story_groups(DOC, major_press={"연합뉴스", "KBS", "MBC", "SBS", "조선일보", "한겨레", "경향신문", "중앙일보", "동아일보"})
G = RES["groups"]
byid = {g["id"]: g for g in G}


def boryung():
    return next((g for g in G if "보령" in g["title"] or sum("보령" in i["title"] for i in g["items"]) >= 3), None)


def t_press_release():
    g = boryung()
    return bool(g) and g["flags"]["press_release"] and g["press_count"] >= 5, g and g["press_count"]


def t_press_release_not_on_top():
    for ln in RES["home"]["lanes"]:
        first = byid[ln["groups"][0]]
        if first["flags"]["press_release"]:
            return False, ln["id"]
    return True, ""


def t_hanjunho_related_not_merged():
    seeds = [g for g in G if g["seed"] and "한준호" in g["title"]]
    appoint = [g for g in G if not g["seed"] and sum("임명" in i["title"] and "한준호" in i["title"] for i in g["items"]) >= 2]
    return bool(seeds) and bool(appoint) and seeds[0]["id"] != appoint[0]["id"], (len(seeds), len(appoint))


def t_wire_fold():
    arts = [{"title": "SK하이닉스 일본 공장 추진", "press": "세계일보"}, {"title": "[속보] SK하이닉스 일본 공장 추진", "press": "매일경제"},
            {"title": "삼성 신제품", "press": "연합뉴스"}]
    out, folded = S.fold_wire(arts)
    return folded == 1 and len(out) == 2, (folded, len(out))


def t_home_once():
    ids = [i for ln in RES["home"]["lanes"] for i in ln["groups"]] + ([RES["home"]["hero"]] if RES["home"]["hero"] else [])
    return len(ids) == len(set(ids)), len(ids)


def t_focus_cap():
    cnt = {}
    for ln in RES["home"]["lanes"]:
        for i in ln["groups"]:
            f = byid[i]["focus"]
            if f:
                cnt[f] = cnt.get(f, 0) + 1
    return all(v <= S.FOCUS_CAP for v in cnt.values()), cnt


def t_focus_quality():
    """일반어·활용형이 주체로 잡히지 않고, 대표 인물·기관은 잡힌다."""
    junk = {"과감히", "내일이라", "안에서", "끝내고", "강렬하게", "뒷걸음", "선도마", "평창서", "글로벌"}
    got = {g["focus"] for g in G}
    bad = sorted(got & junk)
    want = {"버핏", "김민석", "한준호", "김어준", "시진핑"}
    miss = sorted(want - got)
    return not bad and not miss, (bad, miss)


def t_focus_cases():
    arts = lambda *ts: [{"title": t} for t in ts]  # noqa: E731
    def t_duplicate_seed_issues_merged():
    # 같은 사건이 수집 이슈 2개로 쪼개져도(TOP 1·2위 중복) 묶음은 하나여야 한다
    shared = [{'press': '한겨레', 'title': '트럼프, 쿠바 드론·미사일 정밀타격', 'url': 'https://example.com/a', 'time': '2026-12-28T10:00:00+09:00'}, {'press': '조선일보', 'title': '트럼프 쿠바 정밀 타격 지시', 'url': 'https://example.com/b', 'time': '2026-12-28T10:05:00+09:00'}]
    doc = {'date': '2026-12-28', 'issues': [
        {'id': 'cuba-a', 'title': '트럼프, 쿠바에 드론·미사일 정밀타격', 'entities': ['트럼프', '쿠바'], 'keywords': ['트럼프', '쿠바', '드론', '미사일', '정밀타격'], 'mentions': 77, 'presses': 37, 'sources': shared + [{'press': '경향신문', 'title': '미군 쿠바 정밀타격', 'url': 'https://example.com/c', 'time': '2026-12-28T10:10:00+09:00'}], 'timeline': [], 'more': []},
        {'id': 'cuba-b', 'title': '트럼프 쿠바 정밀 타격, 드론·미사일 동원', 'entities': ['트럼프', '쿠바'], 'keywords': ['트럼프', '쿠바', '드론', '미사일', '정밀', '타격'], 'mentions': 70, 'presses': 38, 'sources': shared + [{'press': '중앙일보', 'title': '쿠바 타격한 드론과 미사일', 'url': 'https://example.com/d', 'time': '2026-12-28T10:15:00+09:00'}], 'timeline': [], 'more': []},
        {'id': 'other', 'title': '검찰, 압수수색 착수', 'entities': ['검찰'], 'keywords': ['검찰', '압수수색'], 'mentions': 40, 'presses': 20, 'sources': [{'press': '연합뉴스', 'title': '검찰 압수수색 착수', 'url': 'https://example.com/e', 'time': '2026-12-28T11:00:00+09:00'}], 'timeline': [], 'more': []},
    ]}
    groups = S.build_story_groups(doc, major_press={'한겨레', '조선일보'})['groups']
    cuba = [g for g in groups if '쿠바' in g['title']]
    urls = [i['url'] for g in cuba for i in g['items'] if i.get('url')]
    ok = len(cuba) == 1 and len(urls) == len(set(urls)) and cuba[0]['article_count'] == 77
    return ok, [(g['title'], g['article_count'], g['press_count']) for g in groups]


def t_duplicate_seed_issues_merged():
    # 같은 사건이 수집 이슈 2개로 쪼개져도(TOP 1·2위 중복) 묶음은 하나여야 한다
    shared = [{'press': '한겨레', 'title': '트럼프, 쿠바 드론·미사일 정밀타격', 'url': 'https://example.com/a', 'time': '2026-12-28T10:00:00+09:00'}, {'press': '조선일보', 'title': '트럼프 쿠바 정밀 타격 지시', 'url': 'https://example.com/b', 'time': '2026-12-28T10:05:00+09:00'}]
    doc = {'date': '2026-12-28', 'issues': [
        {'id': 'cuba-a', 'title': '트럼프, 쿠바에 드론·미사일 정밀타격', 'entities': ['트럼프', '쿠바'], 'keywords': ['트럼프', '쿠바', '드론', '미사일', '정밀타격'], 'mentions': 77, 'presses': 37, 'sources': shared + [{'press': '경향신문', 'title': '미군 쿠바 정밀타격', 'url': 'https://example.com/c', 'time': '2026-12-28T10:10:00+09:00'}], 'timeline': [], 'more': []},
        {'id': 'cuba-b', 'title': '트럼프 쿠바 정밀 타격, 드론·미사일 동원', 'entities': ['트럼프', '쿠바'], 'keywords': ['트럼프', '쿠바', '드론', '미사일', '정밀', '타격'], 'mentions': 70, 'presses': 38, 'sources': shared + [{'press': '중앙일보', 'title': '쿠바 타격한 드론과 미사일', 'url': 'https://example.com/d', 'time': '2026-12-28T10:15:00+09:00'}], 'timeline': [], 'more': []},
        {'id': 'other', 'title': '검찰, 압수수색 착수', 'entities': ['검찰'], 'keywords': ['검찰', '압수수색'], 'mentions': 40, 'presses': 20, 'sources': [{'press': '연합뉴스', 'title': '검찰 압수수색 착수', 'url': 'https://example.com/e', 'time': '2026-12-28T11:00:00+09:00'}], 'timeline': [], 'more': []},
    ]}
    groups = S.build_story_groups(doc, major_press={'한겨레', '조선일보'})['groups']
    cuba = [g for g in groups if '쿠바' in g['title']]
    urls = [i['url'] for g in cuba for i in g['items'] if i.get('url')]
    ok = len(cuba) == 1 and len(urls) == len(set(urls)) and cuba[0]['article_count'] == 77
    return ok, [(g['title'], g['article_count'], g['press_count']) for g in groups]


def t_duplicate_seed_issues_merged():
    # 같은 사건이 수집 이슈 2개로 쪼개져도(TOP 1·2위 중복) 묶음은 하나여야 한다
    shared = [{'press': '한겨레', 'title': '트럼프, 쿠바 드론·미사일 정밀타격', 'url': 'https://example.com/a', 'time': '2026-12-28T10:00:00+09:00'}, {'press': '조선일보', 'title': '트럼프 쿠바 정밀 타격 지시', 'url': 'https://example.com/b', 'time': '2026-12-28T10:05:00+09:00'}]
    doc = {'date': '2026-12-28', 'issues': [
        {'id': 'cuba-a', 'title': '트럼프, 쿠바에 드론·미사일 정밀타격', 'entities': ['트럼프', '쿠바'], 'keywords': ['트럼프', '쿠바', '드론', '미사일', '정밀타격'], 'mentions': 77, 'presses': 37, 'sources': shared + [{'press': '경향신문', 'title': '미군 쿠바 정밀타격', 'url': 'https://example.com/c', 'time': '2026-12-28T10:10:00+09:00'}], 'timeline': [], 'more': []},
        {'id': 'cuba-b', 'title': '트럼프 쿠바 정밀 타격, 드론·미사일 동원', 'entities': ['트럼프', '쿠바'], 'keywords': ['트럼프', '쿠바', '드론', '미사일', '정밀', '타격'], 'mentions': 70, 'presses': 38, 'sources': shared + [{'press': '중앙일보', 'title': '쿠바 타격한 드론과 미사일', 'url': 'https://example.com/d', 'time': '2026-12-28T10:15:00+09:00'}], 'timeline': [], 'more': []},
        {'id': 'other', 'title': '검찰, 압수수색 착수', 'entities': ['검찰'], 'keywords': ['검찰', '압수수색'], 'mentions': 40, 'presses': 20, 'sources': [{'press': '연합뉴스', 'title': '검찰 압수수색 착수', 'url': 'https://example.com/e', 'time': '2026-12-28T11:00:00+09:00'}], 'timeline': [], 'more': []},
    ]}
    groups = S.build_story_groups(doc, major_press={'한겨레', '조선일보'})['groups']
    cuba = [g for g in groups if '쿠바' in g['title']]
    urls = [i['url'] for g in cuba for i in g['items'] if i.get('url')]
    ok = len(cuba) == 1 and len(urls) == len(set(urls)) and cuba[0]['article_count'] == 77
    return ok, [(g['title'], g['article_count'], g['press_count']) for g in groups]


CASES = [
        (arts("한준호 임명 재가", "한준호 첫 일성"), [], "한준호"),
        (arts("코스피 약세 마감", "코스피 5100선 하회"), [], "코스피"),
        (arts("과감히 도전하는 청년들", "내일이라도 만나자"), [], ""),
        (arts("아무개 사건 발생"), [], ""),                       # 기사 1건만으로는 일반 명사를 주체로 보지 않음
        (arts("무엇이든"), ["평창서", "김어준"], "김어준"),         # 개체명 목록의 활용형은 건너뜀
    ]
    out = [(S.focus_token(a, e), want) for a, e, want in cases]
    return all(g == w for g, w in out), out


def t_photo_pick():
    import story_photos as P
    res = [{"title": "<b>한준호</b> 행안부 장관 임명안 재가", "link": "https://n.news.naver.com/a/1", "originallink": "https://x.co.kr/1"},
           {"title": "코스피 약세 마감", "link": "https://n.news.naver.com/a/2"}]
    hits = P.pick_results("李, 한준호 행정안전부 장관 임명안 재가", res); hit = hits[0] if hits else None
    none = P.pick_results("전혀 다른 사건 제목입니다", res)
    return bool(hit) and hit["link"] == "https://x.co.kr/1" and none == [], (hit and hit["link"], none)  # OG는 네이버가 아닌 언론사 원문 주소로 읽는다


def _jpg():
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (800, 450), (90, 100, 110)).save(b, "JPEG")
    return b.getvalue()


FAKE_IO = {"fetch": lambda u: _jpg(), "put": lambda k, b: False}


def t_photo_store():
    """RULE #74: 방향 보정·2400px 이하·WebP·내용 해시 이름. 같은 사진은 같은 키, 작은 이미지는 거부, 올리지 못하면 원본 주소."""
    import io
    import story_photos as P
    from PIL import Image
    big = Image.new("RGB", (3000, 1500), (120, 130, 140))
    buf = io.BytesIO()
    big.save(buf, "JPEG")
    raw = buf.getvalue()
    puts = {}
    ok = P.store("https://src/a.jpg", fetch=lambda u: raw, put=lambda k, b: puts.setdefault(k, b) is b)
    w = Image.open(io.BytesIO(puts[ok[1]]))
    ok2 = P.store("https://src/b.jpg", fetch=lambda u: raw, put=lambda k, b: True)
    small = io.BytesIO()
    Image.new("RGB", (100, 100)).save(small, "JPEG")
    tiny = P.store("https://src/t.jpg", fetch=lambda u: small.getvalue(), put=lambda k, b: True)
    fail = P.store("https://src/c.jpg", fetch=lambda u: raw, put=lambda k, b: False)
    rot = Image.new("RGB", (400, 200))
    ex = Image.Exif()
    ex[274] = 6                      # 오른쪽으로 90도 → 세로가 되어야 한다
    rb = io.BytesIO()
    rot.save(rb, "JPEG", exif=ex)
    rr = P.store("https://src/r.jpg", fetch=lambda u: rb.getvalue(), put=lambda k, b: puts.setdefault(k, b) is b)
    rw = Image.open(io.BytesIO(puts[rr[1]]))
    good = (ok[2] and ok[0].endswith("/m/" + ok[1]) and w.format == "WEBP" and max(w.size) == 2400
            and ok[1] == ok2[1] and ok[1].startswith("img/story/") and tiny is None
            and fail[0] == "https://src/c.jpg" and fail[2] is False and rw.size[1] > rw.size[0])
    return good, (ok[1][:24], w.size, rw.size, tiny, fail)


def t_photo_run():
    """사진 없는 그룹만 검색 → 맞는 기사의 og 사진을 캐시에 저장하고, 키 없음/한도는 조용히 멈추며, 일반 이미지·금지 사진은 쓰지 않는다."""
    import shutil
    import tempfile
    import story_photos as P
    d = tempfile.mkdtemp()
    try:
        shutil.copy(os.path.join(FX, "today_story_sample.json"), os.path.join(d, "today.json"))
        calls = []

        def search(q):
            calls.append(q)
            return [{"title": q, "link": "https://n.news.naver.com/a/%d" % len(calls), "originallink": "https://example.co.kr/%d" % len(calls)}]
        st = P.run(d, 3, search=search, og=lambda link: "https://img.example.co.kr/p.jpg" if "example.co.kr" in link else None, **FAKE_IO)
        cache = json.load(open(os.path.join(d, "story_photos.json")))
        n_calls = len(calls)
        st2 = P.run(d, 3, search=lambda q: None, og=lambda link: None, fetch=lambda u: _jpg(), put=lambda k, b: True)   # 이번엔 R2 업로드 성공
        cache2 = json.load(open(os.path.join(d, "story_photos.json")))
        retried = st2["retried"] == 3 and st2["uploaded"] == 3 and all(v["r2"] and "/m/img/story/" in v["url"] for v in cache2["ok"].values())
        st3 = P.run(d, 2, search=search, og=lambda link: ("https://img.example.co.kr/" + "4cdc" + "/slate.jpg") if "example.co.kr" in link else None, deny={"contains": ["/4cdc/"], "fingerprints": []}, **FAKE_IO)
        return (st["tried"] == 3 and st["ok"] == 3 and len(cache["ok"]) == 3 and n_calls == 3 and retried and st["uploaded"] == 0
                and st2["stopped"] == "search" and st3["no_image"] == 2
                and not any("/4cdc/" in v["url"] for v in json.load(open(os.path.join(d, "story_photos.json")))["ok"].values())), (st, st2, st3)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_photo_merge():
    """캐시 사진은 사진 없는 그룹에만 붙고, 금지 목록 사진은 붙지 않는다."""
    base = S.build_story_groups(DOC)
    target = next(g for g in base["groups"] if not g["photos"])
    ep = {target["id"]: {"url": "https://img.example.co.kr/ok.jpg", "press": "예시"}}
    r = S.build_story_groups(DOC, extra_photos=ep)
    got = next(g for g in r["groups"] if g["id"] == target["id"])
    bad = S.build_story_groups(DOC, extra_photos={target["id"]: {"url": "https://x/43284994e5d1e195.jpg"}})
    gb = next(g for g in bad["groups"] if g["id"] == target["id"])
    withp = next(g for g in base["groups"] if g["photos"])
    keep = next(g for g in r["groups"] if g["id"] == withp["id"])
    return got["photos"] and got["photos"][0]["url"].endswith("ok.jpg") and not gb["photos"] and keep["photos"] == withp["photos"], ""


def t_quality_gate():
    ok = S.quality_warnings(G, RES["home"])
    fake = [{"id": "a", "photos": [], "flags": {"press_release": True}, "article_count": 1, "focus": "안에서"}] * 1
    w = S.quality_warnings(fake, {"hero": "", "lanes": [{"id": "x", "name": "x", "groups": ["a"]}]})
    joined = " ".join(w)
    return all(k in joined for k in ("히어로", "사진 있는 비율", "주체로 부적합")), (len(ok), w)


def t_lane_max():
    return all(len(ln["groups"]) <= S.PER_LANE_MAX for ln in RES["home"]["lanes"]), ""


def t_slate_denied():
    deny = S.load_denylist()
    fp = S.dhash(os.path.join(FX, "img_slate.png"))
    return any(S._fp_same(fp, d) for d in deny.get("fingerprints", [])), ""


def t_dhash():
    a, b, o = (S.dhash(os.path.join(FX, f"img_{n}.png")) for n in ("boryung_a", "boryung_b", "other"))
    return S.hamming(a, b) <= S.FP_SAME and S.hamming(a, o) > S.FP_SAME, (S.hamming(a, b), S.hamming(a, o))


def t_no_slate_photo():
    deny = S.load_denylist()
    bad = [p for g in G for p in g["photos"] if any(k in json.dumps(p) for k in deny.get("contains", []))]
    return not bad, len(bad)


def t_home_low_hot_no_thumb():
    def grp(i, arts, presses, photos, items=None):
        return {"id": i, "lane": S.LANES[0][0], "focus": "", "flags": {"press_release": False},
                "article_count": arts, "press_count": presses, "photos": photos, "items": items or []}
    groups = [
        grp("hero", 10, 5, [{"url": "h.jpg"}]),
        grp("low-no-thumb", 1, 1, []),                 # 화제도 2, 썸네일 없음 -> 홈 제외
        grp("low-thumb", 1, 1, [{"url": "a.jpg"}]),      # 낮아도 썸네일 있으면 유지
        grp("low-item-img", 2, 1, [], [{"img": "b.jpg"}]),  # 대표 기사 이미지도 썸네일
        grp("hot-no-thumb", 3, 1, []),                 # 화제도 4면 썸네일 없어도 유지
    ]
    home = S.select_home(groups)
    ids = [i for ln in home["lanes"] for i in ln["groups"]]
    return home["hero"] == "hero" and ids == ["low-thumb", "low-item-img", "hot-no-thumb"], (home, ids)


def t_trend_times():
    doc = {"issues": [{"id": "i1", "title": "사건 제목", "url": "https://example.com/a", "press": "연합뉴스",
                       "sources": [{"title": "사건 제목", "url": "https://example.com/a", "press": "연합뉴스"},
                                   {"title": "사건 후속", "url": "https://example.com/b", "press": "KBS", "t": "2026-12-17T08:10:00+09:00"}],
                       "timeline": [{"title": "사건 제목", "url": "https://example.com/a", "press": "연합뉴스", "t": "2026-12-17T07:30:00+09:00"}]}],
           "more": [{"title": "사건 반응", "url": "https://example.com/c", "press": "MBC", "time": "2026-12-17T08:31:00+09:00"}]}
    rows = S.collect_items(doc)
    by_url = {r["url"]: r for r in rows if r["url"]}
    ok = all(by_url[u]["t"] is not None for u in ("https://example.com/a", "https://example.com/b", "https://example.com/c"))
    ok = ok and all(isinstance(g.get("trend_times"), list) for g in G)
    ok = ok and any(g["trend_times"] for g in G)
    return ok, [str(by_url[u]["t"]) for u in sorted(by_url)]


def t_duplicate_seed_issues_merged():
    # 같은 사건이 수집 이슈 2개로 쪼개져도(TOP 1·2위 중복) 묶음은 하나여야 한다
    shared = [{'press': '한겨레', 'title': '트럼프, 쿠바 드론·미사일 정밀타격', 'url': 'https://example.com/a', 'time': '2026-12-28T10:00:00+09:00'}, {'press': '조선일보', 'title': '트럼프 쿠바 정밀 타격 지시', 'url': 'https://example.com/b', 'time': '2026-12-28T10:05:00+09:00'}]
    doc = {'date': '2026-12-28', 'issues': [
        {'id': 'cuba-a', 'title': '트럼프, 쿠바에 드론·미사일 정밀타격', 'entities': ['트럼프', '쿠바'], 'keywords': ['트럼프', '쿠바', '드론', '미사일', '정밀타격'], 'mentions': 77, 'presses': 37, 'sources': shared + [{'press': '경향신문', 'title': '미군 쿠바 정밀타격', 'url': 'https://example.com/c', 'time': '2026-12-28T10:10:00+09:00'}], 'timeline': [], 'more': []},
        {'id': 'cuba-b', 'title': '트럼프 쿠바 정밀 타격, 드론·미사일 동원', 'entities': ['트럼프', '쿠바'], 'keywords': ['트럼프', '쿠바', '드론', '미사일', '정밀', '타격'], 'mentions': 70, 'presses': 38, 'sources': shared + [{'press': '중앙일보', 'title': '쿠바 타격한 드론과 미사일', 'url': 'https://example.com/d', 'time': '2026-12-28T10:15:00+09:00'}], 'timeline': [], 'more': []},
        {'id': 'other', 'title': '검찰, 압수수색 착수', 'entities': ['검찰'], 'keywords': ['검찰', '압수수색'], 'mentions': 40, 'presses': 20, 'sources': [{'press': '연합뉴스', 'title': '검찰 압수수색 착수', 'url': 'https://example.com/e', 'time': '2026-12-28T11:00:00+09:00'}], 'timeline': [], 'more': []},
    ]}
    groups = S.build_story_groups(doc, major_press={'한겨레', '조선일보'})['groups']
    cuba = [g for g in groups if '쿠바' in g['title']]
    urls = [i['url'] for g in cuba for i in g['items'] if i.get('url')]
    ok = len(cuba) == 1 and len(urls) == len(set(urls)) and cuba[0]['article_count'] == 77
    return ok, [(g['title'], g['article_count'], g['press_count']) for g in groups]


CASES = [
    ("보도자료: 보령·건국대 8건이 한 묶음이고 보도자료로 표시", t_press_release),
    ("보도자료는 레인 맨 위에 오르지 못함", t_press_release_not_on_top),
    ("한준호 임명 보도는 TOP1 묶음과 합치지 않음(함께 보기)", t_hanjunho_related_not_merged),
    ("제목이 같은 기사는 접힘(말머리 무시)", t_wire_fold),
    ("한 묶음은 홈에서 한 번만", t_home_once),
    ("같은 주체는 홈에 FOCUS_CAP번까지", t_focus_cap),
    ("주체: 일반어·활용형 제외, 대표 인물·기관 유지", t_focus_quality),
    ("주체 추출 단위 사례", t_focus_cases),
    ("사진: 검색 결과 중 제목이 닮은 기사만 고름", t_photo_pick),
    ("사진 저장: 방향·2400px·WebP·SHA-256 이름·실패 시 원본", t_photo_store),
    ("사진: 사진 없는 그룹만 검색·캐시, 한도는 조용히 멈춤", t_photo_run),
    ("사진: 캐시 사진은 빈 그룹에만, 금지 사진 제외", t_photo_merge),
    ("품질 점검: 히어로·사진 비율·부적합 주체 경고", t_quality_gate),
    ("레인당 PER_LANE_MAX 이하", t_lane_max),
    ("홈: 화제도 낮고 썸네일 없는 묶음은 제외, 썸네일 있거나 화제도 높으면 유지", t_home_low_hot_no_thumb),
    ("속보 슬레이트 사진은 금지 목록과 일치", t_slate_denied),
    ("이미지 지문: 같은 컷은 가깝고 다른 컷은 멂", t_dhash),
    ("금지 목록 사진이 묶음 사진에 없음", t_no_slate_photo), ("추이 시각 보존", t_trend_times),
    ('같은 사건 중복 이슈는 한 묶음으로 병합(TOP 중복 방지)', t_duplicate_seed_issues_merged),
]


def main():
    bad = 0
    for name, fn in CASES:
        try:
            ok, info = fn()
        except Exception as e:  # noqa: BLE001
            ok, info = False, repr(e)
        print(("PASS" if ok else "FAIL"), "-", name, f"({info})" if info != "" else "")
        bad += 0 if ok else 1
    print(f"{len(CASES) - bad}/{len(CASES)} 통과")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
