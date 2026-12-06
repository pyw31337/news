#!/usr/bin/env bash
# local/run.sh 의 data 업로드(squash 뒤 soft reset) 구간 회귀 테스트.
#   기기 작업 트리에 없는 파일(CI·다른 기기가 만든 파일)을 '삭제'로 커밋하지 않는지 확인한다.
set -uo pipefail
ROOT="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
fail() { echo "FAIL: $*"; exit 1; }
ok() { echo "ok - $*"; }

git init -q --bare "$W/origin.git"
git clone -q "$W/origin.git" "$W/seed"; cd "$W/seed"
git config user.name t; git config user.email t@t; git checkout -q -b data
echo L1 > local.txt; echo X1 > shared.txt
git add -A; git commit -qm init; git push -q origin data

# 이 기기(맥미니)는 이 시점에 받아 둔다 → 이후 CI 가 만든 파일을 체크아웃하지 않은 상태가 된다
mkdir -p "$W/macwork"; git clone -q -b data "$W/origin.git" "$W/macwork/data"

# CI 가 새 파일을 만든다 (이 기기 작업 트리에는 없다)
git clone -q -b data "$W/origin.git" "$W/ci"; cd "$W/ci"
git config user.name c; git config user.email c@c
mkdir -p db/people/t/05/nw_주장에
echo A1 > 'db/people/t/05/nw_주장에/2026-12.json.gz'
git add -A; git commit -qm "data: ci"; git push -q origin data

# 이 기기가 로컬 파일을 고치고, run.sh 의 soft reset 구간을 그대로 실행한다
cd "$W/macwork"
git -C data config user.name m; git -C data config user.email m@m
echo L2 > data/local.txt
git -C data add -A
git -C data fetch -q origin data
[ ! -e 'data/db/people/t/05/nw_주장에/2026-12.json.gz' ] || fail "테스트 준비가 틀렸다 — CI 파일이 작업 트리에 있다"

SNIP="$(sed -n '/^  if ! git -C data merge-base --is-ancestor origin\/data HEAD; then$/,/^  fi$/p' "$ROOT/local/run.sh")"
[ -n "$SNIP" ] || fail "local/run.sh 에서 구간을 찾지 못했다"
eval "$SNIP"

git -C data push -q origin HEAD:data || fail "푸시 실패"
git -C data fetch -q origin data
[ "$(git -C data show origin/data:'db/people/t/05/nw_주장에/2026-12.json.gz' 2>/dev/null)" = "A1" ] \
  || fail "CI 가 만든 파일이 삭제로 커밋됐다"
ok "체크아웃하지 않은 원격 파일을 삭제로 올리지 않는다"
[ "$(git -C data show origin/data:local.txt)" = "L2" ] || fail "이 기기의 수정이 반영되지 않았다"
ok "이 기기의 수정은 그대로 올라간다"
[ -e 'data/db/people/t/05/nw_주장에/2026-12.json.gz' ] || fail "되살린 파일이 작업 트리에 없다"
ok "되살린 파일이 다음 회차 작업 트리에 남는다"

# 이 기기가 실제로 지운 파일은 삭제로 남아야 한다
git -C data rm -q shared.txt; git -C data commit -qm "drop shared"
git -C data fetch -q origin data; git -C data push -q origin HEAD:data || fail "삭제 커밋 푸시 실패"
if git -C data cat-file -e origin/data:shared.txt 2>/dev/null; then fail "이 기기가 지운 파일이 되살아났다"; fi
ok "이 기기가 실제로 지운 파일은 삭제로 남는다"

echo "모든 테스트 통과"
