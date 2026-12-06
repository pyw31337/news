#!/usr/bin/env python3
"""Recover NewsBoard's already published article image derivatives to the iMac vault."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import fcntl
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import plistlib
import re
import sqlite3
import subprocess
import threading
import time
from tempfile import NamedTemporaryFile
from urllib.parse import quote
from urllib.request import Request, build_opener, urlopen
import urllib.error
from zipfile import ZipFile

from imac_r2_read import KeepRedirect, read_json, request, request_headers

WORKER = "https://newsboard-sync.pyw213.workers.dev"
ARTIFACTS = "https://api.github.com/repos/pyw31337/news/actions/artifacts?name=article-images-inventory&per_page=5"
REGISTRY = "https://raw.githubusercontent.com/pyw31337/news/media/r2.json"
VOLUME_UUID = "0D8D8963-1040-473B-A823-554587144DD9"
IMAGE = re.compile(r"img/(?:[a-z0-9_-]+/)*[a-z0-9_-]+\.(?:webp|png|jpg|jpeg)", re.I)
MAX_BYTES = 12 * 1024 * 1024
MANIFEST_BYTES = 64 * 1024 * 1024


def read_url(request, limit=MANIFEST_BYTES, opener=None):
    with (opener or urlopen)(request, timeout=25) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError("Response exceeded size limit")
    return body


def atomic_write(path, body):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        try:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(stream.name, path)
        finally:
            Path(stream.name).unlink(missing_ok=True)


def inventory(root):
    cached = root / "inventory.json.gz"
    try:
        auth = subprocess.run(
            ["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
            text=True, capture_output=True, timeout=8, check=True,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
        secret = dict(line.split("=", 1) for line in auth.stdout.splitlines() if "=" in line)["password"]
        headers = {"Authorization": f"Bearer {secret}", "User-Agent": "newsboard-imac-image-recovery"}
        artifacts = json.loads(read_url(Request(ARTIFACTS, headers=headers)))["artifacts"]
        artifact = next((row for row in artifacts if not row["expired"]), None)
        if artifact:
            artifact_id = int(artifact["id"])
            marker = root / "inventory-artifact-id"
            if not cached.exists() or not marker.exists() or marker.read_text().strip() != str(artifact_id):
                url = f"https://api.github.com/repos/pyw31337/news/actions/artifacts/{artifact_id}/zip"
                try:
                    archive = read_url(Request(url, headers=headers), opener=build_opener(KeepRedirect).open)
                except urllib.error.HTTPError as error:
                    if error.code != 302 or not error.headers["Location"].startswith("https://"):
                        raise
                    archive = read_url(error.headers["Location"])
                with ZipFile(io.BytesIO(archive)) as package:
                    member = package.getinfo("article-images.json.gz")
                    if member.file_size > MANIFEST_BYTES:
                        raise ValueError("Compressed inventory too large")
                    candidate = package.read(member)
                verify_inventory(candidate)
                atomic_write(cached, candidate)
                atomic_write(marker, str(artifact_id).encode())
    except (KeyError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        # A valid retained inventory is usable when GitHub or the artifact is unavailable.
        print(f"Inventory refresh deferred ({type(error).__name__}).")
    if cached.exists():
        document = verify_inventory(cached.read_bytes())
        return document["objects"], "r2_inventory", document["measured_at"]
    registry = json.loads(read_url(REGISTRY))
    objects = {key: [size, None, None] for key, size in registry["files"].items() if IMAGE.fullmatch(key)}
    return objects, "media_registry", registry.get("updated")


def verify_inventory(blob):
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as stream:
        uncompressed = stream.read(MANIFEST_BYTES + 1)
    if len(uncompressed) > MANIFEST_BYTES:
        raise ValueError("Inventory too large")
    document = json.loads(uncompressed)
    if document["schema"] != "news_r2_article_images_v1" or not document["objects"]:
        raise ValueError("Invalid R2 inventory schema")
    return document


def direct_reader():
    try:
        headers = request_headers()
        accounts = read_json("accounts?per_page=10", headers)["result"]
        if len(accounts) != 1:
            raise ValueError("Cloudflare account needs an explicit selection")
        root = f"accounts/{accounts[0]['id']}/r2/buckets/newsboard-backup/objects"
        read_json(root + "?prefix=pub%2Fimg%2F&per_page=1", headers)
    except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError):
        return None

    lock = threading.Lock()
    next_request = 0.0

    def fetch(key, size):
        nonlocal next_request
        with lock:
            delay = next_request - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            next_request = time.monotonic() + 0.4
        with request(root + "/" + quote("pub/" + key, safe=""), headers) as response:
            return response.read(size + 1)

    return fetch


def recover(root, key, size, expected, direct=None):
    try:
        if direct is not None:
            data = direct(key, size)
        else:
            data = subprocess.run(
                ["/usr/bin/curl", "--fail", "--silent", "--show-error", "--connect-timeout", "8",
                 "--max-time", "20", "--max-filesize", str(size), WORKER + "/m/" + quote(key, safe="/")],
                capture_output=True, timeout=23, check=True,
            ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    is_image = (
        (data.startswith(b"RIFF") and data[8:12] == b"WEBP") or
        data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")
    )
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != size or not is_image or (expected and digest != expected):
        return None
    path = root / "objects" / digest[:2] / digest
    if not path.is_file() or path.stat().st_size != size:
        atomic_write(path, data)
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, default=Path("/Volumes/LETS-Developer/LETS_DATA_VAULT"))
    parser.add_argument("--limit", type=int, default=5000)
    args = parser.parse_args()
    if not 1 <= args.limit <= 5000:
        parser.error("--limit must be between 1 and 5000")
    volume = plistlib.loads(subprocess.check_output(["/usr/sbin/diskutil", "info", "-plist", str(args.vault.parent)]))
    if (volume.get("VolumeUUID") != VOLUME_UUID or volume.get("MountPoint") != str(args.vault.parent)
            or args.vault.resolve() != args.vault or not args.vault.is_dir()):
        raise SystemExit("Expected mounted iMac vault is not available")
    root = args.vault / "services/news/data/image-recovery"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        objects, source, measured_at = inventory(root)
        direct = direct_reader()
        request_limit = args.limit if direct is not None else min(args.limit, 1000)
        with sqlite3.connect(root / "receipts.sqlite") as db:
            db.execute("CREATE TABLE IF NOT EXISTS receipts(key TEXT PRIMARY KEY, size INTEGER, digest TEXT, remote_sha TEXT, etag TEXT, verified_at TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS retry(key TEXT PRIMARY KEY, after TEXT NOT NULL)")
            previous = {row[0]: row[1:] for row in db.execute("SELECT key,size,digest,remote_sha,etag FROM receipts")}
            now = datetime.now(timezone.utc)
            eligible = []
            current = 0
            retries = dict(db.execute("SELECT key,after FROM retry WHERE after>?", (now.isoformat(),)))
            for key, (size, digest, etag) in objects.items():
                if not IMAGE.fullmatch(key) or type(size) is not int or not 0 < size <= MAX_BYTES:
                    continue
                row = previous.get(key)
                if row and row[0] == size and (row[1] == digest if digest else not etag or row[3] == etag):
                    file = root / "objects" / row[1][:2] / row[1]
                    if file.is_file() and file.stat().st_size == size:
                        current += 1
                        continue
                if key not in retries and len(eligible) < request_limit:
                    eligible.append((key, size, digest, etag))
            restored = failed = verified_bytes = 0
            with ThreadPoolExecutor(max_workers=4) as pool:
                blobs = pool.map(lambda row: recover(root, *row[:3], direct=direct), eligible)
                for (key, size, digest, etag), recovered in zip(eligible, blobs):
                    if recovered:
                        db.execute("INSERT OR REPLACE INTO receipts VALUES (?,?,?,?,?,?)",
                                   (key, size, recovered, digest, etag, now.isoformat()))
                        db.execute("DELETE FROM retry WHERE key=?", (key,))
                        restored += 1
                        verified_bytes += size
                    else:
                        db.execute("INSERT OR REPLACE INTO retry VALUES (?,?)",
                                   (key, (now + timedelta(days=1)).isoformat()))
                        failed += 1
                    # A process interruption cannot lose the completed batch.
                    if (restored + failed) % 25 == 0:
                        db.commit()
            summary = {
                "status": "partial" if failed else "ok", "checked_at": now.isoformat(),
                "inventory_source": source, "inventory_at": measured_at, "inventory_objects": len(objects),
                "transport": "r2_rest" if direct is not None else "public_worker", "request_limit": request_limit,
                "vault_objects": current + restored, "restored": restored, "failed": failed,
                "restored_bytes": verified_bytes,
            }
            atomic_write(root / "last-run.json", json.dumps(summary, indent=2).encode() + b"\n")
            print(json.dumps(summary))


if __name__ == "__main__":
    main()
