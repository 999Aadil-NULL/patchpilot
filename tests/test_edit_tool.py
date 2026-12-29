"""S1b: HARNESS_EDIT_FORMAT=tool. Tool calls become EditBlocks; no other tool is ever run. No network."""
import json
from types import SimpleNamespace as NS

import pytest

from agent import config, edit_tool, llm, orchestrator, prompts
from agent.config import RoleConfig
from agent.llm import Completion
from agent.orchestrator import Orchestrator
from agent.schemas import Attempt, EditBlock


def call(name="edit_file", i=0, **args):
    return {"id": f"c{i}", "name": name, "arguments": json.dumps(args)}


def edit(path="a.py", old="x = 1", new="x = 2", i=0):
    return call(i=i, path=path, old_text=old, new_text=new)


# ---------------------------------------------------------------- conversion
def test_several_calls_become_edit_blocks():
    edits, problems, ignored = edit_tool.to_edits([edit(path="/testbed/a.py"), edit("./b.py", "y\n", "z\n", 1)])
    assert edits == [EditBlock(file_path="a.py", search="x = 1", replace="x = 2"),
                     EditBlock(file_path="b.py", search="y\n", replace="z\n")]
    assert problems == ignored == []


@pytest.mark.parametrize("old,new,want", [
    ("a\n", "b", "b\n"),      # would join the next line
    ("a", "b\n", "b"),        # would add a blank line
    ("a\n", "", ""),          # deletion
    ("", "new file", "new file\n"),
])
def test_final_newline_follows_old_text(old, new, want):
    assert edit_tool.to_edits([edit(old=old, new=new)])[0][0].replace == want


def test_bad_arguments_are_reported_not_guessed():
    calls = [{"id": "1", "name": "edit_file", "arguments": '{"path": "a.py"'}, call(path="a.py", new_text="x"),
             call(path="a.py", old_text=3, new_text="x"), {"id": "4", "name": "edit_file", "arguments": "[]"}]
    edits, problems, _ = edit_tool.to_edits(calls)
    assert edits == [] and len(problems) == 4
    assert "not valid JSON" in problems[0] and "old_text" in problems[1] and "old_text" in problems[2]


def test_other_tools_are_ignored():
    edits, problems, ignored = edit_tool.to_edits([call("bash", command="rm -rf /"), edit()])
    assert len(edits) == 1 and problems == [] and ignored == ["bash"]


def test_cut_off_reply_loses_its_last_call():
    edits, problems, _ = edit_tool.to_edits([edit(), edit("b.py")], cut_off=True)
    assert [e.file_path for e in edits] == ["a.py"] and "cut off" in problems[0]


# ---------------------------------------------------------------- client
def response(calls, text=None, finish="tool_calls"):
    tc = [NS(id=c["id"], type="function", function=NS(name=c["name"], arguments=c["arguments"])) for c in calls]
    return NS(choices=[NS(message=NS(content=text, tool_calls=tc), finish_reason=finish)],
              usage=NS(prompt_tokens=5, completion_tokens=7))


@pytest.fixture
def client(monkeypatch, tmp_path):
    p = llm.OpenAICompatProvider(RoleConfig("http://x/v1", "k", "m"))
    sent, replies = [], []
    p.client = NS(chat=NS(completions=NS(create=lambda **kw: sent.append(kw) or replies.pop(0))))
    p._no_tokenizer = True
    monkeypatch.setattr(llm, "_provider_for", lambda cfg: p)
    monkeypatch.setattr(llm, "role_config", lambda role: p.cfg)
    monkeypatch.setattr(llm, "LLM_CACHE_DIR", tmp_path)
    for k, v in dict(LLM_CACHE=True, LLM_CONTEXT=32768, LLM_THINKING="off", LLM_SAMPLING={}).items():
        monkeypatch.setattr(config, k, v)
    return sent, replies


MSGS = [{"role": "user", "content": "hello"}]


def test_the_tool_is_sent_and_calls_come_back_also_from_the_cache(client):
    sent, replies = client
    replies.append(response([edit()]))
    first = llm.complete_with_tools("coder", MSGS, edit_tool.TOOLS)
    assert sent[0]["tools"] == edit_tool.TOOLS and [t["function"]["name"] for t in sent[0]["tools"]] == ["edit_file"]
    assert sent[0]["extra_body"]["parallel_tool_calls"] is True
    assert first.tool_calls == [edit()] and not first.empty      # no text, but not an empty reply
    again = llm.complete_with_tools("coder", MSGS, edit_tool.TOOLS)
    assert len(sent) == 1 and again.tool_calls == [edit()]


def test_text_calls_send_no_tools_and_keep_their_cache_key(client):
    sent, replies = client
    replies.append(response([], "fine", "stop"))
    assert llm.complete("coder", MSGS) == "fine"
    assert "tools" not in sent[0] and "parallel_tool_calls" not in sent[0].get("extra_body", {})
    cfg = RoleConfig("http://x/v1", "k", "m")
    assert llm._cache_key(cfg, MSGS, 0.2, 10) == llm._cache_key(cfg, MSGS, 0.2, 10, tools=None)
    assert llm._cache_key(cfg, MSGS, 0.2, 10) != llm._cache_key(cfg, MSGS, 0.2, 10, tools=edit_tool.TOOLS)


def test_a_reply_with_neither_text_nor_calls_is_an_error(client):
    client[1].append(response([], None, "stop"))
    with pytest.raises(llm.LLMError, match="empty response"):
        llm.complete_with_tools("coder", MSGS, edit_tool.TOOLS)


# ---------------------------------------------------------------- prompt
def test_tool_prompt_has_no_search_replace_instructions():
    tool = prompts.patch_system("tool")
    assert prompts.patch_system("text") == prompts.PATCH_SYSTEM and "<<<<<<< SEARCH" in prompts.PATCH_SYSTEM
    assert "edit_file" in tool and not any(w in tool for w in ("SEARCH", "REPLACE", "<<<<", "FILE:"))
    assert "SEARCH" not in prompts.lint_repair_user("e", "tool") and "edit block" not in prompts.lint_repair_user("e", "tool")


# ---------------------------------------------------------------- orchestrator
class Sandbox:
    def __init__(self):
        self.files = {"a.py": "x = 1\n"}

    def read_file(self, path):
        if path not in self.files:
            raise FileNotFoundError(path)
        return self.files[path]

    def write_file(self, path, content):
        self.files[path] = content

    def reset(self):
        self.files = {"a.py": "x = 1\n"}


@pytest.fixture
def orch(monkeypatch):
    o = object.__new__(Orchestrator)
    o.sb, o.events, o.run_id = Sandbox(), [], "r"
    monkeypatch.setattr(o, "ev", lambda t, **kw: o.events.append(kw), raising=False)
    monkeypatch.setattr(config, "HARNESS_EDIT_FORMAT", "tool")
    return o


def test_calls_are_applied_and_other_tools_only_logged(orch):
    att = Attempt(n=1)
    orch._apply(Completion(text="", tool_calls=[call("bash", command="ls"), edit()]), att)
    assert orch.sb.files["a.py"] == "x = 2\n" and att.apply_errors == []
    assert orch.events == [{"message": "tool_calls_ignored", "attempt": 1, "tools": ["bash"]}]


def test_test_files_stay_protected(orch):
    att = Attempt(n=1)
    orch._apply(Completion(text="", tool_calls=[edit("tests/test_a.py", "", "x"), edit("repro_issue.py", "", "x")]), att)
    assert att.edits == [] and "cannot be edited" in att.apply_errors[0] and set(orch.sb.files) == {"a.py"}


def test_search_replace_text_is_not_accepted_in_tool_mode(orch):
    att = Attempt(n=1)
    orch._apply(Completion(text="FILE: a.py\n<<<<<<< SEARCH\nx = 1\n=======\nx = 2\n>>>>>>> REPLACE\n"), att)
    assert att.edits == [] and orch.sb.files["a.py"] == "x = 1\n"


def test_apply_errors_speak_the_tools_language(orch):
    att = Attempt(n=1)
    orch._apply(Completion(text="", tool_calls=[edit(old="nothing like this at all")]), att)
    assert "old_text not found" in att.apply_errors[0] and "SEARCH" not in att.apply_errors[0]


def test_repair_turn_replays_the_calls_as_tool_messages(orch, monkeypatch):
    asked = []
    monkeypatch.setattr(llm, "complete_with_tools",
                        lambda role, messages, tools, **kw: asked.append((messages, tools)) or
                        Completion(text="", tool_calls=[edit()]))
    monkeypatch.setattr(orchestrator, "syntax_check",
                        lambda sb, files: [] if sb.files["a.py"] == "x = 2\n" else ["a.py:1: bad"])
    monkeypatch.setattr(orchestrator, "describe_errors", lambda sb, errors: "\n".join(errors))
    att = Attempt(n=1)
    broken = Completion(text="", tool_calls=[call("bash", command="ls"), edit(new="x = (", i=1)])
    orch._apply(broken, att)
    assert orch._lint_gate(att, MSGS, broken, 0.2) and orch.sb.files["a.py"] == "x = 2\n"
    [(messages, tools)] = asked
    assert tools is edit_tool.TOOLS and [m["role"] for m in messages] == ["user", "assistant", "tool", "user"]
    assert [t["function"]["name"] for t in messages[1]["tool_calls"]] == ["edit_file"]
    assert messages[2]["tool_call_id"] == "c1"
