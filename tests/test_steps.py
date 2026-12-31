"""D4: HARNESS_PATCH=steps."""
import json
import subprocess

import pytest

from agent import config, llm, orchestrator, prompts, steps
from agent.localize.repomap import build_repomap
from agent.orchestrator import Orchestrator
from agent.schemas import (Attempt, ContextBundle, ExecResult, Issue, NoPlan, Plan, ReproCase, RunState)
from agent.schemas import TestResult as Result

MOD = '''import os

LIMIT = 3


class Base:
    def size(self):
        return 0


class Box(Base):
    colour = "red"

    @property
    def name(self):
        return self._name

    @name.setter
    def name(self, value):
        self._name = value

    @staticmethod
    def helper(x):
        return x

    def size(self):
        """Size.

        More text.
at the left edge
        """
        if self.colour:
            return 1
        return 2


def use(box):
    return box.size() + LIMIT


def area(a, b):
    return a + b
'''


def fence(code):
    return f"Some thoughts.\n```python\n{code}\n```\nDone."


# ------------------------------------------------------------------ resolve
@pytest.mark.parametrize("said, symbol, kind", [
    ("area", "area", "function"), ("area()", "area", "function"), ("Box.size", "Box.size", "function"),
    ("pkg.mod.Box.size", "Box.size", "function"), ("pkg/mod.py::Box.size", "Box.size", "function"),
    ("helper", "Box.helper", "function"), ("Box", "Box", "class"), ("Box.name", "Box.name", "several"),
    ("LIMIT", "", "module"), ("Box.colour", "Box", "class"), ("", "", "module"), ("<module>", "", "module"), ("pkg.mod.area", "area", "function")])
def test_resolve(said, symbol, kind):
    t = steps.resolve(MOD, "pkg/mod.py", said)
    assert (t.symbol, t.kind) == (symbol, kind)


@pytest.mark.parametrize("said, says", [("size", "Base.size, Box.size"), ("Box.area", "Similar names there: area"),
                                        ("Crate.size", "not defined"), ("nothing", "not defined")])
def test_resolve_refuses_what_is_not_clear(said, says):
    with pytest.raises(steps.Problem, match=says):
        steps.resolve(MOD, "pkg/mod.py", said)


def test_a_very_long_function_or_class_is_changed_with_text_edits():
    body = "\n".join(f"        x = {i}" for i in range(3000))
    source = f"class A:\n    k = 1\n\n    def long(self):\n{body}\n\n    def short(self):\n        return 1\n"
    assert steps.resolve(source, "m.py", "A.long").kind == "long_function"
    shown = steps.resolve(source, "m.py", "A").code
    assert "k = 1" in shown and "def long" in shown and "x = 5" not in shown and "[body not shown]" in shown


# ------------------------------------------------------------------ swap
SIZE = steps.resolve(MOD, "m.py", "Box.size")


def swapped(reply, target=SIZE):
    return steps.swap(MOD, target, reply)[0]


@pytest.mark.parametrize("shape", ["as shown", "at the left", "in its class"])
def test_swap_keeps_everything_else(shape):
    new = SIZE.code.replace("return 1", "return 7")
    reply = {"as shown": new, "at the left": "\n".join(ln[4:] if ln.startswith("    ") else ln for ln in new.split("\n")),
             "in its class": "class Box(Base):\n" + new}[shape]
    assert swapped(fence(reply)) == MOD.replace("return 1", "return 7")


def test_swap_keeps_decorators_that_the_reply_leaves_out():
    helper = steps.resolve(MOD, "m.py", "Box.helper")
    assert swapped(fence("def helper(x):\n    return -x"), helper) == MOD.replace("return x\n", "return -x\n")
    changed = swapped(fence("@classmethod\ndef helper(cls, x):\n    return x"), helper)
    assert "@staticmethod" not in changed and "    @classmethod\n    def helper(cls, x):\n        return x\n" in changed


def test_of_several_versions_the_last_new_one_counts():
    old, wrong, new = (fence(SIZE.code.replace("return 1", x)) for x in ("return 1", "return 5", "return 7"))
    for reply in (old + new, new + old, wrong + "Wait, no." + new):
        assert swapped(reply) == MOD.replace("return 1", "return 7")


def test_remarks():
    assert steps.remarks("First.\n\n```python\nx = 1\n```\n\nIt is in `other` really.\n```python\ny") == "First.\nIt is in `other` really."


def test_swap_records_the_change_as_an_edit():
    new, edit = steps.swap(MOD, SIZE, fence(SIZE.code.replace("return 1", "return 7")))
    assert MOD.count(edit.search) == 1 and MOD.replace(edit.search, edit.replace) == new


@pytest.mark.parametrize("reply, says", [
    ("no code at all", "no complete ```python block"),
    ("```python\ndef size(self):\n    return 1", "no complete ```python block"),
    (fence("def other(self):\n    return 1"), "no complete ```python block"),
    (fence("def size(self):\n    return (1"), "does not compile"),
    (fence("import re\n\ndef size(self):\n    return 1"), "only `size`"),
    (fence("def size(self):\n    # ... rest unchanged\n    return 1"), "leaves code out"),
    (fence("def size(self):\n    ...\n    return 1"), "leaves code out"),
    (fence(SIZE.code), "is the same as the current code"),
    (fence(SIZE.code.replace("        if self", "        # a comment\n        if self")), "is the same")])
def test_swap_refuses(reply, says):
    with pytest.raises(steps.Problem, match=says):
        swapped(reply)


@pytest.mark.parametrize("symbol, change, hit", [("Box", ("red", "blue"), True), ("Box", ("a + b", "a * b"), False),
                                                 ("Box", ("        return 2\n", "        return 2\n\n    x = 1\n"), True),
                                                 ("", ("a + b", "a * b"), True), ("", ("", ""), False)])
def test_touches(symbol, change, hit):
    t = steps.resolve(MOD, "m.py", symbol)
    assert steps.touches(t, MOD, MOD.replace(*change) if change[0] else MOD) is hit


# ------------------------------------------------------------------ LOOK UP
@pytest.fixture
def repo(tmp_path):
    files = {"pkg/__init__.py": "", "pkg/mod.py": MOD,
             "pkg/other.py": "from pkg.mod import Box\n\n\nclass Crate(Box):\n    def size(self):\n        return 9\n\n\n"
                             "def pack(c):\n    return c.size()\n\n\ndef weigh(c):\n    return [c.size() for _ in 'ab']\n",
             "pkg/far.py": "def last(c):\n    return c.size()\n\n\ndef more(c):\n    # c.size() in a comment\n    return 1\n",
             "tests/test_mod.py": "def test_it(c):\n    assert c.size()\n"}
    for name, text in files.items():
        p = tmp_path / name
        p.parent.mkdir(exist_ok=True)
        p.write_text(text)
    subprocess.run("git init -q && git add -A", shell=True, cwd=tmp_path, check=True)
    return tmp_path


def look(repo, target, need=(), files=("pkg/other.py", "pkg/mod.py"), ran=frozenset()):
    got, missing = steps.look_up(repo, build_repomap(repo), target, list(need), list(files), ran)
    return [f"{c.file_path}:{c.symbol}" for c in got], missing


def test_look_up_needs_parent_and_callers(repo):
    crate = steps.resolve((repo / "pkg/other.py").read_text(), "pkg/other.py", "Crate.size")
    got, missing = look(repo, crate, ["area", "LIMIT", "Box.helper", "too many"])
    assert got[:4] == ["pkg/mod.py:area", "pkg/mod.py:LIMIT", "pkg/mod.py:Box.helper", "pkg/mod.py:Box.size"]
    assert got[4:] == ["pkg/other.py:pack", "pkg/other.py:weigh", "pkg/mod.py:use"] and missing == []
    assert look(repo, crate, ["nowhere", "a b"])[1] == ["nowhere", "a b"]
    assert look(repo, crate, ["pkg.mod.area", "Crate.size", "size"])[0][0] == "pkg/mod.py:area"


def test_callers_that_ran_come_first(repo):
    assert look(repo, SIZE.__class__("pkg/mod.py", "Box.size", "function", SIZE.start, SIZE.end, SIZE.code),
                ran={("pkg/far.py", 1)})[0] == ["pkg/mod.py:Base.size", "pkg/far.py:last", "pkg/mod.py:use", "pkg/other.py:pack"]


def test_names_that_are_called_everywhere_have_no_callers(repo, monkeypatch):
    monkeypatch.setattr(steps, "COMMON_NAME", 2)
    crate = steps.resolve((repo / "pkg/other.py").read_text(), "pkg/other.py", "Crate.size")
    assert look(repo, crate)[0] == ["pkg/mod.py:Box.size"]


def test_look_up_stays_in_its_budget_and_skips_what_is_shown(repo, monkeypatch):
    box = steps.resolve(MOD, "pkg/mod.py", "Box")
    assert look(repo, box, ["Box.size", "area"])[0] == ["pkg/mod.py:area"]
    monkeypatch.setattr(steps, "LOOKUP_TOKENS", 30)
    crate = steps.resolve((repo / "pkg/other.py").read_text(), "pkg/other.py", "Crate.size")
    assert len(look(repo, crate, ["area"])[0]) == 1


# ------------------------------------------------------------------ value trail, names
def test_readable_trail():
    assert steps.readable_trail([("5", "f1"), ("2000", "f2")], "a", "f8") == "a: 5 (f1) -> 2000 (f2) -> fails in f8"
    assert steps.readable_trail([("2", "f"), ("77", "__hash__")], "v", "g") == "v: 2 (f) -> fails in g"
    for nothing in ([], [("99", "__hash__")], [("None", "f")], [("b'<memory at 0x79e737926c48>'", "make_bytes")]):
        assert steps.readable_trail(nothing, "v", "g") == ""


def test_names_in_issue():
    text = "Field.clean fails\nCall `make_it` with a MyModel, see django/db/models.py and e.g. nothing here."
    assert steps.names_in_issue(text)[:3] == ["Field.clean", "make_it", "MyModel"]


# ------------------------------------------------------------------ the loop
PLAN = Plan(kind="bug", summary="THE PLAN", hypothesis="h", steps=[], acceptance_criteria=[], search_terms=[])
EX = ExecResult(exit_code=0, stdout="", stderr="", duration_s=0)
FIXED = fence("def area(a, b):\n    return a * b")
FIXED2 = fence("def area(a, b):\n    return b * a")


def diagnosis(symbol="area", file="pkg/mod.py", **kw):
    return "```json\n" + json.dumps({"cause": f"CAUSE {symbol}", "file": file, "symbol": symbol, "reason": "r", **kw}) + "\n```"


class Sandbox:
    def __init__(self, files):
        self.base, self.files = dict(files), dict(files)

    def reset(self):
        self.files = dict(self.base)

    def read_file(self, path):
        if path not in self.files:
            raise FileNotFoundError(path)
        return self.files[path]

    def write_file(self, path, content):
        self.files[path] = content

    def diff(self):
        return "".join(f"{p}\n{t}" for p, t in sorted(self.files.items()) if self.base.get(p) != t)


@pytest.fixture
def run(monkeypatch, repo):
    """run(replies, failing): the loop with scripted model replies. `failing`: newly failing tests per round; None = no tests."""
    def go(replies, failing=(0,), mode="v1", **flags):
        for name, value in {"HARNESS_PATCH": "steps", "HARNESS_TRACE": False, "HARNESS_REPRO": mode, "HARNESS_SCRIPT_VETO": False,
                            "HARNESS_SAMPLES": 1, "HARNESS_EDIT_FORMAT": "text", "MAX_ATTEMPTS": 3, **flags}.items():
            monkeypatch.setattr(config, name, value)
        issue = Issue(instance_id="a__b-1", repo="a/b", base_commit="x", version="1", problem_statement="THE ISSUE")
        o = Orchestrator.__new__(Orchestrator)
        o.issue, o.run_id, o.state = issue, "r", RunState(run_id="r", issue=issue)
        o.state.context = ContextBundle(candidate_files=["pkg/mod.py"], chunks=[])
        o.state.hint_script, o.state.hint_failure = "THE SCRIPT", "BASE FAILURE"
        o.sb, o.repo_dir, o.seen, o.events, o.stages = Sandbox({"pkg/mod.py": MOD, "notes.txt": "n\n"}), repo, [], [], []
        o._baseline, o._new_failures, o._reflections, o._repro_fixes, o._tests_compared = {}, {}, {}, 0, {}
        o.ev = lambda type_, **kw: o.events.append({"type": type_, **kw})
        o._save, o._save_checks = (lambda: None), (lambda att: None)
        o._stage = lambda s: (setattr(o.state, "status", s), o.stages.append(s))
        o._prepare = lambda: (setattr(o, "patch_context", "THE CODE"), PLAN)[1]
        o._reflect = lambda *a: pytest.fail("REFLECT must not run")
        left = list(replies)

        def complete(role, messages, **kw):
            o.seen.append(messages)
            return left.pop(0)
        monkeypatch.setattr(llm, "complete", complete)
        monkeypatch.setattr(orchestrator, "save_json", lambda *a, **k: None)
        monkeypatch.setattr(orchestrator, "syntax_check", lambda sb, files: [
            f"{f}: line 1: bad" for f in files if "BROKEN" in sb.read_file(f)])
        monkeypatch.setattr(orchestrator, "build_repomap", lambda d, cache_key=None: build_repomap(d))
        per_round = list(failing)
        o._regression_files = lambda att: [] if per_round[0] is None else ["t.py"]

        def regression(files, n):
            bad = per_round.pop(0)
            o._new_failures[n], o._tests_compared[n] = [f"NEW_{i}" for i in range(bad)], 5
            return Result(passed=not bad, exec=EX, failure_summary="NEW FAILURE" if bad else "")
        o._run_regression = regression
        o._finish = lambda target, accepted: (setattr(o, "accepted", accepted), setattr(o, "final", target))
        o._run()
        o.left = left
        o.told = lambda message: [e for e in o.events if e.get("message") == message]
        return o
    return go


def test_one_good_round(run):
    o = run([diagnosis(need=["LIMIT", "nowhere"]), FIXED])
    assert o.accepted and o.final.diff.endswith("return a * b\n") and len(o.seen) == 2
    assert o.stages == ["diagnosing", "writing", "verifying"]
    a = o.final
    assert a.diagnosis.symbol == "area" and a.edit_kind == "function" and a.looked_up == ["pkg/mod.py:LIMIT"]
    assert o.told("looked_up")[0]["missing"] == ["nowhere"]
    diagnose, write = (m[-1]["content"] for m in o.seen)
    assert all(x in diagnose for x in ("THE ISSUE", "THE PLAN", "THE CODE", "THE SCRIPT", "only a hint"))
    assert all(x in write for x in ("THE ISSUE", "CAUSE area", "return a + b", "LIMIT = 3", "THE SCRIPT", "only a hint"))
    assert "THE PLAN" not in write and "THE CODE" not in write and "must pass after your fix" not in diagnose + write


def test_a_failed_round_goes_back_to_diagnose_with_what_happened(run):
    o = run([diagnosis(), FIXED, diagnosis("use"), fence("def use(box):\n    return box.size()")], failing=(2, 0))
    assert o.accepted and o.final.n == 2 and o.final.diagnosis.symbol == "use"
    again = o.seen[2][-1]["content"]
    assert all(x in again for x in ("Round 1", "CAUSE area", "return a * b", "NEW_0, NEW_1", "NEW FAILURE"))
    assert "NEW FAILURE" not in o.seen[3][-1]["content"]          # WRITE does not see earlier rounds


@pytest.mark.parametrize("bad, says", [("no json", "no valid JSON"), (diagnosis("nope"), "not defined"),
                                       (diagnosis(file="pkg/gone.py"), "no file pkg/gone.py"),
                                       (diagnosis(file="tests/test_mod.py"), "test file"),
                                       (diagnosis(file="../x.py"), "not a path inside")])
def test_a_bad_diagnosis_is_redone_once(run, bad, says):
    o = run([bad, diagnosis(), FIXED])
    assert o.accepted and says in o.seen[1][-1]["content"] and len(o.told("diagnosis_redo")) == 1


def test_two_bad_diagnoses_end_the_round_and_the_next_one_hears_why(run):
    o = run([diagnosis("nope"), diagnosis("nope"), diagnosis(), FIXED])
    assert o.accepted and [a.n for a in o.state.attempts] == [1, 2]
    assert o.state.attempts[0].apply_errors[0].startswith("DIAGNOSE: `nope` is not defined")
    assert "No usable patch: DIAGNOSE" in o.seen[2][-1]["content"]


def test_write_is_redone_once(run):
    o = run([diagnosis(), fence("def area(a, b):\n    return BROKEN"), FIXED])
    assert o.accepted and "does not compile" in o.seen[2][-1]["content"] and "BROKEN" not in o.final.diff
    o = run([diagnosis(), "nothing", "nothing", diagnosis(), FIXED])
    assert o.accepted and o.final.n == 2 and o.state.attempts[0].diff == ""


def test_an_empty_reply_is_asked_again(run, monkeypatch):
    o = run(["", diagnosis(), "", FIXED])
    assert o.accepted and len(o.seen) == 4 and o.seen[0] == o.seen[1] and o.seen[2] == o.seen[3]
    monkeypatch.setattr(llm, "complete", lambda *a, **k: (_ for _ in ()).throw(llm.EmptyReply("x")))
    o._step_calls = 0
    assert o._ask_step("coder", [], 0.2) == "" and o._step_calls == 1


def test_diagnose_hears_what_write_said(run):
    o = run([diagnosis(), "The bug is in `use`.", "Still in `use`.", diagnosis("use"),
             fence("def use(box):\n    return box.size()")])
    assert o.accepted and "Still in `use`." in o.seen[3][-1]["content"] and o.final.write_note == ""


def test_the_same_patch_is_not_tested_twice(run):
    o = run([diagnosis(), FIXED, diagnosis(), FIXED, FIXED2], failing=(1, 0))
    assert o.accepted and "same patch as in round 1" in o.seen[4][-1]["content"]


def test_at_most_12_calls_in_3_rounds(run):
    o = run([diagnosis("nope"), diagnosis(), "nothing", "nothing"] * 4)
    assert not o.accepted and len(o.seen) == 12 and len(o.state.attempts) == 3 and len(o.left) == 4
    steps_calls = o._step_calls
    with pytest.raises(steps.Problem, match="limit of 12"):
        o._ask_step("coder", [], 0.2)
    assert steps_calls == o._step_calls == 12


def test_more_than_3_attempts_are_not_allowed_with_steps(run):
    assert len(run([diagnosis("nope")] * 9, MAX_ATTEMPTS=5).state.attempts) == 3


EDIT = "FILE: pkg/mod.py\n<<<<<<< SEARCH\n{}\n=======\n{}\n>>>>>>> REPLACE"


def test_text_edits_outside_a_function(run):
    o = run([diagnosis("Box"), EDIT.format('    colour = "red"', '    colour = "blue"')])
    assert o.accepted and o.final.edit_kind == "text" and "SEARCH" in o.seen[1][0]["content"]
    assert 'colour = "red"' in o.seen[1][-1]["content"]


def test_an_edit_that_misses_the_diagnosis_is_redone_once_and_then_kept(run):
    off = EDIT.format("    return a + b", "    return a * b")
    o = run([diagnosis("Box"), off, off])
    assert o.accepted and "do not change `Box`" in o.seen[2][-1]["content"] and len(o.told("edit_off_diagnosis")) == 1


def test_no_related_test_accepts_nothing_with_v1_scripts(run):
    o = run([diagnosis(), FIXED, diagnosis(), FIXED2, diagnosis("nope"), diagnosis("nope")], failing=(None,))
    assert not o.accepted and "no existing test for this file was found" in o.seen[2][-1]["content"]
    assert run([diagnosis(), FIXED], failing=(None,), mode="flip").state.result_label == "low_confidence"


def test_steps_off_is_the_old_loop(run, monkeypatch):
    monkeypatch.setattr(Orchestrator, "_attempt", lambda self, n, plan: Attempt(n=n, apply_errors=["old"]))
    o = run([], HARNESS_PATCH="v1", MAX_ATTEMPTS=4)
    assert len(o.state.attempts) == 4 and o.seen == []


# ------------------------------------------------------------------ TRACE and PLAN
class Trace:
    files, calls, n_lines, partial, stopped = ["pkg/mod.py", "repro_issue.py"], [[1, "use", 0, 34], [0, "<module>", 1, 1]], 9, False, False


@pytest.mark.parametrize("trail, shown", [([("5", "use")], True), ([("7", "__hash__")], False)])
def test_value_trail(run, monkeypatch, trail, shown):
    o = run([diagnosis(), FIXED])
    o._hint, o.sb.reset = ReproCase(grade="WEAK", body="got = 1"), lambda: None
    seen = []
    monkeypatch.setattr(orchestrator, "record", lambda *a, **k: seen.append(a) or Trace())
    monkeypatch.setattr(orchestrator, "walk", lambda *a: orchestrator.steps and type("W", (), {
        "trail_steps": trail, "trail_name": "a", "trail_end": "use", "trail": "full"})())
    o._trace_values()
    assert bool(o.state.value_trail) is shown and o._ran == {("pkg/mod.py", 34)} and seen[0][2:4] == ("got = 1", 0)
    assert ("Recorded values" in prompts.diagnose_user(o.issue, PLAN, "", "", o.state.value_trail)) is shown
    monkeypatch.setattr(orchestrator, "record", lambda *a, **k: 1 / 0)
    o.state.value_trail = ""
    o._trace_values()
    assert o.state.value_trail == "" and "ZeroDivisionError" in o.told("value_trail")[-1]["skipped"]
    o._hint = None
    o._trace_values()
    assert "no STRONG or WEAK script" in o.told("value_trail")[-1]["skipped"]


def test_a_diagnosis_off_the_path_is_only_noted(run, monkeypatch):
    monkeypatch.setattr(Orchestrator, "_ran", {("pkg/mod.py", 34)})
    assert run([diagnosis(), FIXED]).told("diagnosis_off_path")
    monkeypatch.setattr(Orchestrator, "_ran", {("pkg/mod.py", MOD.split("def area")[0].count("\n") + 1)})
    assert not run([diagnosis(), FIXED]).told("diagnosis_off_path")


@pytest.mark.parametrize("mode", ["steps", "v1"])
def test_plan_without_valid_json(monkeypatch, tmp_path, mode):
    issue = Issue(instance_id="a__b-1", repo="a/b", base_commit="x", version="1", problem_statement="Title\nsee `my_name`")
    o = Orchestrator.__new__(Orchestrator)
    o.issue, o.run_id, o.state, o.stop_after = issue, "r", RunState(run_id="r", issue=issue), "reproduce"
    o.ev, o._save, o._stage = (lambda *a, **k: None), (lambda: None), (lambda s: None)
    o.repo_dir, o.context_text = tmp_path, ""
    monkeypatch.setattr(orchestrator, "Sandbox", lambda *a: type("S", (), {"start": lambda s: 0, "export_repo": lambda s, d: d})())
    monkeypatch.setattr(orchestrator, "save_step", lambda *a, **k: None)
    monkeypatch.setattr(llm, "complete", lambda *a, **k: '{"kind": "bug" "summary"}')
    for name, value in (("HARNESS_PATCH", mode), ("HARNESS_RETRIEVAL", "v1"), ("HARNESS_REPRO", "v1"), ("HARNESS_FILL", "0")):
        monkeypatch.setattr(config, name, value)
    got = []
    monkeypatch.setattr(orchestrator, "localize", lambda issue, plan, *a, **k: got.append(plan) or ContextBundle(
        candidate_files=[], chunks=[]))
    o._reproduce = lambda plan: None
    if mode == "v1":
        with pytest.raises(llm.LLMError, match="failed after repair"):
            o._prepare()
        return
    plan = o._prepare()
    assert isinstance(plan, NoPlan) and got == [plan] and o.state.plan is None
    assert plan.summary == "Title" and plan.search_terms == ["my_name"]
    assert "## Plan" not in prompts.patch_user(issue, plan, "", "", "")
