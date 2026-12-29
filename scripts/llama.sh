#!/usr/bin/env bash
# Start llama-server (official ggml-org/llama.cpp build) for one Phase 4 model, in the foreground.
#   scripts/llama.sh qwen7b|ornith9b|moe35b
# Serves http://127.0.0.1:8080/v1 with the alias as model name. Set LLM_CONTEXT to the context printed at start.
# Overrides: LLAMA_CTX (context), LLAMA_NCMOE (moe35b: layers whose experts stay on the CPU), LLAMA_PORT,
# LLAMA_LOAD (moe35b: mmap or none, see llama-server --help).
set -euo pipefail
ALIAS="${1:-}"
LLAMA_ROOT="${LLAMA_ROOT:-$HOME/llama.cpp/b13368}"
BIN="$LLAMA_ROOT/llama-b13368"
export LD_LIBRARY_PATH="$BIN:$LLAMA_ROOT/cudart-llama-b13368-bin-ubuntu-cuda-13.5-x64"
MODELS="${MODELS_DIR:-$HOME/models}"
THINK="${LLM_THINK_TOKENS:-6144}"

EXTRA=()
case "$ALIAS" in
  qwen7b)    # the file Ollama already downloaded
    MODEL="$HOME/.ollama/models/blobs/sha256-60e05f2100071479f596b964f89f510f057ce397ea22f2833a0cfe029bfc2463"
    CTX="${LLAMA_CTX:-32768}" ;;
  ornith9b)
    MODEL="$MODELS/ornith9b/Ornith-1.5-9B-Q4_K_M.gguf"
    CTX="${LLAMA_CTX:-49152}"
    EXTRA+=(--reasoning-budget "$THINK") ;;
  moe35b)
    MODEL="$MODELS/moe35b/qwen36-reap50-Q4_K_M-imat.gguf"
    CTX="${LLAMA_CTX:-32768}"
    EXTRA+=(--n-cpu-moe "${LLAMA_NCMOE:-23}" --load-mode "${LLAMA_LOAD:-mmap}" --reasoning-budget "$THINK") ;;
  *) echo "usage: $0 qwen7b|ornith9b|moe35b" >&2; exit 2 ;;
esac
[ -f "$MODEL" ] || { echo "model file not found: $MODEL" >&2; exit 1; }
if pgrep -x llama-server > /dev/null; then echo "a llama-server is already running; serve one model at a time" >&2; exit 1; fi

echo "$ALIAS: context $CTX"
# --cache-ram 0: the default keeps up to 8 GB of old prompts in RAM. --fit off: never change these settings silently.
exec "$BIN/llama-server" --model "$MODEL" --alias "$ALIAS" --host 127.0.0.1 --port "${LLAMA_PORT:-8080}" \
  --ctx-size "$CTX" --gpu-layers all --fit off --parallel 1 --flash-attn on \
  --cache-type-k q8_0 --cache-type-v q8_0 --cache-ram 0 --jinja --no-mmproj --no-context-shift \
  ${EXTRA[@]+"${EXTRA[@]}"}
