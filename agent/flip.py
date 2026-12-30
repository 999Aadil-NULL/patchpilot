"""D2: flipped reproduction (HARNESS_REPRO=flip).

The model shows the bug: SETUP and BODY leave a value in `got`, BUGGY is that value today, EXPECTED the value after a
fix, QUOTE the sentence of the issue that says so. Code builds two scripts from it, one that must pass on the buggy
code and one (the flipped script) that must fail, and grades the result:

STRONG  checks 1 to 6 pass                                  can reject patches
WEAK    1 to 4 pass and exactly one of 5 and 6 fails        a hint in the patch prompt, cannot reject a patch
NONE    anything else
"""
from __future__ import annotations

import ast
import io
import re
import tokenize
from typing import Any, Callable

from agent.localize.trace import TracedCall, trace_body
from agent.sandbox import REPRO_FILE
from agent.schemas import ReproCase, TestResult

PARTS = ("SETUP", "BODY", "BUGGY", "EXPECTED", "QUOTE")
CHECKS = {
    0: "the reply has all five parts",
    1: "BUGGY and EXPECTED are different literals",
    2: "the passing script exits 0 on the buggy code",
    3: "the flipped script fails on the CHECK line",
    4: "BODY calls a function of the repository",
    5: "QUOTE is in the issue",
    6: "a second reading of the issue gives the same EXPECTED",
}
GRADES = ("STRONG", "WEAK", "NONE")   # best first
MIN_QUOTE_CHARS = 10     # not counting whitespace; a shorter quote is in almost every issue
RAN_KEPT = 200
_LABEL_RE = re.compile(r"^[-#>*\s`\d.]*(SETUP|BODY|BUGGY|EXPECTED|QUOTE)[*`]*\s*(?:[:=][*`]*[ \t]*(.*)|)$")
_ANSWER_RE = re.compile(r"^[-#>*\s`]*ANSWER[*`]*\s*[:=][*`]*[ \t]*(.*)$", re.M)
_FRAME_RE = re.compile(r'^\s+File "([^"]+)", line (\d+)')


# ------------------------------------------------------------------ reading the reply
def _unfence(text: str) -> str:
    m = re.search(r"^[ \t]*```[^\n]*\n(.*?)(?:^[ \t]*```|\Z)", text, re.S | re.M)
    return (m.group(1) if m else text).strip("\n")


def parse_reply(text: str) -> ReproCase:
    """The five labelled parts. A label inside a fenced block is code, not a label. Missing parts stay empty."""
    found: dict[str, list[str]] = {}
    current, fenced = None, False
    for line in text.splitlines():
        m = None if fenced else _LABEL_RE.match(line)
        if m:
            current = m.group(1)
            found[current] = [m.group(2) or ""]
            continue
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if current:
            found[current].append(line)
    parts = {k.lower(): _unfence("\n".join(v)) for k, v in found.items()}
    for k in ("buggy", "expected"):
        parts[k] = parts.get(k, "").strip().strip("`").strip()
    parts["quote"] = parts.get("quote", "").strip()
    return ReproCase(**parts)


def parse_answer(text: str) -> str:
    """The literal on the last ANSWER line of the second reading."""
    found = _ANSWER_RE.findall(text)
    return found[-1].strip().strip("`").strip() if found else ""


def literal(text: str) -> Any:
    """Value of a Python literal. Raises ValueError if it is none, or if it cannot be written back as one."""
    try:
        value = ast.literal_eval(text.strip())
        if ast.literal_eval(repr(value)) != value:
            raise ValueError("does not survive repr()")
        return value
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError) as e:
        raise ValueError(f"not a Python literal: {text[:80]!r}") from e


def strip_comments(code: str) -> str:
    """BODY for the second reading: a comment could give away the expected value."""
    try:
        tokens = [t for t in tokenize.generate_tokens(io.StringIO(code).readline) if t.type == tokenize.COMMENT]
    except (tokenize.TokenError, SyntaxError):
        return code
    lines = code.splitlines()
    for t in tokens:
        lines[t.start[0] - 1] = lines[t.start[0] - 1][:t.start[1]].rstrip()
    return "\n".join(lines)


def quote_in_issue(quote: str, issue_text: str) -> bool:
    def squeeze(s: str) -> str:
        return re.sub(r"\s+", "", s)

    inner = quote.strip().lstrip(">").strip()
    if len(inner) > 1 and (inner[0], inner[-1]) in (('"', '"'), ("'", "'"), ("`", "`"), ("“", "”")):
        inner = inner[1:-1]
    return any(len(squeeze(q)) >= MIN_QUOTE_CHARS and squeeze(q) in squeeze(issue_text) for q in (quote, inner))


# ------------------------------------------------------------------ building the scripts
def body_line(setup: str) -> int:
    """Number of script lines before BODY."""
    return setup.count("\n") + 1 if setup else 0


def build(setup: str, body: str, value: Any) -> str:
    """SETUP + BODY + one last line, the CHECK line."""
    head = setup + "\n" if setup else ""
    return f"{head}{body}\nassert got == {value!r}, repr(got)  # CHECK\n"


def fails_on_check(res: TestResult, line: int) -> bool:
    """True if the last traceback is an AssertionError raised by the script's own line `line`, not deeper."""
    if res.passed or res.exec.timed_out:
        return False
    lines = res.exec.stderr.splitlines()
    starts = [i for i, ln in enumerate(lines) if ln.startswith("Traceback (most recent call last):")]
    if not starts:
        return False
    tail = lines[starts[-1] + 1:]
    frames = [m.groups() for m in map(_FRAME_RE.match, tail) if m]
    error = next((ln for ln in tail if ln.strip() and not ln[0].isspace()), "")
    return (error.split(":")[0] == "AssertionError" and len(frames) == 1
            and frames[0][0].rsplit("/", 1)[-1] == REPRO_FILE and int(frames[0][1]) == line)


# ------------------------------------------------------------------ checking and grading
def grade(failed: list[int]) -> str:
    if not failed:
        return "STRONG"
    return "WEAK" if failed in ([5], [6]) else "NONE"


def _output(res: TestResult) -> str:
    out = (res.exec.stdout + "\n" + res.exec.stderr).strip()
    return f"Output (exit {res.exec.exit_code}):\n{out[-2000:]}"


def _why_not_passing(res: TestResult, line: int, expected: Any) -> str:
    if not fails_on_check(res, line):
        return f"SETUP and BODY must run to the end without an error on the current code. They did not. {_output(res)}"
    actual = res.failure_summary or res.exec.stderr
    actual = actual.rsplit("AssertionError: ", 1)[-1].strip()[:1500]
    if actual == repr(expected):
        return (f"the code ran, but today `got` is already {actual}, which is your EXPECTED value. So BODY does not "
                "trigger the bug. Change BODY to follow the issue more closely")
    return (f"the code ran, but today `got` is {actual}, not your BUGGY value. If that value shows the bug, use it as "
            "BUGGY and write EXPECTED in the same form. If it does not, BODY does not trigger the bug: change BODY")


def check(case: ReproCase, sandbox, issue_text: str,
          second_reading: Callable[[str, str], str]) -> tuple[ReproCase, list[TracedCall]]:
    """Run the checks in order and fill in the grade. Stops at the first failure among 0 to 4; 5 and 6 always both run.

    `second_reading(setup, body)` asks the model for the value of `got` after a fix and returns its literal."""
    calls: list[TracedCall] = []

    def stop(n: int, why: str) -> tuple[ReproCase, list[TracedCall]]:
        case.failed, case.reason, case.grade = [n], why, "NONE"
        return case, calls

    missing = [p for p in PARTS if p != "SETUP" and not getattr(case, p.lower())]
    if missing:
        return stop(0, f"missing in your reply: {', '.join(missing)}")
    try:
        buggy, expected = literal(case.buggy), literal(case.expected)
    except ValueError as e:
        return stop(1, f"{e}. Write text, such as the name of an exception, in quotes")
    if buggy == expected:
        return stop(1, "BUGGY and EXPECTED are equal, so the script cannot tell the bug from the fix")

    script = build(case.setup, case.body, buggy)
    passing = sandbox.run_repro(script)
    if not passing.passed:
        return stop(2, _why_not_passing(passing, script.count("\n"), expected))
    case.script = build(case.setup, case.body, expected)
    line = case.script.count("\n")
    case.base = sandbox.run_repro(case.script)
    if not fails_on_check(case.base, line):
        return stop(3, "the same script with EXPECTED as the last check did not fail on that check. "
                       f"{_output(case.base)}")
    try:
        calls, error = trace_body(sandbox, case.setup, case.body, body_line(case.setup))
    except (OSError, ValueError, KeyError) as e:
        calls, error = [], f"{type(e).__name__}: {e}"
    case.ran = [f"{c.file_path}::{c.function}:{c.line}" for c in calls][:RAN_KEPT]
    if not calls:
        return stop(4, "BODY never called a function of the repository" + (f" ({error})" if error else "")
                    + ". The call that shows the bug must be in BODY, not in SETUP")

    problems = []
    if not quote_in_issue(case.quote, issue_text):
        problems.append((5, "QUOTE is not in the issue text; copy one sentence exactly"))
    case.blind_answer = second_reading(case.setup, strip_comments(case.body))
    try:
        agrees = literal(case.blind_answer) == expected
    except ValueError:
        agrees = False
    if not agrees:
        problems.append((6, "a second reading of the issue did not give the same EXPECTED value; check what the issue "
                            "really asks for"))
    case.failed, case.reason = [n for n, _ in problems], "; ".join(why for _, why in problems)
    case.grade = grade(case.failed)
    return case, calls


def feedback(case: ReproCase) -> str:
    """What the next try is told about this one."""
    return (f"Problem: {case.reason}\n\nYour previous answer:\nSETUP:\n```python\n{case.setup}\n```\nBODY:\n```python\n"
            f"{case.body}\n```\nBUGGY: {case.buggy}\nEXPECTED: {case.expected}\nQUOTE: {case.quote}")


# ------------------------------------------------------------------ result labels
LABELS = ("verified", "needs_review", "low_confidence", "failed")   # best first


def label(*, applied: bool, strong: bool, script_passed: bool | None, tests: str) -> str:
    """CLAUDE.md section 3. `tests`: no_new_failures | new_failures | none_found | not_readable | not_run."""
    if not applied or (strong and not script_passed):
        return "failed"
    if tests == "new_failures":
        return "needs_review" if strong else "failed"
    return "verified" if strong and tests == "no_new_failures" else "low_confidence"


def best(attempts: list) -> Any | None:
    """The attempt to submit: best label; on a tie the later one, but between two needs_review attempts the one with
    fewer newly failing tests, then the earlier one. Failed attempts without a usable patch come last."""
    def key(a) -> tuple:
        review = a.result_label == "needs_review"
        usable = bool(a.diff.strip()) and not a.apply_errors
        return (LABELS.index(a.result_label), not usable, len(a.new_failures) if review else 0, a.n if review else -a.n)
    return min(attempts, key=key) if attempts else None


def enough(attempts: list) -> bool:
    """Stop after verified or low_confidence, and after the one extra attempt that follows a needs_review."""
    if not attempts:
        return False
    return (attempts[-1].result_label in ("verified", "low_confidence")
            or any(a.result_label == "needs_review" for a in attempts[:-1]))
