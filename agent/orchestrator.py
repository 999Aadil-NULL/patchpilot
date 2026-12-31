"""State machine: PLAN → LOCALIZE → REPRODUCE → [PATCH → VERIFY → (REFLECT)]×≤MAX_ATTEMPTS → ORACLE → AWAITING_REVIEW

With HARNESS_PATCH=steps the loop is [DIAGNOSE → LOOK UP → WRITE → VERIFY]×≤3, and TRACE may come before it.

Writes runs/<run_id>/events.jsonl (via emit) and state.json after every stage. Never raises:
any exception ends the run with status "failed" + failure_reason.
"""
from __future__ import annotations

import re
import subprocess
import time
import traceback
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from agent import config, edit_tool, flip, llm, lookup, prompts, steps
from agent.config import CACHE_DIR
from agent.dataset import get_issue
from agent.guards import describe_errors, syntax_check
from agent.events import emit, save_json, save_step, write_state
from agent.localize.focus import EditLocations, focus_context, validate_locations
from agent.localize.repomap import build_repomap, is_test_path, render
from agent.localize import fill, v2
from agent.localize.ast_index import rank_chunks
from agent.localize import retrieve
from agent.localize.retrieve import _chunks_text, localize
from agent.localize.record import SCRIPT, record
from agent.localize.trace import TracedCall, refine_context, trace_repro
from agent.localize.walk import walk
from agent.oracle import grade
from agent.patcher import apply_edits, parse_edits
from agent.sandbox import REPRO_FILE, Sandbox, failure_summary
from agent.schemas import (Attempt, ContextBundle, Diagnosis, ExecResult, NoPlan, Plan, ReproCase, RunState,
                           TestResult)
from agent.select import select
from agent.starter import starter_for

INVALID_REPRO_EXC = {"ImportError", "ModuleNotFoundError", "SyntaxError", "IndentationError", "NameError",
                     "TabError", "ImproperlyConfigured"}
_EXC_LINE_RE = re.compile(r"^([A-Za-z_][\w.]*)(?::|$)")
REPRO_REWRITES = 2
FLIP_REWRITES = 3                    # HARNESS_REPRO=flip, for all reasons together
MAX_REGRESSION_FILES = 3
MAX_DROPPED_FILES = 10               # stop looking for test files that can run after this many that cannot
FULL_FILE_MAX_LINES = 500
CONTEXT_MAX_CHARS = 60_000
CODER_CHUNK_CHARS = 12_000
REGRESSION_PARSE_CHARS = 5_000_000   # parse the full test log...
REGRESSION_STORE_CHARS = 20_000      # ...but store only a tail in state.json
REPRO_FIXES = 1                      # times REFLECT may replace a repro judged wrong


class Reflection(BaseModel):
    repro_verdict: Literal["patch_wrong", "repro_wrong", "passed"] = "patch_wrong"
    expected_failures: list[str] = []
    analysis: str = ""


# ------------------------------------------------------------------ helpers
def _extract_python(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.S)
    if blocks:
        return max(blocks, key=len).strip() + "\n"
    return text.strip() + "\n"


def _final_exception(tr: TestResult) -> str | None:
    """Exception class name from the last traceback (e.g. 'AssertionError'), whatever its suffix, if any.

    Frames are indented, so the first unindented line after the start is the exception. Without a
    'Traceback' header (a script that does not compile, or trimmed output) start at the last frame.
    """
    lines = ((tr.exec.stdout or "") + "\n" + (tr.exec.stderr or "")).splitlines()
    starts = ([i for i, ln in enumerate(lines) if ln.strip() == "Traceback (most recent call last):"]
              or [i for i, ln in enumerate(lines) if ln.lstrip().startswith('File "')])
    if not starts:
        return None
    for line in lines[starts[-1] + 1:]:
        if line.strip() and not line[0].isspace():
            m = _EXC_LINE_RE.match(line)
            return m.group(1).split(".")[-1] if m else None
    return None


def _module_names(path: str) -> list[str]:
    """sympy/core/power.py → ['sympy.core.power']; src/_pytest/skipping.py → ['_pytest.skipping']."""
    p = path.removesuffix(".py").removesuffix("/__init__")
    if p.startswith("src/"):
        p = p[4:]
    return [p.replace("/", ".")]


# sympy ends the line of a file's last test with "[OK]" or "[FAIL]"; swebench's parser wants the result at the end
_SYMPY_FILE_END_RE = re.compile(r"^(test_.*?)[ \t]*\[(?:OK|FAIL)\][ \t]*$", re.M)


def _parse_statuses(repo: str, output: str) -> dict[str, str]:
    """Test → status, read by swebench's parser, which official grading uses too. Unlike there, the last test of a sympy
    file counts."""
    from swebench.harness.log_parsers.python import MAP_REPO_TO_PARSER_PY

    parser = MAP_REPO_TO_PARSER_PY.get(repo)
    if parser is None:
        return {}
    if repo == "sympy/sympy":
        output = _SYMPY_FILE_END_RE.sub(r"\1", output)
    try:
        return parser(output, None)
    except Exception:
        return {}


def _ok(status: str) -> bool:
    return status in ("PASSED", "XFAIL", "SKIPPED")


_NO_TESTS_RE = re.compile(r"^Ran 0 tests in |tests finished: 0 passed", re.M)


def _cannot_run(res: TestResult, statuses: dict[str, str]) -> str:
    """Why a test file is of no use as a check, from its run on the unpatched code; empty when it is fine.

    No readable result and exit 0 is fine: the exit status then judges the file.
    """
    if res.exec.timed_out:
        return "did not finish on the unpatched code"
    out = res.exec.stdout + "\n" + res.exec.stderr
    if any(st in ("PASSED", "XFAIL") for st in statuses.values()):
        return ""
    if res.passed:
        return "no test in it runs" if statuses or _NO_TESTS_RE.search(out) else ""
    last = next((ln.strip() for ln in reversed(out.splitlines()) if ln.strip()), "")
    return f"no test in it passes on the unpatched code (exit {res.exec.exit_code}): {last[:200]}"


class Orchestrator:
    stop_after: str = ""
    _step_calls: int = 0             # HARNESS_PATCH=steps: model calls of DIAGNOSE and WRITE so far
    _ran: frozenset | set = frozenset()   # HARNESS_TRACE=1: (file, first line) of the functions that the script ran
    _hint: ReproCase | None = None   # flip only: a WEAK script, or any script with HARNESS_SCRIPT_VETO=0

    def __init__(self, instance_id: str, run_id: str | None = None, stop_after: str = ""):
        """`stop_after="reproduce"` ends the run after REPRODUCE: no patch and no grading."""
        if stop_after not in ("", "reproduce"):
            raise ValueError(f"stop_after must be empty or 'reproduce', not {stop_after!r}")
        self.stop_after = stop_after
        self.issue = get_issue(instance_id)
        self.run_id = run_id or f"{instance_id}-{time.strftime('%Y%m%d-%H%M%S')}"
        self.state = RunState(run_id=self.run_id, issue=self.issue)
        self.sb: Sandbox | None = None
        self.repo_dir: Path = CACHE_DIR / "repos" / instance_id
        self.context_text = ""
        self.patch_context = ""
        self._baseline: dict[str, dict[str, str]] = {}  # test file → status map at base commit
        self._unusable: dict[str, str] = {}              # test file → why it cannot run at base commit; "" = it can
        self._new_failures: dict[int, list[str]] = {}    # attempt n → "file::test: STATUS"
        self._reflections: dict[int, str] = {}           # attempt n → reflection analysis
        self._repro_fixes = 0
        self._tests_compared: dict[int, int] = {}        # attempt n → tests that pass at base

    # -------------------------------------------------------------- bookkeeping
    def _stage(self, status: str) -> None:
        self.state.status = status  # type: ignore[assignment]
        llm.set_run_context(self.run_id, status)
        self._save()

    def _save(self) -> None:
        u = llm.get_usage()
        self.state.tokens_in, self.state.tokens_out = u.tokens_in, u.tokens_out
        write_state(self.state)

    def ev(self, type_: str, **kw) -> None:
        emit(self.run_id, self.state.status, type_, **kw)

    # -------------------------------------------------------------- main
    def run(self) -> RunState:
        llm.reset_usage()
        emit(self.run_id, "run", "start", instance_id=self.issue.instance_id, repo=self.issue.repo)
        try:
            self._run()
        except Exception as e:  # never crash the caller / UI
            self.state.failure_reason = self.state.failure_reason or f"{type(e).__name__}: {e}"
            stage = self.state.status
            self.state.status = "failed"
            emit(self.run_id, stage, "error", error=f"{type(e).__name__}: {e}", traceback=traceback.format_exc()[-4000:])
        finally:
            if self.sb is not None:
                self.sb.stop()
            self._save()
            emit(self.run_id, "run", "end", status=self.state.status, failure_reason=self.state.failure_reason,
                 resolved=self.state.oracle.resolved if self.state.oracle else None,
                 tokens_in=self.state.tokens_in, tokens_out=self.state.tokens_out)
        return self.state

    def _prepare(self) -> Plan:
        """Sandbox, PLAN, LOCALIZE, REPRODUCE and edit-scope narrowing. Sets context_text and patch_context."""
        # sandbox + host repo copy
        self._stage("planning")
        self.ev("start")
        self.state.run_config = config.run_config()
        self.ev("info", message="run_config", **self.state.run_config)
        self.sb = Sandbox(self.issue.instance_id, self.run_id)
        self.sb.start()
        self.repo_dir = self.sb.export_repo(self.repo_dir)

        # RETRIEVE (v2): before PLAN, which then sees the code
        with_v2 = config.HARNESS_RETRIEVAL == "v2"
        if with_v2:
            self.ev("end")
            self._retrieve_v2()
            self._stage("planning")
            self.ev("start")

        # PLAN
        try:
            plan = llm.complete_json("planner", [
                {"role": "system", "content": prompts.PLAN_SYSTEM_WITH_CODE if with_v2 else prompts.PLAN_SYSTEM},
                {"role": "user", "content": prompts.plan_user(self.issue, self.context_text)},
            ], Plan)
            self.state.plan = plan
            self.ev("result", plan=plan.model_dump())
        except llm.InvalidJSON as e:
            if config.HARNESS_PATCH != "steps":
                raise
            text = self.issue.problem_statement
            plan = NoPlan(summary=text.strip().split("\n", 1)[0][:300], search_terms=steps.names_in_issue(text))
            self.ev("info", message="plan_failed", reason=str(e)[:300], search_terms=plan.search_terms)
        self.ev("end")

        # LOCALIZE (v1)
        if not with_v2:
            self._stage("localizing")
            self.ev("start")
            self.state.context = localize(self.issue, plan, self.repo_dir, run_id=self.run_id)
            save_step(self.run_id, "localizing", "result", {"issue": self.issue, "plan": plan}, self.state.context)
            if config.HARNESS_FILL != "0":
                self._rank_for_fill(plan)
            self.context_text = self._build_context(self.state.context)
            self.ev("end")

        # REPRODUCE
        self._stage("reproducing")
        self.ev("start")
        if config.HARNESS_REPRO == "flip":
            self._reproduce_flip(plan)
        else:
            self._reproduce(plan)
        self.ev("end")
        if self.stop_after == "reproduce":
            return plan

        # narrowing happens after REPRODUCE so that it can see functions the repro traced
        if config.HARNESS_SBFL:
            self._refine_from_trace()
        if not config.HARNESS_SCRIPT_VETO:
            self._script_as_hint()
        if config.HARNESS_TRACE:
            self._trace_values()
        self.patch_context = self.context_text
        if config.HARNESS_FOCUS:
            self._stage("localizing")
            self.ev("start")
            self._focus(plan)
            self.ev("end")
        return plan

    def _retrieve_v2(self) -> None:
        self._stage("localizing")
        self.ev("start")
        self.state.context = ctx = v2.localize(self.issue, self.repo_dir)
        save_step(self.run_id, "localizing", "result", {"issue": self.issue}, ctx)
        self.context_text = self._build_context(ctx)
        self.ev("result", candidate_files=ctx.candidate_files, n_chunks=len(ctx.chunks),
                chunks=[f"{c.file_path}:{c.symbol} ({c.score})" for c in ctx.chunks])
        self.ev("end")

    def _rank_for_fill(self, plan: Plan) -> None:
        """HARNESS_FILL: rank everything that may fill the prompt."""
        ctx = self.state.context
        assert ctx is not None
        self._ranked = rank_chunks(self.repo_dir, ctx.candidate_files, retrieve.plan_query(plan), top_k=10**5)
        self._ranked_v2 = (v2.rank(self.issue.problem_statement, self.repo_dir).chunks
                           if config.HARNESS_FILL == "merge" else [])

    def _script_as_hint(self) -> None:
        """HARNESS_SCRIPT_VETO=0: from here on there is no script that could judge a patch, only one to show."""
        st = self.state
        if not st.repro_script:
            return
        st.hint_script, st.repro_script = st.repro_script, ""
        st.hint_failure = st.repro_base.failure_summary if st.repro_base else ""
        st.repro_base = None
        if st.repro_grade == "STRONG":
            self._hint = next(t for t in st.repro_tries if t.grade == "STRONG")
        self.ev("info", message="script_is_hint", grade=st.repro_grade)
        self._save()

    def _run(self) -> None:
        plan = self._prepare()
        if self.stop_after:
            self.state.stopped_after = self.stop_after
            self._save()
            return
        if config.HARNESS_REPRO == "flip":
            self._run_labelled(plan)
            return

        # PATCH / VERIFY loop
        verified: Attempt | None = None
        for n in range(1, self._max_rounds() + 1):
            att = self._next_attempt(n, plan)
            self.state.attempts.append(att)
            self._save()
            if self._attempt_ok(att):
                verified = att
                break

        self.state.verification_mode = "repro+regression" if self.state.repro_script else "regression_only"

        # ORACLE (on success, else on the best failed attempt for the record)
        self._finish(verified or self._best_failed(), accepted=verified is not None)

    def _finish(self, target: Attempt | None, accepted: bool) -> None:
        """Official grading of the submitted attempt, then hand over to the human or fail."""
        if target is not None and target.diff.strip():
            self._stage("oracle")
            self.ev("start", attempt=target.n, verified=accepted)
            self.state.oracle = grade(self.issue.instance_id, target.diff)
            self.ev("result", resolved=self.state.oracle.resolved,
                    fail_to_pass=self.state.oracle.fail_to_pass,
                    n_pass_to_pass=len(self.state.oracle.pass_to_pass),
                    p2p_failed=[k for k, v in self.state.oracle.pass_to_pass.items() if v != "PASSED"])
            self.ev("end")

        if accepted and target is not None:
            self._stage("awaiting_review")
            what = target.result_label or ("verified" if config.HARNESS_SCRIPT_VETO else "tests-only")
            self.ev("info", message=f"{what} patch ready for human review", attempt=target.n)
        else:
            self.state.failure_reason = self.state.failure_reason or \
                f"no attempt passed verification after {len(self.state.attempts)} attempt(s)"
            self.state.status = "failed"
            self._save()

    def _run_labelled(self, plan: Plan) -> None:
        """HARNESS_REPRO=flip: code labels every attempt, and the best label is submitted, not the last attempt."""
        for n in range(1, self._max_rounds() + 1):
            att = self._next_attempt(n, plan)
            self._label(att)
            self.state.attempts.append(att)
            self._save()
            if flip.enough(self.state.attempts):
                break
        self.state.verification_mode = "repro+regression" if self.state.repro_script else "regression_only"
        target = flip.best(self.state.attempts)
        if target is not None:
            self.state.result_label, self.state.checks_run = target.result_label, target.checks_run
            self.state.final_attempt = target.n
        self._finish(target, accepted=target is not None and target.result_label != "failed")

    def _label(self, att: Attempt) -> None:
        """Set result_label and checks_run from the check results alone."""
        applied = bool(att.diff.strip()) and not att.apply_errors
        strong = self.state.repro_grade == "STRONG" and config.HARNESS_SCRIPT_VETO
        att.new_failures = list(self._new_failures.get(att.n, [])) if att.regression is not None else []
        compared = self._tests_compared.get(att.n, 0) if att.regression is not None else 0
        if not applied or (att.repro is not None and not att.repro.passed and att.regression is None):
            tests = "not_run"
        elif att.regression is None:
            tests = "none_can_run" if att.dropped_tests else "none_found"
        elif att.new_failures:
            tests = "new_failures"
        else:
            tests = "no_new_failures" if compared else "not_readable"
        att.checks_run = {
            "script": self.state.repro_grade or "NONE",
            "script_passes": att.repro.passed if att.repro is not None else None,
            "related_tests": tests, "test_files": att.regression_files, "tests_compared": compared,
            "new_failures": len(att.new_failures), "dropped_tests": att.dropped_tests,
        }
        if not config.HARNESS_SCRIPT_VETO:
            att.checks_run["script_only_a_hint"] = True
        att.result_label = flip.label(applied=applied, strong=strong, tests=tests,
                                      script_passed=att.repro.passed if att.repro is not None else None)
        self.ev("info", message="result_label", attempt=att.n, label=att.result_label, **att.checks_run)

    # -------------------------------------------------------------- context
    def _build_context(self, ctx: ContextBundle) -> str:
        if config.HARNESS_RETRIEVAL == "v2":     # already packed to its budget, whole chunks only
            return prompts.context_block(_chunks_text(ctx.chunks, max_chars=10**9), "")
        facts = [ln for ln in ctx.notes.splitlines() if ln.startswith("DOES NOT EXIST:")]
        facts_text = "## Verified facts\n" + "\n".join(facts) + "\n\n" if facts else ""
        if config.HARNESS_FILL != "0":
            args = (ctx.candidate_files, ctx.chunks, self._ranked)
            chosen = (fill.fill_v1(*args, self.repo_dir, config.RETRIEVAL_TOKENS) if config.HARNESS_FILL == "v1" else
                      fill.merge(*args, self._ranked_v2, self.repo_dir, config.RETRIEVAL_TOKENS))
            self.ev("info", message="prompt_filled", chunks=[f"{c.file_path}:{c.symbol}" for c in chosen])
            return prompts.context_block(_chunks_text(chosen, max_chars=10**9), "") + facts_text
        files_text = []
        budget = CONTEXT_MAX_CHARS
        full_files: set[str] = set()
        for f in ctx.candidate_files[:2]:  # whole file for the top candidates if small
            p = self.repo_dir / f
            try:
                src = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if len(src.splitlines()) <= FULL_FILE_MAX_LINES and len(src) < budget // 2:
                files_text.append(f"### {f}\n```python\n{src}\n```")
                budget -= len(src)
                full_files.add(f)
        chunks = [c for c in ctx.chunks if c.file_path not in full_files]
        # coder needs complete chunks to copy SEARCH lines verbatim → generous per-chunk limit
        chunks_text = _chunks_text(chunks, max_chars=CODER_CHUNK_CHARS)[:max(budget, 5000)]
        return prompts.context_block(chunks_text, "\n\n".join(files_text)) + facts_text

    def _refine_from_trace(self) -> None:
        """Add functions the failing repro executed to the context. No valid repro, or any failure: no-op."""
        assert self.sb is not None and self.state.context is not None
        if not self.state.repro_script:
            self.ev("info", message="trace", skipped="no valid repro")
            return
        try:
            self.sb.write_file(REPRO_FILE, self.state.repro_script)
            trace = trace_repro(self.sb)
            added = refine_context(self.state.context, trace, self.repo_dir)
        except (OSError, ValueError, RuntimeError, KeyError) as e:
            self.ev("info", message="trace", skipped=f"{type(e).__name__}: {e}"[:300])
            return
        self.ev("info", message="trace", n_functions=len(trace), added=added)
        if added:
            self.context_text = self._build_context(self.state.context)

    def _focus(self, plan: Plan) -> None:
        """Pick edit locations for the patch prompt. Any failure leaves the v1 context in place."""
        ctx = self.state.context
        assert ctx is not None
        suffix = "" if config.HARNESS_RETRIEVAL == "v1" else f"-{config.HARNESS_RETRIEVAL}"
        repomap = build_repomap(self.repo_dir, cache_key=self.issue.instance_id + suffix)
        try:
            picked = llm.complete_json("planner", [
                {"role": "system", "content": prompts.FOCUS_SYSTEM},
                {"role": "user", "content": prompts.focus_user(self.issue, plan, self.context_text,
                                                               render(repomap, ctx.candidate_files))},
            ], EditLocations)
        except llm.LLMError as e:
            self.ev("info", message="edit_locations", locations=[], fallback=f"{type(e).__name__}: {e}"[:300])
            return
        valid, dropped = validate_locations(picked.locations, repomap)
        ctx.edit_locations = [f"{loc.file_path}::{loc.symbol}" for loc in valid]
        self.ev("info", message="edit_locations", locations=ctx.edit_locations, dropped=dropped,
                fallback="" if valid else "no valid locations")
        if valid:
            missing = [ln for ln in ctx.notes.splitlines() if ln.startswith("DOES NOT EXIST:")]
            facts = "## Verified facts\n" + "\n".join(missing) + "\n\n" if missing else ""
            self.patch_context = focus_context(self.repo_dir, repomap, valid, ctx.chunks) + facts

    # -------------------------------------------------------------- reproduce
    def _reproduce(self, plan: Plan) -> None:
        assert self.sb is not None
        feedback = ""
        for i in range(REPRO_REWRITES + 1):
            text = llm.complete("coder", [
                {"role": "system", "content": prompts.REPRO_SYSTEM},
                {"role": "user", "content": prompts.repro_user(self.issue, plan, self.context_text, feedback)},
            ], temperature=0.2 if i == 0 else 0.4)
            script = _extract_python(text)
            res = self.sb.run_repro(script)
            exc = _final_exception(res)
            valid, why = self._repro_valid(res, exc)
            save_step(self.run_id, "reproducing", "run", {"script": script},
                      {"valid": valid, "reason": why, "exception": exc, "result": res}, try_n=i + 1)
            self.ev("info", try_n=i + 1, valid=valid, reason=why, exception=exc, exit_code=res.exec.exit_code,
                    script=script[:4000], output_tail=res.failure_summary[-1500:])
            if valid:
                self.state.repro_script = script
                self.state.repro_base = res
                self.ev("result", valid=True, exception=exc, script=script, failure=res.failure_summary)
                self._save()
                return
            out = (res.exec.stdout + "\n" + res.exec.stderr).strip()
            feedback = (f"Reason: {why}\nScript:\n```python\n{script}\n```\nOutput (exit {res.exec.exit_code}):\n```\n"
                        f"{out[-2500:]}\n```")
        self.state.repro_script = ""
        self.state.repro_base = None
        self.ev("result", valid=False,
                message="no valid reproduction after rewrites; continuing with regression-only verification")
        self._save()

    def _reproduce_flip(self, plan: Plan) -> None:
        """WRITE, RUN, JUDGE and check, up to 1 + FLIP_REWRITES times; see agent/flip.py. The best grade counts.

        A bad QUOTE (check 5) is worth another try, since code verifies it. A second reading that disagrees (check 6) is
        not: trying until it agrees would make it worthless."""
        assert self.sb is not None and self.state.context is not None
        starter = starter_for(self.issue.repo)
        code = lookup.issue_code(self.issue.problem_statement)
        test = lookup.existing_test(self.repo_dir, self.state.context.chunks)
        self.ev("info", message="flip_material", issue_code=len(code), existing_test=test.split("\n", 1)[0])
        tries = self.state.repro_tries
        best, best_calls = ReproCase(), []
        body, failing, judge_note = "", "", ""
        obs: flip.Observation | None = None
        for i in range(1, FLIP_REWRITES + 2):
            rejudge = bool(judge_note)
            if not rejudge:
                reply = llm.complete("coder", [
                    {"role": "system", "content": prompts.FLIP_SYSTEM},
                    {"role": "user", "content": prompts.flip_user(
                        self.issue, plan, self.context_text, starter, code, test,
                        flip.feedback(tries, failing) if tries else "")},
                ], temperature=0.2 if i == 1 else 0.4)
                body = flip.parse_body(reply)
                obs = flip.observe(self.sb, starter, body) if body else None
                body = obs.body if obs else body
            case = ReproCase(try_n=i, setup=starter, body=body, rejudged=rejudge)
            calls: list[TracedCall] = []
            failing = ""
            if obs is None:
                flip.fail(case, 0, "no program in the reply")
            else:
                case.observed, case.crashed = obs.text, obs.crashed
                calls = self._judge_and_check(case, obs, judge_note)
                if case.grade == "NONE" and obs.crashed and case.failed in ([2], [7]):
                    script = f"{starter}\n{body}" if starter else body
                    failing = lookup.failing_line(obs.stderr, script)[1]
                    case.crash_help = lookup.crash_help(self.repo_dir, script, obs.stderr,
                                                        self.state.context.candidate_files)
            tries.append(case)
            save_step(self.run_id, "reproducing", "flip", {"body": body, "rejudged": rejudge}, case, try_n=i)
            self.ev("info", try_n=i, grade=case.grade, failed_checks=case.failed, reason=case.reason[:1500],
                    observed=case.observed[-500:], buggy=case.buggy[:300], expected=case.expected[:300],
                    blind_answer=case.blind_answer[:300], script=(case.script or body)[:4000], n_functions=len(case.ran))
            self._save()
            if i == 1 or flip.GRADES.index(case.grade) < flip.GRADES.index(best.grade):
                best, best_calls = case, calls
            if case.grade == "STRONG" or case.failed == [6]:
                break
            judge_note = case.reason if flip.only_judge_failed(case) else ""
        self.state.repro_grade = best.grade
        if best.grade == "STRONG":
            self.state.repro_script, self.state.repro_base = best.script, best.base
            self._check_retrieval(best_calls)
        elif best.grade == "WEAK":
            self._hint = best
        self.ev("result", valid=best.grade == "STRONG", grade=best.grade, failed_checks=best.failed,
                fallback=best.grade != "STRONG", script=best.script,
                message="" if best.grade == "STRONG" else "no STRONG script: the best possible label is low_confidence")
        self._save()

    def _judge_and_check(self, case: ReproCase, obs: flip.Observation, note: str) -> list[TracedCall]:
        """Fill in `case` from JUDGE's answer and the checks. Returns the repo functions that BODY called."""
        if obs.own_mistake:
            flip.fail(case, 2, obs.own_mistake)
            return []
        said = flip.parse_judgement(llm.complete("coder", [
            {"role": "system", "content": prompts.JUDGE_SYSTEM},
            {"role": "user", "content": prompts.judge_user(self.issue, case.body, obs.text, obs.crashed, note)},
        ], temperature=0.2, max_tokens=2048))
        case.judgement, case.expected, case.quote = said.reason, said.expected, said.quote
        if said.bug is False:
            flip.fail(case, 7, f"this is not the bug from the issue: {said.reason}")
            return []
        if said.bug is None or not said.expected or not said.quote:
            flip.fail(case, 0, "the answer must have the lines BUG, REASON, EXPECTED and QUOTE")
            return []
        case.buggy = obs.value
        if obs.crashed:
            if not flip.crash_in_issue(obs, self.issue.problem_statement):
                flip.fail(case, 7, f"the issue does not mention {obs.value}, so this exception is not the bug from the "
                                   "issue but a mistake of the program")
                return []
            if not flip.names_an_outcome(said.expected):
                flip.fail(case, 1, f"the program stops with {obs.value} today, so EXPECTED must be {flip.NO_ERROR!r} or "
                                   "the name of another exception, in quotes")
                return []
            case.body = flip.catching(case.body)
        case, calls = flip.check(case, self.sb, self.issue.problem_statement, self._second_reading)
        return calls

    def _second_reading(self, setup: str, body: str) -> str:
        """Check 6: what should `got` be after a fix? This call sees neither BUGGY, EXPECTED nor QUOTE."""
        return flip.parse_answer(llm.complete("coder", [
            {"role": "system", "content": prompts.BLIND_SYSTEM},
            {"role": "user", "content": prompts.blind_user(self.issue, setup, body, body.endswith(repr(flip.NO_ERROR)))},
        ], temperature=0.2, max_tokens=2048))

    def _check_retrieval(self, calls: list[TracedCall]) -> None:
        """If the script ran none of the functions that retrieval picked, trust the script and add what it ran."""
        ctx = self.state.context
        assert ctx is not None
        if any(c.file_path == t.file_path and c.start_line <= t.line <= c.end_line for t in calls for c in ctx.chunks):
            return
        added = refine_context(ctx, calls, self.repo_dir)
        files = list(dict.fromkeys(a.split("::")[0] for a in added))
        ctx.candidate_files += [f for f in files if f not in ctx.candidate_files]
        self.ev("info", message="retrieval_mismatch", n_functions=len(calls), added=added)
        if added:
            self.context_text = self._build_context(ctx)

    @staticmethod
    def _repro_valid(res: TestResult, exc: str | None) -> tuple[bool, str]:
        if res.exec.timed_out:
            return False, "script timed out"
        if res.passed:
            return False, "script exited 0 on the buggy code — it does not reproduce the issue"
        if exc in INVALID_REPRO_EXC:
            return False, f"script failed with {exc}, which is a script bug, not the reported issue"
        if exc is None:
            return False, "script exited non-zero without a traceback; use assert or let the exception propagate"
        return True, f"fails with {exc}"

    # -------------------------------------------------------------- attempts
    def _history(self) -> str:
        parts = []
        for a in self.state.attempts:
            lines = [f"### Attempt {a.n}"]
            if a.edits:
                tool = config.HARNESS_EDIT_FORMAT == "tool"
                lines.append("Edits:\n" + "\n".join(
                    f"path: {e.file_path}\nold_text:\n{e.search}\nnew_text:\n{e.replace}" if tool else
                    f"FILE: {e.file_path}\n<<<<<<< SEARCH\n{e.search}=======\n{e.replace}>>>>>>> REPLACE"
                    for e in a.edits)[:6000])
            if a.apply_errors:
                lines.append("Apply errors:\n" + "\n".join(a.apply_errors)[:3000])
            if a.repro and not a.repro.passed:
                lines.append(f"Reproduction still failing:\n```\n{a.repro.failure_summary[-2500:]}\n```")
            if a.regression and not a.regression.passed:
                lines.append(f"Regression failures in {a.regression_files}:\n```\n"
                             f"{a.regression.failure_summary[-2500:]}\n```")
            if a.n in self._reflections:
                lines.append(f"Reviewer analysis: {self._reflections[a.n]}")
            parts.append("\n".join(lines))
        return "\n\n".join(parts[-2:])  # last two attempts are enough context

    def _attempt(self, n: int, plan: Plan) -> Attempt:
        assert self.sb is not None
        self._stage("patching")
        self.ev("start", attempt=n)
        self.sb.reset()
        att = Attempt(n=n)
        repro_summary = self.state.repro_base.failure_summary if self.state.repro_base else ""
        messages = [
            {"role": "system", "content": prompts.patch_system(config.HARNESS_EDIT_FORMAT)},
            {"role": "user", "content": prompts.patch_user(self.issue, plan, self.patch_context,
                                                           self.state.repro_script, repro_summary, self._history(),
                                                           config.HARNESS_EDIT_FORMAT, self._hint,
                                                           self.state.hint_script, self.state.hint_failure)},
        ]
        if config.HARNESS_SAMPLES > 1:
            return self._sampled_attempt(n, plan, messages)
        temperature = 0.2 if n == 1 else 0.5
        save_json(self.run_id, f"prompts/patch_{n}.json", messages)
        reply = self._ask_for_patch(messages, temperature)
        self._apply(reply, att)
        if config.HARNESS_LINT and att.edits and not att.apply_errors:
            self._lint_gate(att, messages, reply, temperature)
        att.diff = self.sb.diff()
        self.ev("result", attempt=n, n_edits=len(att.edits), apply_errors=att.apply_errors, diff=att.diff)
        self.ev("end", attempt=n)

        if not att.diff.strip() or att.apply_errors:
            # partial/failed application: verifying a half-applied patch gives no useful signal —
            # the apply errors themselves are the feedback for the next attempt
            if not att.diff.strip() and not att.apply_errors:
                att.apply_errors = ["Edits produced no change to the code."]
            return att

        self._verify(att)
        if not self._attempt_ok(att) and (att.repro is not None or att.regression is not None):
            self._reflect(att, plan)
        self.ev("result", attempt=n, ok=self._attempt_ok(att))
        self.ev("end", attempt=n)
        return att

    def _verify(self, att: Attempt) -> None:
        """Run the script (only with HARNESS_SCRIPT_VETO=1) and the related tests. The caller ends the stage."""
        assert self.sb is not None
        n = att.n
        self._stage("verifying")
        self.ev("start", attempt=n)
        if self.state.repro_script:
            att.repro = self.sb.run_repro(self.state.repro_script)
            self.ev("info", attempt=n, check="repro", passed=att.repro.passed)
        att.regression_files = self._regression_files(att)
        if att.regression_files:
            att.regression = self._run_regression(att.regression_files, n)
            self.ev("info", attempt=n, check="regression", files=att.regression_files, passed=att.regression.passed,
                    new_failures=self._new_failures.get(n, [])[:20])
        self._save_checks(att)

    # -------------------------------------------------------------- HARNESS_PATCH=steps
    def _max_rounds(self) -> int:
        return min(config.MAX_ATTEMPTS, steps.MAX_ROUNDS) if config.HARNESS_PATCH == "steps" else config.MAX_ATTEMPTS

    def _next_attempt(self, n: int, plan: Plan) -> Attempt:
        return self._round(n, plan) if config.HARNESS_PATCH == "steps" else self._attempt(n, plan)

    def _trace_values(self) -> None:
        """Values on the way to the result of a STRONG or WEAK flip script, for the prompts. Any failure: no trail."""
        assert self.sb is not None and self.state.context is not None
        case = self._hint or next((t for t in self.state.repro_tries if t.grade == "STRONG"), None)
        self._stage("tracing")
        self.ev("start")
        if case is None:
            self.ev("info", message="value_trail", trail="", skipped="no STRONG or WEAK script")
        else:
            try:
                trace = record(self.sb, case.setup, case.body, flip.body_line(case.setup), self.state.context.candidate_files)
                found = walk(trace, self.repo_dir)
                self._ran = {(trace.files[c[2]], c[3]) for c in trace.calls if trace.files[c[2]] != SCRIPT}
                self.state.value_trail = steps.readable_trail(found.trail_steps, found.trail_name, found.trail_end)
                self.ev("info", message="value_trail", trail=self.state.value_trail, full=found.trail[:1000],
                        n_lines=trace.n_lines, n_functions=len(self._ran), partial=trace.partial,
                        skipped="" if self.state.value_trail else "the run was stopped" if trace.stopped else "nothing readable")
            except Exception as e:  # a hint is never worth the run
                self.ev("info", message="value_trail", trail="", skipped=f"{type(e).__name__}: {e}"[:300])
        self.sb.reset()
        self.ev("end")

    def _round(self, n: int, plan: Plan) -> Attempt:
        """DIAGNOSE → LOOK UP → WRITE → RUN. What failed is in the attempt; the next DIAGNOSE reads it."""
        assert self.sb is not None
        self.sb.reset()
        att = Attempt(n=n)
        target = self._diagnose(att, plan)
        if target is not None:
            self._write(att, target)
        if att.apply_errors or not att.diff.strip():
            return att
        self._verify(att)
        self.ev("result", attempt=n, ok=self._attempt_ok(att))
        self.ev("end", attempt=n)
        return att

    def _ask_step(self, role: str, messages: list[dict], temperature: float, **kw) -> str:
        """One model call of DIAGNOSE or WRITE, counted against the limit."""
        if self._step_calls >= steps.MAX_CALLS:
            raise steps.Problem(f"the limit of {steps.MAX_CALLS} model calls is used up")
        self._step_calls += 1
        try:
            return llm.complete(role, messages, temperature=temperature, **kw)
        except llm.EmptyReply:           # not cached, so the redo asks again
            return ""

    def _script_text(self) -> str:
        base = self.state.repro_base.failure_summary if self.state.repro_base else ""
        return prompts.script_block(self.state.repro_script, base, self._hint, self.state.hint_script,
                                    self.state.hint_failure)

    def _rounds_so_far(self) -> str:
        """Earlier diagnoses with what came of them, for DIAGNOSE."""
        parts = []
        for a in self.state.attempts:
            lines = [f"### Round {a.n}"]
            if a.diagnosis:
                lines.append(f"Diagnosis: `{a.diagnosis.symbol or 'module level'}` in {a.diagnosis.file}. {a.diagnosis.cause}")
            if a.diff.strip():
                lines.append(f"Patch:\n```diff\n{a.diff[:4000]}\n```")
            new = self._new_failures.get(a.n, [])
            if a.apply_errors:
                lines.append("No usable patch: " + "\n".join(a.apply_errors)[:2000])
                if a.write_note:
                    lines.append(f"The engineer who should write it said (may be wrong):\n{a.write_note}")
            elif a.repro is not None and not a.repro.passed:
                lines.append(f"The reproduction script still fails:\n```\n{a.repro.failure_summary[-2500:]}\n```")
            elif a.regression is None:
                lines.append("The patch applied, but no existing test for this file was found, so nothing confirms it.")
            elif not a.regression.passed:
                lines.append(f"Existing tests that pass without the patch and fail with it: {', '.join(new[:10])}\n```\n"
                             f"{a.regression.failure_summary[-2500:]}\n```")
            parts.append("\n".join(lines))
        return "\n\n".join(parts)

    def _diagnose(self, att: Attempt, plan: Plan) -> steps.Target | None:
        """The place to change, or None after two answers that cannot be used."""
        assert self.sb is not None
        self._stage("diagnosing")
        self.ev("start", attempt=att.n)
        messages = [{"role": "system", "content": prompts.DIAGNOSE_SYSTEM},
                    {"role": "user", "content": prompts.diagnose_user(
                        self.issue, plan, self.patch_context, self._script_text(), self.state.value_trail,
                        self._rounds_so_far())}]
        save_json(self.run_id, f"prompts/diagnose_{att.n}.json", messages)
        target, reason = None, ""
        for i in range(2):
            try:
                reply = self._ask_step("planner", messages, 0.2 if att.n == 1 else 0.5, kind="json")
            except steps.Problem as e:
                reason = str(e)
                break
            try:
                said = Diagnosis.model_validate(llm.extract_json(reply))
                said.file = steps.clean_path(said.file)
                att.diagnosis = said
                target = steps.resolve(self._source(said.file), said.file, said.symbol)
                break
            except (ValueError, steps.Problem) as e:   # ValidationError is a ValueError
                reason = str(e)[:1500]
                shown = [f"{c.symbol} in {c.file_path}" for c in self.state.context.chunks if c.kind != "module"]
                if isinstance(e, steps.Problem) and shown:
                    reason += f" Functions and classes whose code you saw: {', '.join(shown[:20])}."
                self.ev("info", message="diagnosis_redo", attempt=att.n, try_n=i + 1, reason=reason)
                messages = messages + [{"role": "assistant", "content": reply},
                                       {"role": "user", "content": prompts.redo_json(reason)}] if reply else messages
        if target is None:
            att.apply_errors = [f"DIAGNOSE: {reason}"]
        else:
            if self._ran and target.kind != "module" and not any(
                    f == target.path and target.start <= line <= target.end for f, line in self._ran):
                self.ev("info", message="diagnosis_off_path", attempt=att.n, symbol=target.symbol)
            self.ev("result", attempt=att.n, diagnosis=att.diagnosis.model_dump(), kind=target.kind, symbol=target.symbol)
        self.ev("end", attempt=att.n)
        return target

    def _source(self, path: str) -> str:
        """Text of a file on the current tree. Raises steps.Problem if it may not or cannot be changed."""
        assert self.sb is not None
        if not path or path.startswith("/") or ".." in path.split("/"):
            raise steps.Problem(f"`{path}` is not a path inside the repository.")
        if is_test_path(path) or path == REPRO_FILE:
            raise steps.Problem(f"{path} is a test file. The fix belongs into the code that the tests check.")
        try:
            return self.sb.read_file(path)
        except (FileNotFoundError, IsADirectoryError):
            files = self.state.context.candidate_files if self.state.context else []
            raise steps.Problem(f"There is no file {path}. Files shown to you: {', '.join(files)}.") from None

    def _write(self, att: Attempt, target: steps.Target) -> None:
        """LOOK UP and WRITE. Sets edits, diff and, if two replies cannot be used, apply_errors."""
        assert self.sb is not None and att.diagnosis is not None and self.state.context is not None
        self._stage("writing")
        self.ev("start", attempt=att.n)
        chunks, missing = steps.look_up(
            self.repo_dir, build_repomap(self.repo_dir, cache_key=self.issue.instance_id), target, att.diagnosis.need,
            self.state.context.candidate_files, self._ran)
        att.looked_up = [f"{c.file_path}:{c.symbol}" for c in chunks]
        self.ev("info", message="looked_up", attempt=att.n, need=att.diagnosis.need, shown=att.looked_up, missing=missing)
        whole = target.kind == "function"
        att.edit_kind = "function" if whole else "text"
        messages = [{"role": "system", "content": prompts.WRITE_SYSTEM if whole else prompts.PATCH_SYSTEM},
                    {"role": "user", "content": prompts.write_user(
                        self.issue, att.diagnosis, target, _chunks_text(chunks, max_chars=10**9), self._script_text(),
                        self.state.value_trail)}]
        save_json(self.run_id, f"prompts/write_{att.n}.json", messages)
        source = self._source(target.path)
        for i in range(2):
            try:
                reply = self._ask_step("coder", messages, 0.2 if att.n == 1 else 0.5, max_tokens=8192, kind="patch")
            except steps.Problem as e:
                att.apply_errors = att.apply_errors or [str(e)]
                break
            self.sb.reset()
            att.edits, att.apply_errors = [], []
            try:
                self._apply_step(att, target, source, reply, last=i == 1)
                att.write_note = ""
                break
            except steps.Problem as e:
                att.apply_errors = [str(e)[:3000]]
                self.ev("info", message="write_redo", attempt=att.n, try_n=i + 1, reason=att.apply_errors[0])
                att.write_note = steps.remarks(reply)
                messages = messages + [{"role": "assistant", "content": reply},
                                       {"role": "user", "content": prompts.redo_write(att.apply_errors[0], whole)}] if reply else messages
        att.diff = self.sb.diff()
        self.ev("result", attempt=att.n, edit_kind=att.edit_kind, n_edits=len(att.edits), apply_errors=att.apply_errors,
                diff=att.diff)
        self.ev("end", attempt=att.n)

    def _apply_step(self, att: Attempt, target: steps.Target, source: str, reply: str, last: bool) -> None:
        """Apply a WRITE reply to the tree. Raises steps.Problem with the reason if it cannot be used."""
        assert self.sb is not None
        if target.kind == "function":
            new, edit = steps.swap(source, target, reply)
            att.edits = [edit]
            self.sb.write_file(target.path, new)
        else:
            self._apply(llm.Completion(text=reply), att)
            if att.apply_errors:
                raise steps.Problem("\n".join(att.apply_errors))
        errors = syntax_check(self.sb, sorted({e.file_path for e in att.edits}))
        if errors:
            raise steps.Problem("the result does not compile.\n" + describe_errors(self.sb, errors))
        diff = self.sb.diff()
        if not diff.strip():
            raise steps.Problem("your edits change nothing.")
        same = next((a.n for a in self.state.attempts if a.diff == diff), None)
        if same:
            raise steps.Problem(f"this is the same patch as in round {same}, which did not pass. Fix the bug in another way.")
        if target.kind != "function" and not steps.touches(target, source, self.sb.read_file(target.path)):
            if not last:
                raise steps.Problem(f"your edits do not change `{target.symbol or target.path}`, which the diagnosis names.")
            self.ev("info", message="edit_off_diagnosis", attempt=att.n, files=sorted({e.file_path for e in att.edits}))

    def _candidate(self, i: int, n: int, messages: list[dict],
                   temperature: float | None = None) -> tuple[Attempt, dict]:
        """Generate one candidate on a fresh tree and check it. Regression runs only if repro did not fail."""
        assert self.sb is not None
        self._stage("patching")
        self.sb.reset()
        att = Attempt(n=n)
        if temperature is None:
            temperature = 0.2 if i == 0 else 0.7
        save_json(self.run_id, f"prompts/patch_{n}.json", messages)
        reply = self._ask_for_patch(messages, temperature, sample_idx=i)
        self._apply(reply, att)
        applied = not att.apply_errors
        lint_clean = True
        if config.HARNESS_LINT and att.edits and applied:
            lint_clean = self._lint_gate(att, messages, reply, temperature)
        att.diff = self.sb.diff()
        if not att.diff.strip() and not att.apply_errors:
            att.apply_errors = ["Edits produced no change to the code."]
        self._new_failures.pop(n, None)
        if att.diff.strip() and not att.apply_errors:
            self._stage("verifying")
            if self.state.repro_script:
                att.repro = self.sb.run_repro(self.state.repro_script)
            if att.repro is None or att.repro.passed:
                att.regression_files = self._regression_files(att)
                if att.regression_files:
                    att.regression = self._run_regression(att.regression_files, n)
            self._save_checks(att)
        failures = self._new_failures.get(n, []) if att.regression is not None else None
        summary = {"index": i, "temperature": temperature, "diff": att.diff,
                   "clean_apply": applied and not (att.apply_errors and lint_clean), "lint_clean": lint_clean,
                   "repro_passed": att.repro.passed if att.repro else None,
                   "regression_passed": att.regression.passed if att.regression else None,
                   "new_failures": len(failures) if failures is not None else None,
                   "apply_errors": [e[:300] for e in att.apply_errors]}
        self.ev("info", message="candidate", attempt=n, **{k: v for k, v in summary.items() if k != "diff"})
        return att, summary

    def _sampled_attempt(self, n: int, plan: Plan, messages: list[dict]) -> Attempt:
        """K candidates, one chosen by execution. Its feedback, not the others', goes into the next attempt."""
        assert self.sb is not None
        results = []
        for i in range(config.HARNESS_SAMPLES):
            att, summary = self._candidate(i, n, messages)
            results.append((att, summary, list(self._new_failures.get(n, []))))
        summaries = [r[1] for r in results]
        idx, reason = select(summaries)
        chosen, summary, failures = results[idx]
        summary.update(selected=True, reason=reason)
        chosen.candidates = summaries
        self._new_failures[n] = failures
        self.ev("info", message="candidate_selection", attempt=n, selected=idx, reason=reason, k=len(results))
        self.sb.reset()  # the tree holds the last candidate; reflection needs the chosen one
        if chosen.edits:
            apply_edits(self.sb, chosen.edits)
        self._stage("patching")
        self.ev("result", attempt=n, n_edits=len(chosen.edits), apply_errors=chosen.apply_errors, diff=chosen.diff)
        self.ev("end", attempt=n)
        self._stage("verifying")
        self.ev("start", attempt=n)
        if not self._attempt_ok(chosen) and (chosen.repro is not None or chosen.regression is not None):
            self._reflect(chosen, plan)
        self.ev("result", attempt=n, ok=self._attempt_ok(chosen))
        self.ev("end", attempt=n)
        return chosen

    def _save_checks(self, att: Attempt) -> None:
        save_step(self.run_id, "verifying", "checks",
                  {"diff": att.diff, "script": self.state.repro_script, "test_files": att.regression_files},
                  {"script_result": att.repro, "tests_result": att.regression,
                   "new_failures": self._new_failures.get(att.n, [])}, attempt=att.n)

    def _ask_for_patch(self, messages: list[dict], temperature: float, **kw) -> llm.Completion:
        """One PATCH reply, as SEARCH/REPLACE text or as edit_file calls (HARNESS_EDIT_FORMAT)."""
        kw = dict(temperature=temperature, max_tokens=8192, kind="patch", **kw)
        if config.HARNESS_EDIT_FORMAT == "tool":
            return llm.complete_with_tools("coder", messages, edit_tool.TOOLS, **kw)
        return llm.Completion(text=llm.complete("coder", messages, **kw))

    def _apply(self, reply: llm.Completion, att: Attempt) -> None:
        """Parse the coder's reply and apply it to the tree, recording edits and errors on the attempt."""
        assert self.sb is not None
        tool = config.HARNESS_EDIT_FORMAT == "tool"
        problems: list[str] = []
        if tool:
            edits, problems, ignored = edit_tool.to_edits(reply.tool_calls, reply.finish_reason == "length")
            if ignored:
                self.ev("info", message="tool_calls_ignored", attempt=att.n, tools=ignored)
        else:
            edits = parse_edits(reply.text)
        att.edits = [e for e in edits if not is_test_path(e.file_path) and e.file_path != "repro_issue.py"]
        if not att.edits and tool:
            att.apply_errors = problems + ["No usable edit_file call in your response (test files and repro_issue.py "
                                           "cannot be edited, and no other tool exists)."]
        elif not att.edits:
            att.apply_errors = ["No valid edit blocks found in your response (test files and repro_issue.py "
                                "cannot be edited). Use the exact FILE/SEARCH/REPLACE format."]
        else:
            att.apply_errors = problems + apply_edits(self.sb, att.edits)
        if tool:
            att.apply_errors = [e.replace("SEARCH block", "old_text") for e in att.apply_errors]

    def _lint_gate(self, att: Attempt, messages: list[dict], reply: llm.Completion, temperature: float) -> bool:
        """Compile the edited files. On failure give the coder ONE repair turn, which is not a new attempt.

        Returns False when the result still does not compile.
        """
        assert self.sb is not None
        errors = syntax_check(self.sb, sorted({e.file_path for e in att.edits}))
        if not errors:
            return True
        self.ev("info", message="lint_fail", attempt=att.n, errors=errors)
        repair = prompts.lint_repair_user(describe_errors(self.sb, errors), config.HARNESS_EDIT_FORMAT)
        said = (edit_tool.as_messages(reply.text, reply.tool_calls) if config.HARNESS_EDIT_FORMAT == "tool"
                else [{"role": "assistant", "content": reply.text}])
        messages = messages + said + [{"role": "user", "content": repair}]
        save_json(self.run_id, f"prompts/patch_{att.n}_repair.json", messages)
        fixed = self._ask_for_patch(messages, temperature)
        self.sb.reset()
        self._apply(fixed, att)
        if att.apply_errors:
            att.apply_errors = errors + att.apply_errors  # the next attempt still needs the compile error
            self.ev("info", message="lint_fail", attempt=att.n, after_repair=True, errors=att.apply_errors)
            return False
        errors = syntax_check(self.sb, sorted({e.file_path for e in att.edits}))
        if errors:
            att.apply_errors = errors
            self.ev("info", message="lint_fail", attempt=att.n, after_repair=True, errors=errors)
            return False
        self.ev("info", message="lint_repaired", attempt=att.n)
        return True

    # -------------------------------------------------------------- reflect
    def _reflect(self, att: Attempt, plan: Plan) -> None:
        """Judge failures: patch wrong vs repro wrong vs old-behaviour tests. May fix the repro once and may
        accept regression failures that only assert behaviour the issue asks to change."""
        assert self.sb is not None
        repro_failed = att.repro is not None and not att.repro.passed
        new_fail = self._new_failures.get(att.n, [])
        try:
            ref = llm.complete_json("planner", [
                {"role": "system", "content": prompts.REFLECT_SYSTEM},
                {"role": "user", "content": prompts.reflect_user(
                    self.issue, plan, att.diff, self.state.repro_script,
                    att.repro.failure_summary if repro_failed else "", "\n".join(new_fail))},
            ], Reflection)
        except llm.QuotaExhausted:
            raise
        except llm.LLMError as e:
            self.ev("error", attempt=att.n, error=f"reflection failed: {e}")
            return
        self._reflections[att.n] = ref.analysis
        self.ev("info", attempt=att.n, check="reflect", verdict=ref.repro_verdict,
                expected_failures=ref.expected_failures, analysis=ref.analysis)
        if config.HARNESS_REPRO == "flip":   # an opinion for the reviewer: no script rewrite, no accepted failures
            expected = "; tests it calls expected: " + ", ".join(ref.expected_failures) if ref.expected_failures else ""
            att.review_note = f"{ref.repro_verdict}{expected}. {ref.analysis}"
            return

        # (a) repro judged wrong → rewrite it once; new script must still fail on base and is re-run on the patch
        if repro_failed and ref.repro_verdict == "repro_wrong" and self._repro_fixes < REPRO_FIXES:
            self._repro_fixes += 1
            try:
                self._fix_repro(att, plan, ref.analysis)
            except llm.QuotaExhausted:
                raise
            except llm.LLMError as e:
                self.ev("error", attempt=att.n, error=f"repro fix failed: {e}")

        # (b) regression failures judged to be old-behaviour assertions → accept only if ALL are covered
        if att.regression is not None and not att.regression.passed and new_fail and ref.expected_failures:
            expected = set(ref.expected_failures)
            uncovered = [f for f in new_fail
                         if not any(x and (x in f or f.split(":")[0].endswith(x)) for x in expected)]
            if not uncovered:
                att.regression = TestResult(
                    passed=True, exec=att.regression.exec,
                    failure_summary="ACCEPTED by reflection — these tests assert the old behaviour the issue asks "
                                    "to change:\n" + "\n".join(new_fail) + f"\nAnalysis: {ref.analysis}")
                self.ev("info", attempt=att.n, check="regression_accepted", accepted=new_fail)

    def _fix_repro(self, att: Attempt, plan: Plan, analysis: str) -> None:
        assert self.sb is not None and att.repro is not None
        text = llm.complete("coder", [
            {"role": "system", "content": prompts.REPRO_SYSTEM},
            {"role": "user", "content": prompts.repro_fix_user(self.issue, plan, self.context_text,
                                                               self.state.repro_script, att.repro.failure_summary,
                                                               analysis)},
        ], temperature=0.3)
        script = _extract_python(text)
        # validate on the base commit (patch stashed)
        self._stash()
        try:
            base = self.sb.run_repro(script)
        finally:
            self._unstash()
        valid, why = self._repro_valid(base, _final_exception(base))
        self.ev("info", attempt=att.n, check="repro_fix", valid_on_base=valid, reason=why, script=script[:4000])
        if not valid:
            return
        self.state.repro_script = script
        self.state.repro_base = base
        att.repro = self.sb.run_repro(script)
        self.ev("info", attempt=att.n, check="repro", passed=att.repro.passed, note="re-run with fixed repro")

    def _stash(self) -> None:
        assert self.sb is not None
        st = self.sb.exec("git stash push -u -q", timeout=60)
        if st.exit_code != 0:
            raise RuntimeError(f"git stash failed: {st.stderr[-300:]}")

    def _unstash(self) -> None:
        assert self.sb is not None
        # repro_issue.py is untracked and stashed with -u; a newer copy written meanwhile blocks the pop
        pop = self.sb.exec(f"rm -f {REPRO_FILE} && git stash pop -q", timeout=60)
        if pop.exit_code != 0:
            raise RuntimeError(f"git stash pop failed: {pop.stderr[-300:]}")

    @staticmethod
    def _attempt_ok(att: Attempt) -> bool:
        if not att.diff.strip() or att.apply_errors:
            return False
        if att.repro is not None and not att.repro.passed:
            return False
        if att.regression is not None and not att.regression.passed:
            return False
        return att.repro is not None or att.regression is not None  # need at least one real signal

    def _best_failed(self) -> Attempt | None:
        def score(a: Attempt) -> tuple:
            return (bool(a.diff.strip()), not a.apply_errors, bool(a.repro and a.repro.passed),
                    bool(a.regression and a.regression.passed), a.n)
        cands = [a for a in self.state.attempts if a.diff.strip()]
        return max(cands, key=score) if cands else None

    # -------------------------------------------------------------- regression
    def _regression_files(self, att: Attempt) -> list[str]:
        """The best related test files that can run on the unpatched code; the others go to `att.dropped_tests`.
        The patch is in the tree: it is stashed for the first run of a file."""
        picked: list[str] = []
        att.dropped_tests = []
        first_runs: dict[str, int] = {}
        try:
            for f in self._related_tests(att):
                if len(picked) == MAX_REGRESSION_FILES or len(att.dropped_tests) == MAX_DROPPED_FILES:
                    break
                if f not in self._baseline:
                    if not first_runs:
                        self._stash()
                    first_runs[f] = 0
                    res, self._baseline[f] = self._run_file(f)
                    self._unusable[f] = _cannot_run(res, self._baseline[f])
                    first_runs[f] = len(self._baseline[f])
                if self._unusable.get(f):
                    att.dropped_tests.append(f"{f}: {self._unusable[f]}")
                else:
                    picked.append(f)
        finally:
            if first_runs:
                self._unstash()
        if first_runs:
            self.ev("info", check="regression_baseline", files=list(first_runs), counts=first_runs)
        if att.dropped_tests:
            self.ev("info", attempt=att.n, check="regression_dropped", files=att.dropped_tests)
        return picked

    def _related_tests(self, att: Attempt) -> list[str]:
        """All test files that import or are named after an edited module, best first."""
        modified = sorted({e.file_path for e in att.edits if e.file_path.endswith(".py")})
        scores: dict[str, float] = {}
        for path in modified:
            leaf = Path(path).stem if Path(path).stem != "__init__" else Path(path).parent.name
            for mod in _module_names(path):
                pattern = rf"(from|import)\s+{re.escape(mod)}\b|{re.escape(mod)}"
                try:
                    r = subprocess.run(["git", "grep", "-l", "-E", "-e", pattern, "--", "*.py"],
                                       cwd=self.repo_dir, capture_output=True, text=True, timeout=30)
                    hits = [h for h in r.stdout.splitlines() if is_test_path(h)]
                except subprocess.TimeoutExpired:
                    hits = []
                for h in hits:
                    scores[h] = scores.get(h, 0) + 1
            # test file named after the module, anywhere (e.g. sympy/core/tests/test_power.py)
            try:
                r = subprocess.run(["git", "ls-files", f"*test_{leaf}.py", f"*tests_{leaf}.py", f"*{leaf}_test.py"],
                                   cwd=self.repo_dir, capture_output=True, text=True, timeout=30)
                for h in r.stdout.splitlines():
                    if is_test_path(h):
                        scores[h] = scores.get(h, 0) + 5
            except subprocess.TimeoutExpired:
                pass
        ranked = sorted(scores, key=lambda f: (-scores[f], len(f), f))
        if self.issue.repo == "django/django":
            ranked = [f for f in ranked if f.startswith("tests/")]
        return ranked

    def _run_file(self, f: str) -> tuple[TestResult, dict[str, str]]:
        """Run ONE test file (test names collide across files) and parse the FULL log before trimming."""
        assert self.sb is not None
        r = self.sb.run_tests([f], max_output=REGRESSION_PARSE_CHARS)
        statuses = _parse_statuses(self.issue.repo, r.exec.stdout + "\n" + r.exec.stderr)
        ex = r.exec.model_copy(update={"stdout": r.exec.stdout[-REGRESSION_STORE_CHARS:],
                                       "stderr": r.exec.stderr[-REGRESSION_STORE_CHARS:]})
        return TestResult(passed=r.passed, exec=ex, failure_summary=r.failure_summary), statuses

    def _run_regression(self, files: list[str], n: int) -> TestResult:
        """Compare `files` with their runs on the unpatched code, which `_regression_files` has made."""
        new_failures: list[str] = []
        summaries: list[str] = []
        all_passed_exit = True
        last: TestResult | None = None
        total_dur = 0.0
        for f in files:
            res, now = self._run_file(f)
            last = res
            total_dur += res.exec.duration_s
            all_passed_exit &= res.passed
            base = self._baseline[f]
            if not base:  # it passes on the unpatched code, but without a readable result → rely on exit status
                if not res.passed:
                    new_failures.append(f"{f}: run failed (exit {res.exec.exit_code}); it passes on the unpatched code")
                    summaries.append(res.failure_summary)
                continue
            def _fails(cur_map: dict[str, str]) -> dict[str, str]:
                return {t: cur_map.get(t, "MISSING") for t, st in base.items()
                        if _ok(st) and not _ok(cur_map.get(t, "MISSING"))}

            failing = _fails(now)
            if failing:  # confirm with a second patched run: flaky tests must fail both times
                res2, now2 = self._run_file(f)
                total_dur += res2.exec.duration_s
                again = _fails(now2)
                flaky = sorted(set(failing) - set(again))
                if flaky:
                    self.ev("info", check="regression_flaky_ignored", file=f, tests=flaky[:20])
                failing = {t: failing[t] for t in failing if t in again}
            file_fail = []
            for test, cur in failing.items():
                note = cur if cur != "MISSING" else "MISSING (not run — collection/import error?)"
                file_fail.append(f"{f}::{test}: {note}")
            if file_fail:
                new_failures += file_fail
                summaries.append(failure_summary(res.exec.stdout, res.exec.stderr, 30))
        self._new_failures[n] = new_failures
        self._tests_compared[n] = sum(sum(_ok(st) for st in self._baseline[f].values()) for f in files)
        summary = ""
        if new_failures:
            summary = "NEW failures vs base commit:\n" + "\n".join(new_failures[:40]) + "\n\n" + \
                      "\n\n".join(summaries)[-4000:]
        assert last is not None
        ex = last.exec.model_copy(update={"duration_s": round(total_dur, 3),
                                          "exit_code": 0 if all_passed_exit else last.exec.exit_code})
        return TestResult(passed=not new_failures, exec=ex, failure_summary=summary)


def run(instance_id: str, run_id: str | None = None, stop_after: str = "") -> RunState:
    return Orchestrator(instance_id, run_id, stop_after).run()
