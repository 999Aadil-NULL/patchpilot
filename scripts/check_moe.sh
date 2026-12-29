#!/usr/bin/env bash
# The final check for moe35b (docs/DESIGN.md, S3). It decides once: PASS, or dropped for good.
#
#   scripts/check_moe.sh                      # checks the conditions first and refuses to run if one is not met
#   scripts/check_moe.sh --rehearse qwen7b    # same measurement with a small model: no conditions, nothing saved
#
# Before running it: set memory=9GB in C:\Users\<you>\.wslconfig, quit Docker Desktop, close VS Code, run
# `wsl --shutdown` in PowerShell, then open a plain Ubuntu terminal. It takes about 3 minutes.
# Rule: above 8 tokens/s in every 3-second window, and at least 1.5 GB of Windows RAM free while generating.
set -euo pipefail
cd "$(dirname "$0")/.."
export LLAMA_LOAD=dio LLAMA_NCMOE="${LLAMA_NCMOE:-22}"   # 22 left more Windows RAM free than 23 in S1b
RESULT=results/s1/moe35b-check.json

if [ "${1:-}" = "--rehearse" ]; then
  exec uv run python -m scripts.check_moe --rehearse "${2:?give a model alias}"
fi
[ $# -eq 0 ] || { echo "usage: $0 [--rehearse <alias>]" >&2; exit 2; }

if [ -f "$RESULT" ]; then
  echo "Already decided, no retries. $RESULT says: $(grep '"verdict"' "$RESULT")"
  echo "(STARTED means the check never finished, which counts as FAIL.)"
  exit 2
fi

bad=()
mem=$(awk '/MemTotal/ {print int($2 / 1024)}' /proc/meminfo)
{ [ "$mem" -le 9216 ] && [ "$mem" -ge 8192 ]; } || bad+=("WSL has ${mem} MB of RAM; set memory=9GB in .wslconfig, then run: wsl --shutdown")
if ! win=$(powershell.exe -NoProfile -Command "Get-Process | Select-Object -ExpandProperty ProcessName" 2>/dev/null | tr -d '\r'); then
  bad+=("cannot reach powershell.exe, so Windows RAM cannot be measured")
fi
grep -qi "docker" <<< "$win" && bad+=("Docker Desktop is running on Windows")
grep -qix "code" <<< "$win" && bad+=("VS Code is running on Windows")
pgrep -f "[.]vscode-server" > /dev/null && bad+=("the VS Code server is running in WSL")
[ "${TERM_PROGRAM:-}" = "vscode" ] && bad+=("this is a VS Code terminal; use a plain one")
pgrep -x llama-server > /dev/null && bad+=("a llama-server is already running")
curl -s -m 3 http://127.0.0.1:11434/api/ps 2>/dev/null | grep -q '"name"' && bad+=("Ollama has a model loaded; run: ollama stop <model>")
ls runs/s1_dev/prompts/*.json > /dev/null 2>&1 || bad+=("no dev prompts in runs/s1_dev/prompts")

if [ ${#bad[@]} -gt 0 ]; then
  echo "NOT RUN: the conditions are not met. Nothing was tested and nothing was recorded."
  printf '  - %s\n' "${bad[@]}"
  exit 2
fi
exec uv run python -m scripts.check_moe
