# CLAUDE.md — PatchPilot

Originally the entry for the **Meta Global AI Developer Hackathon 2026** (Indie track, solo),
submitted Nov 5 2026. **Now in Phase 3: test-time scaling (many candidates + strong selection).**
No external deadline. Reliability beats features. An honest result beats an impressive-looking one.

---

## 1. Vision

PatchPilot is an autonomous software-engineering agent for real GitHub issues (SWE-bench Lite):

```
plan → localize → write failing repro → patch → verify in Docker → self-correct (≤3)
     → independent oracle grading → human approval (Streamlit)
```

**The thesis.** A SWE-bench score measures *model + harness*, never the model alone. The
harness is our contribution. We want to show that **structural harness engineering** —
not prompt tricks tuned to one model — makes a small local model (qwen2.5-coder:7b on an
8 GB laptop GPU) measurably more capable, and that the same harness carries over unchanged
to stronger hosted models.

**Phase 3 thesis.** Published SWE systems (CodeMonkeys, R2E-Gym, SWE-Gym) gain most by
generating many candidate patches and investing in *selection*: execution against
model-generated tests plus a model judge. Selection can only recover what generation
covers, so we first **measure coverage (pass@k)**, then build selectors and measure how much
of that coverage each one recovers.

**What makes PatchPilot different from a demo agent**
1. **Integrity by construction.** The agent never sees the gold patch, the official tests,
   or the FAIL_TO_PASS / PASS_TO_PASS lists. Grading is done by a separate oracle.
2. **Self-verification is not trusted.** The oracle already caught 3 false positives that the
   agent's own verification passed. We report both numbers side by side.
3. **Model-agnostic.** Every provider goes through one OpenAI-compatible client; switching
   models is a `.env` change.
4. **Measured, not claimed.** Every harness technique is a feature flag, so each one can be
   ablated on the same instances.

**What we will claim** — only what the results tables support. With ~20 instances, results are
diagnostic evidence, never a benchmark score.

---

## 2. Working protocol (Claude Code: read this every time)

1. Do exactly the step(s) named in the prompt, in order. Nothing else.
2. For each step: implement → run its acceptance check → if it passes, **commit** with message
   `<step id>: <short summary>` (e.g. `T1: candidate pool generation`) and **update §6 Status in
   this file in the same commit**.
3. If an acceptance check fails or something is ambiguous: stop, do not commit that step,
   report what happened and what you propose.
4. Report at the end: what changed, acceptance results, anything surprising, anything
   left undone. Be honest about what was not exercised (e.g. "not run live").
5. Do not edit sections 1, 2, 3 or 7 of this file unless the prompt asks. §6 is yours to
   keep current; §8 (gotchas) you may append to.
6. **Steps marked GATE end with a report to the human. Do not start the next step until the
   human says so in a new prompt.**
7. Long batch jobs: start them, confirm the first instance completes, then report the exact
   command and expected duration so the human can leave it running. Do not sit in a polling loop.

**Code rules**
- Never refactor another module's public interface. Cross-module data goes through
  `agent/schemas.py`. Additive changes are allowed: new OPTIONAL fields / kwargs with defaults.
  Code that reads saved runs must tolerate those fields being absent.
- Every external call (LLM, docker exec, subprocess) has a timeout. Every stage emits events.
- No LangChain / LangGraph / LlamaIndex. No function-calling APIs. Models return text/JSON we parse.
- No prompt wording tuned to one model's quirks. Techniques must make sense for any model.
- Simple, explicit code. LF line endings. Never commit `.env`.
- All new flags default OFF. All flags off = Phase 2 behaviour, byte-identical prompts.

---

## 3. Integrity rule (non-negotiable)

The agent pipeline must NEVER read `patch`, `test_patch`, `FAIL_TO_PASS` or `PASS_TO_PASS`.
- Only `agent/oracle.py` may use them, for grading.
- `scripts/run_batch.py` may read the gold patch only AFTER a run, to score localization.
- Any candidate selection, reranking or stopping decision uses only agent-visible signals:
  repro result, regression result, lint result, diff shape, **results of agent-generated tests,
  and the judge's verdict**. The judge and the test writer see only the issue text, the plan,
  repository code and candidate diffs.

**Phase 3 additions**
- Oracle grades of candidate pools are **measurement only**. They are written by
  `scripts/grade_pool.py` to `results/<tag>/pool_grades.json` and are read only by
  `scripts/eval_selectors.py`, which joins them to selector choices *after* every selector has
  chosen.
- Selector functions live in `agent/select.py` and take `features` only. They must not import
  or open anything under `results/` or any `*grades*` file. A unit test enforces this by
  grepping `agent/` for `pool_grades` and `oracle` imports outside `oracle.py`.
- No selector weights or thresholds are tuned on the 20-instance eval set. Selector rules are
  fixed in §7 before results are seen. If a rule is changed after seeing results, record that in
  §8 and report it as post hoc.

---

## 4. Environment and how to run

- WSL2 Ubuntu, Python 3.11, `uv` (`uv add <pkg>`, `uv run ...`). Project on the Linux FS.
- Machine: ~7.8 GB WSL RAM, RTX 4060 8 GB. **Runs are strictly sequential.**
- **Local model: always start Ollama with `scripts/ollama.sh`** (sets 32,768 context). Plain
  `ollama serve` does not apply it. Model uses ~5.4 GB VRAM at 32k.
- Docker must be running; SWE-bench instance images are pulled per instance. Images are a few
  GB each — check `df -h` before batches; Phase 3 scripts support `--prune-images`.

| Task | Command |
|---|---|
| Tests | `uv run pytest -q` (testpaths = `tests/`) |
| One instance | `uv run python -m scripts.run_one --instance <id>` |
| Dashboard | `uv run streamlit run ui/app.py` |
| Batch | `uv run python -m scripts.run_batch ...` (see `--help`; resumable) |
| Context audit | `uv run python -m scripts.audit_context` |
| Candidate pool (T1) | `uv run python -m scripts.gen_pool --eval data/eval20.json --k 8 --tag pool-qwen-k8` |
| Grade pool (T1) | `uv run python -m scripts.grade_pool --tag pool-qwen-k8` |
| Features (T3, T4) | `uv run python -m scripts.pool_features --tag pool-qwen-k8 --testgen --judge` |
| Selector eval (T5) | `uv run python -m scripts.eval_selectors --tag pool-qwen-k8` |

**Config (`.env`)**
```
PLANNER_BASE_URL=  PLANNER_API_KEY=  PLANNER_MODEL=
CODER_BASE_URL=    CODER_API_KEY=    CODER_MODEL=
JUDGE_BASE_URL=    JUDGE_API_KEY=    JUDGE_MODEL=     # Phase 3: judge + test writer; unset → falls back to CODER_*
LLM_CACHE=1             # disk cache keyed by model + messages (+ sample_idx when non-zero)
LLM_TIMEOUT_S=120
MAX_ATTEMPTS=3
LLM_MAX_PROMPT_TOKENS=30000
HARNESS_LINT=0  HARNESS_FOCUS=0  HARNESS_SAMPLES=1  HARNESS_SBFL=0     # Phase 2 flags
HARNESS_TESTGEN=0  HARNESS_JUDGE=0                                     # Phase 3 flags
TESTGEN_ROLE=judge      # which role writes generated tests: judge | coder
```
Presets in `.env.example`: Ollama `http://localhost:11434/v1` (key `ollama`,
`qwen2.5-coder:7b`), Gemini and Groq OpenAI-compatible endpoints. A provider that is not
OpenAI-compatible gets ONE adapter class in `llm.py` with the same `complete()` signature.

---

## 5. Architecture

**Pipeline (orchestrator state machine)**
```
PLAN → LOCALIZE → REPRODUCE → [GEN_TESTS]? → [PATCH(K) → VERIFY → SELECT → (REFLECT)]×≤MAX_ATTEMPTS
     → ORACLE → AWAITING_REVIEW
```
- REPRODUCE: standalone `repro_issue.py` that must fail on the base commit with an
  AssertionError or the issue's exception. Invalid: ImportError, ModuleNotFoundError,
  SyntaxError, IndentationError, NameError, ImproperlyConfigured, or no traceback. ≤2 rewrites,
  else `verification_mode = "regression_only"`.
- GEN_TESTS (Phase 3, `HARNESS_TESTGEN`): agent-written `tests_gen.py`, run once on the base
  commit to classify tests as *target* (fail on base, valid exception) or *guard* (pass on base).
- PATCH: fresh tree (`sandbox.reset()`) every candidate; SEARCH/REPLACE edits.
- VERIFY: repro passes AND regression passes (≤3 related test files; only NEW failures vs
  base count). Regression-only runs are shown as "PASS (regression only)" and are NOT counted
  as agent-verified.
- SELECT: `agent/select.py`. Phase 2 rule unless Phase 3 flags are on (§7 T5).
- ORACLE: fresh container, official test patch, swebench grading. Also run on the best
  failed attempt, for the record.
- Any exception → status `failed` with a reason. The UI never crashes.

**Phase 3 offline loop (how selectors are developed without re-running generation)**
```
gen_pool.py      → runs/pool/<tag>/<instance>/candidates/*.diff + pool.json   (agent-visible)
grade_pool.py    → results/<tag>/pool_grades.json                             (oracle; measurement only)
pool_features.py → runs/pool/<tag>/<instance>/features.json                   (agent-visible: tests, judge)
eval_selectors.py→ results/<tag>/selectors.md + selectors.json                (joins choices with grades)
```

**Modules** (`agent/schemas.py` is the single source of truth for data contracts)

| Module | Role |
|---|---|
| `schemas.py` | Pydantic contracts: Issue, Plan, CodeChunk, ContextBundle, EditBlock, ExecResult, TestResult, Attempt, OracleResult, RunState (+ Phase 3: Candidate, CandidateFeatures, GenTests) |
| `config.py` | `.env` loading, role configs (planner, coder, judge), harness flags |
| `llm.py` | `complete(role, messages, *, temperature, max_tokens, sample_idx=0)`, `complete_json(...)`, retry, disk cache, token/latency events |
| `events.py` | `emit()` → `runs/<run_id>/events.jsonl`; orchestrator also writes `state.json` |
| `dataset.py` | SWE-bench Lite loader; `get_issue` strips hidden fields; `get_raw` is oracle-only |
| `sandbox.py` | Long-lived Docker container on the instance image (`/testbed`, conda `testbed`), network off, 6g |
| `localize/` | repo map → BM25 top-40 → LLM picks ≤5 files → FastEmbed + in-memory Qdrant top-8 → ≤3-turn read_symbol/grep loop |
| `patcher.py` | Parse + apply SEARCH/REPLACE: exact → whitespace-normalized → fuzzy (ratio ≥ 0.92) → error |
| `guards.py` | `py_compile` lint (H2) |
| `testgen.py` | Phase 3: write + classify + run generated tests |
| `judge.py` | Phase 3: judge prompt, position-swapped double call, verdict parsing |
| `select.py` | Candidate selection; Phase 2 rule + Phase 3 selectors, all pure functions over features |
| `prompts.py` | All prompt templates |
| `orchestrator.py` | State machine above |
| `oracle.py` | The only consumer of hidden fields |
| `ui/app.py` | Streamlit dashboard |
| `scripts/` | `select_instances`, `run_one`, `run_batch`, `audit_context`, `ollama.sh` (+ Phase 3: `build_eval`, `gen_pool`, `grade_pool`, `pool_features`, `eval_selectors`) |

---

## 6. Status (Claude Code keeps this current)

**v1 — complete** (tag `v1-baseline` at `73d8495` on `master`)

Baseline batch `qwen-v1` (13 instances, qwen2.5-coder:7b, 59 min, archived in
`results/qwen-v1/` and `runs/archive/qwen-v1/`). Predates H1 fixes.

| Metric | Result |
|---|---|
| Resolved (official, fair denominator) | 0/12 (`psf__requests-2317` excluded: gold fails, needs live httpbin) |
| Agent-verified | 3/13 originally → 0/13 under H1 rules (all 3 were regression-only false positives) |
| Gold file in candidates | 9/13 |
| Valid repro | 8/13 |
| ≥1 clean patch apply | 10/13 |
| Crashes / timeouts | 0 |
| Grader sanity | gold patches resolve 12/13 |

**Phase 2 — branch `harness-v2` (complete)**

| Step | State | Commit | Notes |
|---|---|---|---|
| H0 context audit | done | 740544b | No truncation in qwen-v1 (max prompt 26,925 = 82% of 32k) |
| H1 correctness fixes | done | 928d176, 5a174cf | Badge, repro exception parsing, prompt-size guard |
| H2 lint guardrail | done, flag default OFF | 5061cd8, 5f524f7 | Caught a real broken edit live; `lint_repaired` only seen in unit tests |
| H3 narrow edit scope | done, flag default OFF | db9597c | PATCH prompt −51% / −34% tokens on two instances |
| H4 sample K + select | done, flag default OFF | ec4d19f | K=3 live on sympy-12481: 9 distinct calls, not resolved, 21 min |
| H5 repro-trace localization | done, flag default OFF | 1da4f1f | Traced functions were hot helpers, not the fault site |
| H6 ablation batch | partial | 4cf4cc3 | `qwen-v2-full` covered the first 5 of 13 instances before the deadline: **1/4 resolved** (`django__django-11099`) vs v1 0/4 on the same 5. Per-flag ablations not run. |
| H7 Meta API | not done | | API access never arrived |
| UI readable names | done | 6a03476 | Display only |
| README rewrite | done | | Mermaid architecture, filled results tables |

**Phase 3 — branch `harness-v3`** (create from `harness-v2`)

| Step | State | Commit | Notes |
|---|---|---|---|
| T0 eval set | done | ead9b3f | `data/eval20.json`: 12 qwen-v1 ids + 8 seed-1337 draws; all 8 new pass gold + empty-patch check; 1 draw rejected (`psf__requests-1963`, gold fails on network tests). +6.7 GB images |
| T1 candidate pool + coverage (GATE) | paused at 9/20 (by request) | faa4933 | 9 graded: pass@1 (sample 0) 0/9, pass@8 2/9, Phase 2 recovery 1/2. Resume with the gen_pool command in §4 + `--grade` |
| T2 judge role | todo | | |
| T3 generated tests | todo | | |
| T4 judge features | todo | | |
| T5 selector evaluation (GATE) | todo | | |
| T6 live integration | todo | | |
| T7 report + README | todo | | |

---

## 7. Phase 3 roadmap — test-time scaling

Inspiration:

| Technique | From | Ours |
|---|---|---|
| Many candidates, measure coverage (pass@k) | CodeMonkeys; Agentless | T1 |
| Model-generated tests, vote by execution | CodeMonkeys; R2E-Gym execution-based verifier | T3 |
| Model judge comparing candidates | CodeMonkeys selection trajectory; R2E-Gym execution-free verifier | T4 |
| Hybrid of execution + judge | R2E-Gym hybrid verifier | T5 |

Not doing (decided): LangGraph (orchestration only, no capability gain; we already have an
explicit state machine), Mixture-of-Agents synthesis (Self-MoA results: mixing models is worse
than sampling the best one; merging diffs is unsafe), fine-tuning, trained verifiers.

### T0 — Eval set (`scripts/build_eval.py`)
- Start from the 12 gradable instances of `qwen-v1` (same ids, excluding `psf__requests-2317`).
- Add 8 more from SWE-bench Lite, seeded (seed 1337), same repo filter and size filter as
  `select_instances.py` (gold touches 1 file, <15 changed lines), excluding images known to be huge
  (matplotlib, astropy, scikit-learn). Gold patch is read ONLY to apply the size filter, as
  `select_instances.py` already does.
- Run the oracle gold check on the 8 new ones (`grade(id, gold)` resolved and `grade(id, "")`
  not resolved). Replace any that fail with the next seeded draw.
- Write `data/eval20.json`: ids, repo, seed, and gold-check results.
- **Acceptance:** 20 ids, all pass the gold check, file committed. Report disk used by images.

### T1 — Candidate pool and coverage (GATE)
`scripts/gen_pool.py`:
- Per instance: PLAN → LOCALIZE → REPRODUCE once (Phase 2 code, flags LINT and FOCUS on), then
  generate **K candidates in a single attempt** (no reflection). Sample 0 at temperature 0.2, the
  rest at 0.8, distinct `sample_idx`. Each candidate: reset → apply → lint (one repair) → repro →
  regression (only if repro passes or regression-only mode). Capture the diff with `git diff`.
- Save per instance: `candidates/<i>.diff`, and `pool.json` with per-candidate agent-visible
  results (applied, lint_ok, repro_pass, regression_ok, new_failures, diff_lines, normalized-diff
  hash, sample_idx, temperature) plus run-level info (valid repro?, verification_mode, tokens,
  wall time, flags, model ids).
- Resumable (skip instances whose `pool.json` exists). `--prune-images` removes the instance
  image after the instance finishes, unless it is also needed by `grade_pool` later (then prune
  after grading).
- Default K=8.

`scripts/grade_pool.py`:
- For each instance, deduplicate candidates by normalized-diff hash; skip empty diffs and those
  that failed to apply. Grade each unique diff with `oracle.grade`. Map grades back to all
  candidates. Write `results/<tag>/pool_grades.json`. Resumable.

Coverage report (`grade_pool.py --report` → `results/<tag>/coverage.md`):
- pass@1 (sample 0 only), unbiased pass@k for k = 1, 2, 4, 8 using
  `1 − C(n−c, k)/C(n, k)`, coverage (any correct), unique-diff counts, mean wall time and tokens.
- Also: how often the Phase 2 selector (`select.py` existing rule) picks a correct candidate when
  one exists ("Phase 2 selection recovery").

**Acceptance:** run on 2 instances end to end (pool + grades + report). Then start the full
20-instance pool, confirm instance 3 completes, report the command and the projected duration.
**GATE:** stop. The human decides from coverage whether T2–T6 are worth doing.

### T2 — Judge role
- `config.py`: role `judge` from `JUDGE_*`; if unset, fall back to `CODER_*` and emit an
  `info` event `judge_fallback_to_coder` once per run.
- Smoke script `scripts/smoke_judge.py`: one plain completion + one `complete_json`.
- **Acceptance:** smoke passes with the configured judge; unit test for the fallback.

### T3 — Generated tests (`agent/testgen.py`, flag `HARNESS_TESTGEN`)
- Writer role = `TESTGEN_ROLE` (default `judge`). Input: issue text, plan, edit-location code
  (H3 focus output, or top chunks), and the repro script if valid. NEVER candidate diffs (tests
  must not be written to fit a candidate).
- Output: one file `tests_gen.py` containing 5–10 independent functions `test_*` using plain
  `assert`, plus a built-in `__main__` runner that runs each test in try/except and prints one
  JSON line `{"test": name, "status": "pass"|"fail"|"error", "exc": "<ExceptionType>"}` per test.
  No pytest dependency. For Django, follow the repro conventions (`settings.configure()` inline).
- Classify on the base commit: **target** = fails with a valid exception (same rule as repro);
  **guard** = passes; **invalid** = errors with an invalid exception type → dropped. If <2 target
  tests survive, one rewrite with the classification shown; still <2 → `testgen_unavailable`.
- Per candidate features: `target_pass` (count), `guard_broken` (count), `testgen_ok`.
- Each run of `tests_gen.py` has a 120 s timeout. One run per candidate.
- **Acceptance:** unit tests for the runner-output parser and classification; offline on 2 pool
  instances: features written, counts logged, no crash.

### T4 — Judge features (`agent/judge.py`, flag `HARNESS_JUDGE`)
- Input: issue text, plan summary, the shown code of edit locations, and up to 3 candidate diffs
  labelled A/B/C, each with its agent-visible results (repro, regression, generated-test counts).
- Output JSON: `{"choice": "A"|"B"|"C"|"none", "reason": str, "confidence": "low"|"medium"|"high"}`.
- Position bias control: call twice with a seeded permutation of labels; agreement → that
  candidate; disagreement → `judge_split`, no judge vote.
- Which 3 candidates: the top 3 distinct normalized diffs by the T5 execution ranking.
  Fewer than 2 distinct applied candidates → no judge call.
- **Acceptance:** unit tests for parsing, permutation mapping and split handling; offline on 2
  pool instances: verdicts saved to `features.json`.

### T5 — Selector evaluation (GATE)
Selectors (pure functions in `select.py`, each returns one candidate index or `None`), **fixed now**:
1. `first` — sample 0 (pass@1 baseline).
2. `phase2` — existing H4 rule.
3. `exec` — rank distinct candidates by: repro_pass, then regression_ok, then `target_pass`
   (desc), then `guard_broken` (asc), then majority count of the normalized diff, then smallest diff.
4. `judge` — judge's agreed choice among the top 3 by `exec`; split or none → `exec` choice.
5. `hybrid` — if the top `exec` candidate is strictly better than the second on
   (repro_pass, regression_ok, target_pass), take it; otherwise take the judge's agreed choice
   among the tied candidates; split → `exec`.
6. `oracle_best` — upper bound: any correct candidate (= coverage). Reporting only.

`scripts/eval_selectors.py` computes each selector's choice from `features.json`/`pool.json`
FIRST, writes `choices.json`, and only then loads `pool_grades.json` to score them.
Report `results/<tag>/selectors.md`: resolved per selector (/20 and /instances-with-coverage),
recovery = resolved / coverage, judge agreement rate, judge split rate, testgen availability,
API tokens used by judge and test writer.
**Acceptance:** report generated; integrity unit test (§3) passes. **GATE:** stop and report.

### T6 — Live integration
- Orchestrator: when `HARNESS_TESTGEN` and/or `HARNESS_JUDGE` are on, run GEN_TESTS after
  REPRODUCE and use the selector the human named after T5 (default `hybrid`) in SELECT.
- Dashboard: show generated tests (target/guard), per-candidate test counts, judge verdict and
  reason. Badges unchanged.
- **Acceptance:** 3 instances end to end with flags on; flags off replays Phase 2 prompts
  identically on one cached instance; suite passes.

### T7 — Report and README
- `results/phase3.md`: coverage table, selector table, cost, caveats (20 instances, single
  model, rules fixed before results, any post hoc changes from §8).
- README: add a "Test-time scaling" section with the pass@1 → pass@8 → selector table and the
  recovery figure; keep every caveat. Update the Mermaid diagram with GEN_TESTS and SELECT.
- **Acceptance:** numbers in README match the results files exactly.

---

## 8. Gotchas and decisions (append-only)
- Ollama truncates over-limit prompts silently (~42k test prompt cut to 16,386). Never lower
  `num_ctx` below 32k; planner prompts reach ~27k.
- `pytest` must use `testpaths = ["tests"]`; otherwise it collects `cache/repos/` (2,755 errors).
- Repro exception parsing: last traceback only; compile failures fall back to the last
  `File "..."` line; a printed exception name without a traceback does not count.
- Saved runs from before H1 lack `verification_mode`; no repro script ⇒ treat as regression-only.
- Moving `runs/batch-*` to the archive hides them from the dashboard; copy a folder back to view it.
- `run_batch.py` skips ids already in its results file — archive before rerunning.
- `patcher.py` strips ```` ``` ```` fence lines inside SEARCH/REPLACE sections (first/last line)
  unless the fenced text really is in the file. Not behind a flag.
- A repro can be "valid" yet never reach the bug: django-11099's repro dies on a setup
  `RuntimeError` before and after the patch. The patch resolved under the oracle while agent
  verification failed (false negative). Not fixed. Generated tests (T3) are a second signal here.
- Long unexplained stalls happen on this machine (gaps of 350–450 s, once 8+ min) with swap 100%
  full and `llama-server` holding ~5 GB RAM. Treat batch timing as unpredictable. Consider raising
  WSL memory in `.wslconfig` before long Phase 3 batches.
- K=3 × 3 attempts took ~21 min on one instance. T1 uses K=8 in ONE attempt; budget roughly
  20–40 min per instance for generation plus oracle grading of unique diffs. Expect the 20-instance
  pool to need two overnight runs; both scripts are resumable.
- Phase 3 branch `harness-v3` was created from `main` (= `harness-v2` + README/gitignore commits), not from
  `harness-v2` itself. CLAUDE.md is untracked on `main` by choice, so §6 updates here are local, not committed.
  `data/` is gitignored; `data/eval20.json` is force-added.
- Docker Desktop auto-updated and restarted mid-run (29.9.2 → 29.10.1, 2026-12-07); a grading call died with
  "connection aborted". `gen_pool` now waits up to 30 min for Docker + the coder endpoint before each instance.
- T1 timing on this machine: K=8 generation took ~5–7 min per instance (setup is mostly LLM-cache hits for the
  12 qwen-v1 instances) and oracle grading <10 s per diff — far below the 20–40 min estimate above.
- In both T1 acceptance instances the single correct candidate had `repro_pass=False`: django-11099's repro
  dies on setup (see above) and sympy-12481's repro asserts the wrong expected value (`[1, 0]` for an identity
  permutation). A "valid" repro is not a trustworthy pass signal; this is what T3 has to beat.
- `grade_pool` groups candidates by normalized-diff hash but grades each distinct RAW diff in a group, because
  `normalize_diff` strips indentation, which is meaningful in Python. Slightly more oracle calls than the spec.
- Pool sample 0 uses the exact Phase 2 first-attempt PATCH prompt (T=0.2), so it replays from the LLM cache when
  an earlier run made the same call. Pool token counts are uncached tokens only.
- Pausing the pool: kill the DRIVER first (`gen_pool --eval`), then the `--instance` child's process group, then
  containers labelled `patchpilot=1`. Killing only the child makes the driver record a "killed by signal 15"
  error pool and move on. Never `pkill -f` a pattern from inside a shell whose own command line contains it.
- A laptop sleep pauses the batch (2026-12-07, ~23:08 → 03:19); it resumes on wake. Subprocess timeouts use a
  monotonic clock, so sleep does not trigger them. Keep the machine awake for long runs.

## 9. Out of scope
Fine-tuning, trained verifiers/reward models, LangGraph or other agent frameworks,
Mixture-of-Agents synthesis, multi-agent debate, parallel runs, changes to oracle grading logic,
prompt tuning aimed at one model, tuning selector rules on the eval set.