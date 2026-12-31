"""Pydantic contracts shared by all modules — single source of truth."""
from typing import Literal, Optional

from pydantic import BaseModel


class Issue(BaseModel):
    instance_id: str
    repo: str
    base_commit: str
    version: str
    problem_statement: str
    hints_text: str = ""  # only set in runs saved before Phase 4; never filled or shown to a model now


class Plan(BaseModel):
    kind: Literal["bug", "feature"]
    summary: str
    hypothesis: str
    steps: list[str]
    acceptance_criteria: list[str]
    search_terms: list[str]  # identifiers/files/strings to grep for


class NoPlan(Plan):
    """PLAN gave no valid JSON (HARNESS_PATCH=steps goes on). Only retrieval uses it; prompts leave the plan out."""
    kind: Literal["bug", "feature"] = "bug"
    hypothesis: str = ""
    steps: list[str] = []
    acceptance_criteria: list[str] = []


class CodeChunk(BaseModel):
    file_path: str
    symbol: str
    kind: Literal["function", "class", "method", "module"]
    start_line: int
    end_line: int
    code: str
    score: float = 0.0


class ContextBundle(BaseModel):
    candidate_files: list[str]
    chunks: list[CodeChunk]
    notes: str = ""
    edit_locations: list[str] = []   # "path::symbol", set when HARNESS_FOCUS narrows the patch prompt


class EditBlock(BaseModel):
    file_path: str
    search: str
    replace: str  # empty search = create new file


class ExecResult(BaseModel):
    exit_code: int
    stdout: str
    stderr: str
    duration_s: float
    timed_out: bool = False


class TestResult(BaseModel):
    passed: bool
    exec: ExecResult
    failure_summary: str = ""  # trimmed traceback


class Diagnosis(BaseModel):
    """D4: what DIAGNOSE says about the bug."""
    cause: str
    file: str
    symbol: str = ""              # function, Class.method or class; empty = module-level code
    reason: str = ""
    need: list[str] = []          # names whose code WRITE should see


class Attempt(BaseModel):
    n: int
    edits: list[EditBlock] = []
    apply_errors: list[str] = []
    diff: str = ""
    repro: Optional[TestResult] = None
    regression: Optional[TestResult] = None
    regression_files: list[str] = []
    dropped_tests: list[str] = []  # related test files that cannot run on the unpatched code, "file: reason"
    candidates: list[dict] = []   # H4: diff + result summary of each sampled candidate
    # D2, only filled with HARNESS_REPRO=flip
    result_label: str = ""        # verified | needs_review | low_confidence | failed, set by code
    checks_run: dict = {}         # what was and was not checked, for the reviewer
    new_failures: list[str] = []  # newly failing tests; their output is in regression.failure_summary
    review_note: str = ""         # REFLECT's opinion; it never changes the label
    # D4, only filled with HARNESS_PATCH=steps
    diagnosis: Optional[Diagnosis] = None
    edit_kind: str = ""           # function (swapped whole) | text
    write_note: str = ""          # what WRITE said next to its code, if no reply could be used
    looked_up: list[str] = []     # "path:symbol" of the code LOOK UP added


class ReproCase(BaseModel):
    """One try at a flipped reproduction: the model writes BODY and judges the result, code builds and checks the
    scripts. Runs from before D2b have a `setup` and a `buggy` written by the model."""
    try_n: int = 0
    setup: str = ""
    body: str = ""
    buggy: str = ""               # literal: the observed value
    expected: str = ""
    quote: str = ""
    blind_answer: str = ""        # second opinion on EXPECTED from a call that did not see it
    script: str = ""              # the flipped script: fails now, should pass after a fix
    base: Optional[TestResult] = None   # the flipped script on the unpatched code
    ran: list[str] = []           # repo functions that BODY called, "path::function:line"
    grade: str = ""               # STRONG | WEAK | NONE
    failed: list[int] = []        # numbers of the failed checks, see agent/flip.py
    reason: str = ""
    # D2b
    observed: str = ""            # what BODY did on the unpatched code: repr(got), or the end of the traceback
    crashed: bool = False         # BODY stopped with an exception
    judgement: str = ""           # JUDGE's reason
    crash_help: str = ""          # what code looked up about the failing line
    rejudged: bool = False        # same BODY as the try before, only JUDGE was asked again


class OracleResult(BaseModel):
    resolved: bool
    fail_to_pass: dict[str, str] = {}
    pass_to_pass: dict[str, str] = {}
    log_tail: str = ""


class RunState(BaseModel):
    run_id: str
    issue: Issue
    status: Literal[
        "planning", "localizing", "reproducing", "tracing", "patching", "diagnosing", "writing", "verifying",
        "oracle", "awaiting_review", "approved", "failed",
    ] = "planning"
    plan: Optional[Plan] = None
    context: Optional[ContextBundle] = None
    repro_script: str = ""
    repro_base: Optional[TestResult] = None
    attempts: list[Attempt] = []
    oracle: Optional[OracleResult] = None
    failure_reason: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    verification_mode: Literal["repro+regression", "regression_only"] = "repro+regression"
    run_config: dict = {}   # harness flags + model ids
    # HARNESS_SCRIPT_VETO=0: the accepted script and its failure at base. repro_script is then empty
    hint_script: str = ""
    hint_failure: str = ""
    value_trail: str = ""         # HARNESS_TRACE=1: shown as a hint
    stopped_after: str = ""       # "reproduce" when the run was asked to stop there
    # D2, only filled with HARNESS_REPRO=flip
    repro_grade: str = ""         # STRONG | WEAK | NONE. repro_script is set only for STRONG
    repro_tries: list[ReproCase] = []
    result_label: str = ""        # label of the submitted attempt
    checks_run: dict = {}
    final_attempt: int = 0        # number of the submitted attempt

    @property
    def regression_only(self) -> bool:
        """True when no valid repro backs the verdict. Runs saved before this field existed have no mode set."""
        return self.verification_mode == "regression_only" or not self.repro_script


# ------------------------------------------------------------------ Phase 3
class Candidate(BaseModel):
    """One sampled patch in a candidate pool, with agent-visible check results only."""
    index: int
    sample_idx: int
    temperature: float
    applied: bool                          # edits parsed and applied cleanly, diff non-empty
    lint_ok: Optional[bool] = None         # None when lint did not run (not applied)
    repro_pass: Optional[bool] = None      # None when repro did not run
    regression_ok: Optional[bool] = None   # None when regression did not run
    new_failures: Optional[int] = None
    regression_files: list[str] = []
    apply_errors: list[str] = []
    diff_path: str = ""                    # relative to the pool instance dir
    diff_lines: int = 0                    # changed lines (+/-), headers excluded
    diff_hash: str = ""                    # sha256 of select.normalize_diff(diff); "" when empty
    seconds: float = 0.0


class CandidatePool(BaseModel):
    """runs/pool/<tag>/<instance>/pool.json — written last, so its presence means the instance is done."""
    instance_id: str
    tag: str
    k: int
    candidates: list[Candidate] = []
    repro_valid: bool = False
    verification_mode: Literal["repro+regression", "regression_only"] = "regression_only"
    candidate_files: list[str] = []
    edit_locations: list[str] = []
    tokens_in: int = 0                     # uncached tokens only
    tokens_out: int = 0
    llm_calls: int = 0
    llm_cached_calls: int = 0
    setup_s: float = 0.0                   # plan + localize + repro + focus
    wall_s: float = 0.0
    run_config: dict = {}
    error: str = ""                        # set when the pipeline failed before/while generating
