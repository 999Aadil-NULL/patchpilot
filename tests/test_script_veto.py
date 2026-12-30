"""HARNESS_SCRIPT_VETO=0: no script, v1 or flip, may accept or reject a patch or give the label `verified`."""
import pytest

from agent import config, orchestrator, prompts
from agent.orchestrator import Orchestrator
from agent.schemas import Attempt, EditBlock, ExecResult, Issue, Plan, ReproCase, RunState
from agent.schemas import TestResult as Result

PLAN = Plan(kind="bug", summary="s", hypothesis="h", steps=[], acceptance_criteria=[], search_terms=[])
EX = ExecResult(exit_code=1, stdout="", stderr="", duration_s=0)
CASE = ReproCase(try_n=1, grade="STRONG", setup="", body="got = f(1)", buggy="1", expected="2", script="SCRIPT")


class Sandbox:
    """Applies any edit. Every script run is recorded; scripts must not run on a patch with the veto off."""

    def __init__(self, passes):
        self.passes, self.scripts = passes, []

    def reset(self): ...

    def diff(self):
        return "diff"

    def run_repro(self, script):
        self.scripts.append(script)
        return Result(passed=self.passes, exec=EX, failure_summary="" if self.passes else "SCRIPT FAILED")


@pytest.fixture
def run(monkeypatch):
    """run(mode, veto, script_passes, failing): one whole run; `failing` = newly failing tests, None = no tests found."""
    def go(mode, veto, passes, failing):
        monkeypatch.setattr(config, "HARNESS_REPRO", mode)
        monkeypatch.setattr(config, "HARNESS_SCRIPT_VETO", veto)
        for name, value in (("HARNESS_SAMPLES", 1), ("HARNESS_LINT", False), ("HARNESS_SBFL", False),
                            ("HARNESS_FOCUS", False), ("HARNESS_EDIT_FORMAT", "text"), ("MAX_ATTEMPTS", 2)):
            monkeypatch.setattr(config, name, value)
        issue = Issue(instance_id="a__b-1", repo="a/b", base_commit="x", version="1", problem_statement="bug")
        o = Orchestrator.__new__(Orchestrator)
        o.issue, o.run_id, o.state = issue, "r", RunState(run_id="r", issue=issue)
        o.sb, o.context_text, o.seen = Sandbox(passes), "", []
        o._baseline, o._new_failures, o._reflections, o._repro_fixes, o._tests_compared = {}, {}, {}, 0, {}
        o.ev, o._save, o._stage = (lambda *a, **k: None), (lambda: None), (lambda s: setattr(o.state, "status", s))
        o._save_checks = lambda att: None

        def prepare():
            st = o.state
            st.repro_script, st.repro_base = "SCRIPT", Result(passed=False, exec=EX, failure_summary="BASE FAILURE")
            if mode == "flip":
                st.repro_grade, st.repro_tries = "STRONG", [CASE]
            if not config.HARNESS_SCRIPT_VETO:
                o._script_as_hint()
            o.patch_context = ""
            return PLAN
        o._prepare = prepare

        def ask(messages, temperature, **kw):
            o.seen.append(messages[-1]["content"])
            return orchestrator.llm.Completion(text="x")

        def apply(reply, att):
            att.edits = [EditBlock(file_path="m.py", search="a", replace="b")]
        o._ask_for_patch, o._apply = ask, apply
        o._regression_files = lambda att: [] if failing is None else ["t.py"]

        def regression(files, n):
            o._new_failures[n], o._tests_compared[n] = ["t"] * failing, 5
            return Result(passed=not failing, exec=EX, failure_summary="NEW FAILURE" if failing else "")
        o._run_regression = regression
        o._reflect = lambda att, plan: None
        monkeypatch.setattr(orchestrator, "save_json", lambda *a, **k: None)
        o._finish = lambda target, accepted: setattr(o, "accepted", accepted)
        o._run()
        return o
    return go


@pytest.mark.parametrize("mode", ["v1", "flip"])
@pytest.mark.parametrize("passes", [True, False])
def test_the_tests_decide_whatever_the_script_does(run, mode, passes):
    o = run(mode, False, passes, 0)
    assert o.accepted and len(o.state.attempts) == 1 and o.sb.scripts == []
    o = run(mode, False, passes, 1)
    assert not o.accepted and len(o.state.attempts) == 2 and o.sb.scripts == []
    assert "Reproduction still failing" not in o.seen[1] and "NEW FAILURE" in o.seen[1]


def test_without_tests_nothing_accepts_a_v1_patch_and_flip_says_low_confidence(run):
    assert not run("v1", False, True, None).accepted
    assert run("flip", False, True, None).state.result_label == "low_confidence"


@pytest.mark.parametrize("failing, label", [(0, "low_confidence"), (2, "failed"), (None, "low_confidence")])
def test_flip_never_says_verified(run, failing, label):
    st = run("flip", False, True, failing).state
    assert st.result_label == label and st.verification_mode == "regression_only"
    assert st.checks_run["script"] == "STRONG" and st.checks_run["script_passes"] is None
    assert st.checks_run["script_only_a_hint"]


def test_the_prompt_calls_the_script_a_hint(run):
    o = run("v1", False, True, 0)
    assert "Unverified script" in o.seen[0] and "SCRIPT" in o.seen[0] and "BASE FAILURE" in o.seen[0]
    assert "must pass after your fix" not in o.seen[0]
    assert (o.state.hint_script, o.state.repro_script, o.state.repro_base) == ("SCRIPT", "", None)
    o = run("flip", False, True, 0)
    assert "only a hint" in o.seen[0] and "got = f(1)" in o.seen[0] and "must pass after your fix" not in o.seen[0]


@pytest.mark.parametrize("mode", ["v1", "flip"])
def test_veto_on_is_the_old_behaviour(run, mode):
    o = run(mode, True, False, 0)
    assert not o.accepted and o.sb.scripts == ["SCRIPT", "SCRIPT"] and o.state.hint_script == ""
    assert "must pass after your fix" in o.seen[0] and "Reproduction still failing" in o.seen[1]
    o = run(mode, True, True, 0)
    assert o.accepted and (mode == "v1" or o.state.result_label == "verified")
    assert "script_only_a_hint" not in o.state.attempts[0].checks_run


def test_prompt_without_a_script_is_unchanged():
    issue = Issue(instance_id="i", repo="r/r", base_commit="c", version="1", problem_statement="p")
    assert prompts.patch_user(issue, PLAN, "ctx", "", "") == prompts.patch_user(issue, PLAN, "ctx", "", "", hint_failure="x")


def test_an_attempt_without_a_script_or_tests_is_not_ok():
    assert not Orchestrator._attempt_ok(Attempt(n=1, diff="d"))
