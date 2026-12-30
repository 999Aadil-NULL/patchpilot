"""Test files that cannot run on the unpatched code are left out, and the next related file is taken."""
import pytest

from agent import orchestrator
from agent.orchestrator import Orchestrator
from agent.schemas import Attempt, ExecResult, Issue, RunState
from agent.schemas import TestResult as Result
from ui.app import checks_text

GIS = "Aborting: A GIS database backend is required to run gis_tests."


def result(exit_code=0, out="", timed_out=False):
    return Result(passed=exit_code == 0 and not timed_out,
                  exec=ExecResult(exit_code=exit_code, stdout=out, stderr="", duration_s=1, timed_out=timed_out))


@pytest.fixture
def orch(monkeypatch):
    """orch(base, patched): {file: (result, statuses)} on the unpatched and on the patched code, best file first."""
    def make(base, patched=None):
        o = Orchestrator.__new__(Orchestrator)
        o.issue = Issue(instance_id="a__b-1", repo="a/b", base_commit="x", version="1", problem_statement="bug")
        o.run_id, o.state = "r", RunState(run_id="r", issue=o.issue)
        o._baseline, o._unusable, o._new_failures, o._tests_compared = {}, {}, {}, {}
        o.is_patched, o.runs, o.events = True, [], []
        o._stash = lambda: setattr(o, "is_patched", False)
        o._unstash = lambda: setattr(o, "is_patched", True)
        o.ev = lambda type_, **k: o.events.append(k)
        o._related_tests = lambda att: list(base)

        def run_file(f):
            o.runs.append((f, o.is_patched))
            return (patched or base).get(f, base[f]) if o.is_patched else base[f]
        o._run_file = run_file
        return o
    return make


GOOD = (result(), {"t1": "PASSED", "t2": "FAILED"})


def test_files_that_cannot_run_are_replaced_by_the_next_ones(orch):
    base = {"gis.py": (result(1, GIS), {}), "a.py": GOOD, "helper.py": (result(out="Ran 0 tests in 0.0s\n\nOK"), {}),
            "all_fail.py": (result(1, "boom"), {"t": "ERROR"}), "slow.py": (result(124, timed_out=True), {"t": "PASSED"}),
            "skip.py": (result(), {"t": "SKIPPED"}), "b.py": GOOD, "c.py": GOOD, "d.py": GOOD}
    o, att = orch(base), Attempt(n=1)
    assert o._regression_files(att) == ["a.py", "b.py", "c.py"]
    assert [d.split(":")[0] for d in att.dropped_tests] == ["gis.py", "helper.py", "all_fail.py", "slow.py", "skip.py"]
    assert GIS in att.dropped_tests[0] and "did not finish" in att.dropped_tests[3]
    assert not any(patched for _, patched in o.runs) and o.is_patched and "d.py" not in dict(o.runs)
    assert any(e.get("check") == "regression_dropped" for e in o.events)
    # the next attempt uses the same first runs
    n, again = len(o.runs), Attempt(n=2)
    assert o._regression_files(again) == ["a.py", "b.py", "c.py"] and len(o.runs) == n
    assert again.dropped_tests == att.dropped_tests


def test_tests_that_fail_already_never_count(orch):
    o = orch({"a.py": GOOD}, {"a.py": (result(1), {"t1": "PASSED", "t2": "ERROR", "t3": "FAILED"})})
    res = o._run_regression(o._regression_files(Attempt(n=1)), 1)
    assert res.passed and o._new_failures[1] == [] and o._tests_compared[1] == 1


def test_a_test_that_passed_still_counts(orch):
    o = orch({"a.py": GOOD}, {"a.py": (result(1), {"t2": "FAILED"})})
    assert not o._run_regression(o._regression_files(Attempt(n=1)), 1).passed
    assert o._new_failures[1][0].startswith("a.py::t1: MISSING")


@pytest.mark.parametrize("statuses", [{}, {"t": "FAILED"}])
def test_a_passing_file_without_a_readable_result_is_judged_by_its_exit_status(orch, statuses):
    base = {"one.py": (result(out="test_x ok    [OK]\n= tests finished: 1 passed, in 0.3 seconds ="), {})}
    o = orch(base)
    assert o._regression_files(Attempt(n=1)) == ["one.py"] and o._run_regression(["one.py"], 1).passed
    o = orch(base, {"one.py": (result(1), statuses)})
    assert not o._run_regression(o._regression_files(Attempt(n=1)), 1).passed


def test_it_stops_looking_after_ten(orch):
    o, att = orch({f"gis{i}.py": (result(1, GIS), {}) for i in range(30)}), Attempt(n=1)
    assert o._regression_files(att) == [] and len(att.dropped_tests) == orchestrator.MAX_DROPPED_FILES == len(o.runs)


def test_the_reviewer_sees_them():
    text = checks_text({"script": "NONE", "related_tests": "none_can_run", "dropped_tests": ["gis.py: " + GIS]})
    assert "can run" in text and "`gis.py: Aborting" in text
    assert "left out" not in checks_text({"script": "NONE", "related_tests": "none_found"})


def test_the_label_tells_them_apart(orch, monkeypatch):
    o = orch({})
    att = Attempt(n=1, diff="d", dropped_tests=["gis.py: x"])
    o._label(att)
    assert att.checks_run["related_tests"] == "none_can_run" and att.result_label == "low_confidence"
    assert att.checks_run["dropped_tests"] == ["gis.py: x"]
