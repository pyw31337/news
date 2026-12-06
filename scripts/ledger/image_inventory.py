#!/usr/bin/env python3
"""Export an authenticated, paginated R2 article-image inventory."""
import gzip
import json
import re
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

from measure_r2_usage import BASE, get_json, token

IMAGE = re.compile(r"img/(?:[a-z0-9_-]+/)*[a-z0-9_-]+\.(?:webp|png|jpg|jpeg)", re.I)
SHA256 = re.compile(r"[0-9a-f]{64}")


def read_objects(fetch):
    seen, objects = set(), {}
    excluded = 0
    cursor = None
    while True:
        page = fetch(cursor)
        for key, size, digest, etag in page["objects"]:
            if not IMAGE.fullmatch(key) or type(size) is not int or not 0 < size <= 12 * 1024 * 1024:
                excluded += 1
                continue
            if key in objects:
                raise ValueError("Duplicate R2 inventory key")
            objects[key] = [size, digest if SHA256.fullmatch(digest) else None, etag]
        cursor = page["next_cursor"]
        if cursor is None:
            return objects, excluded
        if not isinstance(cursor, str) or not cursor or cursor in seen:
            raise ValueError("Invalid R2 inventory cursor")
        seen.add(cursor)


def main(filename):
    auth, renewed = token(), time.monotonic()

    def fetch(cursor):
        nonlocal auth, renewed
        if time.monotonic() - renewed > 180:
            auth, renewed = token(), time.monotonic()
        query = "?" + urlencode({"cursor": cursor}) if cursor else ""
        return get_json(f"{BASE}/pub/image-inventory{query}", auth)

    objects, excluded = read_objects(fetch)
    if not objects:
        raise ValueError("Empty R2 image inventory")
    with gzip.open(filename, "wt", encoding="utf-8", compresslevel=6) as stream:
        json.dump({
            "schema": "news_r2_article_images_v1",
            "measured_at": datetime.now(timezone.utc).isoformat(),
            "excluded": excluded,
            "objects": objects,
        }, stream, separators=(",", ":"))
    print(f"Article-image objects: {len(objects)}; bytes: {sum(row[0] for row in objects.values())}; excluded: {excluded}.")


if __name__ == "__main__":
    main(sys.argv[1])
