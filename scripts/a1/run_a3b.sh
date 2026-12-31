#!/usr/bin/env bash
# The second half of A3 (docs/DESIGN.md, A3b): the shell agent on the other 20 P0/P1 issues, then official grading, then the report.
#
#   scripts/a1/run_a3b.sh --check                                  # looks at everything it needs, starts nothing
#   tmux new-session -d -s a3b scripts/a1/run_a3b.sh               # the whole run
#
# Resumable: the same command again skips finished issues and finished gradings. Log: runs/a1/a3b.log.
# Report: results/a1/a3b-notes.md. It commits nothing.
set -uo pipefail
cd "$(dirname "$0")/../.."
FROZEN=ef16840    # the commit the first half ran on
LOG=runs/a1/a3b.log
PY=.venv/bin/python
export HF_HUB_OFFLINE=1
say() { mkdir -p runs/a1; echo "$(date '+%F %T')  $*" | tee -a "$LOG"; }

check() {    # prints every problem, returns 1 if there is one
  local bad=0
  no() { echo "PROBLEM: $*"; bad=1; }
  git diff --quiet "$FROZEN" -- scripts/a1/run_agent.py scripts/a1/a1.yaml scripts/a1/hide_history.sh scripts/a1/run_a1.sh scripts/llama.sh \
    || no "the agent's files are not the ones of the first half ($FROZEN)"
  [ "$(git -C "$HOME/tools/mini-swe-agent" describe --tags --dirty 2>/dev/null)" = v3.1.0 ] || no "mini-SWE-agent is not a clean v3.1.0"
  [ -x "$HOME/tools/mini-swe-agent/.venv/bin/python" ] || no "mini-SWE-agent has no virtual environment"
  [ -f "$HOME/models/ornith9b/Ornith-1.5-9B-Q4_K_M.gguf" ] || no "the model file is missing"
  nvidia-smi > /dev/null 2>&1 || no "the graphics card is not visible"
  if pgrep -x llama-server > /dev/null; then no "a llama-server is already running"; fi
  if ! timeout 20 docker info > /dev/null 2>&1; then no "Docker is not running: start Docker Desktop on Windows"; else
    local images image
    images=$($PY -c "
from agent.sandbox import image_name
from scripts.a1.export_tasks import issue_ids
print('\n'.join(image_name(i) for i in issue_ids('a3b')))") || no "cannot list the issues"
    for image in $images; do docker image inspect "$image" > /dev/null 2>&1 || no "Docker image missing: $image"; done
  fi
  for f in results/a1/a3.json results/p4-p0-fill0/batch_results.json results/p4-p0-fill0/labels.json; do [ -f "$f" ] || no "missing: $f"; done
  return $bad
}

if [ "${1:-}" = --check ]; then
  check || exit 1
  echo "ready, nothing was started. $(ls runs/a1/a3b/*.traj.json 2>/dev/null | wc -l) of 20 issues have been started so far."
  exit 0
fi
[ $# -eq 0 ] || { echo "usage: $0 [--check]" >&2; exit 2; }
problems=$(check) || { say "STOP: $problems"; exit 1; }
A1_STEPS=250 scripts/a1/run_a1.sh a3b off a3b || { say "STOP: the agent run did not start or was interrupted"; exit 1; }
$PY -m scripts.a1.report_a3b 2>&1 | tee -a "$LOG"
[ "${PIPESTATUS[0]}" = 0 ] || { say "STOP: no report yet. Start the same command again"; exit 1; }
say "=== finished: results/a1/a3b-notes.md"
