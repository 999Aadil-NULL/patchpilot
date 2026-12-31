"""Loads .env and exposes per-role LLM configs + global settings."""
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

Role = Literal["planner", "coder"]

DATA_DIR = ROOT / "data"
CACHE_DIR = ROOT / "cache"
RUNS_DIR = ROOT / "runs"


@dataclass(frozen=True)
class RoleConfig:
    base_url: str
    api_key: str
    model: str
    reasoning_effort: str = ""  # optional: low|medium|high for thinking models (OpenAI-compat param)


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GEMINI_DEFAULT_MODEL = "gemini-3-flash-preview"


def role_config(role: Role) -> RoleConfig:
    """Role settings from <ROLE>_* env vars; unset fields fall back to Gemini if GEMINI_API_KEY is set."""
    p = role.upper()
    base_url = _env(f"{p}_BASE_URL")
    api_key = _env(f"{p}_API_KEY")
    model = _env(f"{p}_MODEL")
    gemini_key = _env("GEMINI_API_KEY")
    if gemini_key and (not base_url or base_url == GEMINI_BASE_URL):
        base_url = base_url or GEMINI_BASE_URL
        api_key = api_key or gemini_key
        model = model or GEMINI_DEFAULT_MODEL
    if not (base_url and api_key and model):
        raise RuntimeError(
            f"LLM role '{role}' not configured: set {p}_BASE_URL, {p}_API_KEY, {p}_MODEL in .env"
        )
    return RoleConfig(base_url=base_url, api_key=api_key, model=model,
                      reasoning_effort=_env(f"{p}_REASONING_EFFORT"))


LLM_CACHE: bool = _env("LLM_CACHE", "1") == "1"
LLM_TIMEOUT_S: int = int(_env("LLM_TIMEOUT_S", "900"))
# Server context window in tokens. When set, prompt + max_tokens never exceeds it, and this budget replaces
# LLM_MAX_TOKENS_FLOOR and the doubling on truncation. 0 = not set (old behaviour).
LLM_CONTEXT: int = int(_env("LLM_CONTEXT") or "0")
LLM_THINK_TOKENS: int = int(_env("LLM_THINK_TOKENS") or "6144")   # added to the answer budget for thinking
LLM_THINKING: str = _env("LLM_THINKING") or "default"             # on | off | default (= the model's own default)
LLM_THINKING_JSON: str = _env("LLM_THINKING_JSON")                # JSON calls only; empty = LLM_THINKING
LLM_THINKING_PATCH: str = _env("LLM_THINKING_PATCH")              # PATCH calls only; empty = LLM_THINKING
for _name in ("LLM_THINKING", "LLM_THINKING_JSON", "LLM_THINKING_PATCH"):
    if globals()[_name] not in ("on", "off", "default", *([] if _name == "LLM_THINKING" else [""])):
        raise ValueError(f"{_name} must be on, off or default, not {globals()[_name]!r}")
# Sampling per model alias, as JSON: {"ornith9b": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}}.
# A model listed here ignores the temperature the caller asks for. Models not listed are unchanged.
LLM_SAMPLING: dict = json.loads(_env("LLM_SAMPLING") or "{}")


def thinking_for(kind: str) -> str:
    """Thinking mode for one kind of call: json | patch | text."""
    return {"json": LLM_THINKING_JSON, "patch": LLM_THINKING_PATCH}.get(kind, "") or LLM_THINKING


def sampling_for(model: str) -> dict:
    return dict(LLM_SAMPLING.get(model, {}))

MAX_ATTEMPTS: int = int(_env("MAX_ATTEMPTS", "3"))
# minimum max_tokens sent to the provider (thinking models consume hidden tokens from this budget)
LLM_MAX_TOKENS_FLOOR: int = int(_env("LLM_MAX_TOKENS_FLOOR", "16384"))
# prompts above this estimate get a warning event (Ollama truncates over-limit prompts silently)
LLM_MAX_PROMPT_TOKENS: int = int(_env("LLM_MAX_PROMPT_TOKENS", "30000"))

# Phase 2 harness flags: all off = v1 behaviour plus the H1 fixes
HARNESS_LINT: bool = _env("HARNESS_LINT", "0") == "1"
HARNESS_FOCUS: bool = _env("HARNESS_FOCUS", "0") == "1"
HARNESS_SAMPLES: int = int(_env("HARNESS_SAMPLES", "1"))
HARNESS_SBFL: bool = _env("HARNESS_SBFL", "0") == "1"
# How PATCH asks for edits: SEARCH/REPLACE text blocks, or the edit_file tool (agent/edit_tool.py)
HARNESS_EDIT_FORMAT: str = _env("HARNESS_EDIT_FORMAT") or "text"
if HARNESS_EDIT_FORMAT not in ("text", "tool"):
    raise ValueError(f"HARNESS_EDIT_FORMAT must be text or tool, not {HARNESS_EDIT_FORMAT!r}")

# REPRODUCE: v1 = the model writes a failing script; flip = it shows the bug and code builds the test (agent/flip.py)
HARNESS_REPRO: str = _env("HARNESS_REPRO") or "v1"
if HARNESS_REPRO not in ("v1", "flip"):
    raise ValueError(f"HARNESS_REPRO must be v1 or flip, not {HARNESS_REPRO!r}")
# RETRIEVE: v1 = BM25 on names, file pick and exploration by the model; v2 = agent/localize/v2.py, no model call
HARNESS_RETRIEVAL: str = _env("HARNESS_RETRIEVAL") or "v1"
if HARNESS_RETRIEVAL not in ("v1", "v2"):
    raise ValueError(f"HARNESS_RETRIEVAL must be v1 or v2, not {HARNESS_RETRIEVAL!r}")
RETRIEVAL_TOKENS: int = int(_env("RETRIEVAL_TOKENS") or "6000")   # code shown in prompts, for v2 and HARNESS_FILL
# with HARNESS_RETRIEVAL=v1: 0 = its old prompt; v1 = filled up to RETRIEVAL_TOKENS; merge = v1 and v2 results together,
# up to twice RETRIEVAL_TOKENS (agent/localize/fill.py)
HARNESS_FILL: str = _env("HARNESS_FILL") or "0"
if HARNESS_FILL not in ("0", "v1", "merge"):
    raise ValueError(f"HARNESS_FILL must be 0, v1 or merge, not {HARNESS_FILL!r}")
# 1 = an accepted script must pass after the patch; 0 = scripts (v1 and flip) are only shown and the existing tests decide
HARNESS_SCRIPT_VETO: bool = (_env("HARNESS_SCRIPT_VETO") or "1") == "1"

# PATCH: v1 = one prompt per attempt; steps = DIAGNOSE, LOOK UP, WRITE, RUN (agent/steps.py)
HARNESS_PATCH: str = _env("HARNESS_PATCH") or "v1"
if HARNESS_PATCH not in ("v1", "steps"):
    raise ValueError(f"HARNESS_PATCH must be v1 or steps, not {HARNESS_PATCH!r}")
if HARNESS_PATCH == "steps" and (HARNESS_SAMPLES != 1 or HARNESS_EDIT_FORMAT != "text"):
    raise ValueError("HARNESS_PATCH=steps needs HARNESS_SAMPLES=1 and HARNESS_EDIT_FORMAT=text")
# 1 = values recorded while a flip script ran are shown to DIAGNOSE and WRITE as a hint
HARNESS_TRACE: bool = _env("HARNESS_TRACE", "0") == "1"
if HARNESS_TRACE and (HARNESS_PATCH != "steps" or HARNESS_REPRO != "flip"):
    raise ValueError("HARNESS_TRACE=1 needs HARNESS_PATCH=steps and HARNESS_REPRO=flip")


def run_config() -> dict:
    """Flags and model ids, recorded on every run so results can be attributed."""
    return {"HARNESS_LINT": HARNESS_LINT, "HARNESS_FOCUS": HARNESS_FOCUS, "HARNESS_SAMPLES": HARNESS_SAMPLES,
            "HARNESS_SBFL": HARNESS_SBFL, "HARNESS_EDIT_FORMAT": HARNESS_EDIT_FORMAT, "HARNESS_REPRO": HARNESS_REPRO,
            "HARNESS_SCRIPT_VETO": HARNESS_SCRIPT_VETO,
            "HARNESS_RETRIEVAL": HARNESS_RETRIEVAL, "RETRIEVAL_TOKENS": RETRIEVAL_TOKENS,
            "HARNESS_FILL": HARNESS_FILL, "HARNESS_PATCH": HARNESS_PATCH, "HARNESS_TRACE": HARNESS_TRACE,
            "LLM_THINKING": LLM_THINKING,
            "LLM_THINKING_JSON": thinking_for("json"), "LLM_THINKING_PATCH": thinking_for("patch"),
            "LLM_SAMPLING": LLM_SAMPLING, "LLM_CONTEXT": LLM_CONTEXT,
            "LLM_THINK_TOKENS": LLM_THINK_TOKENS, "MAX_ATTEMPTS": MAX_ATTEMPTS, "planner_model": role_config("planner").model,
            "coder_model": role_config("coder").model}
