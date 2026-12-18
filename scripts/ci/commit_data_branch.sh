#!/usr/bin/env bash
# scripts/ci/commit_data_branch.sh — 수집 결과를 data 브랜치에 올린다 (collect.yml 43단계)
#
# 왜 스크립트로 뺐나
#   워크플로 안의 긴 run 블록은 고칠 때마다 `.github/workflows/` 수정 권한이 필요하고,
#   한 번 실패하면 어느 시도에서 무엇이 남았는지 로그로만 알 수 있다. 병합 규칙은 여기에 둔다.
#
# 지키는 것
#   · entity_pool.json은 GitHub 파일 한계(100MiB)에 닿아 data 브랜치에 .gz로만 둔다.
#     커밋 전에 scripts/entity_pool_store.py로 압축하고, 수집·배포 시작 때 풀어 쓴다.
#   · data 브랜치에는 맥미니(local/run.sh)·아이맥과 Actions(collect·people·ontology …)가 동시에 쓴다.
#     강제 푸시·reset 으로 남의 결과를 지우지 않고, 밀린 만큼 병합 커밋을 만들어 다시 올린다.
#   · 일반 파일 충돌은 이번 수집 결과(ours)를 남긴다. 중간 파일 _arts.json 만 원격본(theirs)을 남긴다.
#   · 원격에서 지운 파일을 이번 수집이 수정했으면(modify/delete) 그 수정본을 되살린다 —
#     다른 기기가 체크아웃하지 않은 파일을 '삭제'로 올린 경우가 있어, 지우는 쪽보다 남기는 쪽이 안전하다.
#   · 경로에 한글·공백이 있어도 확실히 해소한다. git 은 기본값(core.quotePath)에서 이런 경로를
#     "db/people/t/05/nw_\354\243\274..." 처럼 따옴표로 감싸 출력하고, 그 문자열을 pathspec 으로
#     쓰면 'did not match any file(s)' 로 실패한다(2026-12-05 run 47561105281 이 이 이유로 6회 모두 실패).
#     그래서 이름 목록은 항상 -z(NUL 구분) + core.quotePath=false 로 읽는다.
#   · 충돌 목록은 반드시 먼저 배열로 받아 둔다(2026-12-18 run 50170164631: 충돌 300여 건에서
#     process substitution 으로 그때그때 읽으며 index 를 고치면 목록 읽기가 중간에 끊겨
#     '미해결 5~11건' 이 남고 12회 모두 실패했다). 남은 건은 index 단계(--stage=2)로 한 번 더 확정한다.
#
# 실행: data 브랜치 워크트리에서 (collect.yml 은 working-directory: data 로 부른다)
#   커밋 전에 v4_archive(말 바꾸기·추적·프레임 누적)를 갱신한다.
#   bash ../scripts/ci/commit_data_branch.sh [시도횟수]
set -uo pipefail

ATTEMPTS="${1:-6}"
ARTIFACT="_arts.json"
# 이 스크립트(scripts/ci/) 옆의 압축 도우미 — data 워크트리 위치와 무관하게 찾는다.
ENTITY_POOL_STORE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/entity_pool_store.py"

# 한글 경로를 따옴표·8진 이스케이프 없이 다룬다.
git config core.quotePath false
git config user.name "newsboard-bot"
git config user.email "actions@users.noreply.github.com"

# 수집 중간 파일은 결과 원장에 넣지 않는다. 다만 data 브랜치에 이미 있는 파일을 삭제하면
# 맥미니가 같은 파일을 갱신했을 때 수정/삭제 충돌이 나므로, 원격의 기존 파일은 병합 때 보존한다.
grep -qx "$ARTIFACT" .git/info/exclude 2>/dev/null || echo "$ARTIFACT" >> .git/info/exclude

log() { echo "[data-commit] $*" >&2; }

abort_stale_merge() {
  if git rev-parse -q --verify MERGE_HEAD >/dev/null 2>&1; then
    git merge --abort >/dev/null 2>&1 || true
  fi
}

commit_generated() {
  # entity_pool.json(99.6MiB)은 원본째 올리면 아래 90MiB 제외 규칙에 걸려 새 누적분이
  # 버려진다. 커밋 전에 .gz로 압축하고 원본은 지운다(병합 뒤 원본이 되살아나도 다시 압축).
  if [ -f "$ENTITY_POOL_STORE" ]; then
    python3 "$ENTITY_POOL_STORE" pack . || { log "entity_pool 압축 실패 — 이번 커밋을 중단한다"; return 1; }
  fi
  git restore --source=HEAD --staged --worktree "$ARTIFACT" 2>/dev/null || true
  git add -A; git diff --cached --name-only -z | while IFS= read -r -d '' f; do sz=$(git cat-file -s ":$f" 2>/dev/null || echo 0); if [ "$sz" -gt 94371840 ]; then log "90MiB 초과 파일은 이번 커밋에서 제외하고 기존본 유지: $f ($sz bytes)"; git restore --source=HEAD --staged --worktree -- "$f" 2>/dev/null || git rm -q --cached -- "$f" 2>/dev/null || true; fi; done
  # 메인 워킹트리는 data/를 무시하지만 data 브랜치에는 인수인계 큐를 보존한다.
  git add -f editorial/queue.json 2>/dev/null || true
  git diff --cached --quiet || git commit -qm "data: $(TZ=Asia/Seoul date '+%Y-%m-%d %H:%M') KST"
}

# 충돌 하나를 해소한다. 되돌릴 수 없는 쪽(삭제)보다 남기는 쪽을 고른다.
resolve_one() {
  local f="$1"
  if [ "$f" = "$ARTIFACT" ]; then
    if git checkout -q --theirs -- "$f" 2>/dev/null; then
      git add -- "$f"
    else
      git rm -q -f --ignore-unmatch -- "$f" 2>/dev/null || true
    fi
    return 0
  fi
  if git cat-file -e "HEAD:$f" 2>/dev/null; then      # 이번 수집 결과에 파일이 있다
    if ! git checkout -q --ours -- "$f" 2>/dev/null; then
      git checkout -q HEAD -- "$f" 2>/dev/null || true
    fi
    git add -- "$f" 2>/dev/null || true
  else                                               # 이번 수집이 지운 파일 → 삭제로 확정
    git rm -q -f --ignore-unmatch -- "$f" 2>/dev/null || true
  fi
}

# 워크트리·pathspec 해석을 거치지 않고 index 단계에서 확정한다.
# 위 resolve_one 이 어떤 이유로든 남긴 건(경로 이스케이프·바이너리·대량 충돌)을 여기서 마무리한다.
resolve_one_stage() {
  local f="$1"
  if git rev-parse -q --verify ":2:$f" >/dev/null 2>&1; then
    if git checkout-index -f --stage=2 -- "$f" 2>/dev/null; then
      git add -f -- "$f" 2>/dev/null && return 0
    fi
  fi
  git rm -q -f --ignore-unmatch -- "$f" 2>/dev/null || true
  return 0
}

# 미해결 충돌 경로 목록을 NUL 구분으로 한 번에 받아 두고 출력한다.
# (읽으면서 index 를 고치면 목록이 끊긴다 — 위 머리말 2026-12-18 항목)
conflicted_list() {
  local -a files=()
  mapfile -d '' files < <(git -c core.quotePath=false diff --name-only -z --diff-filter=U 2>/dev/null)
  local f
  for f in "${files[@]+"${files[@]}"}"; do
    [ -n "$f" ] && printf '%s\0' "$f"
  done
}

unmerged_count() {
  local -a files=()
  mapfile -d '' files < <(git -c core.quotePath=false diff --name-only -z --diff-filter=U 2>/dev/null)
  local n=0 f
  for f in "${files[@]+"${files[@]}"}"; do [ -n "$f" ] && n=$((n + 1)); done
  echo "$n"
}

merge_remote_data() {
  git fetch -q --unshallow origin data 2>/dev/null || git fetch -q origin data || return 1
  # 스쿼시(데이터 브랜치 용량 관리 단계) 뒤에는 공통 조상이 없을 수 있다 — 같은 나무의 두 사본이므로 병합한다.
  local opts="--no-edit -X ours"
  git merge-base HEAD origin/data >/dev/null 2>&1 || opts="$opts --allow-unrelated-histories"
  # data/에는 맥미니가 공식 데이터·overlay를 동시에 쓰므로 rebase로 히스토리를 다시 쓰지 않는다.
  if GIT_EDITOR=true git merge -q $opts origin/data; then
    return 0
  fi
  local pass count=0 f left
  for pass in 1 2; do
    while IFS= read -r -d '' f; do
      [ -n "$f" ] || continue
      count=$((count + 1))
      if [ "$pass" = 1 ]; then resolve_one "$f"; else resolve_one_stage "$f"; fi
    done < <(conflicted_list)
    left="$(unmerged_count)"
    [ "${left:-0}" = "0" ] && break
    log "충돌 해소 ${pass}차 뒤 미해결 ${left}건 — index 단계로 다시 확정한다"
  done
  left="$(unmerged_count)"
  if [ "${left:-0}" != "0" ]; then
    log "충돌 해소 뒤에도 미해결 ${left}건 — 이번 시도는 접는다"
    while IFS= read -r -d '' f; do [ -n "$f" ] && log "  남은 충돌: $f"; done < <(conflicted_list)
    abort_stale_merge
    return 1
  fi
  [ "$count" -gt 0 ] && log "충돌 ${count}건 해소(이번 수집 결과 보존)"
  if ! GIT_EDITOR=true git commit -q --no-edit; then
    abort_stale_merge
    return 1
  fi
  return 0
}

# 말 바꾸기·끝까지 추적·프레임 대조 누적(v4_archive/)
# 홈(v4_home.json)은 하루치로 덮어써지므로, 커밋 직전에 오늘 화면을 다시 조립해
# 날짜별 기록으로 병합한다. 워크플로(.github/workflows)를 고치지 않아도 매 회차 쌓인다.
build_v4_archive() {
  [ -f ../scripts/v4/build_home.py ] || return 0
  [ -f today.json ] || return 0
  local tmp
  tmp="$(mktemp -d)" || return 0
  mkdir -p "$tmp/data"
  cp today.json "$tmp/data/today.json"
  ln -sfn "$PWD/archive" "$tmp/data/archive"
  if python3 ../scripts/v4/build_home.py "$tmp" >/dev/null 2>&1; then
    python3 ../scripts/v4/archive_store.py "$tmp/data/v4_home.json" --store v4_archive >&2 || true
  else
    log "v4_home 조립 실패 — v4_archive는 이번 회차를 건너뛴다"
  fi
  rm -rf "$tmp"
}
build_v4_archive

for n in $(seq 1 "$ATTEMPTS"); do
  abort_stale_merge
  commit_generated || exit 1
  push_err="$(git push origin HEAD:data 2>&1)" && push_ok=1 || push_ok=0; if [ "$push_ok" = 1 ]; then
    log "data 브랜치 푸시 완료(시도 $n/$ATTEMPTS)"
    exit 0
  fi
  log "푸시 거부(시도 $n/$ATTEMPTS) — 원격을 병합해 다시 올린다"; printf '%s\n' "$push_err" | sed -E 's/(gh[pousr]_[A-Za-z0-9_]+|x-access-token:[^@ ]+)/[가림]/g' | head -20 >&2
  sleep $((RANDOM % 3 + 1))  # 길게 쉬면 그 사이 다른 작성자가 또 올려 경합만 커진다
  merge_remote_data || { log "data 병합 실패(시도 $n/$ATTEMPTS)"; sleep $((n * 5)); }
done

log "data 브랜치에 올리지 못했습니다(${ATTEMPTS}회 시도)"
exit 1
