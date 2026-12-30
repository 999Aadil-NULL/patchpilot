"""Results of sympy test files, from saved output: the last test of a file shares its line with [OK] or [FAIL]."""
import re
from pathlib import Path

import pytest

from agent.orchestrator import Orchestrator, _cannot_run, _parse_statuses
from agent.schemas import Attempt, ExecResult, Issue
from agent.schemas import TestResult as Result

DATA = Path(__file__).parent / "data"
FAILS = (DATA / "sympy_only_last_fails.txt").read_text()       # sympy-18057, unpatched, sympy/core/tests/test_expr.py
ERROR = (DATA / "sympy_single_test_error.txt").read_text()     # sympy-18199, unpatched, one test
PASSES = (DATA / "sympy_all_pass.txt").read_text()             # sympy-21379, two files that pass
FILE, LAST = "sympy/core/tests/test_expr.py", "test_non_string_equality"
PASSED_BEFORE = re.sub(rf"^{LAST} F(\s+)\[FAIL\]", rf"{LAST} ok\1[OK]", FAILS.split("\n___")[0], flags=re.M)


def parse(text):
    return _parse_statuses("sympy/sympy", text)


def test_the_last_test_is_read():
    s = parse(PASSES)
    assert s["test_mathematica"] == s["test_userfuncs"] == s["test_Integer"] == "PASSED" and len(s) == 17
    assert parse(ERROR)["test_residue"] == "ERROR"
    s = parse(FAILS)
    assert s[LAST] == "FAILED" and [t for t, st in s.items() if st != "PASSED" and ":" not in t] == [LAST]


def test_nothing_else_changes():
    from swebench.harness.log_parsers.python import parse_log_sympy
    for text in (FAILS, ERROR, PASSES):
        official, ours = parse_log_sympy(text, None), parse(text)
        assert official.items() <= ours.items()
        assert len(ours) - len(official) == len(re.findall(r"\[(?:OK|FAIL)\]\s*$", text, re.M))
    line = "test_a ok      [OK]\n"
    assert _parse_statuses("django/django", line) == {} and _parse_statuses("a/b", line) == {}


@pytest.mark.parametrize("line, status", [("test_a ok [OK]", "PASSED"), ("test_a E   [FAIL]  ", "ERROR"),
                                          ("test_a f   [OK]", None), ("test_a Slow w   [OK]", None)])
def test_endings(line, status):
    assert parse(line).get("test_a") == status


def result(out, code):
    return Result(passed=code == 0, exec=ExecResult(exit_code=code, stdout=out, stderr="", duration_s=1))


@pytest.mark.parametrize("before, after, new", [(PASSED_BEFORE, FAILS, [f"{FILE}::{LAST}: FAILED"]),
                                                (FAILS, FAILS, []), (FAILS, PASSED_BEFORE, [])])
def test_a_patch_that_breaks_only_the_last_test_is_caught(before, after, new):
    o = Orchestrator.__new__(Orchestrator)
    o.issue = Issue(instance_id="a", repo="sympy/sympy", base_commit="x", version="1", problem_statement="bug")
    o._baseline, o._unusable, o._new_failures, o._tests_compared = {}, {}, {}, {}
    o.ev = lambda *a, **k: None
    o._related_tests = lambda att: [FILE]
    tree = {"now": after}
    o._stash, o._unstash = lambda: tree.update(now=before), lambda: tree.update(now=after)

    class Sandbox:
        def run_tests(self, files, max_output):
            return result(tree["now"], int("[FAIL]" in tree["now"]))
    o.sb = Sandbox()
    res = o._run_regression(o._regression_files(Attempt(n=1)), 1)
    assert o._new_failures[1] == new and res.passed == (not new)


def test_a_file_whose_only_test_fails_cannot_be_used():
    assert "no test in it passes" in _cannot_run(result(ERROR, 1), parse(ERROR))
    assert _cannot_run(result(PASSES, 0), parse(PASSES)) == ""
