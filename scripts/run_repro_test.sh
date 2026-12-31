#!/usr/bin/env bash
# D2 and D3: run PLAN, LOCALIZE and REPRODUCE with ornith9b (thinking off), once with v1 scripts and once with flip.
#
#   scripts/run_repro_test.sh data/dev15b.json p4-d2b        # results/p4-d2b-v1/ and results/p4-d2b-flip/
#   scripts/run_repro_test.sh data/dev15.json d2b-dev flip   # one mode only
#   scripts/run_repro_test.sh data/dev25.json p4-d3 flip     # new scripts for the D3 final check
#
# Resumable: issues already in results/<tag>/batch_results.json are skipped. An issue that failed because of the model
# server or Docker is not recorded and is tried again in the second pass. v1 runs first; flip then takes the same PLAN
# and LOCALIZE replies from the cache, so both write their scripts from the same context. No patches and no grading.
set -uo pipefail
cd "$(dirname "$0")/.."
[ $# -eq 2 ] || [ $# -eq 3 ] || { echo "usage: $0 <ids file> <tag prefix> [v1|flip]" >&2; exit 2; }
IDS_FILE=$1
PREFIX=$2
case "$IDS_FILE" in *eval20*) echo "eval20 is for final comparisons only" >&2; exit 2 ;; esac
SCRATCH=runs/d2
mkdir -p "$SCRATCH"
LOG=$SCRATCH/$PREFIX.log
log() { echo "$(date '+%F %T')  $*" | tee -a "$LOG"; }

exec 9> "$SCRATCH/lock"
flock -n 9 || { echo "already running" >&2; exit 1; }
if pgrep -x llama-server > /dev/null; then log "STOP: another llama-server is running"; exit 1; fi

export HARNESS_LINT=1 HARNESS_FOCUS=0 HARNESS_SAMPLES=1 HARNESS_SBFL=0 HARNESS_EDIT_FORMAT=text MAX_ATTEMPTS=3
export HARNESS_SCRIPT_VETO=0 HARNESS_RETRIEVAL=v1 HARNESS_FILL=${HARNESS_FILL:-0}      # D3 used merge; 0 again since P0P1
export LLM_THINKING=off LLM_THINKING_JSON="" LLM_THINKING_PATCH="" LLM_THINK_TOKENS=6144 LLM_TIMEOUT_S=900 LLM_CACHE=1
export LLM_CONTEXT=49152 LLAMA_CTX=49152 LLM_SAMPLING='{"ornith9b": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}}'
for r in PLANNER CODER; do
  export "${r}_BASE_URL=http://127.0.0.1:8080/v1" "${r}_API_KEY=local" "${r}_REASONING_EFFORT=" "${r}_MODEL=ornith9b"
done

scripts/llama.sh ornith9b >> "$SCRATCH/server.log" 2>&1 9>&- &
SERVER=$!
stop_server() { pkill -P "$SERVER" 2> /dev/null; kill "$SERVER" 2> /dev/null; wait "$SERVER" 2> /dev/null; }
trap stop_server EXIT
trap 'log interrupted; exit 130' INT TERM
for _ in $(seq 300); do
  curl -sf -m 5 http://127.0.0.1:8080/health > /dev/null 2>&1 && break
  kill -0 "$SERVER" 2> /dev/null || { log "STOP: the server exited, see $SCRATCH/server.log"; exit 1; }
  sleep 2
done
curl -sf -m 5 http://127.0.0.1:8080/v1/models | grep -q '"ornith9b"' || { log "STOP: ornith9b is not answering"; exit 1; }

rc=0
for mode in ${3:-v1 flip}; do
  log "$mode: start"
  for pass in 1 2; do
    HARNESS_REPRO=$mode uv run python -u -m scripts.run_batch --ids-file "$IDS_FILE" --tag "$PREFIX-$mode" \
      --timeout-min 45 --stop-after reproduce --infra-retry >> "$LOG" 2>&1 9>&-
    rc=$?
    [ "$rc" -eq 0 ] && break
  done
  log "$mode: finished (exit $rc)"
done
exit "$rc"
