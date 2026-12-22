#!/usr/bin/env python3
"""today.json 실데이터로 썸네일 커버리지를 측정한다.
사용: measure_thumbnail_coverage.py [입력경로|URL] [--out 출력경로]
기본값은 라이브 URL을 측정해 docs/thumbnail_coverage.json에 기록한다.
픽스처/쇼케이스/폴백 샘플은 세지 않는다. 기사 행 = title/headline + url/link를 가진 dict."""
import argparse, json, urllib.request, pathlib, datetime
URL = "https://pyw31337.github.io/news/data/today.json"
def measure(data):
    total = witht = 0
    def walk(x):
        nonlocal total, witht
        if isinstance(x, dict):
            if ("title" in x or "headline" in x) and ("url" in x or "link" in x):
                total += 1
                if any(isinstance(x.get(k), str) and x[k].strip() for k in ("img", "thumbnail", "image", "image_url", "thumb")):
                    witht += 1
            for v in x.values(): walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(data)
    return total, witht
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", nargs="?", default=URL)
    ap.add_argument("--out", default="docs/thumbnail_coverage.json")
    args = ap.parse_args()
    if args.source.startswith(("http://", "https://")):
        data = json.loads(urllib.request.urlopen(args.source, timeout=30).read())
    else:
        data = json.loads(pathlib.Path(args.source).read_text(encoding="utf-8"))
    total, witht = measure(data)
    out = {"source": args.source, "data_updated": data.get("updated"), "data_date": data.get("date"),
           "measured_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
           "articles": total, "with_thumbnail": witht,
           "coverage_pct": round(witht / total * 100, 2) if total else None,
           "note": "today.json 실데이터 측정. 픽스처/쇼케이스/폴백 제외."}
    pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out)
if __name__ == "__main__":
    main()
