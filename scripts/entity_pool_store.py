#!/usr/bin/env python3
"""entity_pool.json을 data 브랜치에 gzip으로 저장한다.

원본이 99.6MiB까지 커져 GitHub 파일 한계(100MiB)에 닿았고, 커밋 스크립트의
90MiB 초과 제외 규칙 때문에 새 누적분이 data 브랜치에 반영되지 않았다.
그래서 data 브랜치에는 entity_pool.json.gz만 두고, 수집·배포가 시작될 때
entity_pool.json으로 풀어 기존 스크립트(collect.py·portrait_audit.py)가
그대로 읽고 쓰게 한다. 커밋 직전에는 다시 압축한다.

사용법:
    python3 scripts/entity_pool_store.py unpack data   # .gz -> .json
    python3 scripts/entity_pool_store.py pack data     # .json -> .gz (원본 삭제)

어느 쪽 파일이 없어도 조용히 넘어간다(첫 실행·이미 변환된 상태). 깨진 파일은
빈 풀로 덮어쓰지 않도록 오류로 멈춘다.
"""
import gzip
import json
import os
import shutil
import sys

PLAIN = "entity_pool.json"
PACKED = "entity_pool.json.gz"
# commit_data_branch.sh가 커밋에서 제외하는 90MiB와 같은 한계.
LIMIT = 90 * 1024 * 1024


def _check_json(path):
    with open(path, encoding="utf-8") as f:
        pool = json.load(f)
    if not isinstance(pool, dict):
        raise ValueError(f"{path}: 최상위가 객체가 아니다")
    return len(pool)


def pack(root):
    plain = os.path.join(root, PLAIN)
    packed = os.path.join(root, PACKED)
    if not os.path.isfile(plain):
        return
    count = _check_json(plain)
    tmp = packed + ".tmp"
    try:
        with open(plain, "rb") as src, open(tmp, "wb") as raw:
            # mtime=0: 내용이 같으면 압축본도 같아 불필요한 커밋이 생기지 않는다.
            with gzip.GzipFile(filename="", mode="wb", compresslevel=6,
                               mtime=0, fileobj=raw) as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
        size = os.path.getsize(tmp)
        if size > LIMIT:
            raise ValueError(f"압축해도 {size}바이트로 90MiB를 넘는다")
        # 원본을 지우기 전에 압축본이 온전히 풀리는지 확인한다.
        with gzip.open(tmp, "rb") as f:
            restored = sum(len(chunk) for chunk in iter(lambda: f.read(1024 * 1024), b""))
        if restored != os.path.getsize(plain):
            raise ValueError("압축본을 풀었을 때 원본 크기와 다르다")
        os.replace(tmp, packed)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    os.remove(plain)
    print(f"entity_pool: {count}개 항목, {os.path.getsize(packed)}바이트로 압축해 {PACKED}에 저장")


def unpack(root):
    plain = os.path.join(root, PLAIN)
    packed = os.path.join(root, PACKED)
    if not os.path.isfile(packed):
        return
    tmp = plain + ".tmp"
    try:
        with gzip.open(packed, "rb") as src, open(tmp, "wb") as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
        count = _check_json(tmp)
        os.replace(tmp, plain)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    print(f"entity_pool: {PACKED}에서 {count}개 항목을 {PLAIN}으로 해제")


def main(argv):
    if len(argv) != 3 or argv[1] not in ("pack", "unpack"):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        (pack if argv[1] == "pack" else unpack)(argv[2])
    except Exception as ex:
        print(f"entity_pool_store {argv[1]} 실패: {ex}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
