#!/bin/bash
# NewsBoard 로컬 새벽 분석(맥·리눅스 공용): 수집 + AI(애플 온디바이스/Ollama/API) → data 브랜치 overlay/ 업로드
set -u
B="${NB_HOME:-$HOME/Developer/newsboard-local}"; cd "$B" || exit 1
mkdir -p logs upload-queue; exec >> "$B/logs/run-$(date +%Y%m%d).log" 2>&1
echo "== start $(date)"
if [ "${NB_RUN_REEXEC:-}" = "1" ]; then
  # run.sh 가 갱신되어 같은 PID 로 다시 실행된 경우 — 락은 그대로 잡고 있다.
  printf '%s\n' "$$" > "$B/.lock/pid"
else
  if ! mkdir "$B/.lock" 2>/dev/null; then
    lock_pid="$(cat "$B/.lock/pid" 2>/dev/null || true)"
    if [ -n "$lock_pid" ] && kill -0 "$lock_pid" 2>/dev/null; then
      echo "already running (pid $lock_pid)"
      exit 0
    fi
    echo "removing stale lock${lock_pid:+ (pid $lock_pid is not running)}"
    rm -f "$B/.lock/pid"
    rmdir "$B/.lock" 2>/dev/null || { echo "lock is being acquired; exiting"; exit 0; }
    mkdir "$B/.lock" 2>/dev/null || { echo "already running"; exit 0; }
  fi
  printf '%s\n' "$$" > "$B/.lock/pid"
fi
trap 'rm -f "$B/.lock/pid"; rmdir "$B/.lock" 2>/dev/null || true' EXIT
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
bounded_fetch() {
  local remote="${1:-origin}" refspec="${2:-}"
  # fetch 제한 — 30초는 짧다. 2026-12-22 실측: iMac data fetch 가 39초 걸려 매번 SIGTERM(early EOF)
  # 으로 끊기고 업로드가 보류되어 data 브랜치 overlay 가 12-19 16:49 이후 멈췄다.
  local seconds="${NB_FETCH_TIMEOUT:-300}"
  GIT_SSH_COMMAND="ssh -o ConnectTimeout=15 -o ServerAliveInterval=5 -o ServerAliveCountMax=2" \
    git -C "${3:-.}" fetch -q "$remote" $refspec &
  local child="$!" watchdog
  ( sleep "$seconds"; kill -TERM "$child" 2>/dev/null || true ) & watchdog="$!"
  wait "$child"; local rc="$?"
  kill "$watchdog" 2>/dev/null || true
  wait "$watchdog" 2>/dev/null || true
  return "$rc"
}
run_bounded() {
  local seconds="$1"; shift
  "$@" &
  local child="$!" watchdog
  ( sleep "$seconds"; kill -TERM "$child" 2>/dev/null || true ) & watchdog="$!"
  wait "$child"; local rc="$?"
  kill "$watchdog" 2>/dev/null || true
  wait "$watchdog" 2>/dev/null || true
  return "$rc"
}
[ -f "$B/local.env" ] && set -a && . "$B/local.env" && set +a
R="${NB_REMOTE:-git@github-newsboard:pyw31337/news.git}"
[ -d news ] || git clone -q "$R" news
cd news || exit 1
# 작업 중인 소스나 수집 결과를 초기화하지 않는다. 원격 변경은 fast-forward일 때만 반영한다.
GIT_SSH_COMMAND="ssh -o ConnectTimeout=15 -o ServerAliveInterval=5 -o ServerAliveCountMax=2" \
bounded_fetch origin "" . && git merge -q --ff-only origin/main || echo "source update deferred; local checkout retained"
# $B/run.sh 는 설치 때 복사된 사본이라 저장소(local/run.sh)의 수정이 저절로 반영되지 않는다.
# 그 사이 수정(원격 observability·db/articles 보존, 삭제 파일 복원)이 빠진 옛 사본이 계속 돌아
# 로컬 업로드가 CI 가 남긴 observability/latest.json 과 기사 묶음을 옛 상태로 되돌렸다(2026-12-15~19).
# 저장소 사본과 다르면 백업을 남기고 새 사본으로 다시 실행한다.
if [ "${NB_RUN_REEXEC:-}" != "1" ] && [ -r local/run.sh ] && ! cmp -s local/run.sh "$B/run.sh"; then
  cp -p "$B/run.sh" "$B/run.sh.bak-$(date +%Y%m%d%H%M%S)" 2>/dev/null || true
  if cp local/run.sh "$B/run.sh.new" && chmod +x "$B/run.sh.new" && mv -f "$B/run.sh.new" "$B/run.sh"; then
    echo "run.sh가 저장소 사본과 달라 갱신했습니다 — 새 파일로 다시 시작합니다"
    export NB_RUN_REEXEC=1
    exec bash "$B/run.sh"
  fi
  rm -f "$B/run.sh.new"
fi
# data는 절대 reset하지 않는다. 원격보다 앞선 로컬 커밋이 업로드 대기열이다.
if [ ! -d data ]; then git clone -q -b data "$R" data
elif [ ! -e data/.git ]; then echo "data가 Git 저장소가 아닙니다. 기존 데이터를 보호하기 위해 중단합니다."; exit 1
fi
queue_status(){
  { printf 'checked_at=%s\n' "$(date '+%Y-%m-%dT%H:%M:%S%z')"; printf 'head=%s\n' "$(git -C data rev-parse --short HEAD 2>/dev/null || true)"; printf 'pending_commits:\n'; git -C data log --oneline origin/data..HEAD 2>/dev/null || true; } > "$B/upload-queue/data.status"
}
# elite_network.json의 비공개 등급(의원 가족 재산·고지거부, 사건·조직, 큐레이션 가족)은
# 렛츠피플 비공개 API로만 보낸다. 업로드가 확인되면 로컬 파일을 공개본으로 바꾸고,
# 실패하면 이번 업로드에서 이 파일만 빼서 원본이 공개 data 브랜치로 나가지 않게 한다.
export PEOPLE_PRIVATE_API="${PEOPLE_PRIVATE_API:-https://lets-people-private.pyw31337.workers.dev}"
if [ -z "${PEOPLE_INGEST_KEY:-}" ] && [ -r "$HOME/.lets-people-ingest-key" ]; then
  PEOPLE_INGEST_KEY="$(tr -d '[:space:]' < "$HOME/.lets-people-ingest-key")"; export PEOPLE_INGEST_KEY
fi
private_split(){
  [ -f data/elite_network.json ] || return 0
  PYS="${PY:-$B/venv/bin/python}"; [ -x "$PYS" ] || PYS=python3
  if [ -n "${PEOPLE_INGEST_KEY:-}" ] && run_bounded 180 "$PYS" scripts/people/elite_split.py split data/elite_network.json; then
    "$PYS" -c "import json,sys;d=json.load(open('data/elite_network.json'));sys.exit(1 if d.get('crime_underworld') or d.get('curated_families') or any(isinstance(v,dict) and v.get('families') for v in (d.get('assembly_families') or {}).values()) else 0)" && return 0
  fi
  echo "elite_network 비공개 등급 분리 실패: 이번 업로드에서 제외(로컬 원본은 보존)"
  return 1
}
sync_data(){
  private_split; split_ok=$?
  git -C data add -A
  if [ "$split_ok" -ne 0 ]; then
    git -C data reset -q -- elite_network.json 2>/dev/null || true
    # 이전 로컬 커밋에 원본이 들어 있어도 올라가는 트리에는 원격(공개본)을 쓴다.
    git -C data cat-file -e origin/data:elite_network.json 2>/dev/null && git -C data update-index --add --cacheinfo "100644,$(git -C data rev-parse origin/data:elite_network.json),elite_network.json"
  fi
  git -C data diff --cached --quiet || git -C data -c user.name="newsboard-$(hostname -s)" -c user.email=local@users.noreply.github.com commit -qm "local data: $(date '+%Y-%m-%d %H:%M') KST"
  local old_tip; old_tip=$(git -C data rev-parse -q --verify origin/data 2>/dev/null || true)
  bounded_fetch origin data data || { echo "원격 확인 실패: 로컬 큐에 보존"; queue_status; return 1; }
  local new_tip; new_tip=$(git -C data rev-parse -q --verify origin/data 2>/dev/null || true)
  if [ -n "$old_tip" ] && [ -n "$new_tip" ] && [ "$old_tip" != "$new_tip" ] && ! git -C data merge-base --is-ancestor "$old_tip" "$new_tip" 2>/dev/null; then
    # 원격 히스토리가 재작성됨(collect.yml 이 .git 400MB 초과 시 squash·force push).
    # 이때 로컬 트리를 origin/data 위에 그대로 커밋하면 마지막 fetch 이후 CI 가 쌓은 원격 변경을
    # 오래된 로컬 사본으로 되돌리게 된다(2026-12-22 실측: 2,644파일·-60,290줄).
    # 로컬 HEAD 는 백업 브랜치로 남기고 워킹트리를 원격본으로 맞춘다 — 다음 단계가 원격을 바탕으로 다시 만든다.
    local bk; bk="backup-local-$(date '+%Y%m%d%H%M%S')"
    git -C data branch -f "$bk" HEAD 2>/dev/null || true
    git -C data reset -q --hard "$new_tip"
    echo "원격 히스토리 재작성 감지 — 로컬 HEAD를 $bk 에 백업하고 원격본($(git -C data rev-parse --short HEAD))으로 맞춤"
    queue_status; return 2
  fi
  if ! git -C data merge-base --is-ancestor origin/data HEAD; then
    # 원격이 squash 등으로 히스토리가 재작성되었을 때 수백 개 구버전 커밋 rebase 루프 방지:
    # origin/data 기준으로 soft reset 후 로컬 변경분만 단일 커밋으로 깔끔하게 통합
    git -C data reset --soft origin/data
    # 이 기기 작업 트리에 없는 파일은 '지운 것'이 아니라 '체크아웃하지 않은 것'이다.
    # 그대로 커밋하면 CI·다른 기기가 만든 파일이 통째로 삭제된다(2026-12-05 de7c8fb3 에서 300여 건).
    # 원격에 남아 있는 파일은 원격본으로 되살리고, 이 기기가 실제로 지운 파일만 삭제로 남긴다.
    WT=$(git -C data rev-parse --show-toplevel 2>/dev/null)
    git -C data diff --cached --name-only --diff-filter=D -z --no-renames 2>/dev/null \
      | while IFS= read -r -d '' p; do
          [ -n "$p" ] || continue
          [ -e "$WT/$p" ] && continue
          git -C data cat-file -e "origin/data:$p" 2>/dev/null && git -C data checkout -q origin/data -- "$p"
        done
    git -C data commit -qm "local data: $(date '+%Y-%m-%d %H:%M') KST" 2>/dev/null || true
  fi
  # GitHub Actions owns the public run ledger and the summary-gate report
  # (summary_gate.json is written only by collect.yml). A local data checkout
  # can be hours or days behind, so never let its stale copies overwrite the
  # current remote evidence.
  for p in observability/latest.json observability/runs.jsonl summary_gate.json; do
    if git -C data cat-file -e "origin/data:$p" 2>/dev/null; then
      git -C data checkout -q origin/data -- "$p" || { echo "원격본 복원 실패: $p"; queue_status; return 1; }
    fi
  done
  git -C data add -f -- observability/latest.json observability/runs.jsonl summary_gate.json 2>/dev/null || true
  # 기자(reporters_local.json)와 공공데이터(gov/, briefs.json, global_weather.json, db/briefs)는
  # 아이맥의 전용 LaunchAgent(newsboard-journalists 매시 :50, newsboard-gov 매시 :20)만 발행한다.
  # 이 실행기의 data 체크아웃은 원격보다 오래될 수 있어, 원격이 바뀐 뒤 soft reset 하면
  # 오래된 사본이 전용 발행본을 되돌린다(2026-12-31 11:43·11:51 실측). 그래서 항상 원격본을 쓴다.
  for p in reporters_local.json gov briefs.json global_weather.json db/briefs; do
    if git -C data cat-file -e "origin/data:$p" 2>/dev/null; then
      git -C data checkout -q origin/data -- "$p" || { echo "원격본 복원 실패: $p"; queue_status; return 1; }
    fi
  done
  git -C data add -A -- reporters_local.json gov briefs.json global_weather.json db/briefs 2>/dev/null || true
  if ! git -C data diff --cached --quiet; then
    git -C data -c user.name="newsboard-$(hostname -s)" -c user.email=local@users.noreply.github.com \
      commit -qm "local data: preserve current observability"
  fi
  for delay in 0 5 15; do
    [ "$delay" -eq 0 ] || sleep "$delay"
    git -C data push -q origin HEAD:data && { echo "data uploaded"; printf 'uploaded_at=%s\npending_commits=0\n' "$(date '+%Y-%m-%dT%H:%M:%S%z')" > "$B/upload-queue/data.status"; return 0; }
  done
  echo "업로드 보류: 다음 회차가 재시도"; queue_status; return 1
}
sync_data || true
PY="$B/venv/bin/python"
# 백엔드 고르기
BK="${LLM_BACKEND:-auto}"
if [ "$BK" = auto ]; then
  if [ -x "$B/bin/nbai" ] && "$B/bin/nbai" "OK라고만 답해" 5 </dev/null >/dev/null 2>&1; then BK=apple
  elif curl -s -m 3 http://127.0.0.1:11434/api/tags >/dev/null; then BK=ollama
  elif [ -n "${LLM_API_KEY:-}" ]; then BK=api; else BK=none; fi
fi
echo "backend: $BK"
case "$BK" in
  apple)  export LLM_BACKEND=apple NBAI="$B/bin/nbai" ;;
  ollama) export LLM_BACKEND=openai LLM_ENDPOINT=http://127.0.0.1:11434/v1/chat/completions LLM_MODEL="${OLLAMA_MODEL:-qwen2.5:3b}" LLM_API_KEY=ollama LLM_SMALL=1 ;;
  api)    export LLM_BACKEND=openai ;;
  *)      export LLM_BACKEND=openai LLM_API_KEY= ;;
esac
"$PY" scripts/collect.py > "$B/logs/collect.last.log" 2>&1 || { echo "collect failed"; sync_data || true; exit 1; }
# 원본 수집을 분석 결과와 분리하여 즉시 보존한다.
sync_data || true
# 번역·해외 데이터는 AI 심층 분석보다 먼저 갱신한다. 분석이 오래 걸려도 독자가 보는 뉴스는 지연되지 않는다.
run_bounded "${NB_GLOBAL_TIMEOUT:-300}" "$PY" scripts/global_news.py > "$B/logs/global.last.log" 2>&1 || echo "global collect deferred"
sync_data || true
OVERLAY_WRITE=1 LLM_BUDGET=${LLM_BUDGET:-90} "$PY" scripts/enrich.py > "$B/logs/enrich.last.log" 2>&1 || { echo "enrich failed"; tail -5 "$B/logs/enrich.last.log"; sync_data || true; exit 1; }
tail -1 "$B/logs/enrich.last.log"
sync_data || true
find "$B/logs" -name 'run-*.log' -mtime +30 -delete; echo "== end $(date)"
