#!/usr/bin/env bash
# D1: retrieve for one half of dev100. v1-full needs ornith9b (thinking off); the other two versions use no model.
#
#   scripts/run_retrieval_test.sh tune v1-full          # versions: v1-nollm v1-full v2
#   scripts/run_retrieval_test.sh check                  # all three, one after the other; only on committed code
#
# Resumable: issues that already have a file in runs/d1/<half>/<version>/ are skipped. Results: scripts/eval_retrieval.py.
set -uo pipefail
cd "$(dirname "$0")/.."
[ $# -ge 1 ] || { echo "usage: $0 tune|check|extra [version...]" >&2; exit 2; }
HALF=$1; shift
[ $# -gt 0 ] || set -- v1-nollm v1-full v2
mkdir -p runs/d1
exec 9> runs/d1/lock
flock -n 9 || { echo "already running" >&2; exit 1; }
export LLM_THINKING=off LLM_THINKING_JSON="" LLM_THINKING_PATCH="" LLM_THINK_TOKENS=6144 LLM_TIMEOUT_S=900 LLM_CACHE=1
export LLM_CONTEXT=49152 LLAMA_CTX=49152 LLM_SAMPLING='{"ornith9b": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}}'
for r in PLANNER CODER; do
  export "${r}_BASE_URL=http://127.0.0.1:8080/v1" "${r}_API_KEY=local" "${r}_REASONING_EFFORT=" "${r}_MODEL=ornith9b"
done
SERVER=""
stop_server() { [ -z "$SERVER" ] || { pkill -P "$SERVER"; kill "$SERVER"; wait "$SERVER"; } 2> /dev/null; SERVER=""; }
trap stop_server EXIT
trap 'exit 130' INT TERM
for version in "$@"; do
  if [ "$version" = v1-full ]; then
    if pgrep -x llama-server > /dev/null; then echo "STOP: another llama-server is running"; exit 1; fi
    scripts/llama.sh ornith9b > runs/d1/server.log 2>&1 9>&- &
    SERVER=$!
    for _ in $(seq 300); do
      curl -sf -m 5 http://127.0.0.1:8080/health > /dev/null 2>&1 && break
      kill -0 "$SERVER" 2> /dev/null || { echo "STOP: the server exited, see runs/d1/server.log"; exit 1; }
      sleep 2
    done
  fi
  uv run python -u -m scripts.eval_retrieval --half "$HALF" --run "$version" 9>&- || exit 1
  stop_server
done
