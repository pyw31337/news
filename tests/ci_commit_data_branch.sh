#!/usr/bin/env bash
# 수집 결과 커밋 스크립트 회귀 테스트 — 한글 경로 · modify/delete · 스쿼시 히스토리
set -uo pipefail
ROOT="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
SCRIPT="$ROOT/scripts/ci/commit_data_branch.sh"
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT

fail() { echo "FAIL: $*"; exit 1; }
ok() { echo "ok - $*"; }

git -C "$W" init -q --bare origin.git
git clone -q "$W/origin.git" "$W/seed" 2>/dev/null
cd "$W/seed" || exit 1
git config user.name t; git config user.email t@t
git checkout -q -b data
mkdir -p 'db/people/t/05/nw_주장에' db/entities
echo v1 > 'db/people/t/05/nw_주장에/2026-12.json.gz'
echo e1 > db/entities/8c71272a1a.json
echo keep > keep.txt
echo arts0 > _arts.json
git add -A && git commit -qm init && git push -q origin data

# ── 1. CI 작업 사본 ──
git clone -q -b data "$W/origin.git" "$W/ci"
cd "$W/ci" || exit 1
echo v2-ci > 'db/people/t/05/nw_주장에/2026-12.json.gz'   # 수정
echo e2-ci > db/entities/8c71272a1a.json                    # 수정(원격은 지울 것)
echo arts1 > _arts.json

# ── 2. 다른 기기(맥미니)가 같은 파일을 '삭제'로 먼저 올린다 ──
git clone -q -b data "$W/origin.git" "$W/mac"
cd "$W/mac" || exit 1
git rm -q 'db/people/t/05/nw_주장에/2026-12.json.gz' db/entities/8c71272a1a.json
git -c user.name=m -c user.email=m@m commit -qm "local data: drop not-checked-out files"
git push -q origin data

# ── 3. CI 가 스크립트로 올린다: 푸시 거부 → 병합 → 충돌 해소 → 재푸시 ──
cd "$W/ci" || exit 1
git config user.name ci; git config user.email ci@ci
bash "$SCRIPT" 4 >/dev/null 2>"$W/log" || { cat "$W/log"; fail "스크립트가 실패했다"; }
[ -z "$(git ls-files -u)" ] || fail "미해결 충돌이 남았다"
git fetch -q origin data
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/data)" ] || fail "푸시가 원격에 닿지 않았다"
ok "한글 경로 modify/delete 병합 뒤 푸시 완료"

# 원격에서 지운 파일을 수정한 쪽(수집 결과)이 남아야 한다
git fetch -q origin data
[ "$(git show origin/data:'db/people/t/05/nw_주장에/2026-12.json.gz')" = "v2-ci" ] || fail "수정본이 보존되지 않았다"
ok "수정한 파일은 삭제 대신 보존"

# _arts.json 은 원격본이 남는다
[ "$(git show origin/data:_arts.json)" = "arts0" ] || fail "_arts.json 은 원격본(theirs)이어야 한다"
ok "_arts.json 은 원격본 보존"

# ── 4. 스쿼시로 히스토리가 끊긴 경우 ──
cd "$W/mac" || exit 1
git fetch -q origin data && git reset -q --hard origin/data
SQUASH=$(git commit-tree "$(git write-tree)" -m "data: squashed" 2>/dev/null || true)
git checkout -q --orphan squash && git add -A && git -c user.name=m -c user.email=m@m commit -qm "data: squashed 2"
git push -q -f origin HEAD:data
cd "$W/ci" || exit 1
echo v3-ci > 'db/people/t/05/nw_주장에/2026-12.json.gz'
bash "$SCRIPT" 4 >/dev/null 2>"$W/log2" || { cat "$W/log2"; fail "스쿼시 뒤 병합 실패"; }
git fetch -q origin data
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/data)" ] || fail "스쿼시 뒤 푸시 실패"
[ "$(git show origin/data:'db/people/t/05/nw_주장에/2026-12.json.gz')" = "v3-ci" ] || fail "스쿼시 뒤 수정본이 사라졌다"
ok "공통 조상이 없는(스쿼시) 원격과도 병합해 푸시"

# ── 5. entity_pool.json은 .gz로만 올라간다 ──
printf '{"a":{"name":"a"}}' > entity_pool.json
bash "$SCRIPT" 4 >/dev/null 2>"$W/log3" || { cat "$W/log3"; fail "entity_pool 압축 커밋 실패"; }
git fetch -q origin data
git cat-file -e origin/data:entity_pool.json.gz || fail "entity_pool.json.gz가 원격에 없다"
if git cat-file -e origin/data:entity_pool.json 2>/dev/null; then fail "entity_pool.json 원본이 원격에 남았다"; fi
[ "$(git show origin/data:entity_pool.json.gz | python3 -c 'import gzip,sys; sys.stdout.write(gzip.decompress(sys.stdin.buffer.read()).decode())')" = '{"a":{"name":"a"}}' ] || fail "압축본 내용이 원본과 다르다"
python3 "$ROOT/scripts/entity_pool_store.py" unpack . || fail "압축 해제 실패"
[ "$(cat entity_pool.json)" = '{"a":{"name":"a"}}' ] || fail "압축 해제 내용이 다르다"
ok "entity_pool gzip 저장·해제"

echo "모든 테스트 통과"
