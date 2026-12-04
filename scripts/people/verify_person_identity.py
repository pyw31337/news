"""Check every generated public bundle before deployment."""
import json
import sys
from collections import defaultdict
from pathlib import Path

from pcommon import norm_name
from reviewed_bio import REVIEWED_EVENTS


def verify(directory):
    people = {}
    paths = sorted((directory / "x").glob("*.json"))
    if len(paths) != 256:
        raise ValueError(f"expected 256 people bundles, found {len(paths)}")
    for path in paths:
        people.update(json.loads(path.read_text(encoding="utf-8")))
    observed = defaultdict(dict)
    for pid, row in people.items():
        events = row.get("ev") or []
        if row.get("ns") not in (True, False):
            raise ValueError(f"identity metadata missing for {pid}")
        if not row["ns"]:
            continue
        allowed = {(e["d"], e["title"], e["url"]) for e in REVIEWED_EVENTS.get(pid, [])}
        pol = row.get("pol")
        assembly_url = f"https://raw.githubusercontent.com/pyw31337/news/politicians/people/{pol}.json" if pol else None
        for day, title, kind, stage, description, publisher, url, *_ in events:
            if (day, title, url) not in allowed and url != assembly_url:
                raise ValueError(f"unverified namesake biography for {pid}")
            name_events = observed[norm_name(row["n"])]
            if (day, title, url) in name_events:
                raise ValueError(f"shared biography for {pid} and {name_events[day, title, url]}")
            name_events[day, title, url] = pid
    for pid, forbidden, required, pol in (
        ("wd:Q28699292", "오리엔트", "인천 부평구을", "MB17923Y"),
        ("wd:Q12612463", "인천 부평구을", "오리엔트시계공장 소년공 근무", "IUD9392R"),
    ):
        row = people.get(pid)
        if not row:
            raise ValueError(f"regression profile missing: {pid}")
        titles = " ".join(event[1] for event in row.get("ev", []))
        if row.get("pol") != pol or not row["ns"] or forbidden in titles or required not in titles:
            raise ValueError(f"namesake regression for {pid}")
    print(f"Verified {len(people):,} people, {sum(row['ns'] for row in people.values()):,} namesake profiles")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
