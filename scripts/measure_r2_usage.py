#!/usr/bin/env python3
"""Measure the authenticated NewsBoard bucket across bounded Worker requests."""
import argparse
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://newsboard-sync.pyw213.workers.dev"


def get_json(url, token):
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
            with urllib.request.urlopen(request, timeout=25) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (TimeoutError, urllib.error.URLError):
            if attempt == 2:
                raise
        time.sleep(attempt + 1)


def token():
    path = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"]
    query = urllib.parse.urlencode({"audience": "newsboard-sync"})
    return get_json(f"{path}&{query}", os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"])["value"]


def measure(fetch, stop_at=None):
    result, prefixes, cursor = {}, {}, None
    total_bytes = objects = 0
    seen = set()
    while True:
        response = fetch(cursor)
        if cursor is None:
            result = {k: v for k, v in response.items() if k != "r2"}
        page = response["r2"]
        for field in ("bytes", "objects"):
            if type(page[field]) is not int or page[field] < 0:
                raise ValueError("Invalid R2 page count")
        if "next_cursor" not in page:
            raise ValueError("The Worker has not deployed the paginated usage contract")
        by_prefix = page["by_prefix"]
        if (sum(v["objects"] for v in by_prefix.values()) != page["objects"]
                or sum(v["bytes"] for v in by_prefix.values()) != page["bytes"]):
            raise ValueError("R2 page totals and prefixes differ")
        total_bytes += page["bytes"]
        objects += page["objects"]
        for name, part in by_prefix.items():
            out = prefixes.setdefault(name, {"bytes": 0, "objects": 0})
            for field in out:
                out[field] += part[field]
        cursor = page["next_cursor"]
        if cursor is None or (stop_at is not None and total_bytes >= stop_at):
            break
        if not isinstance(cursor, str) or not cursor or cursor in seen:
            raise ValueError("Invalid R2 continuation cursor")
        seen.add(cursor)
    result["r2"] = {"bytes": total_bytes, "objects": objects, "by_prefix": prefixes, "complete": cursor is None}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--stop-at", type=int)
    args = parser.parse_args()
    bearer, renewed = token(), time.monotonic()

    def fetch(cursor):
        nonlocal bearer, renewed
        if time.monotonic() - renewed > 180:
            bearer, renewed = token(), time.monotonic()
        query = "?" + urllib.parse.urlencode({"cursor": cursor}) if cursor else ""
        return get_json(f"{BASE}/usage{query}", bearer)

    document = json.dumps(measure(fetch, args.stop_at), ensure_ascii=False)
    if args.output:
        args.output.write_text(document + "\n", encoding="utf-8")
    else:
        print(document)


if __name__ == "__main__":
    main()
