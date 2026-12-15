#!/usr/bin/env python3
"""사진 없는 분야별·더보기 행에 이미 확보한 보도사진을 연결한다.

풀: 대표 이슈 사진 + 이슈 소스 기사 사진 + 더보기 사진 +
이전 회차 스토리 사진 캐시(story_photos.json). URL·제목이 정확히
일치할 때만 채운다. 없는 사진은 만들지 않는다.
"""
import json
import os
import sys


def image_pool(data, story_cache=None):
    by_url, by_title = {}, {}

    def add(url, title, image):
        if not image:
            return
        if url:
            by_url.setdefault(url, image)
        if title:
            by_title.setdefault(title, image)

    for issue in data.get("issues") or []:
        add(issue.get("url"), issue.get("title"), issue.get("image"))
        for src in issue.get("sources") or []:
            add(src.get("url"), src.get("title"), src.get("img") or src.get("image"))
    for row in data.get("more") or []:
        add(row.get("url"), row.get("title"), row.get("img") or row.get("image"))
    for entry in ((story_cache or {}).get("ok") or {}).values():
        add(entry.get("link"), entry.get("title"), entry.get("url"))
    return by_url, by_title


def fill(data, by_url, by_title):
    filled = 0
    rows = [row for section in (data.get("sections") or {}).values() for row in section or []]
    rows += list(data.get("more") or [])
    for row in rows:
        if row.get("image") or row.get("img"):
            continue
        image = by_url.get(row.get("url")) or by_title.get(row.get("title"))
        if image:
            row["img"] = row["image"] = image  # 화면·스토리 그룹은 img 필드를 읽는다
            filled += 1
    return filled


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "data/today.json"
    data = json.load(open(path, encoding="utf-8"))
    story_cache = {}
    cache_path = os.path.join(os.path.dirname(os.path.abspath(path)), "story_photos.json")
    try:
        story_cache = json.load(open(cache_path, encoding="utf-8"))
    except Exception:
        pass
    filled = fill(data, *image_pool(data, story_cache))
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"section images enriched: {filled}")


if __name__ == "__main__":
    main()
