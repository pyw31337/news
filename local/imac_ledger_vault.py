#!/usr/bin/env python3
"""Recover compressed NewsBoard ledger objects using the Cloudflare R2 REST API."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
from tempfile import NamedTemporaryFile
from urllib.parse import quote, urlencode
import urllib.error

from imac_image_vault import atomic_write
from imac_r2_read import request_headers, request, read_json

VAULT = Path("/Volumes/LETS-Developer/LETS_DATA_VAULT")
ROOT = VAULT / "services/news/data/ledger-r2-recovery"
KEY = re.compile(r"ledger/(?:raw|ana|manifest)/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9._-]+")
SHA = re.compile(r"[0-9a-f]{64}")


def ensure_volume():
    info = plistlib.loads(subprocess.check_output(["/usr/sbin/diskutil", "info", "-plist", str(VAULT.parent)]))
    if (info.get("VolumeUUID") != "0D8D8963-1040-473B-A823-554587144DD9"
            or info.get("MountPoint") != str(VAULT.parent) or VAULT.resolve() != VAULT or not VAULT.is_dir()):
        raise SystemExit("Expected external volume unavailable.")


def list_prefix(base, prefix, headers):
    cursor = None
    seen = set()
    while True:
        query = {"prefix": prefix, "per_page": 1000}
        if cursor:
            query["cursor"] = cursor
        page = read_json(base + "?" + urlencode(query), headers)
        if not page.get("success"):
            raise RuntimeError("R2 listing not complete")
        yield from page["result"]
        info = page.get("result_info") or {}
        if not info.get("is_truncated"):
            break
        cursor = info.get("cursor")
        if not cursor or cursor in seen:
            raise RuntimeError("R2 cursor did not advance")
        seen.add(cursor)


def restore(base, row, headers, previous):
    key, size = row["key"], row["size"]
    expected = (row.get("custom_metadata") or {}).get("sha256")
    if not KEY.fullmatch(key) or ".." in key.split("/") or not expected or not SHA.fullmatch(expected):
        return False
    destination = ROOT / key
    if destination.is_file() and destination.stat().st_size == size:
        stamp = destination.stat().st_mtime_ns
        if previous.get(key) == [size, expected, stamp]:
            return True
        with destination.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == expected:
                return True
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    h = hashlib.sha256()
    try:
        with NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
            tmp = Path(stream.name)
            try:
                with request(base + "/" + quote(key, safe=""), headers) as response:
                    received = 0
                    while block := response.read(1024 * 1024):
                        received += len(block)
                        if received > size:
                            return False
                        h.update(block)
                        stream.write(block)
                if received != size or h.hexdigest() != expected:
                    return False
                stream.flush()
                os.fsync(stream.fileno())
                os.replace(tmp, destination)
                return True
            finally:
                tmp.unlink(missing_ok=True)
    except (OSError, urllib.error.URLError):
        return False


def capture_account_usage(account, headers):
    now = datetime.now(timezone.utc)
    query = """query($id:string!,$start:Date,$end:Date,$since:Time,$now:Time) {
      viewer { accounts(filter:{accountTag:$id}) {
        d1AnalyticsAdaptiveGroups(limit:100,filter:{date_geq:$start,date_leq:$end}) {
          dimensions { databaseId date } sum { rowsRead rowsWritten }
        }
        r2StorageAdaptiveGroups(limit:100,filter:{datetime_geq:$since,datetime_leq:$now}) {
          dimensions { bucketName } max { payloadSize metadataSize objectCount }
        }
      } }
    }"""
    variables = {
        "id": account, "start": (now - timedelta(days=1)).date().isoformat(),
        "end": now.date().isoformat(), "since": (now - timedelta(hours=6)).isoformat(), "now": now.isoformat(),
    }
    body = json.dumps({"query": query, "variables": variables}).encode()
    with request("graphql", headers, body) as response:
        result = json.load(response)
    if result.get("errors"):
        raise ValueError("Cloudflare analytics query failed")
    metrics = result["data"]["viewer"]["accounts"][0]
    databases = read_json(f"accounts/{account}/d1/database?per_page=100", headers)["result"]
    names = {entry["uuid"]: entry["name"] for entry in databases}
    for entry in metrics["d1AnalyticsAdaptiveGroups"]:
        dimensions = entry["dimensions"]
        dimensions["database"] = names.get(dimensions.pop("databaseId"), "unknown")
    root = VAULT / "manifests/ops/cloudflare"
    output = {"observed_at": now.isoformat(), **metrics}
    atomic_write(root / f"{now.date().isoformat()}.json", json.dumps(output, indent=2).encode() + b"\n")
    print("Stored the Cloudflare D1 and R2 account observations on the external vault.")


def sync_ledger():
    headers = request_headers()
    accounts = read_json("accounts?per_page=10", headers)["result"]
    if len(accounts) != 1:
        raise SystemExit("Cloudflare account must be identified explicitly.")
    account = accounts[0]["id"]
    base = f"accounts/{account}/r2/buckets/newsboard-backup/objects"
    rows = [obj for part in ("raw", "ana", "manifest") for obj in list_prefix(base, f"ledger/{part}/", headers)]
    if not rows or len({r["key"] for r in rows}) != len(rows):
        raise SystemExit("Missing or repeated ledger inventory.")
    print(f"Ledger restore: {len(rows)} objects; {sum(r['size'] for r in rows)} bytes.", flush=True)
    receipt = ROOT / "object-receipts.json"
    try:
        previous = json.loads(receipt.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        previous = {}
    checked = dict(previous)
    summary = {"checked_at": datetime.now(timezone.utc).isoformat(), "expected": len(rows), "verified": 0, "verified_bytes": 0}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row, recovered in zip(rows, pool.map(lambda r: restore(base, r, headers, previous), rows)):
            if recovered:
                key = row["key"]
                checked[key] = [row["size"], row["custom_metadata"]["sha256"], (ROOT / key).stat().st_mtime_ns]
                summary["verified"] += 1
                summary["verified_bytes"] += row["size"]
    summary["failed"] = len(rows) - summary["verified"]
    atomic_write(receipt, json.dumps(checked, separators=(",", ":")).encode() + b"\n")
    atomic_write(ROOT / "last-run.json", json.dumps(summary, indent=2).encode() + b"\n")
    print(json.dumps(summary), flush=True)
    try:
        capture_account_usage(account, headers)
    except (OSError, ValueError, KeyError, IndexError) as error:
        print(f"Cloudflare metrics deferred ({type(error).__name__}).", flush=True)
    return 1 if summary["failed"] else 0


def main():
    ensure_volume()
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (ROOT / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        return sync_ledger()


if __name__ == "__main__":
    raise SystemExit(main())
