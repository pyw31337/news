#!/usr/bin/env python3
"""Cache the compact Let's Law coverage and justice roster for NewsBoard consumers."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile

KINDS = ("prec", "detc", "expc", "decc")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    fd, name = tempfile.mkstemp(prefix=".legal-source-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(value, out, ensure_ascii=False, separators=(",", ":"))
            out.write("\n")
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def refresh(root, revision, index_path, roster_path):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Invalid Let's Law revision")
    index, roster = read(index_path), read(roster_path)
    counts = {key: index["lawgo"][key] for key in KINDS}
    if any(type(value) is not int or value <= 0 for value in counts.values()):
        raise ValueError("Invalid official coverage")
    if not isinstance(roster, list) or not roster or not all(
        isinstance(row, dict) and re.fullmatch(r"Q[1-9]\d*", row.get("qid", ""))
        and isinstance(row.get("name"), str) and row["name"]
        and isinstance(row.get("posts"), list) for row in roster
    ):
        raise ValueError("Invalid justice roster")
    updated = datetime.fromisoformat(index["updated"])
    if updated.tzinfo is None:
        raise ValueError("Missing owner timezone")
    base = root / "legal" / "v1"
    cache = base / "official_source.json"
    if cache.exists():
        current = read(cache)
        if any(counts[key] < current["counts"][key] for key in KINDS):
            raise ValueError("The owner coverage would regress")
        if current.get("revision") == revision:
            return
    (base / "people").mkdir(parents=True, exist_ok=True)
    write(base / "people" / "justices_wikidata.json", roster)
    write(cache, {"owner": "pyw31337/law", "branch": "legal", "revision": revision,
                  "updated": updated.isoformat(), "counts": counts})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("revision")
    parser.add_argument("index", type=Path)
    parser.add_argument("roster", type=Path)
    args = parser.parse_args()
    refresh(args.root, args.revision, args.index, args.roster)
