import subprocess
import sys
from types import SimpleNamespace

import pytest

from agent import config, events, flip, llm, orchestrator
from agent.localize import trace as tr
from agent.orchestrator import Orchestrator
from agent.schemas import Attempt, CodeChunk, ContextBundle, ExecResult, Issue, Plan, ReproCase, RunState
from agent.schemas import TestResult as Result

LIB = "import helper\n\n\ndef slugify(s):\n    return s.replace(' ', '-')\n\n\ndef quiet(s):\n    return s\n"
FIXED = LIB.replace("s.replace", "s.strip().replace")
ISSUE = "slugify should drop\n  trailing dashes, but 'a b ' gives 'a-b-'."
REPLY = """Here it is.

**SETUP:**
```python
from pkg import slugify
```
## BODY
```python
# BODY: not a label, this is code
INPUT = 'a b '  # INPUT
got = slugify(INPUT)
```
BUGGY: `'a-b-'`
EXPECTED: 'a-b'
QUOTE: "slugify should drop trailing dashes"
"""


class HostSandbox:
    """Runs the real scripts and the real tracer with the host Python in a temp directory that stands in for /testbed."""

    def __init__(self, root):
        self.root = root
        (root / "pkg.py").write_text(LIB)
        (root / "helper.py").write_text("def on_import():\n    return 1\n\n\non_import()\n")

    def _path(self, path):
        return self.root / path.replace("/tmp/", "tmp_")

    def write_file(self, path, content):
        for a, b in (("/testbed/", f"{self.root}/"), (tr.PARTS_PATH, str(self._path(tr.PARTS_PATH))),
                     (tr.OUTPUT_PATH, str(self._path(tr.OUTPUT_PATH)))):
            content = content.replace(a, b)
        self._path(path).write_text(content)

    def read_file(self, path):
        return self._path(path).read_text()

    def exec(self, cmd, timeout=300):
        return self._run(str(self._path(tr.RUNNER_PATH)))

    def run_repro(self, script):
        self.write_file("repro_issue.py", script)
        res = self._run("repro_issue.py")
        return Result(passed=res.exit_code == 0, exec=res)

    def _run(self, script):
        p = subprocess.run([sys.executable, script], cwd=self.root, capture_output=True, text=True, timeout=30)
        return ExecResult(exit_code=p.returncode, stdout=p.stdout, stderr=p.stderr, duration_s=0.1)


@pytest.fixture
def sb(tmp_path):
    return HostSandbox(tmp_path)


def run_check(sb, answer="'a-b'", **changes):
    case = flip.parse_reply(REPLY).model_copy(update=changes)
    return flip.check(case, sb, ISSUE, lambda setup, body: answer)


# ------------------------------------------------------------------ parsing
def test_parse_reply():
    c = flip.parse_reply(REPLY)
    assert c.setup == "from pkg import slugify"
    assert c.body.splitlines()[0] == "# BODY: not a label, this is code" and c.body.endswith("got = slugify(INPUT)")
    assert (c.buggy, c.expected) == ("'a-b-'", "'a-b'")
    assert flip.quote_in_issue(c.quote, ISSUE)


def test_parse_reply_with_values_in_fences_and_missing_parts():
    c = flip.parse_reply("BODY:\n```\ngot = 1\n```\nBUGGY:\n```python\n[1,\n 2]\n```\nEXPECTED = 3\n")
    assert flip.literal(c.buggy) == [1, 2] and c.expected == "3" and c.quote == "" and c.setup == ""


def test_parse_reply_written_as_a_list():
    c = flip.parse_reply("- SETUP:\n```python\nimport x\n```\n- BODY:\n```python\ngot = 1\n```\n- BUGGY: 1\n"
                         "4. EXPECTED: -2\n- **QUOTE:** some words here\n")
    assert (c.setup, c.body, c.buggy, c.expected, c.quote) == ("import x", "got = 1", "1", "-2", "some words here")


def test_parse_answer_takes_the_last_line():
    assert flip.parse_answer("ANSWER: 1 is wrong\nso\n**ANSWER:** `'a-b'`") == "'a-b'"
    assert flip.parse_answer("no answer") == ""


@pytest.mark.parametrize("text", ["TypeError", "foo()", "1 +", "", "1e999", "..."])
def test_not_a_literal(text):
    with pytest.raises(ValueError):
        flip.literal(text)


def test_quote_needs_real_text():
    assert flip.quote_in_issue("> slugify should drop trailing dashes", ISSUE)
    assert not flip.quote_in_issue("slugify should keep trailing dashes", ISSUE)
    assert not flip.quote_in_issue("a b", ISSUE) and not flip.quote_in_issue("", ISSUE)


def test_strip_comments_keeps_strings():
    assert flip.strip_comments("x = '# no'  # should be 3\ny = 1") == "x = '# no'\ny = 1"


# ------------------------------------------------------------------ checks and grades
def test_strong_and_the_script_passes_after_a_fix(sb):
    case, calls = run_check(sb)
    assert (case.grade, case.failed) == ("STRONG", [])
    assert [(c.file_path, c.function) for c in calls] == [("pkg.py", "slugify")]
    assert not case.base.passed
    (sb.root / "pkg.py").write_text(FIXED)
    assert sb.run_repro(case.script).passed


@pytest.mark.parametrize("changes, failed", [
    ({"quote": ""}, 0),
    ({"expected": "ValueError"}, 1),
    ({"expected": "'a-b-'"}, 1),
    ({"buggy": "'something else'"}, 2),
    ({"body": "raise KeyError('x')"}, 2),
    ({"body": "import sys\ngot = 'a-b-'\nsys.exit(0)"}, 3),
    ({"body": "got = 'a-b-'"}, 4),
    ({"setup": "from pkg import slugify\nv = slugify('a b ')", "body": "got = v"}, 4),   # called in SETUP only
    ({"setup": "", "body": "import pkg\ngot = 'a-b-'"}, 4),                              # called by an import only
])
def test_checks_0_to_4_give_none(sb, changes, failed):
    case, _ = run_check(sb, **changes)
    assert (case.grade, case.failed) == ("NONE", [failed]), case.reason
    assert case.blind_answer == ""   # the second reading is not asked


@pytest.mark.parametrize("body, hint", [
    ("got = slugify(3)", "without an error"),
    ("got = slugify('a b')", "already 'a-b', which is your EXPECTED"),
    ("got = slugify('x y ')", "today `got` is 'x-y-', not your BUGGY value"),
])
def test_check_2_tells_the_model_what_happened(sb, body, hint):
    case, _ = run_check(sb, body=body)
    assert case.failed == [2] and hint in case.reason


def test_import_inside_body_does_not_hide_the_real_call(sb):
    case, calls = run_check(sb, setup="", body="from pkg import slugify\ngot = slugify('a b ')")
    assert case.grade == "STRONG" and [c.function for c in calls] == ["slugify"]


def test_future_import_and_line_numbers(sb):
    case, _ = run_check(sb, setup="from __future__ import annotations\n\nfrom pkg import slugify\n")
    assert case.grade == "STRONG", case.reason


@pytest.mark.parametrize("quote, answer, grade, failed", [
    ("slugify is a function", "'a-b'", "WEAK", [5]),
    ("slugify should drop trailing dashes", "'a-b-'", "WEAK", [6]),
    ("slugify should drop trailing dashes", "not a literal", "WEAK", [6]),
    ("slugify is a function", "'other'", "NONE", [5, 6]),
])
def test_weak_and_none(sb, quote, answer, grade, failed):
    case, _ = run_check(sb, answer, quote=quote)
    assert (case.grade, case.failed) == (grade, failed) and case.blind_answer == answer


def test_an_assertion_from_deeper_code_is_not_the_check_line():
    def res(frames, last="AssertionError: 'x'"):
        err = "Traceback (most recent call last):\n" + "".join(f'  File "{f}", line {n}, in x\n' for f, n in frames)
        return Result(passed=False, exec=ExecResult(exit_code=1, stdout="", stderr=err + last, duration_s=0))
    assert flip.fails_on_check(res([("repro_issue.py", 9)]), 9)
    assert not flip.fails_on_check(res([("repro_issue.py", 8)]), 9)
    assert not flip.fails_on_check(res([("repro_issue.py", 9), ("/testbed/pkg.py", 3)]), 9)
    assert not flip.fails_on_check(res([("repro_issue.py", 9)], "NameError: got"), 9)


def test_body_runner_avoids_syntax_newer_than_python_36():
    assert 'f"' not in tr.BODY_RUNNER and ":=" not in tr.BODY_RUNNER


# ------------------------------------------------------------------ labels
@pytest.mark.parametrize("applied, strong, passed, tests, want", [
    (True, True, True, "no_new_failures", "verified"),
    (True, True, True, "new_failures", "needs_review"),
    (True, True, True, "none_found", "low_confidence"),
    (True, True, True, "not_readable", "low_confidence"),
    (True, True, False, "no_new_failures", "failed"),
    (True, False, None, "no_new_failures", "low_confidence"),
    (True, False, None, "none_found", "low_confidence"),
    (True, False, None, "new_failures", "failed"),
    (False, True, None, "not_run", "failed"),
])
def test_label(applied, strong, passed, tests, want):
    assert flip.label(applied=applied, strong=strong, script_passed=passed, tests=tests) == want


def att(n, label, failures=0, diff="d"):
    return Attempt(n=n, result_label=label, new_failures=["t"] * failures, diff=diff)


def test_best_for_every_pair_of_labels():
    for i, a in enumerate(flip.LABELS):
        for j, b in enumerate(flip.LABELS):
            want = 1 if i < j else 2 if j < i else (1 if a == "needs_review" else 2)
            assert flip.best([att(1, a), att(2, b)]).n == want, (a, b)


def test_ties_between_needs_review_attempts():
    assert flip.best([att(1, "needs_review", 3), att(2, "needs_review", 1)]).n == 2
    assert flip.best([att(1, "needs_review", 1), att(2, "needs_review", 3)]).n == 1
    assert flip.best([att(1, "needs_review", 2), att(2, "needs_review", 2)]).n == 1


def test_a_failed_attempt_without_a_patch_is_not_preferred():
    assert flip.best([att(1, "failed"), att(2, "failed", diff="")]).n == 1
    assert flip.best([]) is None


@pytest.mark.parametrize("labels, stop", [
    ([], False), (["failed"], False), (["needs_review"], False), (["verified"], True), (["low_confidence"], True),
    (["needs_review", "failed"], True), (["needs_review", "needs_review"], True), (["failed", "needs_review"], False),
])
def test_enough(labels, stop):
    assert flip.enough([att(i, x) for i, x in enumerate(labels, 1)]) is stop


# ------------------------------------------------------------------ orchestrator
PLAN = Plan(kind="bug", summary="s", hypothesis="h", steps=["a"], acceptance_criteria=["b"], search_terms=["c"])


@pytest.fixture
def orch(sb, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "HARNESS_REPRO", "flip")
    o = Orchestrator.__new__(Orchestrator)
    o.issue = Issue(instance_id="i", repo="r/r", base_commit="c", version="1", problem_statement=ISSUE)
    o.run_id = "t"
    o.state = RunState(run_id="t", issue=o.issue, status="reproducing",
                       context=ContextBundle(candidate_files=["other.py"], chunks=[]))
    o.sb, o.repo_dir, o.context_text, o.patch_context = sb, sb.root, "ctx", "ctx"
    o._baseline, o._new_failures, o._reflections, o._tests_compared, o._repro_fixes = {}, {}, {}, {}, 0
    return o


def replies(monkeypatch, *texts):
    left, seen = list(texts), []

    def complete(role, messages, **kw):
        seen.append(messages[-1]["content"])
        return left.pop(0)
    monkeypatch.setattr(llm, "complete", complete)
    return seen


def test_reproduce_strong_after_one_rewrite(orch, monkeypatch):
    seen = replies(monkeypatch, REPLY.replace("BUGGY: `'a-b-'`", "BUGGY: 'zzz'"), REPLY, "ANSWER: 'a-b'")
    orch._reproduce_flip(PLAN)
    st = orch.state
    assert st.repro_grade == "STRONG" and "== 'a-b'" in st.repro_script and [t.failed for t in st.repro_tries] == [[2], []]
    assert "Your previous answer was rejected" in seen[1] and "'zzz'" in seen[1]
    # the second reading sees neither value nor quote (the issue itself contains the quote)
    program = seen[2].split("## Program")[1]
    assert "a-b" not in program and "BUGGY" not in program and "EXPECTED" not in program and "not a label" not in program
    # retrieval had picked nothing the script ran
    assert "pkg.py" in st.context.candidate_files and st.context.chunks[0].symbol == "slugify"
    assert any(e.get("message") == "retrieval_mismatch" for e in events.read_events("t"))


def test_no_mismatch_when_retrieval_had_the_function(orch, monkeypatch):
    orch.state.context.chunks = [CodeChunk(file_path="pkg.py", symbol="slugify", kind="function", start_line=4,
                                           end_line=5, code="x")]
    replies(monkeypatch, REPLY, "ANSWER: 'a-b'")
    orch._reproduce_flip(PLAN)
    assert not any(e.get("message") == "retrieval_mismatch" for e in events.read_events("t"))


def test_weak_is_a_hint_and_cannot_reject(orch, monkeypatch):
    replies(monkeypatch, REPLY, "ANSWER: 'other'")
    orch._reproduce_flip(PLAN)
    assert orch.state.repro_grade == "WEAK" and orch.state.repro_script == "" and orch._hint.expected == "'a-b'"
    text = orchestrator.prompts.patch_user(orch.issue, PLAN, "ctx", "", "", hint=orch._hint)
    assert "only a hint" in text and "slugify(INPUT)" in text


def test_a_bad_quote_is_retried_and_the_best_grade_is_kept(orch, monkeypatch):
    bad_quote = REPLY.replace("slugify should drop trailing", "not in the issue at all")
    replies(monkeypatch, bad_quote, "ANSWER: 'a-b'", REPLY, "ANSWER: 'a-b'")
    orch._reproduce_flip(PLAN)
    assert orch.state.repro_grade == "STRONG" and [t.grade for t in orch.state.repro_tries] == ["WEAK", "STRONG"]
    orch.state.repro_tries, orch.state.repro_script = [], ""
    replies(monkeypatch, bad_quote, "ANSWER: 'a-b'", "nothing", "nothing")
    orch._reproduce_flip(PLAN)
    assert orch.state.repro_grade == "WEAK" and orch._hint.try_n == 1 and orch.state.repro_script == ""


def test_a_disagreeing_second_reading_is_not_retried(orch, monkeypatch):
    seen = replies(monkeypatch, REPLY, "ANSWER: 'other'", REPLY, "ANSWER: 'a-b'")
    orch._reproduce_flip(PLAN)
    assert orch.state.repro_grade == "WEAK" and len(seen) == 2


def test_none_after_two_rewrites(orch, monkeypatch):
    replies(monkeypatch, "nothing", "nothing", "nothing")
    orch._reproduce_flip(PLAN)
    assert orch.state.repro_grade == "NONE" and len(orch.state.repro_tries) == 3 and orch._hint is None


def test_reflect_only_stores_an_opinion(orch, monkeypatch):
    orch.state.repro_script = "script"
    ex = ExecResult(exit_code=1, stdout="", stderr="", duration_s=0)
    a = Attempt(n=1, diff="d", repro=Result(passed=False, exec=ex), regression=Result(passed=False, exec=ex))
    orch._new_failures[1] = ["f.py::t: FAILED"]
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: orchestrator.Reflection(
        repro_verdict="repro_wrong", expected_failures=["f.py::t"], analysis="old behaviour"))
    monkeypatch.setattr(orch, "_fix_repro", lambda *a: pytest.fail("flip must not rewrite the script"))
    orch._reflect(a, PLAN)
    assert not a.regression.passed and not a.repro.passed and "f.py::t" in a.review_note
    assert orch.state.repro_script == "script"


def scripted_run(orch, monkeypatch, outcomes):
    """outcomes: (script passes, newly failing tests or None for no related tests) per attempt."""
    ex = ExecResult(exit_code=0, stdout="", stderr="", duration_s=0)
    left = list(outcomes)

    def attempt(n, plan):
        script_ok, failing = left.pop(0)
        a = Attempt(n=n, diff=f"diff {n}", repro=Result(passed=script_ok, exec=ex))
        if failing is not None:
            a.regression = Result(passed=not failing, exec=ex)
            orch._new_failures[n], orch._tests_compared[n] = ["t"] * failing, 10
        return a
    graded = []
    monkeypatch.setattr(config, "MAX_ATTEMPTS", 3)
    monkeypatch.setattr(orch, "_prepare", lambda: PLAN)
    monkeypatch.setattr(orch, "_attempt", attempt)
    monkeypatch.setattr(orchestrator, "grade", lambda i, d: graded.append(d) or orchestrator_result())
    orch.state.repro_grade, orch.state.repro_script = "STRONG", "script"
    orch._run()
    return graded


def orchestrator_result():
    from agent.schemas import OracleResult
    return OracleResult(resolved=False)


@pytest.mark.parametrize("outcomes, n_attempts, label, final", [
    ([(True, 0)], 1, "verified", 1),
    ([(True, 2), (False, 0), (True, 0)], 2, "needs_review", 1),       # one more attempt, then stop
    ([(True, 2), (True, 1), (True, 0)], 2, "needs_review", 2),
    ([(True, 2), (True, 0)], 2, "verified", 2),
    ([(False, 0), (True, 3), (True, 3)], 3, "needs_review", 2),
    ([(True, None)], 1, "low_confidence", 1),
    ([(False, 0)] * 3, 3, "failed", 3),
])
def test_loop_labels_and_submitted_attempt(orch, monkeypatch, outcomes, n_attempts, label, final):
    graded = scripted_run(orch, monkeypatch, outcomes)
    st = orch.state
    assert (len(st.attempts), st.result_label, st.final_attempt) == (n_attempts, label, final)
    assert graded == [f"diff {final}"] and st.status == ("failed" if label == "failed" else "awaiting_review")
    assert st.checks_run["script"] == "STRONG"


def test_no_related_tests_is_its_own_state(orch, monkeypatch):
    scripted_run(orch, monkeypatch, [(True, None)])
    assert orch.state.checks_run["related_tests"] == "none_found"


def test_stop_after_reproduce(orch, monkeypatch):
    orch.stop_after = "reproduce"
    monkeypatch.setattr(orch, "_prepare", lambda: PLAN)
    monkeypatch.setattr(orch, "_attempt", lambda *a: pytest.fail("no patch expected"))
    monkeypatch.setattr(orchestrator, "grade", lambda *a: pytest.fail("no grading expected"))
    orch._run()
    assert orch.state.stopped_after == "reproduce" and orch.state.attempts == []


def test_v1_ignores_the_new_code(orch, monkeypatch):
    monkeypatch.setattr(config, "HARNESS_REPRO", "v1")
    monkeypatch.setattr(orch, "_run_labelled", lambda *a: pytest.fail("flip only"))
    scripted_run(orch, monkeypatch, [(True, 0)])
    assert orch.state.result_label == "" and orch.state.final_attempt == 0 and orch.state.attempts[0].checks_run == {}


def test_old_saved_state_still_loads():
    st = RunState.model_validate({"run_id": "r", "issue": {"instance_id": "i", "repo": "r", "base_commit": "c",
                                  "version": "1", "problem_statement": "p"}, "attempts": [{"n": 1}]})
    assert st.result_label == "" and st.repro_tries == [] and isinstance(ReproCase(), ReproCase)
    assert SimpleNamespace(**st.attempts[0].model_dump()).checks_run == {}


# ------------------------------------------------------------------ scripts/score_repro.py
def test_score_report_counts_only_strong_as_accepted():
    from scripts import score_repro
    base = {"failure_reason": "", "script": "s", "sha": "x", "tries": [], "repro_calls": 2, "repro_model_s": 10.0}
    v1 = [{**base, "instance_id": "a", "kind": "accepted", "grade": "", "good": False, "passes_after": False},
          {**base, "instance_id": "b", "kind": "none", "grade": ""}]
    flipped = [{**base, "instance_id": "a", "kind": "accepted", "grade": "STRONG", "good": True, "passes_after": True},
               {**base, "instance_id": "b", "kind": "weak", "grade": "WEAK", "good": True, "passes_after": True,
                "tries": [{"failed": [2]}, {"failed": [6]}]}]
    text = score_repro.report({"v1": v1, "flip": flipped})
    assert "| Accepted scripts | 1 | 1 |" in text and "(of the accepted ones) | 0/1 | 1/1 |" in text
    assert "STRONG 1, WEAK 1, NONE 0" in text and "fails with the gold patch too" in text


def test_score_uses_the_right_script():
    from scripts.score_repro import script_of
    issue = Issue(instance_id="i", repo="r", base_commit="c", version="1", problem_statement="p")
    weak = RunState(run_id="r", issue=issue, repro_grade="WEAK", repro_tries=[ReproCase(script="w", grade="WEAK"),
                                                                         ReproCase(grade="NONE")])
    assert script_of(weak) == ("weak", "w")
    assert script_of(RunState(run_id="r", issue=issue, repro_script="s")) == ("accepted", "s")
    assert script_of(RunState(run_id="r", issue=issue)) == ("none", "")
