"""보도사진 고해상도 후보 고르기.

썸네일 주소만 주어져도 원본·큰 후보를 먼저 시도할 수 있게 후보 목록을 만든다.
후보가 실패하면 원래 주소로 돌아가므로, 호출 쪽은 후보를 차례로 받아
실제로 가장 큰 이미지를 고르면 된다. 네트워크는 쓰지 않는다.
"""
import html
import re
import urllib.parse

_BAD = re.compile(r"logo|icon|sprite|blank|noimage|no_image|default|avatar|favicon|badge|button", re.I)
_SIZE_PARAMS = {"type", "w", "h", "width", "height", "resize", "fit", "crop", "quality", "q",
                "thumb", "thumbnail", "imwidth", "imheight", "maxwidth", "maxheight"}
_SIZE_VALUE = re.compile(r"^(?:\d+|\d+x\d+|w\d+|nf\d+_\d+|crop|fit|cover|contain|thumb(?:nail)?)$", re.I)
_UNWRAP_KEYS = {"fname", "src", "u", "url", "imgurl", "imageurl", "original"}
_THUMB_HOSTS = ("daumcdn", "kakaocdn", "pstatic")


def _dedupe(urls):
    return list(dict.fromkeys(u for u in urls if u))


def upgrade_candidates(url):
    """썸네일 주소 -> 원본·고해상도 후보(큰 것부터, 원래 주소는 마지막)."""
    if not url or not str(url).startswith("http"):
        return [url] if url else []
    out = []
    pu = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(pu.query, keep_blank_values=True)
    # 다음/카카오 thumb?fname=, 네이버 search.pstatic.net/?src= 처럼 원본이 파라미터에 든 경우
    for key, value in query:
        if key.lower() in _UNWRAP_KEYS and value.startswith("http") and (
                any(h in pu.netloc for h in _THUMB_HOSTS) or "thumb" in pu.path):
            out += upgrade_candidates(value)
    # 위키미디어 썸네일 320px -> 1920px, 그리고 원본 파일
    if "upload.wikimedia.org" in pu.netloc and "/thumb/" in pu.path:
        out.append(re.sub(r"/\d+px-", "/1920px-", url))
        m = re.match(r"^(.*)/thumb/(.+)/\d+px-[^/]+$", pu.path)
        if m:
            out.append(urllib.parse.urlunsplit(pu._replace(path=m.group(1) + "/" + m.group(2), query="")))
    # 크기 파라미터를 키운 후보(?type=w800 -> w1600, ?w=320 -> w=1600). 높이는 비율을 깨지 않게 뺀다.
    enlarged, changed = [], False
    for key, value in query:
        lk = key.lower()
        if lk == "type" and "pstatic" in pu.netloc and re.fullmatch(r"(?:w|nf)\d+(?:_\d+)?", value):
            enlarged.append((key, "w1600")); changed = True
        elif lk in ("w", "width", "imwidth", "maxwidth") and value.isdigit() and int(value) < 1600:
            enlarged.append((key, "1600")); changed = True
        elif lk in ("h", "height", "imheight", "maxheight") and value.isdigit():
            changed = True
        else:
            enlarged.append((key, value))
    if changed:
        out.append(urllib.parse.urlunsplit(pu._replace(query=urllib.parse.urlencode(enlarged))))
    # 크기 파라미터를 아예 뺀 후보(원본을 주는 CDN이 많다)
    stripped = [(k, v) for k, v in query
                if not (k.lower() in _SIZE_PARAMS and _SIZE_VALUE.match(v or ""))]
    if len(stripped) < len(query):
        out.append(urllib.parse.urlunsplit(pu._replace(query=urllib.parse.urlencode(stripped))))
    # 경로에 박힌 축소 표기 제거(워드프레스 -300x200, _thumb 등)
    for variant in (re.sub(r"-\d{2,4}x\d{2,4}(?=\.[a-z]+$)", "", pu.path, flags=re.I),
                    re.sub(r"[_-](?:thumb|thumbnail|small|mini)(?=\.[a-z]+$)", "", pu.path, flags=re.I),
                    pu.path.replace("/thumb/", "/", 1) if "/thumb/" in pu.path
                    and "wikimedia" not in pu.netloc else pu.path,
                    re.sub(r"/resize/\d+x\d+/", "/", pu.path)):
        if variant != pu.path:
            out.append(urllib.parse.urlunsplit(pu._replace(path=variant)))
    out.append(url)
    return _dedupe(out)


def _attrs(tag):
    return {m.group(1).lower(): html.unescape(m.group(3))
            for m in re.finditer(r"([\w:-]+)\s*=\s*([\"'])(.*?)\2", tag, re.S)}


def _clean(url, base=""):
    url = html.unescape((url or "").strip())
    if not url or url.startswith("data:") or _BAD.search(url):
        return ""
    url = urllib.parse.urljoin(base, url) if base else url
    return url if url.startswith("http") else ""


def srcset_candidates(value, base=""):
    """srcset에서 큰 후보부터. 1600w·2x 같은 표기를 크기로 본다."""
    found = []
    for part in (value or "").split(","):
        bits = part.strip().split()
        if not bits:
            continue
        score = 0.0
        if len(bits) > 1:
            m = re.fullmatch(r"(\d+(?:\.\d+)?)(w|x)", bits[1])
            if m:
                score = float(m.group(1)) * (1000 if m.group(2) == "x" else 1)
        url = _clean(bits[0], base)
        if url:
            found.append((score, url))
    found.sort(key=lambda x: -x[0])
    return _dedupe(u for _, u in found)


def meta_image_candidates(text, base=""):
    """og:image·twitter:image 후보. og:image:width가 큰 것을 먼저 둔다."""
    found = []
    for tag in re.findall(r"<meta\b[^>]*>", text or "", re.I):
        a = _attrs(tag)
        prop = (a.get("property") or a.get("name") or "").lower()
        if prop in ("og:image", "og:image:url", "og:image:secure_url",
                    "twitter:image", "twitter:image:src"):
            url = _clean(a.get("content", ""), base)
            if url:
                found.append([0, url])
        elif prop in ("og:image:width", "twitter:image:width") and found and not found[-1][0]:
            found[-1][0] = int(a.get("content") or 0) if str(a.get("content") or "").isdigit() else 0
    found.sort(key=lambda x: -x[0])
    return _dedupe(u for _, u in found)


def _norm_page_url(url):
    """기사 주소 비교용: 스킴·쿼리·www./m.·/mnews/·끝슬래시 차이만 무시한다."""
    u = html.unescape(str(url or "").strip())
    if not u:
        return ""
    pu = urllib.parse.urlsplit(u)
    host = (pu.hostname or "").lower()
    for pre in ("www.", "m."):
        if host.startswith(pre):
            host = host[len(pre):]
    path = re.sub(r"/+", "/", pu.path or "/").rstrip("/")
    path = re.sub(r"^/mnews/", "/", path)
    return host + path


def page_identity_url(text, base=""):
    """페이지가 스스로 밝힌 대표 주소(og:url → canonical)."""
    for tag in re.findall(r"<meta\b[^>]*>", text or "", re.I):
        a = _attrs(tag)
        prop = (a.get("property") or a.get("name") or "").lower()
        if prop == "og:url" and a.get("content"):
            u = html.unescape(a["content"].strip())
            return urllib.parse.urljoin(base, u) if base else u
    for tag in re.findall(r"<link\b[^>]*>", text or "", re.I):
        a = _attrs(tag)
        rel = (a.get("rel") or "").lower().split()
        if "canonical" in rel and a.get("href"):
            u = html.unescape(a["href"].strip())
            return urllib.parse.urljoin(base, u) if base else u
    return ""


def page_identity_status(text, url):
    """'match' = og:url/canonical이 요청 주소와 같다 · 'mismatch' = 다른 기사·목록 페이지 · 'unknown' = 표시 없음."""
    ident = page_identity_url(text, url)
    if not ident:
        return "unknown"
    return "match" if _norm_page_url(ident) == _norm_page_url(url) else "mismatch"


def article_image_candidates(text, url):
    """기사 자신의 대표 이미지(og:image·twitter:image)만 고른다.

    페이지 전체 <img>/srcset를 훑으면 같은 언론사의 다른 기사·추천 목록 이미지가
    더 큰 화면이라 '가장 큰 이미지'로 뽑히는 사고가 난다(MC몽 기사에 이재명 사진).
    og:url/canonical이 요청 주소와 다른 페이지면 후보를 버린다."""
    if not text or not url:
        return []
    if page_identity_status(text, url) == "mismatch":
        return []
    return meta_image_candidates(text, url)


def page_image_candidates(text, base=""):
    """기사 페이지의 보도사진 후보: 대표 메타 -> srcset 큰 것 -> 본문 img."""
    text = text or ""
    out = meta_image_candidates(text, base)
    for value in re.findall(r"(?:data-)?srcset\s*=\s*[\"']([^\"']+)[\"']", text, re.I):
        out += srcset_candidates(value, base)
    for tag in re.findall(r"<img\b[^>]*>", text, re.I):
        a = _attrs(tag)
        for key in ("data-original", "data-lazy-src", "data-src", "src"):
            url = _clean(a.get(key, ""), base)
            if url:
                out.append(url)
                break
    return _dedupe(out)[:24]
