# PatchPilot Phase 4 design

Read only the section for the step you are doing. The rules in `CLAUDE.md` always apply.

---

## S0. Archive, remove hints, script audit

**Hints.** SWE-bench's `hints_text` holds later discussion from the issue and can reveal the fix.
- Remove it from `prompts._issue_block` and stop filling it in `dataset.get_issue`. Keep the schema
  field, so old runs still load.
- Test: an instance with non-empty hints produces prompts that do not contain them.
- Report which past instances had non-empty hints, including `django__django-11099`.
- README, Results section: say that earlier prompts included `hints_text` when the issue had it (9 of 13
  issues in v1, 6 of 9 in the pool), and that the issues with a correct patch had none.

**Script audit.** Write `scripts/audit_repro.py`, which creates `results/repro_audit.md` from the
saved runs and pools. For each issue: id, first 300 characters of the issue, the final script, the
last 15 lines of its output on the unpatched code, and an empty `mark:` field. The human fills in
`right`, `wrong` or `no_failure`. Do not guess the marks.

**Development set.** Write `scripts/build_dev.py`, which creates `data/dev100.json`: 100 SWE-bench
Lite issues from the same five repos, seed 2027, excluding every id in `eval20.json`, every id in
any saved run, `psf__requests-2317` and `psf__requests-1963`. If fewer than 100 qualify, use all of them
and report the number.

**.gitignore.** Replace `data/` with these lines (git cannot re-include a file inside an ignored folder):
```
data/*
!data/eval20.json
!data/dev100.json
docs/PROMPTS-phase3.md
```

---

## S1. Models and smoke test (GATE)

**llama.cpp**
- Install it in WSL with CUDA from the official `ggml-org/llama.cpp` repo: a release build if a
  CUDA one exists for Linux, otherwise build from source. Do not pipe third-party install scripts
  into a shell. Record the commit or release in `CLAUDE.md` section 7.
- `scripts/llama.sh <qwen7b|ornith9b|moe35b>` starts `llama-server` on port 8080 with `--alias` set
  to that name. Check every flag against `llama-server --help` first, because names change.

| Alias | Context | GPU placement |
|---|---|---|
| `qwen7b` | 32768 | all layers |
| `ornith9b` | 49152 if at least 700 MB of VRAM stays free, else 40960, else 32768 | all layers |
| `moe35b` | 32768 | all layers, with the experts of the first N layers on the CPU (`--n-cpu-moe N`). Lower N until about 700 MB of VRAM is left |

  All three: flash attention, `q8_0` KV cache, one slot, `--jinja`, no vision file.
- `qwen7b`: reuse the Ollama file if it loads. `ollama show qwen2.5-coder:7b --modelfile` prints
  its path on the `FROM` line. Download a copy only if it does not load.

**`llm.py` changes**
- New setting `LLM_CONTEXT`. Never send a request where prompt + `max_tokens` exceeds it. Use the
  server's tokenizer endpoint for the count if it has one; otherwise keep a 10% margin.
- When `LLM_CONTEXT` is set, this budget replaces the floor and the doubling:
  - `max_tokens` = the caller's answer budget, plus `LLM_THINK_TOKENS` (default 6144) if thinking is on.
  - If it does not fit, reduce the thinking part first. If less than 2,048 is left for thinking, send
    the request with thinking off and emit `thinking_skipped`.
  - If less than 2,048 is left for the answer, raise a clear error and emit an event.
  - If a reply stops because of length, or its content is empty, retry once with thinking off and emit
    `retry_without_thinking`. Never cache a cut-off reply.
  - If the server has a flag that limits thinking to N tokens, set it to `LLM_THINK_TOKENS`.
- Thinking may arrive in a separate field (`reasoning_content`). Read it, log its length, and never mix
  it into the answer.
- `LLM_TIMEOUT_S` = 900, in the code and in `.env`. After a timeout, retry once at most. Keep the
  existing retries for connection errors and rate limits.
- `run_batch`: add `--timeout-min` (default 40, use 90 for Phase 4 runs).
- New setting `LLM_THINKING=on|off|default`, sent as `chat_template_kwargs.enable_thinking`. The
  Ornith model card does not document an off switch, so test whether it has any effect and report.
- Add the thinking mode and `LLM_CONTEXT` to the cache key. Existing cache entries must stay valid
  when neither is set.
- If a reply contains `<think>...</think>` in its content, remove it before parsing.
- Record in the `llm_call` event: thinking tokens if known, finish reason, tokens per second.

**Smoke test.** For each model: 3 short completions, one `complete_json`, and one real saved PATCH
prompt. Report load time, VRAM, RAM, tokens per second for prompt and output, and truncations.
- `ornith9b`: thinking on and off, with Docker running.
- `moe35b`: with Docker stopped. If it swaps heavily or generates fewer than 4 tokens per second,
  report that and do not try to work around it.

**GATE.**

---

## S2. Failure labels and baselines (GATE)

Save the exact message list of every PATCH call to `runs/<run_id>/prompts/patch_<n>.json`.
Also save every state's input and output to `runs/<run_id>/states/`. This is future training data.

**`run_batch`:** add `--ids-file` (for `data/eval20.json`). Without it, behaviour does not change.

**`scripts/label_failures.py`** (offline; reads gold data after the run). One label per issue, the
first that applies:

| Label | Meaning |
|---|---|
| `resolved` | official grading passes |
| `wrong_file` | no gold file among the candidate files |
| `code_not_shown` | a gold file was found, but some lines to edit are missing from the PATCH prompt |
| `not_applied` | the lines were shown, but no attempt applied cleanly |
| `wrong_fix` | a patch applied, but grading fails |

Also record: script valid or not, agent-verified (old rule), script or tests rejected a correct patch,
script passed a wrong patch, PATCH prompt tokens, wall time. Result labels do not exist until D2.

To find the lines to edit: split each gold hunk into groups of changed lines. For a group with
removed lines, those lines must appear in the prompt. For a pure insertion, the nearest non-blank
line above it must appear, or the line below if the insertion starts the file. Compare with trailing
spaces removed, and require the file path in the prompt too. Put this logic in `scripts/gold_lines.py`,
so D1 can reuse it. Test it on removed lines, a pure insertion, and a hunk with two separate changes.

Tests: one fake run per label, plus a check that nothing under `agent/` except `oracle.py` imports
this script.

**Baselines on `eval20`:** B1 = `qwen7b`, B2 = `ornith9b` with the thinking mode the human chose.
Same flags (`CLAUDE.md` section 4). Report one table: labels per model, and both models side by side
per issue.

**GATE.**

---

## S3. Same-prompt patch test (GATE)

**Skipped (2026-12-30).** `moe35b` failed its final check: Windows fell to 558 MB of free RAM while generating, and the
rule was 1,536 MB. VS Code and Docker had been opened during the check, and that is the reason it stays dropped: a model
that struggles as soon as they open is not practical here. `ornith9b` with thinking off and text edits writes the patches. The rest of
this section is kept as the record of what was planned.

Question: is the MoE really better at writing patches? Everything except the patching model stays
the same.

**Before generating with `moe35b`: one final check.** In S1b it passed on speed (at least 35 tokens/s) but Windows
fell to 0.7 and 1.0 GB of free RAM. WSL had 11 GB at the time instead of 9, and VS Code was open, so that did not
settle it. Run `scripts/check_moe.sh` once, from a plain terminal, with WSL at 9 GB, Docker off, VS Code closed and
direct I/O on. The script refuses to start if a condition is not met. It records speed, WSL swap and free Windows
RAM, and prints PASS or FAIL. The rule is unchanged: above 8 tokens/s in every 3-second window, and at least 1.5 GB
of Windows RAM free while generating. Loading and the 15 seconds after it are recorded but not judged.
- PASS: S3 compares `moe35b` with `ornith9b`. Generate with the settings the check used (`LLAMA_LOAD=dio`, `LLAMA_NCMOE=22`)
  under the same conditions.
- FAIL: `moe35b` is dropped for good and S3 is skipped. No more retries.

`scripts/replay_patch.py` has two separate phases, because the MoE and Docker do not fit in memory
together:
1. `generate --model <alias>`: for each `eval20` issue, take the attempt-1 PATCH prompt saved in B2
   and send it 4 times (`sample_idx` 0 to 3) with the sampling below. Save the raw replies.
   **Needs no Docker.** Run it from a plain terminal with VS Code closed, not from a Claude Code session. Save
   each reply as soon as it is complete, so a stopped run continues where it left off.
2. `grade`: apply each reply, remove duplicate diffs, grade with the oracle. **Needs no model.**

Both phases are resumable. Run `generate` for the three rows below. `qwen7b` is not in S3: it solved 0/20 in S2.

**Sampling, fixed in S1b.** Each model uses its own recommended settings, the same for all 4 samples.

| Model | Temperature | top_p | top_k | Thinking | Edit format |
|---|---|---|---|---|---|
| `ornith9b` | 0.6 | 0.95 | 20 | off | `text` |
| `ornith9b` | 0.6 | 0.95 | 20 | off | `tool` |
| `moe35b` | 1.0 | 0.95 | 20 | off | `text` |

The `moe35b` values are the ones stored in its model file. Set all of them with `LLM_SAMPLING`, which
overrides the temperature the caller asks for. For the `tool` row, use the same saved prompt and exchange only the
format instructions, as in S1b.

Report per row: issues solved by sample 0, issues solved by any of 4, clean-apply rate,
truncations, seconds per reply. Report separately the issues where the lines to edit were visible
in the prompt, because no model can fix code it was not shown.

**Decision rule, fixed now:** use `moe35b` for WRITE only if it passed the check, solves at least 3 more issues
than the better `ornith9b` row (any of 4) and averages under 10 minutes per reply. Otherwise use `ornith9b` everywhere.

**GATE.**

---

## D1. Retrieval v2 (`HARNESS_RETRIEVAL=v2`)

Losses in v1: BM25 sees only paths and symbol names; only the first 1,000 characters of a chunk are
embedded; module constants and class attributes after the first method are in no chunk.

1. **Full coverage.** Every non-blank line of a non-test `.py` file belongs to a chunk. Add a
   `module` chunk for leftover top-level lines and a `class` chunk for leftover class-body lines.
   Test this on a real repo.
2. **Search bodies.** BM25 over whole chunks: path, symbol, body. Split identifiers on `_` and on
   case changes, and keep the original too.
3. **Embed whole chunks.** Split long chunks into overlapping windows of up to 1,000 characters. A
   chunk's score is its best window. Always return the whole function, never a window.
4. **Combine.** Embed only the top 200 BM25 chunks, then merge the two rankings with reciprocal rank
   fusion (k = 60).
5. Files and lines named in an issue traceback go first.
6. PLAN runs after retrieval and sees the retrieved code. The search query uses only the issue text and
   the identifiers in it, not the plan's search terms. With `v1`, the old order stays.
7. Symbol maps are cached by issue id only. Add the retrieval version to the cache key, so `v2` never
   loads `v1` data.

Fill the prompt up to a fixed budget of 6,000 tokens (`RETRIEVAL_TOKENS`), best chunks first. A chunk that does not fit is
skipped and the next one is tried.

**Settings chosen on the tuning half:** BM25 with k1 = 2.0 and b = 0.9; every issue word counts once, a word of the title three
times; path and symbol words of a chunk count three times; the embedding query is the first 2,000 characters of the issue;
up to 3 innermost traceback frames go first; any other chunk that needs more than a third of the budget is left out.

**Offline test, no Docker, no patches.** `scripts/eval_retrieval.py`, with the repos checked out at each base commit in
`cache/dev_repos`.

**Two halves.** The seed 2027 order of `dev100` (the one D2 and D2b drew from, `scripts/pick_dev15.py`): the first 50 issues
are for tuning, the last 50 for the check. 34 of the 39 issues read closely before are in the tuning half, 5 in the check
half. The check half is run and looked at once, after the code is frozen and committed.

**Three versions, all at 6,000 tokens** (counted as 3.5 characters per token, headers included; real prompts have 3.7 to 4.3):

| Version | What it does |
|---|---|
| `v1-nollm` | v1 without its LLM steps: BM25 files and embedding rank, with only the issue text as the query |
| `v1-full` | v1 as it runs today, with ornith9b: PLAN, file pick, embedding rank, exploration |
| `v2` | this section; no LLM call |

v1 has no budget of 6,000 tokens of its own. Its chunks are packed into it, and the rest is filled with the next best chunks
of its candidate files. The way of packing (whole small files first or not, chunks that exploration asked for first or last)
is the one that gives v1 its best result on the tuning half: small files whole first, explored chunks last, 5 files.

**Scores, per issue.** Only `.py` files that the gold patch changes count; new files need nothing. Lines are compared by
file and line number, not by text.
- Gold file found: every changed file has at least one line in the prompt.
- Gold function found: every changed function has at least one line in the prompt. Issues whose patch changes no existing
  function are left out of this count.
- All lines to edit visible: every line that the patch removes, and for a pure insertion the nearest non-blank line above.

**Rule, fixed before any run:** accept `v2` if, on the 50 check issues, all lines to edit are visible on at least 4 more issues
than with `v1-full`. **GATE.**

**Result:** 33 of 50 with `v2`, 32 with `v1-full`: +1, so `v2` is not accepted and stays off. See `results/d1/report.md`.

**Also report:** the issues that `v2` loses and `v1-full` had, the time per issue, and, for information only, what the real
v1 prompt shows today without the 6,000-token limit (up to 60,000 characters).


---

## D1b. Prompt budget (`HARNESS_FILL`, with `HARNESS_RETRIEVAL=v1`)

After D1: the old v1 prompt is seldom full (about 3,700 tokens at the median), and v1 and `v2` miss different issues.

| | `HARNESS_FILL` | The prompt shows |
|---|---|---|
| (a) | `0` | v1 as it is today |
| (b) | `v1` | the same results in v1's order (small files whole, best chunks, explored chunks), then the next best chunks of its first 5 candidate files, up to 6,000 tokens (`RETRIEVAL_TOKENS`) |
| (c) | `merge` | what (b) shows, what `v2` shows in 6,000 tokens, then the rest of both rankings in turn, up to 12,000 tokens. No line twice |

The code is `agent/localize/fill.py`; the test scores the pipeline's own code. `merge` runs both retrievals. PLAN stays first, as in v1.

**Test.** `data/dev_extra.json` holds the 94 eligible issues that `dev100` did not use. 50 of them, drawn with seed 2027, are
for this test; the other 44 stay unused. One run on committed code, full v1 with ornith9b, scores as in D1. No Docker, no patches.

**Rule, fixed before the run:** choose (b) if it shows all lines to edit on at least 3 more issues than (a). Choose (c) if it
shows them on at least 4 more than (b). Otherwise keep the simpler one.

For information only: v1 alone filled to 12,000 tokens, which shows how much of (c) comes from the larger budget.

**Result:** (a) 37, (b) 36, (c) 42 of 50, so `HARNESS_FILL=merge` for new runs (the default in code stays `0`). v1 alone at
12,000 tokens had 43, so on these issues the gain came from the budget, not from `v2`. See `results/d1b/report.md`.

---

### P0 against P1: does the larger prompt lead to more correct patches? (human decision, 2026-12-30)

**Result:** P0 resolved 9 of 40, P1 6 of 40, so new runs use `HARNESS_FILL=0`. This replaces the choice of D1b. See
`results/p0p1/notes.md`.

D1b only measured which lines the prompt shows. This test measures patches. Two full pipeline runs with ornith9b and
`HARNESS_SCRIPT_VETO=0`, everything else as in B2: **P0** with `HARNESS_FILL=0`, **P1** with `HARNESS_FILL=merge`.

- **Issues:** 40 drawn with seed 2027 from the 55 gold-checked issues of the D2, D2b and D3 test sets (`data/dev40.json`). The other
  15 (`for_d4` in that file) are kept for developing D4.
- **Order:** P0 and then P1 on each issue before the next one, so a partial run is still a fair comparison. Both use the same
  cached PLAN and LOCALIZE replies.
- **Rule, fixed before the run:** keep `merge` if P1 resolves at least as many issues as P0 by official grading. Otherwise new
  runs go back to `0`.
- Runner: `scripts/run_fill_pairs.sh`. Report: `scripts/compare_fill.py`, to `results/p0p1/`.

---

## D2. Flipped reproduction (`HARNESS_REPRO=flip`)

Writing a script that fails on purpose is hard for a small model. Ask it to demonstrate the bug, and
let code do the flip.

**The model returns** two code parts and three fields:
- `SETUP`: imports, settings and anything else needed before the bug (for Django,
  `settings.configure()` and `django.setup()`)
- `BODY`: the code that shows the bug. It ends by setting a variable `got`, and marks its main input as
  `INPUT = <literal>  # INPUT` when the bug depends on a simple value
- `BUGGY`: the literal that `got` equals today
- `EXPECTED`: the literal it should equal after a fix
- `QUOTE`: the exact sentence in the issue that supports `EXPECTED`

If the bug is an exception, the body catches it and stores its type name in `got`.

**Code builds two scripts** from SETUP + BODY by adding one last line:
```python
assert got == BUGGY, repr(got)     # CHECK   -> passing script
assert got == EXPECTED, repr(got)  # CHECK   -> flipped script
```

Example (django-11099), already tested on a copy of that validator: `INPUT = 'aadil\n'`, `BUGGY = "accepted"`,
`EXPECTED = "rejected"`. The passing script passes on the buggy code, the flipped one fails, and the
flipped one passes after the real fix.

**Checks, in order**
1. `BUGGY != EXPECTED`, and both parse as Python literals.
2. The passing script exits 0 on the base commit.
3. The flipped script fails with `AssertionError` on the CHECK line, not anywhere else.
4. At least one non-test repo function was called while BODY ran. Calls during SETUP do not count, and
   neither does code that runs because of an import inside BODY.
5. `QUOTE` appears in the issue text, ignoring whitespace differences.
6. In a separate call, give the model the issue, `SETUP` and `BODY`, but not `BUGGY`, `EXPECTED` or
   `QUOTE`, and ask what `got` should equal after a correct fix. The answer must equal `EXPECTED`.
   Record both answers.

| Grade | When | Effect |
|---|---|---|
| STRONG | 1 to 6 pass | can reject patches (only with `HARNESS_SCRIPT_VETO=1`), starts TRACE |
| WEAK | 1 to 4 pass, and exactly one of 5 and 6 fails | shown in prompts as a hint; cannot reject a patch |
| NONE | otherwise (including when 5 and 6 both fail), after 2 rewrites | fallback route |

If only 5 fails, the remaining rewrites are used too, because code can verify a quote; the best grade counts. If only 6
fails, stop: trying until the second reading agrees would make it worthless.

**If the script never ran a function that retrieval picked,** trust the script: add the functions it
did run to the candidates and emit `retrieval_mismatch`.

**Fallback route (NONE or WEAK):** no TRACE; patch from retrieval; check with existing tests; label
`low_confidence`. Record how often this happens.

**REFLECT, only when `HARNESS_REPRO=flip`:** it may not turn a failing test into a pass and may not
rewrite the script. Its opinion is stored for the reviewer. With `v1`, REFLECT stays exactly as it is.

**Test files that cannot run:** a related test file must have a test that passes on the unpatched code. If not, it is dropped,
the next related file is taken, and the reviewer sees which files were dropped and why. If none is left, `checks_run` says
`none_can_run`, and the label is the same as without related tests. This holds for every mode.

**Result labels:** add `result_label` and `checks_run` to `RunState`, set by code as in `CLAUDE.md`
section 3, and show them in the dashboard. "No related tests found" is its own state, not a pass. For `needs_review`,
store the newly failing tests and show them with their output: the reviewer decides whether they expect the old
behaviour (sympy-12481 in S2) or the patch broke something (django-12184 in S2).

**Final patch:** the attempt with the best label, not the last one. Order: `verified`, `needs_review`,
`low_confidence`, `failed`. On a tie, take the later attempt, except between two `needs_review` attempts: fewest newly
failing tests, then the earlier attempt. Test every pair of labels, and the ties. This applies with `flip`; `v1` keeps
its own choice.

**When to stop:** at `verified` or `low_confidence` (another attempt would have nothing new to work from). After a first
`needs_review`, make one more attempt that sees the newly failing tests, then stop, whatever its label. Never more
than `MAX_ATTEMPTS` in total.

**Test on 15 `dev100` issues**, chosen by seed 2027. Run the oracle gold check on them first and replace
any that fail. Report STRONG, WEAK and NONE counts for `v1`
and `flip`. Then, offline only, run each script against the gold patch: a good script fails before
it and passes after it. Report how many STRONG scripts are good.

An "accepted" script is one that may reject a patch: for `v1` a script our old check accepted, for `flip` only a STRONG
one. WEAK scripts are checked and reported separately and never count as accepted.

**Rule, fixed before the runs:** `flip` is accepted if it gives more good scripts than `v1`, and at least 3 in 4 STRONG
scripts are good. Prompts may be tuned only on `dev100` issues outside these 15. **GATE.**

---

## D2b. Flipped reproduction, second and last version (`HARNESS_REPRO=flip`)

D2 gave no STRONG script on its 15 issues. Of 32 failures of check 2, 19 were crashes and 13 a wrong guess of `got`.
Causes of the 19 crashes: wrong use of the API 11, project setup 6, wrong import 1, missing table 1. D2b replaces how the
script is written. Checks, grades, labels, the retry rule for checks 5 and 6 and everything after REPRODUCE stay as in D2.

**A. SETUP comes from our code, for Django only.** The model writes only BODY, with its own imports. The Django starter
runs before BODY. It configures settings and an in-memory database, registers `demo` as a real app, makes `demo` the
default app of models defined in the script, and offers `create_tables()`, which creates the tables of all models. It
must work on every Django version in the images and holds only general knowledge of Django. Other repos get no starter.
A second `settings.configure()` in BODY only changes settings, apart from the apps and the database.
Calls made inside `create_tables()` are setup and do not count for check 4.

**B. Observe first.**
1. WRITE: the model writes BODY, which sets `got`.
2. RUN: code runs it on the buggy code and reads the real `got`, or the exception.
3. JUDGE, a separate call: it sees the issue, BODY and what happened, and answers whether this is the bug from the
   issue, what EXPECTED is, and which QUOTE supports it.
4. BUGGY is the observed value. If the bug is an uncaught exception, code wraps BODY so that `got` becomes the name of
   the exception type, or `'no error'` if BODY runs to its end. EXPECTED is then `'no error'`, or the name of the
   exception that should be raised instead.

Code sends these back to WRITE without asking JUDGE: `got` is missing or no plain literal, or BODY fails with a
`SyntaxError` or `NameError` of its own. If `got` is no plain literal or contains a memory address,
code first adds lines that turn it into text: like `str(got)`, but without addresses and with sets and dicts in sorted
order, so that the text is the same in every run. Scripts of `flip` run with a fixed hash seed for the same reason.

An exception counts as the bug only if the issue names its type or quotes its message. Code checks this (part of check
7), because the second reading cannot: `'no error'` is a plausible answer for every crash.

**C. More to work from.** WRITE also sees the code blocks of the issue and one short existing test that uses a function
or class retrieval picked. The test is found by code, in the repo at the base commit. No fitting test: leave it out.

**D. Help after a crash.** WRITE gets the traceback and the failing line. Code also looks up the repo function or class
called on that line and adds its signature, the first lines of its docstring and one real use from the repo, up to 400
tokens. If a name could not be imported or is not defined, code adds the line with which the repo imports it instead. If
it is not found, or not clearly one definition, leave it out. No extra model call. At most 3 rewrites per
issue, for all reasons together. If only the answer of JUDGE is unusable (a part is missing, EXPECTED is no literal, or
only check 5 fails), JUDGE is asked again about the same BODY, and this counts as a rewrite.

**Check 7** is new: JUDGE says that what happened is the bug from the issue. Check 2 now also covers crashes that are not
the bug.

**Before using the model,** test the starter in a real container of every Django version in `dev100` images we have.

**Development** uses only dev issues that were read before: the 15 of D2, the 5 of its pilot and the 10 of S1b.

**Test, once:** the next 15 issues in the seed 2027 order of `dev100` that were not used before (`data/dev15b.json`), gold
check first. Nothing changes after it starts. `v1` runs on the same issues.

**Rule, fixed before the runs:** accept `flip` if at least 4 of the 15 issues get a good STRONG script, at least 3 in 4
STRONG scripts are good, and it gives more good accepted scripts than `v1` on the same 15 issues. If it misses this, `flip`
stays off and D1 is next. **GATE.**

**Report** the tables of D2, in total and per repo. One extra measurement, offline, that changes nothing: for each issue
and for both modes, did the final script call a function that the gold patch changes, on the buggy code? Imports and
setup (the starter, `settings.configure()`, `django.setup()`, `create_tables()`) do not count. The final script is the
accepted or WEAK one, otherwise the last try. List which of them failed, or gave the wrong result, because of the real bug.

---

## Scripts as a hint only (`HARNESS_SCRIPT_VETO=0`)

Decided by the human on 2026-12-30: first for `v1` scripts, before the D2b test was scored, then after it for `flip` too.
No script can judge patches well enough.

**Why, `v1`.** Accepted scripts on dev issues. A script that is not good fails with the gold patch too, so it would have
rejected a correct patch.

| Dev issues | Issues | Accepted | Good |
|---|---|---|---|
| D2 pilot (tuned `flip` only; the `v1` prompt did not change) | 5 | 4 | 3 |
| D2 test | 15 | 9 | 0 |
| D2b test | 15 | 13 | 2 |
| **Total** | 35 | 26 | 5 |

**Why, `flip`.** It missed its rule twice: no STRONG script on the 15 issues of D2, and 2 good STRONG scripts on the 15 of
D2b, where 4 were needed.

**Rule for `v1`, fixed before the D2b test was scored:** scripts stay hint-only unless at least 3 in 4 accepted scripts are
good over all these dev issues. Result: 5 of 26.

| Value | Meaning |
|---|---|
| `1` (default) | The old behaviour: an accepted script must pass after the patch |
| `0` (run scripts for new runs) | No script, `v1` or `flip`, can accept or reject a patch or give the label `verified`. It is only shown, and the existing tests decide |

The default in code stays `1`, so that all flags off is still the old pipeline. `run_config` records the value.
`scripts/run_baselines.sh` stays at `1`, because it makes B1 and B2.

With `0`:
- REPRODUCE runs as before. Then code moves an accepted script to `hint_script` and empties `repro_script`, so nothing
  that judges a patch can find one.
- PATCH shows the script as unverified: for `v1` the script and its failure on the current code, for `flip` (STRONG or
  WEAK) the program, today's value and the probable value. The words "must pass after your fix" do not appear.
- The script is not run after a patch. It has no part in whether an attempt is accepted, in the choice of the best
  attempt, in the history for the next attempt, in REFLECT, or in any rewrite of the script.
- `v1`: an attempt is accepted if it applies and no existing test newly fails. If no related test is found, nothing can
  accept it: the agent uses its remaining attempts and submits the best one, as it does without a script.
- `flip`: the only labels left are `low_confidence` and `failed`. `needs_review` also needs a script that passes, so a patch
  that makes an existing test newly fail is `failed`, even if that test expects the old behaviour.
- `verification_mode` is always `regression_only`, and the dashboard calls the script an unverified hint.
- `HARNESS_SBFL=1` still traces an accepted script, because that only adds code to the prompt.

**Comparisons:** B1 and B2 ran with `1`. A new run with `0` differs from them in this too, so say so wherever they are
compared.

---

## D3. Trace walk (`HARNESS_TRACE=1`, STRONG and WEAK `flip` scripts)

D3 comes right after D1. The walk starts from a STRONG or WEAK `flip` script. Its result is used only to raise functions in
the ranking and to add hints to prompts. It never accepts or rejects a patch, and never removes a function.

**Why WEAK scripts too.** On the 15 issues of the D2b test, the final script showed the real bug (its result changes with the
gold patch) in 2 of 3 STRONG, 5 of 5 WEAK and 1 of 7 NONE cases. A WEAK script often shows the bug and is only wrong about
the right value, which the walk does not need. NONE scripts are not used.

Start at the CHECK line of the flipped script and walk back through the code that produced `got`.

**Recorder** (runs in the container: Python 3.6, standard library, `sys.settrace`)
- Run SETUP untraced, then BODY traced, in the same namespace. Compile them so that line numbers match
  the script file.
- While an import is running (a `<module>` frame is on the stack), record nothing.
- Trace only non-test files under `/testbed`, plus the script itself.
- For each call: an id, function, file, caller id, caller line, arguments, return line.
- For each executed line: a step number, and which local variables changed since the previous line.
- For methods, also compare `vars(self)` between lines, one level deep. For lists, dicts and sets,
  record length changes and mark them `approximate`.
- **Never call the program's own code while recording.** No `repr()` or attribute access on
  arbitrary objects, because that can change behaviour (Django lazy objects). Store values only for
  exact built-in types: `int`, `float`, `bool`, `None`, `str`, `bytes`, cut to 80 characters. For
  everything else store the type name.
- First do a counting run. Up to 300,000 line events: record everything. Above that: record values only
  for calls that were still open at the failure, for functions in files that retrieval picked, and for
  the last 100,000 events. Mark the trace `partial`. Stop any run after 120 seconds.
- Report the event counts for the D2 and D2b test issues before building the walker.

**Walker** (runs on the host with `ast` over `cache/repos/<id>`)
1. Take the names read on the current line.
2. For each, find the last line that set it before this step. That is one step back.
3. An argument leads to the matching expression in the caller. A call result leads to the callee's
   return line. A `self.x` leads to the last recorded change of `x` on that object.
4. The condition of an enclosing `if`, `for` or `while` counts as two steps back.
5. Mark each (call, line, name) as visited, so the walk is linear in the trace and cannot loop.
   Stop at 20,000 visits.

**Output**
- Functions ranked by distance from the failure, and a value trail of at most 8 lines, such as:
  `a: 5 (f1) -> 2000 (f2) -> 2001 (f6) -> fails in f8`
- The top 10 functions get a higher retrieval rank, and the value trail goes into the prompt as a hint. **Never remove a function for being off the
  path:** bugs caused by missing code are never on it.

**Unit test from the original sketch.** `f1` returns `a=5, b=1`. `f3`, `f4` and `f5` feed only `b`.
`f2` wrongly multiplies `a` by 400. `f6` returns `a + 1` and `f7` returns `b * 2`. `f8` raises if
`a > 1000`. The path must be exactly `f8, f6, f2, f1` (plus the caller); `f3, f4, f5, f7` must be
absent. Add tests for: `self.x` set in another method, a list changed in place, recursion, a trace
that hits the limit, and an object whose `__repr__` raises.

**Test on the STRONG and WEAK issues from D2 and D2b,** reported separately: how often a gold function is in the top 5
and top 10, against
the most-called functions (what `HARNESS_SBFL` uses today) and against retrieval alone.

### D3 offline test (human decision, 2026-12-30)

**Result: not accepted** (top 5 on 25 issues: (a) 16, (b) 11, (c) 17, (d) 17). See `results/d3/notes.md`. The human accepted
this (2026-12-30): the walk is not used for ranking. The recorder and the walker stay, because D4 will test value trails as a hint.

No patches and no change to the live pipeline. Code: `agent/localize/record.py`, `agent/localize/walk.py`, scoring in
`scripts/eval_walk.py`. New runs use `HARNESS_FILL=merge` and `HARNESS_SCRIPT_VETO=0`.

- **Development:** the saved STRONG and WEAK `flip` scripts of the D2b practice issues and the D2 test (29 scripts, 15 issues).
- **Final check, once, on frozen code:** the 8 STRONG and WEAK scripts of the D2b test, plus new `flip` scripts for 25 of the 50
  issues of the prompt budget test (`data/dev25.json`, seed 2027, gold check first), of which only STRONG and WEAK count.
- **Four rankings** of functions: (a) retrieval alone, (b) the walk alone, (c) retrieval with the walk's functions raised,
  (d) the same with the most-called functions, as a control. An issue whose gold patch changes no existing function is left
  out. With several changed functions, the best rank counts.
- **Rule, fixed before any result:** accept the walk if (c) has the right function in the top 5 on at least 3 more issues than
  (a), loses it on at most 1, and does better than (d).

**Choices that the spec left open, made on the development scripts**
- `merge` has no single order of functions. (a) takes the function lists of v1 and v2 in turn: the best of three orders on 81
  issues of `dev100` (without the 15 issues of the D2b test). A function inside another one counts as the outer one.
- (c) and (d) use the same formula: 1 / (5 + rank in retrieval) + 0.5 / (5 + rank among the 10 raised functions). (d) orders the
  most-called functions as `HARNESS_SBFL` does: those in candidate files first.
- Walk costs: 1 for a value or for the line that made the call, 2 for a condition or for a call that is not written as one
  (operator, property), 4 for where an object came from (receiver, constructor). Without the last one, class building and
  constructors filled the first places.
- An exception starts where it was raised, found through its traceback. If the script sets `got` to a fixed text such as
  `'no error'`, the walk goes on with the statement that ran before it.

---

## D4. Patch in steps (`HARNESS_PATCH=steps`)

Revised by the human on 2026-12-31, after the P0/P1 result. Changed against the first version: scripts never judge a patch,
WRITE returns a whole function, and WRITE no longer sees the retrieved code or the plan.

Needs `HARNESS_SAMPLES=1` and `HARNESS_EDIT_FORMAT=text`; code refuses other combinations. New runs also use `HARNESS_FILL=0`
and `HARNESS_SCRIPT_VETO=0`.

| State | Sees | Returns | Code checks |
|---|---|---|---|
| DIAGNOSE | the normal patch prompt (issue, plan, retrieved code, script as an unverified hint), the value trail, earlier rounds | JSON: `cause`, `file`, `symbol`, `reason`, `need` (up to 3 names) | valid JSON, the file exists and is no test, the symbol is in it |
| LOOK UP | no model call | code for each name in `need`, the overridden parent method, up to 3 callers | at most 3,000 tokens |
| WRITE | only the issue, the diagnosis, the named function in full, the looked-up code, the script as an unverified hint, the value trail | the whole new function, or text edits | see "Edit format" |
| RUN | no model call | nothing | the patch makes no related existing test newly fail, as in `v1` |

- **Rounds.** If RUN fails, or a state fails twice, go back to DIAGNOSE with the earlier diagnoses, the patches and the failure
  output, and ask for a different or a corrected cause. At most 3 rounds (`MAX_ATTEMPTS`, never more than 3).
- **Redo.** If a check of DIAGNOSE or WRITE fails, redo only that state, once, with the reason.
- **Limit.** 12 model calls per issue in these states, counted by code. 3 rounds with every redo use exactly 12.
- **RUN is unchanged.** Same related tests and same comparison as with `HARNESS_PATCH=v1`. In particular, with `v1` scripts a
  patch without any related test file is not accepted. REFLECT is not called; DIAGNOSE does its job. One consequence: with
  `v1` scripts REFLECT can accept a patch although old tests newly fail, if it says they all expect the old behaviour.
  Nothing does that with `steps`.
- **"Did `got` change" is not used.** It missed its rule in step 1 (`results/d4/signal.md`), so nothing goes back to
  DIAGNOSE because of it.

**Edit format**
- `symbol` names a function or method: the model returns its whole new version in one code block and code swaps it in.
  Decorators that the reply leaves out are kept. Code corrects the indentation.
- `symbol` is empty or names a class, so the fix belongs outside a function: WRITE sees the class or the module-level
  code and returns the current text edits (SEARCH/REPLACE).
- Text edits also when the function is too long to be written again (over 5,000 tokens) or when its name has more than one
  definition in the same place (property and setter).
- Checks for a function: a code block with exactly that function (of several versions the last new one counts), no placeholder such as `# ... rest unchanged`, it
  compiles in the container, it differs from the current code, and it is not the patch of an earlier round.
- Checks for text edits: they apply and compile, and they touch the diagnosed class or file. If they still miss it after the redo,
  keep them and emit `edit_off_diagnosis`.
- Known limit: one function per round. A fix that needs two functions or a new import at the top of the file can only be made
  with text edits, or with an import inside the function.

**LOOK UP**
- A name in `need` is searched in the candidate files first, then in the whole repo without tests. Names that are not found are
  reported as an event.
- Parent method: the nearest base class that defines the same method, found by class name.
- Callers are matched by name, functions that ran in the trace first, then the same file, then candidate files. Skip them for
  names with two leading underscores and for names called from more than 20 functions: such matches are mostly unrelated.
- Order when the budget is short: `need`, parent method, callers.

**Value trail** (`HARNESS_TRACE=1`, needs `HARNESS_PATCH=steps` and `HARNESS_REPRO=flip`)
- After REPRODUCE, if there is a STRONG or WEAK script: record it, walk it (D3), and show the trail to DIAGNOSE and WRITE,
  labelled as a hint. The ranking stays as it is (D3 was not accepted).
- Steps in `__hash__` and texts with a memory address are not readable and are left out. If nothing but `None` is left, the trail
  is skipped, with an event.
- A diagnosis that is not among the functions that ran is allowed. Emit `diagnosis_off_path`.
- If recording fails or takes too long, go on without a trail.

**PLAN.** With `steps`, if PLAN's JSON is still invalid after the repair call, go on without a plan: prompts leave the plan
out, and retrieval uses the issue title and the names in the issue. Emit `plan_failed`. With `HARNESS_PATCH=v1` the
issue still ends there, so that all flags off stays the old pipeline.

**Status values:** `tracing`, `diagnosing` and `writing` are added to `RunState.status` and the dashboard. The dashboard shows a status
it does not know as plain text.

**Development, on the 15 `for_d4` issues of `data/dev40.json` only.** ornith9b, one run per issue and setting:

| Run | Patch | Script | Trail |
|---|---|---|---|
| A, the current pipeline | `v1` | `v1` | no |
| B | `steps` | `v1` | no |
| C | `steps` | `flip` | no |
| D | `steps` | `flip` | `HARNESS_TRACE=1` |

A against B shows what the steps change. C against D shows what the trail changes, because a trail needs a `flip` script. Without
a readable trail D is the same as C. Report resolved, labels, model calls and time. **These are practice numbers:** prompts and code may
change because of these issues, so they are no evidence. Then freeze, commit and stop. The final check comes later, on
other issues, with a rule fixed before it. Never use `eval20` here.

Not tested here: `text` against `tool` edits, which the first version of this section planned.

**Result (2026-12-31), practice numbers:** A 5/15, B 3/15, C 3/15, D 3/15 officially resolved. `steps` stays off and gets no final check
(human decision). See `results/d4/notes.md`.

---

## D5. Before/after check (`HARNESS_BEHAVIOR=1`, needs an `# INPUT` line)

A lazy patch can pass the script by handling only the issue's own example.

- Code generates about 10 variants of `INPUT`, with no model call.
  - Strings: drop the last character, repeat it, reverse, upper case, replace letters with `z`, add a
    space, swap the last character for a tab, first and last character only, empty string.
  - Numbers: 0, negative, plus and minus 1, times 10. Lists and tuples: empty, drop one, repeat one.
- Run the body for each variant before and after the patch, and record `got` or the exception type.
- Show the table to the reviewer. Flag `only_example_changed` if at least 5 variants ran and the
  original input is the only one whose result changed.
- This is information, never a pass or fail: the issue does not say what the variants should do.

**Test:** on the django-11099 validator, the real fix (`\Z` instead of `$`) must change several
variants, and a patch that special-cases `'aadil\n'` must be flagged.

---

## D6. Final comparison and README

Run `eval20` once per row, adding one part at a time, with `ornith9b` (thinking off, text edits; S3 was skipped):
B2 (all off: 4/20 official, 3 hold up, because the django-12184 patch drops the first positional URL argument and
official grading does not test that), + D2, + D1, + D3, + D4 and D5.

Report per row: resolved, failure labels, result labels, correct but rejected, mean time. State that
20 issues is too few for small differences to mean anything, and list every post hoc change.

README: new diagram, this table, the limits, and the "Ideas behind" and "Methods used" parts of
`docs/REFERENCES.md`. Cite only papers marked `read`.

---

## A1. A shell agent instead of the pipeline (human decision, 2026-12-31)

Question: does ornith9b do better as an agent with a shell than in our fixed pipeline? This is an experiment outside the pipeline;
nothing under `agent/` changes. The agent is mini-SWE-agent v3.1.0 (commit eea7bc9f), unchanged, in its own virtual environment in
`~/tools/mini-swe-agent`. Our files are in `scripts/a1/`: `a1.yaml` (its own SWE-bench settings with our limits), `run_agent.py` (runs one
issue, collects the patch), `hide_history.sh`, `export_tasks.py`.

- **Model.** ornith9b on llama-server, 49,152 tokens of context, temperature 0.6, top_p 0.95, top_k 20, native tool calls, one
  command per reply.
- **Limits.** 60 steps (model calls, summaries included) and 40 minutes per issue, 60 s per command, 8,192 tokens per reply. Command
  output over 8,000 characters is cut in the middle. At 70% of the context the agent writes a summary, which replaces the earlier messages.
- **Integrity.** The agent process reads only a file with issue text and image name. The container has no network. Its git history is
  one commit; pip's cache is deleted.
- **The patch.** What the agent submits, if it applies to the original code. Otherwise (limit, error, broken patch) whatever
  change exists: all changes to existing files, and new Python files in a package that is not a test directory.
- **Infrastructure.** If the model server or Docker fails, nothing is recorded and the issue runs again.

**Thinking on or off.** Two of the 15 `for_d4` issues, django-11133 and sympy-13043, once with each mode. Fixed before the first run: take
the mode in which more of the two issues end with a submitted patch that applies, within the limits. On a tie take the one with less
time. The official grade plays no part.
**Result: off** (`results/a1/trial.md`). Settings frozen before the 15 issues.

**Decision rule, fixed by the human before any run.** All 15 `for_d4` issues, one run each, graded officially, next to the current
pipeline's 5/15. 8 or more: the agent becomes the new direction. 6 or 7: repeat on the 40 P0/P1 issues, where the pipeline got 9. 5 or
fewer: the agent is not better on this hardware. Report also steps, time, limits hit, whether the bug was reproduced before
the first edit, and the three most common ways it failed.

**Result (2026-12-31): 3 of 15 against 5 of 15.** By the rule the agent is not better on this hardware. See `results/a1/notes.md`.

---

## A2. The same pipeline with a much stronger model (human decision, 2026-12-31)

Question: is the model the limit? A diagnostic experiment, not a new direction.

- **Pipeline.** The code and all `HARNESS_*` settings of setting A in `scripts/run_d4.sh` (the 5/15 run, `results/d4-base-a`). Nothing under
  `agent/` changes. The same 15 `for_d4` issues, one run each, official grading.
- **Model.** `gemini-helium` for both roles. On 2026-12-31 Google's price page lists it as "Free of charge" for input and output on
  the free tier; Pro, Carbon and Neon are paid only. It is the newest free model, and on Google's own model card it is ahead of
  `gemini-4-hydrogen` (SWE-sweep with mini-SWE 9.1% against 5.3%). No other model is used as a fallback.
- **What has to differ.** Thinking cannot be turned off for this model, so it stays at its default, `high`. It ignores temperature. Replies may have up
  to 65,536 tokens, because thinking counts as output. `LLM_CONTEXT` is not set, because it describes llama-server.
- **No cost.** The key must belong to a project without billing; only the human can check that, so the runner asks for `--no-billing`. All
  requests go through a small local relay (`scripts/a2/relay.py`), which holds the key, allows only this model and passes on only
  messages and token limit: no tools, no search. The key is never printed or logged.
- **Quota.** Google shows the free limits only in AI Studio. Reports from others say 5 requests per minute and 20 per day for Flash models; the
  5/15 run needed 7.9 model calls per issue, about 120 in total, so about 6 days at 20 per day. The relay waits for the limit per minute. When the limit per day
  is used up, the runner sleeps until midnight Pacific time. An issue during which the provider failed is not recorded and runs again; its
  earlier replies come from the cache and cost no quota.
- **Rule, fixed by the human before the run.** 9 or more resolved: the model is the main limit. 6 to 8: unclear. 5 or fewer: the pipeline
  is also a limit.

## A3. The shell agent with 250 steps (human decision, 2026-12-31)

Question: were 60 steps too few in A1? The last test of the agent.

- **Agent.** As in A1: mini-SWE-agent v3.1.0, ornith9b, thinking off, the same sampling, context, prompts, limits per command, integrity
  measures and patch collection. Only the step limit changes, from 60 to 250, also in the sentence of the prompt that names it. 40 minutes
  per issue stay, so for slow issues the time becomes the limit.
- **Issues.** 20 of the 40 P0/P1 issues: `random.Random(2027).sample(sorted(ids), 20)`, sorted first as in every other draw here. None of them is a
  `for_d4` issue, so A1 did not use them:
  django-11019, django-11999, django-12308, django-13230, django-13321, django-13768, django-14382, django-14667, django-15789,
  django-15790, django-15819, django-16229, sympy-14817, sympy-16281, sympy-16503, sympy-17655, sympy-18057, sympy-18835,
  sympy-21055, sympy-21171.
- **Compared with** P0 (`results/p4-p0-fill0`), already graded: 3 of these 20 resolved.
- **Rule, fixed by the human before the run.** The agent becomes the new direction only if it resolves at least 3 more than P0, so at least 6 of
  20. Otherwise it is closed for good, with no further change of limits.
- The P0 counts were looked at before the draw was written down: 3 with the ids sorted, 5 with the ids in file order. Sorted is the
  convention of this repo (`build_dev.py`, `pick_dev15.py`, `compare_fill.py`).

**Result (2026-12-31): 8 of 20 against 3 of 20.** By the rule the agent becomes the new direction. See `results/a1/a3-notes.md`.

**Both reports** give the result per issue, time, failure types and the issues that only one side resolved. They also say that public SWE-bench
issues, and their fixes, may be in the training data of either model. For A2 this matters most: a higher score of a newer, larger model can partly
be memory.

## A3b. The second half: the shell agent on the other 20 issues (human decision, 2026-12-31)

Question: does the result of A3 hold on issues that the agent has not seen? Written before the run; the run is started by the human.

- **Agent.** Exactly as in A3: mini-SWE-agent v3.1.0, ornith9b, thinking off, 250 steps, 40 minutes per issue. `run_a3b.sh` stops if the
  agent's files differ from the commit A3 ran on (ef16840).
- **Issues.** The 20 of the 40 P0/P1 issues that were not drawn for A3 (`issue_ids("a3b")`):
  django-11815, django-12113, django-12284, django-13315, django-14672, django-14730, django-14855, django-15202, django-15252,
  django-15320, django-15388, django-15851, django-16041, django-16046, django-16910, sympy-11897, sympy-13471, sympy-15678,
  sympy-20212, sympy-23191.
  None is in `eval20`, in the 44 unused issues or among the 15 `for_d4` issues, and no agent run has used one.
- **Compared with** P0 (`results/p4-p0-fill0`), already graded: 6 of these 20, 9 of all 40.
- **Rule, fixed by the human before the run.** The result of A3 is confirmed if the agent resolves at least 6 of these 20. With the 8 of A3
  that is at least 14 of 40, against 9 for P0. With 5 or fewer it is not confirmed.
- **Known before the run.** P0 resolved 6 of these 20, so exactly 6 confirms A3 by the rule but is only equal to P0 on this half. The report
  says so if it happens.
- **Grading and report.** `run_a3b.sh` runs the agent, grades every patch officially and writes `results/a1/a3b-notes.md` with the verdict, the
  result per issue, time, failure types and the issues that only one side resolved. It commits nothing. A failure of Docker during grading is not saved
  as a grade. Reading the transcripts comes afterwards, by hand.
- **No other change.** No stop for repeated commands, no other limits: that would be another agent.

---

## Parked

- Weighted code graph (idea 2). Return to it if `wrong_file` stays common after D1.
- Phase 3 selection (T2 to T7). Return to it once some issues have a correct patch among several.
- Training small adapters per state. See `PROMPTS.md`, "Later".
