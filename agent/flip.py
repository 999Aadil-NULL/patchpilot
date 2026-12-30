"""D2 and D2b: flipped reproduction (HARNESS_REPRO=flip).

WRITE   the model writes BODY, which leaves a value in `got`. SETUP is our own code (agent/starter.py)
RUN     code runs it on the buggy code and reads the real `got`, or the exception
JUDGE   the model says whether that is the bug, what EXPECTED is, and which QUOTE of the issue supports it

BUGGY is the observed value. Code then builds two scripts, one that must pass on the buggy code and one (the flipped
script) that must fail, and grades the result:

STRONG  checks 1 to 6 pass                                  can reject patches
WEAK    1 to 4 pass and exactly one of 5 and 6 fails        a hint in the patch prompt, cannot reject a patch
NONE    anything else
"""
from __future__ import annotations

import ast
import io
import re
import tokenize
from dataclasses import dataclass
from typing import Any, Callable

from agent.localize.trace import TracedCall, trace_body
from agent.sandbox import REPRO_FILE
from agent.schemas import ReproCase, TestResult

CHECKS = {
    0: "the reply has all its parts",
    1: "BUGGY and EXPECTED are different literals",
    2: "BODY runs on the buggy code and leaves a plain value in `got`",
    3: "the flipped script fails on the CHECK line",
    4: "BODY calls a function of the repository",
    5: "QUOTE is in the issue",
    6: "a second reading of the issue gives the same EXPECTED",
    7: "JUDGE says that the result is the bug from the issue",
}
GRADES = ("STRONG", "WEAK", "NONE")   # best first
MIN_QUOTE_CHARS = 10     # not counting whitespace; a shorter quote is in almost every issue
RAN_KEPT = 200
OBSERVED_CHARS = 1500
NO_ERROR = "no error"
NOT_PLAIN = "`got` is not a plain value"
_LABEL_RE = re.compile(r"^[-#>*\s`\d.]*(BUG|REASON|EXPECTED|QUOTE)[*`]*\s*(?:[:=][*`]*[ \t]*(.*)|)$")
_MARK = "@@GOT@@ "
_ADDRESS_RE = re.compile(r" at 0x[0-9a-fA-F]+")
_ANSWER_RE = re.compile(r"^[-#>*\s`]*ANSWER[*`]*\s*[:=][*`]*[ \t]*(.*)$", re.M)
_FRAME_RE = re.compile(r'^\s+File "([^"]+)", line (\d+)')


# ------------------------------------------------------------------ reading the reply
def _unfence(text: str) -> str:
    m = re.search(r"^[ \t]*```[^\n]*\n(.*?)(?:^[ \t]*```|\Z)", text, re.S | re.M)
    return (m.group(1) if m else text).strip("\n")


def parse_body(text: str) -> str:
    """The program of a WRITE reply: the longest python block, if possible one that sets `got`. "" if there is none.
    A program that is meant to stop with an exception may have no `got`; whether that is so, running it shows."""
    blocks = re.findall(r"^[ \t]*```(?:python|py)?[ \t]*\n(.*?)^[ \t]*```", text + "\n", re.S | re.M)
    return max((b.strip("\n") for b in blocks), key=lambda b: (bool(re.search(r"\bgot\b", b)), len(b)), default="")


@dataclass
class Judgement:
    bug: bool | None = None      # None: no clear yes or no
    reason: str = ""
    expected: str = ""
    quote: str = ""


def parse_judgement(text: str) -> Judgement:
    """The labelled lines of a JUDGE reply. The last use of a label counts; a label inside a fenced block does not."""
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
    parts = {k: _unfence("\n".join(v)).strip() for k, v in found.items()}
    word = re.match(r"\W*(yes|no)\b", parts.get("BUG", ""), re.I)
    return Judgement(bug=word.group(1).lower() == "yes" if word else None, reason=parts.get("REASON", ""),
                     expected=parts.get("EXPECTED", "").strip("`* \n"), quote=parts.get("QUOTE", ""))


def parse_answer(text: str) -> str:
    """The literal on the last ANSWER line of the second reading."""
    found = _ANSWER_RE.findall(text)
    return found[-1].strip("`* \n") if found else ""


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
    plain = [q.replace('\\"', '"').replace("\\'", "'").replace("\\n", "\n") for q in (quote, inner)]
    return any(len(squeeze(q)) >= MIN_QUOTE_CHARS and squeeze(q) in squeeze(issue_text) for q in (quote, inner, *plain))


# ------------------------------------------------------------------ building the scripts
def body_line(setup: str) -> int:
    """Number of script lines before BODY."""
    return setup.count("\n") + 1 if setup else 0


def build(setup: str, body: str, value: Any) -> str:
    """SETUP + BODY + one last line, the CHECK line."""
    head = setup + "\n" if setup else ""
    return f"{head}{body}\nassert got == {value!r}, repr(got)  # CHECK\n"


def catching(body: str) -> str:
    """BODY for a bug that is an uncaught exception: `got` becomes the name of its type, or NO_ERROR without one."""
    lines = body.splitlines()
    inside: set[int] = set()     # lines that start within a multi-line string keep their indentation
    for t in tokenize.generate_tokens(io.StringIO(body + "\n").readline):
        if t.type == tokenize.STRING:
            inside.update(range(t.start[0] + 1, t.end[0] + 1))
    indented = [ln if n in inside or not ln.strip() else "    " + ln for n, ln in enumerate(lines, 1)]
    return "\n".join(["try:", *indented, "except Exception as e:", "    got = type(e).__name__", "else:",
                      f"    got = {NO_ERROR!r}"])


# ------------------------------------------------------------------ observing
@dataclass
class Observation:
    text: str                    # repr(got), or the end of the traceback
    crashed: bool
    value: str = ""              # `got`, or the exception type, as a literal; "" if there is no plain value
    own_mistake: str = ""        # why there is no point in asking JUDGE
    stderr: str = ""
    body: str = ""               # BODY as it ran: with one more line if code had to convert `got`


# Added after BODY if `got` is no plain value. Must run on Python 3.6 and give the same text in every run.
STABLE_TEXT = '''
def stable_text(value, inner=False):
    """Like str(value), but without memory addresses, and with sets and dicts in sorted order."""
    import re
    kind = type(value)
    if kind in (set, frozenset) and value:
        text = "{" + ", ".join(sorted(stable_text(v, True) for v in value)) + "}"
        text = "frozenset(" + text + ")" if kind is frozenset else text
    elif kind is dict:
        pairs = [stable_text(k, True) + ": " + stable_text(v, True) for k, v in value.items()]
        text = "{" + ", ".join(sorted(pairs)) + "}"
    elif kind is list:
        text = "[" + ", ".join(stable_text(v, True) for v in value) + "]"
    elif kind is tuple:
        text = "(" + ", ".join(stable_text(v, True) for v in value) + ("," if len(value) == 1 else "") + ")"
    else:
        text = repr(value) if inner else str(value)
    return re.sub(r" at 0x[0-9a-fA-F]+", "", text)


got = stable_text(got)'''


def observe(sandbox, setup: str, body: str) -> Observation:
    """Run BODY on the buggy code. No model is involved. A `got` that is no plain value, or that contains a memory
    address, is turned into text that is the same in every run."""
    obs = _observe(sandbox, setup, body)
    obs.body = body
    if obs.own_mistake.startswith(NOT_PLAIN) or (not obs.crashed and _ADDRESS_RE.search(obs.text)):
        text = _observe(sandbox, setup, f"{body}\n{STABLE_TEXT}")
        if not text.own_mistake and not text.crashed:
            text.body = f"{body}\n{STABLE_TEXT}"
            return text
    return obs


def _observe(sandbox, setup: str, body: str) -> Observation:
    head = setup + "\n" if setup else ""
    script = f"{head}{body}\nprint({_MARK!r} + repr(got))\n"
    res = sandbox.run_repro(script).exec
    if res.timed_out:
        return Observation("the program did not finish in time", True, own_mistake="the program did not finish in time")
    printed, found, after = res.stdout.rpartition(_MARK)
    if found and res.exit_code == 0:
        text = after.strip()
        obs = Observation(text[:OBSERVED_CHARS], False)
        try:
            literal(text)
        except ValueError:
            obs.own_mistake = f"{NOT_PLAIN}: {text[:300]}. Convert it, for example with str()"
        else:
            if text in ("None", "'None'") and set(printed.split()) - {"None"}:
                obs.own_mistake = ("`got` is None, but the program printed something: the function that you called prints "
                                   "its result. Call one that returns it, or capture the output with "
                                   "contextlib.redirect_stdout(io.StringIO())")
            elif len(text) > OBSERVED_CHARS:
                obs.own_mistake = f"`got` is too long ({len(text)} characters). Store only the part that shows the bug"
            else:
                obs.value = text
        return obs
    tail = res.stderr.rsplit("Traceback (most recent call last):", 1)
    lines = tail[-1].strip("\n").splitlines()   # a SyntaxError of the script has no "Traceback" line
    error = next((ln for ln in reversed(lines) if re.match(r"[A-Za-z_][\w.]*(:|$)", ln)), "")
    name = error.split(":")[0].split(".")[-1]
    obs = Observation(res.stderr.strip()[-OBSERVED_CHARS:], True, repr(name) if name else "", stderr=res.stderr)
    frames = [m.group(1) for m in map(_FRAME_RE.match, lines) if m]
    if name == "NameError" and "'got'" in error:
        obs.own_mistake = "the program never sets `got`"
    elif name in ("ImportError", "ModuleNotFoundError") and re.search(
            r"^\s*(from|import) demo\b|'demo\b", "\n".join(lines), re.M):
        obs.own_mistake = ("the app `demo` is empty: it has only the models that your program defines. Write the model "
                           "classes in the program itself and import nothing from `demo`")
    elif "no such table: demo_" in error:
        obs.own_mistake = f"{error}. Call create_tables() after the last model class and before the first query"
    elif not name:
        obs.own_mistake = f"the program stopped without an exception and without setting `got` (exit {res.exit_code})"
    elif name in ("SyntaxError", "IndentationError", "TabError") or (
            name == "NameError" and frames and frames[-1].endswith(REPRO_FILE)):
        obs.own_mistake = f"the program stopped with a {name} of its own"
    return obs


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


def fail(case: ReproCase, n: int, why: str) -> ReproCase:
    case.failed, case.reason, case.grade = [n], why, "NONE"
    return case


def check(case: ReproCase, sandbox, issue_text: str,
          second_reading: Callable[[str, str], str]) -> tuple[ReproCase, list[TracedCall]]:
    """Checks 1 to 6, in order. Stops at the first failure among 1 to 4; 5 and 6 always both run.

    `second_reading(setup, body)` asks the model for the value of `got` after a fix and returns its literal."""
    calls: list[TracedCall] = []
    try:
        buggy, expected = literal(case.buggy), literal(case.expected)
    except ValueError as e:
        return fail(case, 1, f"{e}. Write text, such as the name of an exception, in quotes"), calls
    if buggy == expected:
        return fail(case, 1, "EXPECTED equals the value of today, so the program does not show the bug"), calls

    passing = sandbox.run_repro(build(case.setup, case.body, buggy))
    if not passing.passed:
        return fail(case, 2, f"the result of the program changes from run to run. {_output(passing)}"), calls
    case.script = build(case.setup, case.body, expected)
    line = case.script.count("\n")
    case.base = sandbox.run_repro(case.script)
    if not fails_on_check(case.base, line):
        return fail(case, 3, "the same program with EXPECTED as the last check did not fail on that check. "
                             f"{_output(case.base)}"), calls
    try:
        calls, error = trace_body(sandbox, case.setup, case.body, body_line(case.setup))
    except (OSError, ValueError, KeyError) as e:
        calls, error = [], f"{type(e).__name__}: {e}"
    case.ran = [f"{c.file_path}::{c.function}:{c.line}" for c in calls][:RAN_KEPT]
    if not calls:
        return fail(case, 4, "the program never called a function of the repository"
                             + (f" ({error})" if error else "")), calls

    problems = []
    if not quote_in_issue(case.quote, issue_text):
        problems.append((5, "QUOTE is not in the issue text; copy one sentence exactly"))
    case.blind_answer = second_reading(case.setup, strip_comments(case.body))
    try:
        agrees = literal(case.blind_answer) == expected
    except ValueError:
        agrees = False
    if not agrees:
        problems.append((6, "a second reading of the issue did not give the same EXPECTED value"))
    case.failed, case.reason = [n for n, _ in problems], "; ".join(why for _, why in problems)
    case.grade = grade(case.failed)
    return case, calls


def crash_in_issue(obs: Observation, issue_text: str) -> bool:
    """An exception can only be the bug if the issue names its type or quotes its message. Otherwise it is most likely a
    mistake of the program, and the second reading cannot notice that: 'no error' is always a plausible answer."""
    name = obs.value.strip("'")
    lines = [ln for ln in obs.text.splitlines() if ln.strip()]
    message = lines[-1].partition(": ")[2].strip() if lines else ""
    return bool(re.search(rf"\b{re.escape(name)}\b", issue_text)) or (len(message) >= MIN_QUOTE_CHARS
                                                                     and message in issue_text)


def names_an_outcome(expected: str) -> bool:
    """EXPECTED of a program that crashes today: NO_ERROR or the name of an exception."""
    try:
        value = literal(expected)
    except ValueError:
        return False
    return value == NO_ERROR or (isinstance(value, str) and value.isidentifier())


def only_judge_failed(case: ReproCase) -> bool:
    """The program may be fine and only JUDGE's answer is unusable: ask JUDGE again about the same program."""
    if case.failed == [1]:
        if case.crashed:     # JUDGE called the exception the bug, but did not say what should happen instead
            return True
        try:
            literal(case.expected)
        except ValueError:
            return True
    return case.failed in ([0], [5]) and bool(case.body)


def feedback(tries: list[ReproCase], failing: str = "") -> str:
    """What WRITE is told about the last program. `failing` is the text of the line that crashed."""
    case = tries[-1]
    if not case.body:
        return "Your reply had no ```python block."
    parts = [f"```python\n{case.body}\n```", f"Problem: {case.reason}"]
    if case.crashed:
        parts.append(f"What happened:\n```\n{case.observed}\n```")
        if failing:
            parts.append(f"The line that failed: `{failing}`")
        if case.crash_help:
            parts.append(f"What the repository has for it:\n```python\n{case.crash_help}\n```")
    elif case.observed:
        parts.append(f"`got` was: {case.observed}")
    # what was wrong with JUDGE's own answer is of no use to WRITE
    earlier = list(dict.fromkeys(t.reason.splitlines()[0][:200] for t in tries[:-1]
                                 if t.reason and not only_judge_failed(t)))
    if earlier:
        parts.append("Problems of earlier programs:\n" + "\n".join(f"- {r}" for r in earlier))
    same = sum(t.body == case.body and not t.rejudged for t in tries)
    if same > 1:
        parts.append(f"You have written this same program {same} times. Write a different one.")
    return "\n".join(parts)


# ------------------------------------------------------------------ result labels
LABELS = ("verified", "needs_review", "low_confidence", "failed")   # best first


def label(*, applied: bool, strong: bool, script_passed: bool | None, tests: str) -> str:
    """CLAUDE.md section 3. `tests`: no_new_failures | new_failures | none_found | none_can_run |
    not_readable | not_run."""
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
