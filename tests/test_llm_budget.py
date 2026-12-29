"""S1: context budget, thinking switch, retries and cache key. No network."""
from types import SimpleNamespace as NS

import httpx
import openai
import pytest

from agent import config, llm
from agent.config import RoleConfig
from agent.llm import Completion

MSGS = [{"role": "user", "content": "hello"}]


class Provider:
    def __init__(self, prompt_tokens, replies):
        self.prompt_tokens, self.replies, self.calls = prompt_tokens, list(replies), []

    def count_prompt(self, messages, thinking="default"):
        return self.prompt_tokens

    def count_text(self, text):
        return len(text)

    def complete(self, messages, temperature, max_tokens, thinking="default"):
        self.calls.append((max_tokens, thinking))
        return self.replies.pop(0)


@pytest.fixture
def setup(monkeypatch, tmp_path):
    events = []
    monkeypatch.setattr(llm, "emit", lambda run, stage, type, **kw: events.append({"type": type, **kw}))
    monkeypatch.setattr(llm, "role_config", lambda role: RoleConfig("http://x/v1", "k", "m"))
    monkeypatch.setattr(llm, "LLM_CACHE_DIR", tmp_path)
    for k, v in dict(LLM_CACHE=True, LLM_CONTEXT=32768, LLM_THINKING="on", LLM_THINK_TOKENS=6144).items():
        monkeypatch.setattr(config, k, v)
    llm.set_run_context("run", "patching")

    def use(prompt_tokens, *replies):
        p = Provider(prompt_tokens, replies)
        monkeypatch.setattr(llm, "_provider_for", lambda cfg: p)
        return p
    yield use, events, tmp_path
    llm.set_run_context(None)


def ok(text="fine", **kw):
    return Completion(text=text, tokens_in=10, tokens_out=5, finish_reason="stop", **kw)


def test_answer_budget_plus_thinking(setup):
    use, events, _ = setup
    p = use(1000, ok(thinking="abc"))
    assert llm.complete("coder", MSGS, max_tokens=4096) == "fine"
    assert p.calls == [(4096 + 6144, "on")]
    call = [e for e in events if e["type"] == "llm_call"][0]
    assert call["finish_reason"] == "stop" and call["thinking_tokens"] == 3 and "output_tps" in call


@pytest.mark.parametrize("prompt,sent,mode", [
    (32768 - 8192 - 3000, 8192 + 3000, "on"),   # thinking shrinks first
    (32768 - 8192 - 2047, 8192, "off"),         # under 2,048 left for thinking: send without it
    (32768 - 5000, 5000, "off"),                # then the answer shrinks
])
def test_tight_context(setup, prompt, sent, mode):
    use, events, _ = setup
    p = use(prompt, ok())
    llm.complete("coder", MSGS, max_tokens=8192)
    assert p.calls == [(sent, mode)] and prompt + sent <= 32768
    assert any(e.get("message") == "thinking_skipped" for e in events) == (mode == "off")


def test_no_room_for_an_answer_raises_and_emits(setup):
    use, events, _ = setup
    p = use(32768 - 2047)
    with pytest.raises(llm.ContextBudgetError, match="2047"):
        llm.complete("coder", MSGS, max_tokens=8192)
    assert p.calls == [] and events[0]["error"] == "context_budget"


def test_short_answers_need_only_their_own_budget(setup, monkeypatch):
    monkeypatch.setattr(config, "LLM_THINKING", "off")
    use, _, _ = setup
    p = use(32768 - 600, ok())
    llm.complete("coder", MSGS, max_tokens=512)
    assert p.calls == [(512, "off")]


@pytest.mark.parametrize("bad", [Completion("partial", 10, 99, "length"), Completion("", 10, 99, "stop", thinking="hm")])
def test_cut_off_or_empty_reply_retries_once_without_thinking(setup, bad):
    use, events, cache = setup
    p = use(1000, bad, ok("answer"))
    assert llm.complete("coder", MSGS, max_tokens=4096) == "answer"
    assert p.calls == [(10240, "on"), (4096, "off")]
    assert any(e.get("message") == "retry_without_thinking" for e in events)
    assert len(list(cache.glob("*.json"))) == 1


def test_a_reply_that_is_still_cut_off_is_not_cached(setup):
    use, _, cache = setup
    use(1000, Completion("a", 1, 1, "length"), Completion("b", 1, 1, "length"))
    assert llm.complete("coder", MSGS) == "b" and not list(cache.glob("*"))


def test_thinking_off_is_not_retried(setup, monkeypatch):
    monkeypatch.setattr(config, "LLM_THINKING", "off")
    use, _, _ = setup
    p = use(1000, Completion("part", 1, 1, "length"))
    assert llm.complete("coder", MSGS) == "part" and len(p.calls) == 1


def test_estimate_is_used_when_the_server_cannot_count(setup):
    use, _, _ = setup
    p = use(None, ok())
    big = [{"role": "user", "content": "x" * 25_000}]           # 10,000 tokens at 2.5 chars, 11,000 with margin
    llm.complete("coder", big, max_tokens=20_000)
    assert p.calls == [(20_000, "off")]                          # 1,768 left for thinking


def test_cache_key_is_unchanged_unless_a_setting_is_set(monkeypatch):
    cfg = RoleConfig("http://localhost:11434/v1", "k", "m")
    monkeypatch.setattr(config, "LLM_CONTEXT", 0)
    monkeypatch.setattr(config, "LLM_THINKING", "default")
    import hashlib
    import json
    old = hashlib.sha256(json.dumps({"base_url": cfg.base_url, "model": "m", "messages": MSGS, "temperature": 0.2,
                                     "max_tokens": 5}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    keys = {llm._cache_key(cfg, MSGS, 0.2, 5)}
    assert keys == {old}
    for ctx, mode in [(0, "on"), (0, "off"), (32768, "default"), (49152, "default"), (32768, "off")]:
        monkeypatch.setattr(config, "LLM_CONTEXT", ctx)
        monkeypatch.setattr(config, "LLM_THINKING", mode)
        keys.add(llm._cache_key(cfg, MSGS, 0.2, 5))
    assert len(keys) == 6


@pytest.mark.parametrize("content,answer,thinking", [
    ("plain", "plain", ""),
    ("<think>a {\"x\": 1}</think>\n\n{\"y\": 2}", '{"y": 2}', '<think>a {"x": 1}</think>'),
    ("<think>never closed", "", "<think>never closed"),
])
def test_think_blocks_are_removed(content, answer, thinking):
    assert llm.split_thinking(content) == (answer, thinking)


def _provider(monkeypatch, create):
    monkeypatch.setattr(llm.OpenAICompatProvider.complete.retry, "sleep", lambda s: None)
    p = llm.OpenAICompatProvider(RoleConfig("http://x/v1", "k", "m"))
    p.client = NS(chat=NS(completions=NS(create=create)))
    return p


REQ = httpx.Request("POST", "http://x")


@pytest.mark.parametrize("error,tries", [(openai.APITimeoutError(REQ), 2), (openai.APIConnectionError(request=REQ), 6)])
def test_timeouts_retry_once_connection_errors_keep_their_retries(monkeypatch, error, tries):
    calls = []

    def create(**kw):
        calls.append(kw)
        raise error
    with pytest.raises(type(error)):
        _provider(monkeypatch, create).complete(MSGS, 0.2, 10)
    assert len(calls) == tries


def test_separate_reasoning_field_and_switch(monkeypatch):
    sent = []

    def create(**kw):
        sent.append(kw)
        msg = NS(content="answer", reasoning_content="secret thoughts")
        return NS(choices=[NS(message=msg, finish_reason="stop")], usage=NS(prompt_tokens=3, completion_tokens=4),
                  timings={"prompt_per_second": 100.0, "predicted_per_second": 20.0})
    p = _provider(monkeypatch, create)
    c = p.complete(MSGS, 0.2, 10, thinking="off")
    assert (c.text, c.thinking, c.output_tps) == ("answer", "secret thoughts", 20.0)
    assert sent[0]["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}
    p.complete(MSGS, 0.2, 10)
    assert "extra_body" not in sent[1]


def test_thinking_mode_per_kind_of_call(setup, monkeypatch):
    from pydantic import BaseModel

    class Out(BaseModel):
        a: int
    use, _, _ = setup
    monkeypatch.setattr(config, "LLM_THINKING_JSON", "off")
    p = use(1000, ok('{"a": 1}'), ok("patch"), ok("text"))
    assert llm.complete_json("planner", MSGS, Out).a == 1
    llm.complete("coder", MSGS, kind="patch")
    monkeypatch.setattr(config, "LLM_THINKING_PATCH", "off")
    monkeypatch.setattr(config, "LLM_THINKING", "off")
    monkeypatch.setattr(config, "LLM_THINKING_JSON", "on")
    llm.complete("coder", MSGS, temperature=0.9)
    assert [m for _, m in p.calls] == ["off", "on", "off"]
    assert config.thinking_for("json") == "on" and config.thinking_for("patch") == "off"


def test_sampling_applies_only_to_the_listed_model_and_changes_its_key(monkeypatch, tmp_path):
    sent = []

    class P:
        def complete(self, messages, temperature, max_tokens, **kw):
            sent.append((temperature, kw))
            return ok()
    monkeypatch.setattr(llm, "_provider_for", lambda cfg: P())
    monkeypatch.setattr(llm, "LLM_CACHE_DIR", tmp_path)
    for k, v in dict(LLM_CACHE=True, LLM_CONTEXT=0, LLM_THINKING="default",
                     LLM_SAMPLING={"ornith9b": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}}).items():
        monkeypatch.setattr(config, k, v)
    keys = {}
    for model in ("qwen7b", "ornith9b"):
        cfg = RoleConfig("http://x/v1", "k", model)
        monkeypatch.setattr(llm, "role_config", lambda role, cfg=cfg: cfg)
        llm.complete("coder", MSGS, temperature=0.2, max_tokens=5)
        keys[model] = [f.stem for f in tmp_path.glob("*.json")]
    assert sent == [(0.2, {}), (0.6, {"sampling": {"top_p": 0.95, "top_k": 20}})]
    assert keys["qwen7b"] == [llm._cache_key(RoleConfig("http://x/v1", "k", "qwen7b"), MSGS, 0.2, 5)]
    assert len(keys["ornith9b"]) == 2 and config.LLM_SAMPLING["ornith9b"]["temperature"] == 0.6


def test_model_time_and_sampling_reach_the_request(monkeypatch):
    def create(**kw):
        assert kw["extra_body"] == {"top_k": 20, "chat_template_kwargs": {"enable_thinking": True}}
        return NS(choices=[NS(message=NS(content="a"), finish_reason="stop")],
                  usage=NS(prompt_tokens=1, completion_tokens=1), timings={"prompt_ms": 500, "predicted_ms": 1500})
    assert _provider(monkeypatch, create).complete(MSGS, 0.6, 9, thinking="on", sampling={"top_k": 20}).model_s == 2.0


def test_every_call_is_saved_with_its_input_and_output(setup):
    import json

    from agent import events
    use, _, _ = setup
    use(1000, ok("one"), ok("two"))
    llm.complete("coder", MSGS, kind="patch")
    llm.complete("coder", MSGS, sample_idx=1)
    a, b = sorted((events.RUNS_DIR / "run" / "states").glob("*.json"))
    d = json.loads(a.read_text())
    assert (a.name, b.name) == ("001_patching_llm_patch.json", "002_patching_llm_text.json")
    assert d["input"] == MSGS and d["output"]["text"] == "one" and d["finish_reason"] == "stop" and not d["cached"]
