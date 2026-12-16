"""추적·일정 카드에 쓰는 인물 사진을 빌드 때 우리 사이트(`img/person/*.webp`)로 내려받는다.

- 외부 사진 주소(위키미디어 Special:FilePath 등)를 화면에서 바로 부르면 브라우저에 따라 막히거나 느려서
  카드가 비는 일이 있었다. 사이트 안에 정방향 WebP로 두면 항상 뜬다(RULE #74).
- 대상: 추적 사건·앞으로 일정·같은 곳 다른 보도의 주체 이름. entity_media에 주소가 있으면 그걸, 없으면 위키백과 대표 사진을 찾는다.
- 네트워크가 실패하면 조용히 건너뛴다(화면은 일러스트로 대체). 외부에 쓰는 일은 없다.
"""
import hashlib, io, json, os, re, time, urllib.error, urllib.parse, urllib.request

UA = "LetsNewsBuild/1.0 (public portrait fetch for news site)"
EN_ALIAS = {"최태원": "Chey Tae-won"}


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for wait in (0, 3, 8):                    # 429(요청 과다)면 잠깐 쉬었다 다시
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as ex:
            if ex.code != 429:
                raise
    raise RuntimeError("429")


def _wiki_thumb(name):
    """ko 위키백과 → (별칭이 있으면) en 위키백과 순으로 대표 사진 주소를 찾는다."""
    for lang, title in (("ko", name), ("en", EN_ALIAS.get(name))):
        if not title:
            continue
        api = "https://%s.wikipedia.org/w/api.php?action=query&prop=pageimages&format=json&pithumbsize=600&redirects=1&titles=%s" % (
            lang, urllib.parse.quote(title))
        try:
            j = json.loads(_get(api))
            for p in (j.get("query", {}).get("pages") or {}).values():
                src = (p.get("thumbnail") or {}).get("source")
                if src and (lang == "en" or p.get("title") == title):   # 동명이인 문서는 쓰지 않는다
                    return src
        except Exception:
            pass
    return ""


def _to_webp(raw):
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(raw))
    im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((600, 600))
    out = io.BytesIO()
    im.save(out, "WEBP", quality=85, method=4)
    return out.getvalue()


def candidate_names(v4, known):
    """추적·일정·대조 카드의 제목에서 인물 이름을 뽑는다(known = entity_media 인물 이름 집합)."""
    main = [c.get("title", "") for c in (v4.get("tracked") or {}).get("cases", [])]
    main += [u.get("title", "") for u in v4.get("upcoming", [])]
    titles = main + [x.get("subject", "") for x in v4.get("storylines", []) if x.get("subject_type") == "person"]
    names = []
    for t in titles:
        t = str(t)
        hit = [k for k in known if len(k) >= 2 and k in t]
        if hit:
            nm = max(hit, key=len)
        else:
            m = re.match(r"^([가-힣]{3,4})(?:\s|$)", t) if t in main else None
            nm = m.group(1) if m else ""
        if nm and nm not in names:
            names.append(nm)
    return names


def build(site, v4, media):
    """media: {이름: 외부주소}. 반환: {이름: 사이트 안 상대 경로}"""
    names = candidate_names(v4, set(media))
    out_dir = os.path.join(site, "img", "person")
    os.makedirs(out_dir, exist_ok=True)
    got = {}
    for nm in names:
        try:
            src = media.get(nm) or _wiki_thumb(nm)
            if src and not src.startswith("http"):
                continue                      # 이미 사이트 안에 있는 사진(data/pol/photos 등)은 그대로 쓴다
            if not src:
                continue
            webp = _to_webp(_get(src))
            fn = hashlib.sha1(nm.encode("utf-8")).hexdigest()[:12] + ".webp"
            with open(os.path.join(out_dir, fn), "wb") as f:
                f.write(webp)
            got[nm] = "img/person/" + fn
        except Exception as ex:
            print("  [person] %s 건너뜀: %s" % (nm, str(ex)[:60]))
        time.sleep(0.3)
    print("  [person] 인물 사진 %d/%d명 내려받음" % (len(got), len(names)))
    return got
