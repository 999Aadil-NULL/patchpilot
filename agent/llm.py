"""Provider-agnostic LLM client: text completion, JSON extraction/validation, disk cache, usage log.

All providers go through the openai SDK via base_url. If a provider is not OpenAI-compatible
(e.g. Meta at the final stage), add ONE adapter class with the same `complete()` signature as
OpenAICompatProvider and select it in `_provider_for()`. Nothing else changes.
"""
from __future__ import annotations

import contextvars
import hashlib
import json
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Literal, TypeVar

import httpx
import openai
from openai import OpenAI
from pydantic import BaseModel, ValidationError
from tenacity import retry, retry_if_exception, wait_exponential

from agent import config
from agent.config import CACHE_DIR, RoleConfig, role_config
from agent.events import emit, save_step

Role = Literal["planner", "coder"]
T = TypeVar("T", bound=BaseModel)

LLM_CACHE_DIR = CACHE_DIR / "llm"


class LLMError(RuntimeError):
    pass


# ---------------------------------------------------------------- run context + usage
# Set by the orchestrator so llm_call events land in the right run without changing signatures.
_run_ctx: contextvars.ContextVar[tuple[str, str] | None] = contextvars.ContextVar("_run_ctx", default=None)


def set_run_context(run_id: str | None, stage: str = "llm") -> None:
    _run_ctx.set((run_id, stage) if run_id else None)


@dataclass
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    calls: int = 0
    cached_calls: int = 0


_usage = Usage()
_usage_lock = threading.Lock()


def get_usage() -> Usage:
    with _usage_lock:
        return Usage(**_usage.__dict__)


def reset_usage() -> None:
    global _usage
    with _usage_lock:
        _usage = Usage()


# ---------------------------------------------------------------- providers
@dataclass
class Completion:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    finish_reason: str = ""
    thinking: str = ""                    # reasoning text; logged by length, never part of the answer
    thinking_tokens: int | None = None    # None when unknown
    prompt_tps: float | None = None
    output_tps: float | None = None
    model_s: float | None = None          # time the server spent computing; excludes machine pauses
    tool_calls: list[dict] = field(default_factory=list)   # [{"id", "name", "arguments"}]; only when tools were sent

    @property
    def empty(self) -> bool:
        return not self.text.strip() and not self.tool_calls


class InvalidJSON(LLMError):
    """complete_json got no valid JSON, not even after its repair call."""


class EmptyReply(LLMError):
    """The model answered with nothing."""


class ContextBudgetError(LLMError):
    """The prompt leaves too little of LLM_CONTEXT for an answer."""


class QuotaExhausted(LLMError):
    """Hard quota (e.g. requests-per-day) — retrying won't help."""


_HARD_QUOTA_MARKERS = ("PerDay", "per day", "insufficient_quota", "billing")


def _is_hard_quota(exc: BaseException) -> bool:
    if not isinstance(exc, openai.APIStatusError) or exc.status_code != 429:
        return False
    body = str(getattr(exc, "body", "")) + str(exc)
    return any(m in body for m in _HARD_QUOTA_MARKERS)


def _retryable(exc: BaseException) -> bool:
    if _is_hard_quota(exc):
        return False
    if isinstance(exc, (openai.RateLimitError, openai.APITimeoutError, openai.APIConnectionError,
                        openai.InternalServerError)):
        return True
    if isinstance(exc, openai.APIStatusError):
        return exc.status_code == 429 or exc.status_code >= 500
    return False


MAX_TRIES = 6
MAX_TIMEOUTS = 2   # the first try plus one retry: each timeout already costs LLM_TIMEOUT_S


def _stop_retrying(state) -> bool:
    exc = state.outcome.exception() if state.outcome else None
    if isinstance(exc, openai.APITimeoutError):
        state.timeouts = getattr(state, "timeouts", 0) + 1
        if state.timeouts >= MAX_TIMEOUTS:
            return True
    return state.attempt_number >= MAX_TRIES


_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)


def split_thinking(content: str) -> tuple[str, str]:
    """(answer, thinking) for servers that leave <think> blocks in the content. A block that never closes was
    cut off: there is no answer."""
    thinking = "".join(_THINK_RE.findall(content))
    answer = _THINK_RE.sub("", content)
    if answer.lstrip().startswith("<think>"):
        return "", thinking + answer
    return (answer.lstrip("\n") if thinking else content), thinking


class OpenAICompatProvider:
    def __init__(self, cfg: RoleConfig):
        self.cfg = cfg
        self.client = OpenAI(base_url=cfg.base_url, api_key=cfg.api_key,
                             timeout=config.LLM_TIMEOUT_S, max_retries=0)
        self._no_tokenizer = False

    # per-minute rate limits on free tiers need long waits: 5s, 10s, 20s, 40s, 60s
    @retry(retry=retry_if_exception(_retryable), stop=_stop_retrying,
           wait=wait_exponential(multiplier=5, min=5, max=60), reraise=True)
    def complete(self, messages: list[dict], temperature: float, max_tokens: int,
                 thinking: str = "default", sampling: dict | None = None,
                 tools: list[dict] | None = None) -> Completion:
        kw: dict = {}
        body = dict(sampling or {})   # top_p, top_k, ...: sent as given
        if thinking != "default":
            body["chat_template_kwargs"] = {"enable_thinking": thinking == "on"}
        if tools:
            kw["tools"] = tools
            body["parallel_tool_calls"] = True   # llama-server allows only one call per reply otherwise
        if body:
            kw["extra_body"] = body
        if self.cfg.reasoning_effort:
            kw["reasoning_effort"] = self.cfg.reasoning_effort
        resp = self.client.chat.completions.create(
            model=self.cfg.model, messages=messages,
            temperature=temperature, max_tokens=max_tokens, **kw,
        )
        choice = resp.choices[0] if resp.choices else None
        text, inline = split_thinking((choice.message.content or "") if choice else "")
        separate = (getattr(choice.message, "reasoning_content", None) or "") if choice else ""
        u = resp.usage
        details = getattr(u, "completion_tokens_details", None)
        timings = getattr(resp, "timings", None) or {}   # llama-server only
        return Completion(text=text,
                          tokens_in=getattr(u, "prompt_tokens", 0) or 0,
                          tokens_out=getattr(u, "completion_tokens", 0) or 0,
                          finish_reason=(choice.finish_reason or "") if choice else "",
                          thinking=separate + inline,
                          thinking_tokens=getattr(details, "reasoning_tokens", None),
                          prompt_tps=timings.get("prompt_per_second"),
                          output_tps=timings.get("predicted_per_second"),
                          model_s=(timings["prompt_ms"] + timings["predicted_ms"]) / 1000
                          if "prompt_ms" in timings and "predicted_ms" in timings else None,
                          tool_calls=[{"id": t.id or f"call_{i}", "name": t.function.name or "",
                                       "arguments": t.function.arguments or ""}
                                      for i, t in enumerate((choice.message.tool_calls or []) if choice else [])
                                      if t.type == "function"] if tools else [])

    def _post(self, path: str, body: dict) -> dict:
        """llama-server endpoints outside /v1."""
        root = self.cfg.base_url.rstrip("/").removesuffix("/v1")
        r = httpx.post(f"{root}{path}", json=body, timeout=30,
                       headers={"Authorization": f"Bearer {self.cfg.api_key}"})
        r.raise_for_status()
        return r.json()

    def count_text(self, text: str) -> int | None:
        """Exact token count, or None if the server has no tokenizer endpoint."""
        if self._no_tokenizer:
            return None
        try:
            return len(self._post("/tokenize", {"content": text, "add_special": True, "parse_special": True})["tokens"])
        except (httpx.HTTPError, KeyError, ValueError):
            self._no_tokenizer = True
            return None

    def count_prompt(self, messages: list[dict], thinking: str = "default",
                     tools: list[dict] | None = None) -> int | None:
        """Exact size of the prompt after the chat template, or None if the server cannot tell."""
        if self._no_tokenizer:
            return None
        body: dict = {"messages": messages, **({"tools": tools} if tools else {})}
        if thinking != "default":
            body["chat_template_kwargs"] = {"enable_thinking": thinking == "on"}
        try:
            return self.count_text(self._post("/apply-template", body)["prompt"])
        except (httpx.HTTPError, KeyError, ValueError):
            self._no_tokenizer = True
            return None


_providers: dict[tuple, OpenAICompatProvider] = {}


def _provider_for(cfg: RoleConfig) -> OpenAICompatProvider:
    key = (cfg.base_url, cfg.api_key, cfg.model)
    if key not in _providers:
        _providers[key] = OpenAICompatProvider(cfg)
    return _providers[key]


# ---------------------------------------------------------------- cache
def _cache_key(cfg: RoleConfig, messages: list[dict], temperature: float, max_tokens: int,
               sample_idx: int = 0, *, thinking: str | None = None, sampling: dict | None = None,
               tools: list[dict] | None = None) -> str:
    fields = {"base_url": cfg.base_url, "model": cfg.model, "messages": messages,
              "temperature": temperature, "max_tokens": max_tokens}
    # everything below is added only when set, so existing cache entries stay valid
    if sample_idx:
        fields["sample_idx"] = sample_idx
    thinking = thinking or config.LLM_THINKING
    if thinking != "default":
        fields["thinking"] = thinking
    if sampling:
        fields["sampling"] = sampling
    if tools:   # HARNESS_EDIT_FORMAT=tool
        fields["tools"] = tools
    if config.LLM_CONTEXT:
        fields["context"] = config.LLM_CONTEXT
        if thinking != "off":
            fields["think_tokens"] = config.LLM_THINK_TOKENS
    blob = json.dumps(fields, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def _cache_get(key: str) -> Completion | None:
    p = LLM_CACHE_DIR / f"{key}.json"
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return Completion(text=d["text"], tokens_in=d.get("tokens_in", 0), tokens_out=d.get("tokens_out", 0),
                          finish_reason=d.get("finish_reason", ""), tool_calls=d.get("tool_calls", []))
    except (json.JSONDecodeError, KeyError):
        return None


def _cache_put(key: str, c: Completion, model: str) -> None:
    LLM_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = LLM_CACHE_DIR / f"{key}.tmp"
    entry = {"model": model, "text": c.text, "tokens_in": c.tokens_in, "tokens_out": c.tokens_out, "ts": time.time()}
    if c.tool_calls:
        entry.update(tool_calls=c.tool_calls, finish_reason=c.finish_reason)
    tmp.write_text(json.dumps(entry), encoding="utf-8")
    tmp.replace(LLM_CACHE_DIR / f"{key}.json")


# ---------------------------------------------------------------- prompt-size guard
CHARS_PER_TOKEN = 3.5


def _estimate_prompt_tokens(messages: list[dict]) -> int:
    return int(sum(len(m.get("content") or "") for m in messages) / CHARS_PER_TOKEN)


def _warn_if_prompt_large(role: Role, messages: list[dict]) -> None:
    """Warn only: the call still goes out unchanged. `warning` keeps the UI from marking the stage as failed."""
    estimate = _estimate_prompt_tokens(messages)
    ctx = _run_ctx.get()
    if ctx and estimate > config.LLM_MAX_PROMPT_TOKENS:
        emit(ctx[0], ctx[1], "error", error="prompt_near_limit", warning=True, role=role,
             estimated_tokens=estimate, limit=config.LLM_MAX_PROMPT_TOKENS)


# ---------------------------------------------------------------- context budget (LLM_CONTEXT)
MIN_PART_TOKENS = 2048          # least worth sending, for the thinking part and for the answer
SAFE_CHARS_PER_TOKEN = 2.5      # densest saved prompt (sympy); used only when the server cannot count
ESTIMATE_MARGIN = 1.10


def _emit_info(message: str, **kw) -> None:
    ctx = _run_ctx.get()
    if ctx:
        emit(ctx[0], ctx[1], "info", message=message, **kw)


def _prompt_tokens(provider, messages: list[dict], thinking: str, tools: list[dict] | None = None) -> int:
    n = provider.count_prompt(messages, thinking, **({"tools": tools} if tools else {}))
    if n is not None:
        return n
    chars = sum(len(m.get("content") or "") + len(json.dumps(m.get("tool_calls") or "")) for m in messages)
    return int((chars + len(json.dumps(tools or ""))) / SAFE_CHARS_PER_TOKEN * ESTIMATE_MARGIN)


def plan_budget(prompt_tokens: int, max_tokens: int, thinking: str) -> tuple[int, str]:
    """(max_tokens to send, thinking mode to send) so that prompt + max_tokens fits LLM_CONTEXT.

    The answer keeps its budget first; thinking gets what is left. `default` also reserves room for thinking,
    because the model may think by itself.
    """
    room = config.LLM_CONTEXT - prompt_tokens
    if room < min(MIN_PART_TOKENS, max_tokens):
        raise ContextBudgetError(f"prompt has {prompt_tokens} tokens; only {max(room, 0)} of LLM_CONTEXT="
                                 f"{config.LLM_CONTEXT} are left for the answer")
    answer = min(max_tokens, room)
    if thinking == "off":
        return answer, "off"
    think = min(config.LLM_THINK_TOKENS, room - answer)
    if think < min(MIN_PART_TOKENS, config.LLM_THINK_TOKENS):
        return answer, "off"
    return answer + think, thinking


def _complete_in_budget(provider, role: Role, messages: list[dict], temperature: float, max_tokens: int,
                        mode: str, **kw) -> Completion:
    """One reply that respects LLM_CONTEXT, plus at most one retry without thinking."""
    prompt = _prompt_tokens(provider, messages, mode, kw.get("tools"))
    try:
        budget, thinking = plan_budget(prompt, max_tokens, mode)
    except ContextBudgetError as e:
        ctx = _run_ctx.get()
        if ctx:
            emit(ctx[0], ctx[1], "error", error="context_budget", role=role, prompt_tokens=prompt,
                 limit=config.LLM_CONTEXT, detail=str(e))
        raise
    if thinking != mode:
        _emit_info("thinking_skipped", role=role, prompt_tokens=prompt, limit=config.LLM_CONTEXT)
    comp = provider.complete(messages, temperature, budget, thinking=thinking, **kw)
    if thinking != "off" and (comp.finish_reason == "length" or comp.empty):
        _emit_info("retry_without_thinking", role=role, finish_reason=comp.finish_reason, max_tokens=budget,
                   tokens_out=comp.tokens_out, thinking_chars=len(comp.thinking), answer_chars=len(comp.text))
        prompt = _prompt_tokens(provider, messages, "off", kw.get("tools"))   # the template can differ by a few tokens
        first = comp
        comp = provider.complete(messages, temperature, plan_budget(prompt, max_tokens, "off")[0], thinking="off",
                                 **kw)
        comp.tokens_in += first.tokens_in                    # both calls were paid for
        comp.tokens_out += first.tokens_out
        if comp.model_s is not None and first.model_s is not None:
            comp.model_s += first.model_s
    if comp.thinking and comp.thinking_tokens is None:
        comp.thinking_tokens = provider.count_text(comp.thinking)
    return comp


# ---------------------------------------------------------------- public API
def complete(role: Role, messages: list[dict], *, temperature: float = 0.2, max_tokens: int = 4096,
             sample_idx: int = 0, kind: str = "text") -> str:
    """`kind` (json | patch | text) selects the thinking mode; see config.thinking_for."""
    return _complete(role, messages, temperature, max_tokens, sample_idx, kind).text


def complete_with_tools(role: Role, messages: list[dict], tools: list[dict], *, temperature: float = 0.2,
                        max_tokens: int = 4096, sample_idx: int = 0, kind: str = "text") -> Completion:
    """Like complete(), but offers tools and returns the whole Completion. The caller reads tool_calls; nothing
    is executed. Used only for agent.edit_tool."""
    return _complete(role, messages, temperature, max_tokens, sample_idx, kind, tools)


def _complete(role: Role, messages: list[dict], temperature: float, max_tokens: int, sample_idx: int, kind: str,
              tools: list[dict] | None = None) -> Completion:
    cfg = role_config(role)
    thinking, sampling = config.thinking_for(kind), config.sampling_for(cfg.model)
    temperature = sampling.pop("temperature", temperature)
    key = _cache_key(cfg, messages, temperature, max_tokens, sample_idx, thinking=thinking, sampling=sampling,
                     tools=tools)
    t0 = time.time()
    cached = False
    comp = _cache_get(key) if config.LLM_CACHE else None
    if comp is not None:
        cached = True
    else:
        _warn_if_prompt_large(role, messages)
        # thinking models spend hidden reasoning tokens from the same budget → enforce a floor,
        # and on finish_reason=length retry with a doubled budget (truncated output is never cached)
        budget = max(max_tokens, config.LLM_MAX_TOKENS_FLOOR)
        comp = None
        # unset = the old call, without the arguments
        kw: dict = {"sampling": sampling} if sampling else {}
        if tools:
            kw["tools"] = tools
        for _ in range(3):
            try:
                if config.LLM_CONTEXT:
                    comp = _complete_in_budget(_provider_for(cfg), role, messages, temperature, max_tokens,
                                               thinking, **kw)
                    break
                comp = _provider_for(cfg).complete(messages, temperature, budget, **kw,
                                                    **({} if thinking == "default" else {"thinking": thinking}))
            except ContextBudgetError:
                raise
            except Exception as e:
                _emit_call(role, cfg.model, 0, 0, time.time() - t0, False, error=f"{type(e).__name__}: {e}")
                cls = QuotaExhausted if _is_hard_quota(e) else LLMError
                raise cls(f"{role} call to {cfg.model} failed: {type(e).__name__}: {str(e)[:400]}") from e
            if comp.finish_reason != "length" or budget >= 65536:
                break
            budget *= 2
        assert comp is not None
        if comp.empty:
            _emit_call(role, cfg.model, comp.tokens_in, comp.tokens_out, time.time() - t0, False,
                       error=f"empty response (finish_reason={comp.finish_reason})")
            raise EmptyReply(f"{role} model {cfg.model} returned an empty response")
        if config.LLM_CACHE and comp.finish_reason != "length":
            _cache_put(key, comp, cfg.model)

    with _usage_lock:
        _usage.calls += 1
        if cached:
            _usage.cached_calls += 1
        else:
            _usage.tokens_in += comp.tokens_in
            _usage.tokens_out += comp.tokens_out
    latency = time.time() - t0
    extra = {} if cached else {
        "finish_reason": comp.finish_reason, "thinking_tokens": comp.thinking_tokens,
        "thinking_chars": len(comp.thinking), "model_s": comp.model_s, "prompt_tps": comp.prompt_tps,
        "output_tps": comp.output_tps or (comp.tokens_out / latency if latency > 0 else None)}
    _emit_call(role, cfg.model, comp.tokens_in, comp.tokens_out, latency, cached, cache_key=key[:12], **extra)
    ctx = _run_ctx.get()
    if ctx:
        save_step(ctx[0], ctx[1], f"llm_{kind}", messages, {"text": comp.text, "tool_calls": comp.tool_calls},
                  role=role, model=cfg.model, temperature=temperature, sampling=sampling, thinking=thinking,
                  finish_reason=comp.finish_reason, cached=cached, cache_key=key[:12],
                  tokens_in=comp.tokens_in, tokens_out=comp.tokens_out)
    return comp


def _emit_call(role, model, tin, tout, latency, cached, error: str | None = None, cache_key: str = "",
               **extra) -> None:
    ctx = _run_ctx.get()
    if not ctx:
        return
    run_id, stage = ctx
    payload = dict(role=role, model=model, tokens_in=tin, tokens_out=tout,
                   latency_s=round(latency, 3), cached=cached)
    payload.update({k: round(v, 2) if isinstance(v, float) else v for k, v in extra.items() if v is not None})
    if error:
        payload["error"] = error
    if cache_key:
        payload["cache_key"] = cache_key
    emit(run_id, stage, "llm_call", **payload)


# ---------------------------------------------------------------- JSON helpers
_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*\n(.*?)```", re.DOTALL)


def _first_balanced(text: str, open_ch: str = "{", close_ch: str = "}") -> str | None:
    """Return the first balanced {...} substring, respecting JSON string literals."""
    start = text.find(open_ch)
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    return text[start:i + 1]
        start = text.find(open_ch, start + 1)
    return None


_ESCAPE_RE = re.compile(r'\\(["\\/bfnrt]|u[0-9a-fA-F]{4})?')


def repair_escapes(text: str) -> str:
    """Double every backslash that starts no valid JSON escape, as in "\\." or "\\w". Valid escapes stay as they are."""
    return _ESCAPE_RE.sub(lambda m: m.group(0) if m.group(1) else "\\\\", text)


def extract_json(text: str) -> dict:
    """Fenced ```json block first, else first balanced {...}. Raises ValueError."""
    candidates = [m.strip() for m in _FENCE_RE.findall(text)]
    bal = _first_balanced(text)
    if bal:
        candidates.append(bal)
    texts = [s for c in candidates for s in (c, _first_balanced(c)) if s]
    last_err: Exception | None = None
    for s in texts + [repair_escapes(s) for s in texts]:   # repaired text only when nothing parses as it is
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError as e:
            last_err = last_err or e
    raise ValueError(f"no valid JSON object found in response ({last_err or 'no braces'})")


def _schema_instructions(schema: type[BaseModel]) -> str:
    return (
        "Respond with a single JSON object inside a ```json fenced code block, and nothing else "
        "after it. It must validate against this JSON Schema:\n"
        f"```json\n{json.dumps(schema.model_json_schema(), indent=1)}\n```"
    )


def complete_json(role: Role, messages: list[dict], schema: type[T], *,
                  temperature: float = 0.2, max_tokens: int = 4096) -> T:
    msgs = [dict(m) for m in messages]
    instr = _schema_instructions(schema)
    if msgs and msgs[-1]["role"] == "user":
        msgs[-1]["content"] = f"{msgs[-1]['content']}\n\n{instr}"
    else:
        msgs.append({"role": "user", "content": instr})

    text = complete(role, msgs, temperature=temperature, max_tokens=max_tokens, kind="json")
    try:
        return schema.model_validate(extract_json(text))
    except (ValueError, ValidationError) as e:
        err = str(e)[:2000]

    repair = msgs + [
        {"role": "assistant", "content": text},
        {"role": "user", "content": f"Your previous response was invalid:\n{err}\n\n"
                                    f"Return ONLY the corrected JSON object in a ```json fence."},
    ]
    text2 = complete(role, repair, temperature=0.0, max_tokens=max_tokens, kind="json")
    try:
        return schema.model_validate(extract_json(text2))
    except (ValueError, ValidationError) as e:
        raise InvalidJSON(f"complete_json({schema.__name__}) failed after repair: {str(e)[:500]}") from e
