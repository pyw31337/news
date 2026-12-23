#!/usr/bin/env python3
"""today.json 실데이터로 썸네일 커버리지를 측정한다.
사용: measure_thumbnail_coverage.py [입력경로|URL] [--out 출력경로] [--history 이력경로]
기본값은 라이브 URL을 측정해 docs/thumbnail_coverage.json에 기록한다.
픽스처/쇼케이스/폴백 샘플은 세지 않는다. 기사 행 = title/headline + url/link를 가진 dict.

기존 필드(articles/with_thumbnail/coverage_pct)는 중복 포함 재귀 행 기준 그대로 두고,
분해 계측을 함께 남긴다: 최상위 경로별(by_path) 행 수·보유 수, 고유 URL 기준
(unique_url) 보유 수, img가 비었는데 img_via가 남은 행 수
(empty_img_with_img_via), sanitize_today가 남긴 사유별 제거 건수(sanitize_images),
fill_thumbs가 남긴 채운 건수·경로별 잔여·실패 건수(thumbnail_fill).
측정 결과는 출력 파일 옆 thumbnail_coverage_history.jsonl에도 한 줄씩 append한다
(collect에서는 data/ 아래라 data 브랜치 커밋에 함께 들어간다). --no-history로 끌 수 있다.
"""
import argparse, json, urllib.request, pathlib, datetime

URL = "https://pyw31337.github.io/news/data/today.json"
THUMB_KEYS = ("img", "thumbnail", "image", "image_url", "thumb")


def _has_thumb(x):
    return any(isinstance(x.get(k), str) and x[k].strip() for k in THUMB_KEYS)


def _path_label(path):
    # issues.sources/timeline/flow/past, entities.timeline처럼 두 단계까지 구분하고
    # sections/more 등 나머지는 최상위 키로 묶는다.
    if not path:
        return "(root)"
    if path[0] in ("issues", "entities") and len(path) > 1:
        return path[0] + "." + path[1]
    return path[0]


def _bucket():
    return {"articles": 0, "with_thumbnail": 0, "empty_img_with_img_via": 0}


def _finish(b):
    b = dict(b)
    b["coverage_pct"] = round(b["with_thumbnail"] / b["articles"] * 100, 2) if b["articles"] else None
    return b


def measure_detail(data):
    total = _bucket()
    by_path = {}
    url_thumb = {}

    def walk(x, path):
        if isinstance(x, dict):
            if ("title" in x or "headline" in x) and ("url" in x or "link" in x):
                label = _path_label(path)
                b = by_path.setdefault(label, _bucket())
                has = _has_thumb(x)
                orphan = not (isinstance(x.get("img"), str) and x["img"].strip()) and bool(x.get("img_via"))
                for tgt in (total, b):
                    tgt["articles"] += 1
                    tgt["with_thumbnail"] += 1 if has else 0
                    tgt["empty_img_with_img_via"] += 1 if orphan else 0
                u = x.get("url") or x.get("link")
                if isinstance(u, str) and u.strip():
                    u = u.strip()
                    url_thumb[u] = url_thumb.get(u, False) or has
            for k, v in x.items():
                walk(v, path + [str(k)])
        elif isinstance(x, list):
            for v in x:
                walk(v, path)

    walk(data, [])
    uniq_with = sum(1 for v in url_thumb.values() if v)
    return {
        "articles": total["articles"],
        "with_thumbnail": total["with_thumbnail"],
        "coverage_pct": round(total["with_thumbnail"] / total["articles"] * 100, 2) if total["articles"] else None,
        "empty_img_with_img_via": total["empty_img_with_img_via"],
        "unique_url": {
            "articles": len(url_thumb),
            "with_thumbnail": uniq_with,
            "coverage_pct": round(uniq_with / len(url_thumb) * 100, 2) if url_thumb else None,
        },
        "by_path": {k: _finish(by_path[k]) for k in sorted(by_path)},
    }


def measure(data):
    d = measure_detail(data)
    return d["articles"], d["with_thumbnail"]


def thin_history(lines, recent=96):
    """최근 측정 96건(이틀치)은 모두, 그 앞은 하루 마지막 1건만 남긴다.

    30분마다 약 2KB씩 붙어 그대로 두면 1년에 35MB가 된다. 추이는 하루 1건이면 충분하다.
    """
    lines = [x for x in lines if x.strip()]
    last_of_day = {}
    for x in lines[:-recent]:
        try:
            last_of_day[str(json.loads(x)["measured_at"])[:10]] = x
        except (ValueError, KeyError, TypeError):
            continue  # 깨진 줄은 옮기지 않는다
    return [last_of_day[d] for d in sorted(last_of_day)] + lines[-recent:]


def _sidecar_stats(source, name):
    # today.json 옆에 남긴 통계 파일(sanitize_images.json·thumbnail_fill.json)을 병합한다.
    if source.startswith(("http://", "https://")):
        return None
    p = pathlib.Path(source).parent / name
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _sanitize_stats(source):
    # sanitize_today.py가 today.json 옆에 남긴 사유별 제거 건수(shared/denylist/placeholder)
    return _sidecar_stats(source, "sanitize_images.json")


def _fill_stats(source):
    # fill_thumbs.py가 today.json 옆에 남긴 채운 건수·경로별 잔여·실패 건수
    return _sidecar_stats(source, "thumbnail_fill.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", nargs="?", default=URL)
    ap.add_argument("--out", default="docs/thumbnail_coverage.json")
    ap.add_argument("--history", default=None,
                    help="append할 이력 파일(기본: --out 옆 thumbnail_coverage_history.jsonl)")
    ap.add_argument("--no-history", action="store_true")
    args = ap.parse_args()
    if args.source.startswith(("http://", "https://")):
        data = json.loads(urllib.request.urlopen(args.source, timeout=30).read())
    else:
        data = json.loads(pathlib.Path(args.source).read_text(encoding="utf-8"))
    detail = measure_detail(data)
    out = {"source": args.source, "data_updated": data.get("updated"), "data_date": data.get("date"),
           "measured_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
           "articles": detail["articles"], "with_thumbnail": detail["with_thumbnail"],
           "coverage_pct": detail["coverage_pct"],
           "empty_img_with_img_via": detail["empty_img_with_img_via"],
           "unique_url": detail["unique_url"],
           "by_path": detail["by_path"],
           "sanitize_images": _sanitize_stats(args.source),
           "thumbnail_fill": _fill_stats(args.source),
           "note": "today.json 실데이터 측정. 픽스처/쇼케이스/폴백 제외. "
                   "articles/with_thumbnail/coverage_pct는 중복 포함 재귀 행 기준, "
                   "분해는 by_path·unique_url 참조."}
    pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not args.no_history:
        hist = pathlib.Path(args.history) if args.history else \
            pathlib.Path(args.out).parent / "thumbnail_coverage_history.jsonl"
        hist.parent.mkdir(parents=True, exist_ok=True)
        old = hist.read_text(encoding="utf-8").splitlines() if hist.exists() else []
        old.append(json.dumps(out, ensure_ascii=False))
        hist.write_text("\n".join(thin_history(old)) + "\n", encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
