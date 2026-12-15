"""분야별 기사 행 구성 — 수집한 모든 소스를 실제로 쓴다.

기존에는 (구글+다음+RSS)[:12]라 구글이 12건을 채우면 다음·RSS 기사는
사진이 있어도 홈 섹션에 들어오지 못했다. 소스를 번갈아 뽑고, 다음·RSS는
사진 있는 기사를 큐 앞으로 올려 보도사진 커버리지를 높인다.
없는 사진은 만들지 않는다: 기사 자체 사진, 같은 사건 묶음의 사진,
대표 이슈에서 확보한 사진만 쓴다.
"""
import re


def _norm(title):
    return re.sub(r"[^0-9A-Za-z가-힣]+", "", title or "").lower()


def cluster_image_maps(clusters):
    """같은 사건 묶음의 보도사진을 사진 없는 기사에 연결한다.

    제목 명사가 충분히 겹칠 때만 같은 사건 사진으로 인정한다.
    """
    by_url, by_title = {}, {}
    for c in clusters or []:
        arts = c.get("arts") or []
        with_img = [a for a in arts if a.get("img")]
        if not with_img:
            continue
        best = max(with_img, key=lambda a: a.get("w") or 0)
        best_nouns = set(best.get("nouns") or [])
        for a in arts:
            if a.get("img"):
                continue
            nouns = set(a.get("nouns") or [])
            if nouns and best_nouns and len(nouns & best_nouns) / len(nouns | best_nouns) < 0.25:
                continue
            if a.get("url"):
                by_url.setdefault(a["url"], best["img"])
            if a.get("title"):
                by_title.setdefault(a["title"], best["img"])
    return by_url, by_title


def build_section_rows(sources, section, limit=12, img_by_url=None, img_by_title=None):
    """sources=[구글, 다음, RSS]를 번갈아 뽑아 분야별 행을 만든다."""
    queues = []
    for idx, src in enumerate(sources):
        q = [a for a in src if a.get("section") == section]
        if idx > 0:  # 다음·RSS는 사진 있는 기사를 먼저(안정 정렬이라 원래 순서 유지)
            q = sorted(q, key=lambda a: not a.get("img"))
        queues.append(q)
    rows, seen, pos = [], set(), [0] * len(queues)
    while len(rows) < limit and any(pos[i] < len(queues[i]) for i in range(len(queues))):
        for i, q in enumerate(queues):
            while pos[i] < len(q):
                a = q[pos[i]]
                pos[i] += 1
                key = _norm(a.get("title")) or a.get("url")
                if not key or key in seen:
                    continue
                seen.add(key)
                img = (a.get("img") or (img_by_url or {}).get(a.get("url"))
                       or (img_by_title or {}).get(a.get("title")) or "")
                rows.append(dict(title=a["title"], url=a["url"], press=a["press"],
                                 time=a.get("time") or "", related=a.get("related", 1), img=img))
                break
            if len(rows) >= limit:
                break
    return rows
