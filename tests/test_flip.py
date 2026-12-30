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
CRASH_ISSUE = ISSUE + " And slugify(None) stops with an AttributeError."
BODY = "from pkg import slugify\nINPUT = 'a b '  # INPUT: should be 'a-b'\ngot = slugify(INPUT)"
WRITE = f"Here it is.\n```python\n{BODY}\n```\n"
JUDGE = """The dash stays.
**BUG:** yes
REASON: the trailing dash is kept
EXPECTED: `'a-b'`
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
    case = ReproCase(body=BODY, buggy="'a-b-'", expected="'a-b'", quote="slugify should drop trailing dashes")
    case = case.model_copy(update=changes)
    return flip.check(case, sb, ISSUE, lambda setup, body: answer)


# ------------------------------------------------------------------ parsing
def test_parse_body():
    assert flip.parse_body(WRITE) == BODY
    assert flip.parse_body("```python\nx = 1\n```\n```\ngot = 1\n```") == "got = 1"
    assert flip.parse_body("got = 1") == "" and flip.parse_body("```python\nx = 1\n```") == "x = 1"


def test_parse_judgement():
    j = flip.parse_judgement(JUDGE)
    assert (j.bug, j.reason, j.expected) == (True, "the trailing dash is kept", "'a-b'")
    assert flip.quote_in_issue(j.quote, ISSUE)
    j = flip.parse_judgement("BUG: yes\nwait\n- BUG: No.\n- REASON: it is right already")
    assert j.bug is False and j.expected == ""
    assert flip.parse_judgement("I cannot tell").bug is None
    assert flip.literal(flip.parse_judgement("BUG: yes\nEXPECTED:\n```python\n[1,\n 2]\n```\nQUOTE: q").expected) == [1, 2]


def test_catching_keeps_multi_line_strings():
    body = "x = \"\"\"a\n  b\nc\"\"\"\n\nif x:\n    raise KeyError(x)\ngot = 1"
    space: dict = {}
    exec(flip.catching(body), space)
    assert space["got"] == "KeyError" and space["x"] == "a\n  b\nc"
    exec(flip.catching("got = 5"), space)
    assert space["got"] == flip.NO_ERROR


# ------------------------------------------------------------------ observing
@pytest.mark.parametrize("body, value, crashed, own", [
    (BODY, "'a-b-'", False, ""),
    ("print('noise')\ngot = [1, None]", "[1, None]", False, ""),
    ("from pkg import slugify\nslugify(3)\ngot = 1", "'AttributeError'", True, ""),
    ("got = object()", "'<object object>'", False, ""),
    ("got = [object()] * 500", "", False, "not a plain value"),
    ("from fractions import Fraction\ngot = [Fraction(1, 2)]", "'[Fraction(1, 2)]'", False, ""),
    ("raise RuntimeError('no such table: demo_book')", "'RuntimeError'", True, "Call create_tables()"),
    ("got = 'x' * 5000", "", False, "too long"),
    ("x = 1", "'NameError'", True, "never sets"),
    ("got = slugify('a')", "'NameError'", True, "NameError of its own"),
    ("got = (", "'SyntaxError'", True, "SyntaxError of its own"),
    ("import sys\nsys.exit(0)", "", True, "without setting"),
    ("from demo.models import Author\ngot = 1", "'ModuleNotFoundError'", True, "app `demo` is empty"),
    ("got = str(print('a  b'))", "", False, "prints its result"),
    ("got = None\nprint(got)", "None", False, ""),
])
def test_observe(sb, body, value, crashed, own):
    obs = flip.observe(sb, "", body)
    assert (obs.value, obs.crashed) == (value, crashed)
    assert own in obs.own_mistake and bool(own) == bool(obs.own_mistake)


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
    assert flip.quote_in_issue('"it says \\"hello there\\" twice"', 'Now it says "hello there" twice.')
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
    ({"expected": "ValueError"}, 1),
    ({"body": "from pkg import slugify\ndef create_tables():\n    slugify('x')\ncreate_tables()\ngot = 'a-b-'"}, 4),
    ({"expected": "'a-b-'"}, 1),
    ({"buggy": "'something else'"}, 2),
    ({"body": "raise KeyError('x')"}, 2),
    ({"body": "import sys\ngot = 'a-b-'\nsys.exit(0)"}, 3),
    ({"body": "got = 'a-b-'"}, 4),
    ({"setup": "from pkg import slugify\nv = slugify('a b ')", "body": "got = v"}, 4),   # called in SETUP only
    ({"body": "import pkg\ngot = 'a-b-'"}, 4),                              # called by an import only
])
def test_checks_0_to_4_give_none(sb, changes, failed):
    case, _ = run_check(sb, **changes)
    assert (case.grade, case.failed) == ("NONE", [failed]), case.reason
    assert case.blind_answer == ""   # the second reading is not asked


def test_import_inside_body_does_not_hide_the_real_call(sb):
    case, calls = run_check(sb, body="def f():\n    from pkg import slugify\n    return slugify('a b ')\ngot = f()")
    assert case.grade == "STRONG" and [c.function for c in calls] == ["slugify"]


def test_future_import_and_line_numbers(sb):
    case, _ = run_check(sb, setup="from __future__ import annotations\n\nimport helper\n")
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


def test_reproduce_strong_after_a_program_that_is_not_the_bug(orch, monkeypatch):
    first = WRITE.replace("'a b '  #", "'a b'  #")
    no = "BUG: no\nREASON: the input has no trailing space"
    seen = replies(monkeypatch, first, no, WRITE, JUDGE, "ANSWER: 'a-b'")
    orch._reproduce_flip(PLAN)
    st = orch.state
    assert st.repro_grade == "STRONG" and "== 'a-b'" in st.repro_script
    assert [t.failed for t in st.repro_tries] == [[7], []] and st.repro_tries[1].buggy == "'a-b-'"
    assert "'a-b'" in seen[1] and "`got` was: 'a-b'" in seen[2] and "no trailing space" in seen[2]
    # the second reading sees neither value, nor the quote (the issue itself contains it), nor what happened
    program = seen[4].split("## Program")[1]
    assert "a-b" not in program and "EXPECTED" not in program and "INPUT = 'a b '" in program
    assert "pkg.py" in st.context.candidate_files and st.context.chunks[0].symbol == "slugify"
    assert any(e.get("message") == "retrieval_mismatch" for e in events.read_events("t"))


def test_no_mismatch_when_retrieval_had_the_function(orch, monkeypatch):
    orch.state.context.chunks = [CodeChunk(file_path="pkg.py", symbol="slugify", kind="function", start_line=4,
                                           end_line=5, code="x")]
    replies(monkeypatch, WRITE, JUDGE, "ANSWER: 'a-b'")
    orch._reproduce_flip(PLAN)
    assert not any(e.get("message") == "retrieval_mismatch" for e in events.read_events("t"))


def test_a_converted_got_becomes_part_of_the_script(orch, monkeypatch):
    body = "from fractions import Fraction\nfrom pkg import slugify\ngot = [slugify('a b '), Fraction(1, 2)]"
    judge = JUDGE.replace("'a-b'", "\"['a-b', Fraction(1, 2)]\"")
    replies(monkeypatch, f"```python\n{body}\n```", judge, "ANSWER: \"['a-b', Fraction(1, 2)]\"")
    orch._reproduce_flip(PLAN)
    assert orch.state.repro_grade == "STRONG" and "got = stable_text(got)\nassert got ==" in orch.state.repro_script


def test_text_of_got_is_the_same_in_every_run(sb):
    body = ("class Thing:\n    pass\nclass Named:\n    def __init__(self, n):\n        self.n = n\n"
            "    def __repr__(self):\n        return 'N' + self.n\n"
            "got = [Thing(), {Named(c) for c in 'dacbfe'}, {Named('z'): 1, Named('y'): {'b', 'a'}}, (1,), set(), "
            "frozenset(['q'])]")
    seen = {flip.observe(sb, "", body).value for _ in range(6)}     # a new process and a new hash seed each time
    assert len(seen) == 1
    text = flip.literal(seen.pop())
    assert text == ("[<__main__.Thing object>, {Na, Nb, Nc, Nd, Ne, Nf}, {Ny: {'a', 'b'}, Nz: 1}, (1,), set(), "
                    "frozenset({'q'})]")
    # text that the program made itself, and a plain value, which stays as it is
    assert flip.observe(sb, "", "got = str(object())").value == "'<object object>'"
    assert flip.observe(sb, "", "got = {'b': 1, 'a': 2}").value == "{'b': 1, 'a': 2}"


def test_an_exception_that_the_issue_does_not_mention_is_not_the_bug(orch, monkeypatch):
    crash = "```python\nfrom pkg import slugify\ngot = slugify(None)\n```"
    yes = "BUG: yes\nREASON: crash\nEXPECTED: 'no error'\nQUOTE: slugify should drop trailing dashes"
    seen = replies(monkeypatch, crash, yes, WRITE, JUDGE, "ANSWER: 'a-b'")
    orch._reproduce_flip(PLAN)
    assert [t.failed for t in orch.state.repro_tries] == [[7], []] and "does not mention 'AttributeError'" in seen[2]
    obs = flip.Observation("Traceback\nValueError: bad input given", True, "'ValueError'")
    assert flip.crash_in_issue(obs, "It says bad input given.") and not flip.crash_in_issue(obs, "MyValueError")


def test_a_bug_that_is_an_exception(orch, monkeypatch):
    orch.issue.problem_statement = CRASH_ISSUE
    crash = "```python\nfrom pkg import slugify\ngot = slugify(None)\n```"
    yes = "BUG: yes\nREASON: crash\nEXPECTED: 'no error'\nQUOTE: slugify should drop trailing dashes"
    seen = replies(monkeypatch, crash, yes, "ANSWER: 'no error'")
    orch._reproduce_flip(PLAN)
    st = orch.state
    assert st.repro_grade == "STRONG" and st.repro_tries[0].buggy == "'AttributeError'"
    assert "The last lines overwrite `got`" in seen[2]
    assert "It stopped with this exception" in seen[1] and "got = type(e).__name__" in st.repro_script


def test_a_program_without_got_is_run_too(orch, monkeypatch):
    orch.issue.problem_statement = CRASH_ISSUE
    yes = "BUG: yes\nREASON: crash\nEXPECTED: 'no error'\nQUOTE: slugify should drop trailing dashes"
    seen = replies(monkeypatch, "```python\nfrom pkg import slugify\nslugify('a')\n```",
                   "```python\nfrom pkg import slugify\nslugify(None)\n```", yes, "ANSWER: 'no error'")
    orch._reproduce_flip(PLAN)
    assert [t.failed for t in orch.state.repro_tries] == [[2], []] and "never sets `got`" in seen[1]


def test_a_crash_needs_an_outcome_as_expected(orch, monkeypatch):
    orch.issue.problem_statement = CRASH_ISSUE
    crash = "```python\nfrom pkg import slugify\ngot = slugify(None)\n```"
    yes = "BUG: yes\nREASON: crash\n**EXPECTED: {}**\nQUOTE: slugify should drop trailing dashes"
    seen = replies(monkeypatch, crash, yes.format("'a-b'"), yes.format("'AttributeError'"), yes.format("'no error'"),
                   "ANSWER: 'no error'")
    orch._reproduce_flip(PLAN)
    tries = orch.state.repro_tries
    assert [t.failed for t in tries] == [[1], [1], []] and [t.rejudged for t in tries] == [False, True, True]
    assert "EXPECTED must be 'no error'" in seen[2] and orch.state.repro_grade == "STRONG"


def test_the_same_program_again_is_pointed_out(orch, monkeypatch):
    no = "BUG: no\nREASON: it is right"
    seen = replies(monkeypatch, WRITE, "?", no, WRITE, no, WRITE, no)
    orch._reproduce_flip(PLAN)
    assert "same program" not in seen[3] and "written this same program 2 times" in seen[5]
    assert "must have the lines" not in seen[5]     # a problem of JUDGE's answer, not of the program


def test_a_crash_that_is_not_the_bug_shows_line_and_lookup(orch, monkeypatch):
    crash = "```python\nfrom pkg import slugify\ngot = slugify(None)\n```"
    seen = replies(monkeypatch, crash, "BUG: no\nREASON: wrong argument", WRITE, JUDGE, "ANSWER: 'a-b'")
    monkeypatch.setattr(orchestrator.lookup, "crash_help", lambda *a: "def slugify(s):")
    orch._reproduce_flip(PLAN)
    assert "The line that failed: `got = slugify(None)`" in seen[2] and "def slugify(s):" in seen[2]
    assert "AttributeError" in seen[2] and orch.state.repro_grade == "STRONG"


def test_own_mistakes_do_not_reach_judge(orch, monkeypatch):
    seen = replies(monkeypatch, "```python\ngot = nope\n```", WRITE, JUDGE, "ANSWER: 'a-b'")
    orch._reproduce_flip(PLAN)
    assert [t.failed for t in orch.state.repro_tries] == [[2], []] and "NameError of its own" in seen[1]


def test_weak_is_a_hint_and_cannot_reject(orch, monkeypatch):
    seen = replies(monkeypatch, WRITE, JUDGE, "ANSWER: 'other'", WRITE)
    orch._reproduce_flip(PLAN)
    assert len(seen) == 3   # a second reading that disagrees is not retried
    assert orch.state.repro_grade == "WEAK" and orch.state.repro_script == "" and orch._hint.expected == "'a-b'"
    text = orchestrator.prompts.patch_user(orch.issue, PLAN, "ctx", "", "", hint=orch._hint)
    assert "only a hint" in text and "slugify(INPUT)" in text


def test_a_bad_quote_asks_only_judge_again_and_the_best_grade_is_kept(orch, monkeypatch):
    bad = JUDGE.replace("slugify should drop trailing", "not in the issue at all")
    seen = replies(monkeypatch, WRITE, bad, "ANSWER: 'a-b'", JUDGE, "ANSWER: 'a-b'")
    orch._reproduce_flip(PLAN)
    assert [t.grade for t in orch.state.repro_tries] == ["WEAK", "STRONG"] and orch.state.repro_tries[1].rejudged
    assert "Your previous answer could not be used: QUOTE is not in the issue" in seen[3]
    orch.state.repro_tries, orch.state.repro_script = [], ""
    replies(monkeypatch, WRITE, bad, "ANSWER: 'a-b'", "?", "?", "?")
    orch._reproduce_flip(PLAN)
    assert orch.state.repro_grade == "WEAK" and orch._hint.try_n == 1 and orch.state.repro_script == ""


def test_none_after_three_rewrites(orch, monkeypatch):
    replies(monkeypatch, "nothing", "nothing", "nothing", "nothing")
    orch._reproduce_flip(PLAN)
    assert orch.state.repro_grade == "NONE" and len(orch.state.repro_tries) == 4 and orch._hint is None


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


GOLD = """diff --git a/m.py b/m.py
--- a/m.py
+++ b/m.py
@@ -1,4 +1,4 @@
-X = 1
+X = 2
 def one():
     a = 1
     return a
@@ -6,6 +6,9 @@
 @deco
 def two():
     b = 1
+    b += 1
     return b
+
+def new():
+    return 3
"""


def test_gold_functions(tmp_path):
    from scripts.gold_lines import gold_functions
    (tmp_path / "m.py").write_text("X = 1\ndef one():\n    a = 1\n    return a\n\n@deco\ndef two():\n    b = 1\n    return b\n")
    assert gold_functions(GOLD, tmp_path) == {("m.py", "two", 6)}   # not one(), not new(), not X


def test_final_script_is_the_graded_one_else_the_last():
    from scripts.score_repro import final_parts
    issue = Issue(instance_id="i", repo="r", base_commit="c", version="1", problem_statement="p")
    tries = [ReproCase(setup="s", body="a", grade="WEAK"), ReproCase(setup="s", body="b", grade="NONE"), ReproCase()]
    assert final_parts(RunState(run_id="r", issue=issue, repro_grade="WEAK", repro_tries=tries)) == ("s", "a")
    tries[0].grade = "NONE"
    assert final_parts(RunState(run_id="r", issue=issue, repro_grade="NONE", repro_tries=tries)) == ("s", "b")
    assert final_parts(RunState(run_id="r", issue=issue, repro_script="x")) == ("", "x")
