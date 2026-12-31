# CLAUDE.md: PatchPilot, Phase 4

PatchPilot is an autonomous agent for real GitHub issues (SWE-bench Lite). It runs on one laptop:
RTX 4060 with 8 GB VRAM, 16 GB system RAM, WSL2. Phase 3 (test-time scaling) is paused at T1; its
spec is in `docs/CLAUDE-phase3.md`.

**Phase 4 goal:** a stronger local model, plus a pipeline that uses evidence from running the code.
The stage designs are in `docs/DESIGN.md`. The step prompts are in `PROMPTS.md`.

No deadline. Reliability beats features. An honest result beats an impressive one.

## 1. How to work here (read every time)

1. Do only the step named in the prompt. Read the matching section of `docs/DESIGN.md` first.
2. Implement, run the step's acceptance check, then commit as `<step id>: <short summary>`.
   Update section 6 of this file in the same commit.
3. If a check fails or something is unclear, stop. Do not commit. Report what happened.
4. **At a GATE, stop and report. Do not start the next step until the human says so.**
5. End every step with: what changed, check results, surprises, and what was NOT tested live.
6. Long jobs: make them resumable, confirm the first item completes, then give the human the exact
   command and a duration projected from that item. Do not wait in a polling loop.
7. Do not edit sections 1 to 5 unless asked. Section 7 is append-only.
8. Ask before pushing to GitHub, deleting models, or removing Docker images.

**Code rules**
- Cross-module data goes through `agent/schemas.py`. Only add optional fields with defaults, so old
  saved runs still load.
- Every external call has a timeout. Every stage emits events.
- No LangChain, LangGraph or LlamaIndex. No function-calling APIs. Models return text or JSON that
  we parse. One exception: with `HARNESS_EDIT_FORMAT=tool` (default `text`) PATCH offers one tool,
  `edit_file`. Its calls become `EditBlock`s. Never run any other tool a model asks for.
- Simple, explicit code. LF line endings. Never commit `.env`, model files or `runs/`.
- Every new behaviour has a flag that is OFF by default. All flags off = the old pipeline, except
  that hints are gone.
- Anything important is enforced by code, not only requested in a prompt.

## 2. Integrity rules (non-negotiable)

- The agent pipeline must NEVER read `patch`, `test_patch`, `FAIL_TO_PASS`, `PASS_TO_PASS` or
  `hints_text`.
- Only `agent/oracle.py` and offline scoring scripts (run after the agent has finished) may read
  gold data. Nothing under `agent/` except `oracle.py` may import a scoring script. A unit test
  enforces this.
- Two issue sets, never mixed:
  - `data/eval20.json`: final comparisons only. Never tune anything on it.
  - `data/dev100.json`: development. All tuning happens here.
- Fix decision rules before seeing results. Record any later change in section 7 as post hoc.
- With 20 issues, one issue is 5 points. Always report counts (3/20), never only percentages.

## 3. Pipeline

```
RETRIEVE -> PLAN -> REPRODUCE -> TRACE -> [DIAGNOSE -> LOOK UP -> WRITE -> RUN] x<=3 -> CHECK -> ORACLE -> HUMAN
                        |                     ^
                        +-- no good script ---+   (skips TRACE; result can only be "low confidence")
```

One model, called fresh at each state. It remembers nothing between calls, so code must pass
forward whatever the next state needs.

**Result labels, set by code and never by the model.** They start in D2. Runs without `HARNESS_REPRO=flip` keep
reporting the old "agent-verified" and "regression only" fields.

| Label | Requirements |
|---|---|
| `verified` | STRONG script failed before the patch and passes after it, at least one related test file ran, and no test newly fails |
| `needs_review` | STRONG script failed before the patch and passes after it, but some existing tests newly fail. Store those tests and show them to the reviewer |
| `low_confidence` | A patch applied and nothing newly fails, but there is no STRONG script or no related test was found. Store `checks_run`, so the reviewer sees what was and was not checked |
| `failed` | Anything else |

The final patch is the attempt with the best label, not the last attempt. Order: `verified`, `needs_review`,
`low_confidence`, `failed`. On a tie, take the later attempt; between two `needs_review` attempts take the one
with the fewest newly failing tests, then the earlier one. After a first `needs_review`, one more attempt sees the
newly failing tests, then the loop stops.

With `flip` on, only the human may excuse a newly failing test. The model may say it looks expected;
that is shown to the reviewer and does not change the label.

## 4. Flags

| Flag | Values | Step |
|---|---|---|
| `HARNESS_RETRIEVAL` | `v1` / `v2` | D1 |
| `HARNESS_REPRO` | `v1` / `flip` | D2 |
| `HARNESS_TRACE` | `0` / `1` (needs `flip`) | D3 |
| `HARNESS_PATCH` | `v1` / `steps` | D4 |
| `HARNESS_BEHAVIOR` | `0` / `1` (needs `flip`) | D5 |
| `HARNESS_SCRIPT_VETO` | `1` (old behaviour, default in code) / `0` (run scripts for new runs; `v1` and `flip`) | after D2b |

Older flags stay as they are: `HARNESS_LINT`, `HARNESS_FOCUS`, `HARNESS_SAMPLES`, `HARNESS_SBFL`.
Phase 4 runs use `LINT=1 FOCUS=0 SAMPLES=1 SBFL=0 MAX_ATTEMPTS=3`. Record all flags, the model alias
and the thinking mode in `run_config`.

## 5. Environment

- WSL2 Ubuntu, Python 3.11, `uv`. The project lives on the Linux filesystem.
- Runs are strictly sequential. Serve one model at a time.
- Models live in `~/models`, outside the repo.
- `cache/repos/<instance_id>/` holds host copies of the repos. Instance containers use old Python
  versions (3.6 to 3.9), so any code run inside them must be valid Python 3.6, standard library only.
- `.env` overrides the defaults in code. When a step changes a setting, change it in `.env` too, but
  never print the file: it holds a real API key.
- Never run `docker system prune -a`: it deletes the SWE-bench images.
- Tests: `uv run pytest -q`. One issue: `uv run python -m scripts.run_one --instance <id>`.
  Batch: `uv run python -m scripts.run_batch --help`.

| Alias | Model | File size | Used for |
|---|---|---|---|
| `qwen7b` | Qwen2.5-Coder-7B-Instruct Q4_K_M | already installed | old baseline |
| `ornith9b` | `ornith-ai/Ornith-1.5-9B-GGUF` Q4_K_M | 5.78 GB | main model since S2: thinking off, text edits |
| `moe35b` | `anik-jha/Qwen3.6-35B-A3B-coding-reap50-GGUF` Q4_K_M | 11.4 GB | dropped: failed its final check |

## 6. Status (Claude Code keeps this current)

| Step | State | Commit | Notes |
|---|---|---|---|
| S0 archive, remove hints, script audit | done | `git log --grep "^S0:"` | Hints out of all prompts. `dev100`: 100 of 194 eligible. Audit in `results/repro_audit.md`: 1 of 14 scripts right, 9 wrong, 4 with no failure; of the 8 our check accepted, 1 was right |
| S1 models and smoke test (GATE) | done, at GATE | `git log --grep "^S1:"` | Usable PATCH edits on 5 dev prompts: qwen7b 4/5; ornith9b 3/5 thinking off, 2/5 on (6144), 2/5 on (12288). moe35b: see S1b. See `results/s1/` |
| S1b edit tool, 10 dev prompts, moe35b retry | done | `git log --grep "^S1b:"` | Usable PATCH edits on 10 dev prompts: ornith9b `text` 6/10, ornith9b `tool` 6/10, qwen7b `text` 6/10. By the fixed rule ornith9b keeps `text`, thinking off. moe35b dropped later, see S3. See `results/s1/dev_compare_s1b.md` |
| S2 failure labels and baselines (GATE) | done, at GATE | `git log --grep "^S2:"` | eval20. B1 qwen7b: 0/20 resolved, 7 wrong_file, 4 code_not_shown, 2 not_applied, 7 wrong_fix. B2 ornith9b: 4/20 official, 3 hold up (django-12184 drops the first positional URL argument, which official grading does not test), 5 / 2 / 1 / 8. Our checks rejected all 4 of these (django-12184 rightly, see section 7) and accepted 5 wrong patches (B2), 2 (B1). See `results/s2/labels.md` |
| S3 same-prompt patch test (GATE) | skipped | | moe35b failed its final check (`results/s1/moe35b-check.json`), so there is nothing to compare |
| D1 retrieval v2 (GATE) | done, at GATE; `v2` not accepted | `git log --grep "^D1:"` | 50 check issues of `dev100`, one run, 6,000 tokens. All lines to edit visible: v1 without LLM 28, full v1 32, `v2` 33. Needed +4, got +1, so `v2` stays off. 32.8 s per issue against 44.2 s for full v1. See `results/d1/` |
| D1b prompt budget (GATE) | done, at GATE; `HARNESS_FILL=merge` chosen | `git log --grep "^D1b:"` | 50 fresh issues (`data/dev_extra.json`), one run. All lines to edit visible: (a) v1 today 37, (b) v1 filled to 6,000 tokens 36, (c) v1 and `v2` merged, 12,000 tokens, 42. For information: v1 alone at 12,000 tokens 43. See `results/d1b/` |
| D2 flipped reproduction (GATE) | done, at GATE; `flip` not accepted | `git log --grep "^D2:"` | 15 dev issues (`data/dev15.json`), ornith9b. `v1`: 9 accepted scripts, 0 good. `flip`: 0 STRONG, 3 WEAK (1 good), 12 NONE. The rule needed more good scripts than `v1`, so `flip` fails it and stays off. See `results/d2/` |
| D2b flipped reproduction, last version (GATE) | done, at GATE; `flip` not accepted | `git log --grep "^D2b:"` | 15 new dev issues (`data/dev15b.json`), one run. `flip`: 3 STRONG (2 good), 5 WEAK (1 good), 7 NONE. `v1`: 13 accepted, 2 good. Needed 4 good STRONG, so `flip` stays off and D1 is next. See `results/d2b/` |
| D3 trace walk, offline test (GATE) | done, at GATE; walk not accepted | `git log --grep "^D3:"` | 25 STRONG or WEAK `flip` scripts (8 from D2b, 17 new), one run, no patches. Right function in the top 5: retrieval 16, walk alone 11, retrieval with the walk 17, control with the most-called functions 17. Needed 19 and better than the control. Nothing in the pipeline changed. See `results/d3/notes.md` |
| P0 against P1, prompt size on patches (GATE) | done, at GATE; back to `HARNESS_FILL=0` | `git log --grep "^P0P1:"` | 40 dev issues (`data/dev40.json`), full pipeline, ornith9b, one run each. Officially resolved: P0 (`0`) 9/40, P1 (`merge`) 6/40; only P0 5, only P1 2. Wrong patches our tests accepted: 11 and 18. The rule needed P1 to resolve at least as many. See `results/p0p1/notes.md` |
| D4 patch in steps (GATE) | done, at GATE; `steps` stays off, no final check | `git log --grep "^D4:"` | Step 1: a change of `got` is not used as a signal. Step 2: practice runs on the 15 `for_d4` issues, no evidence. Officially resolved: current pipeline 5/15, `steps` 3/15, with `flip` 3/15, with `flip` and trail 3/15. Wrong patches our tests accepted: 2, 9, 8, 10. See `results/d4/notes.md` |
| A1 shell agent instead of the pipeline (GATE) | done, at GATE; agent not better | `git log --grep "^A1:"` | mini-SWE-agent v3.1.0 with ornith9b, thinking off, outside the pipeline (`scripts/a1/`). The 15 `for_d4` issues, one run, officially resolved: agent 3/15, pipeline 5/15. The rule needed 6 to go on. 10 of 15 reached the limit of 60 steps, none the 40 minutes. See `results/a1/notes.md` |
| A2 the pipeline with `gemini-helium` (GATE) | blocked: Google rejects the stored API key | `git log --grep "^A2:"` | Is the model the limit? The 15 `for_d4` issues, setting A. 9 or more: the model is the main limit; 6 to 8 unclear; 5 or fewer: the pipeline is also a limit |
| A3 the shell agent with 250 steps (GATE) | done, at GATE; agent is the new direction | `git log --grep "^A3:"` | 20 of the 40 P0/P1 issues, one run, officially resolved: agent 8/20, P0 3/20; only the agent 5, only P0 none. The rule needed 6. 19 minutes per issue; 8 runs reached a limit and gave 1 resolved issue. See `results/a1/a3-notes.md` |
| A3b the shell agent on the other 20 issues (GATE) | ready, not started | `git log --grep "^A3b:"` | Same agent and settings as A3. Confirmed with at least 6 of 20 (14 of 40 against 9 for P0). P0 has 6 of these 20. The human starts `scripts/a1/run_a3b.sh` |
| D5 before/after check | todo | | |
| D6 final comparison and README | todo | | |

D2 comes before D1, based on the S0 script audit (1 of 14 scripts right).

**Earlier results.** The prompts included `hints_text` whenever an issue had it: 9 of 13 issues in v1
and 6 of the 9 pool issues. The issues that got a correct patch (django-11099, sympy-12481) had none.
- v1: 0/12 resolved, gold file among the candidates 9/13, valid script 8/13.
- v2: 1/4 resolved (`django__django-11099`).
- Phase 3 pool, 9 of 20 issues done (tag `v3-baseline`): first sample correct 0/9, any of 8 correct
  2/9, selector 1/9, valid script 6/9.
- In that pool the script rejected both correct patches (django-11099, sympy-12481), and the only two
  candidates that passed a script (django-14016) were wrong.

## 7. Gotchas and decisions (append-only)

- Ollama silently cuts prompts that exceed its context. llama-server is used from Phase 4 on.
- `llm.py` raises `max_tokens` to a floor (16384 in code, 4096 in the current `.env`) and doubles it on
  truncation. That can exceed the context. S1 replaces it.
- "Valid" scripts were not always about the bug: on django-11099 the script died on a setup
  `RuntimeError` before and after the patch, so a correct patch was rejected.
- Saved runs from before H1 lack `verification_mode`. No script means regression only.
- The gold patches of `psf__requests-2317` and `psf__requests-1963` fail our gold check. Exclude both.
- `docs/PROMPTS-phase3.md` is a raw chat log. It stays out of git.
- Importing sympy under a line tracer costs about 440,000 events, and Django setup about 45,000
  (measured on recent versions). Trace only after setup.
- This machine stalls when swap is full. Do not trust single timings.
- `data/dev100.json` is fixed. Saved runs count as exclusions, so rebuilding it after new runs would give a
  different set; `build_dev.py` refuses to replace it without `--force`.
- Removing hints changed the prompts, so cached replies no longer match for issues that had hints.
- llama.cpp: official release v1.2.0, build b13368 (commit 7b923e60a), Ubuntu CUDA 13.5 binaries in
  `~/llama.cpp/b13368`, checksums verified. Its `--cache-ram` default keeps up to 8 GB of prompts in RAM, so
  `scripts/llama.sh` turns it off.
- `ornith9b` fits at 49152 tokens with 820 to 1,020 MB of VRAM free. `enable_thinking` works both ways. With
  thinking on it used its whole thinking budget in almost every long reply, at 6144 and at 12288.
- `ornith9b` behaves like a tool-using agent: without tools it may write made-up tool calls, loop until it is cut
  off, or claim a fix it never made. Formats are saved in `results/s1/tool_calls.md`; nothing parses them.
- `moe35b` (`--n-cpu-moe 23`) wrote 37 tokens/s at first, then Windows ran out of RAM (0.4 of 16 GB free) and it
  dropped to 4 and stalled. WSL showed 9 GB available all the time: check free memory on Windows, not only in WSL.
- Report model time (`model_s` in `llm_call` events), not clock time: this machine has paused for 2 minutes
  or more in the middle of a reply.
- Post hoc, before any graded result: on 2026-12-29 the parser began to accept a closing `>>>>>>>` without
  REPLACE, after an ornith9b reply was lost to it. This applies to every model, qwen7b included.
- `LLM_SAMPLING` overrides the temperature a caller asks for. S3 asks for 0.2 and 0.7, so decide there which wins.
- `moe35b` is on hold, not dropped (S1b). With direct I/O (`LLAMA_LOAD=dio`) on django-17051:
  `--n-cpu-moe 23` ran at 35.6 to 39.7 tokens/s with at least 0.7 GB of Windows RAM free; 22 ran at 36.5 to 40.1 with
  at least 1.0 GB. Speed passed, RAM did not. The planned 9 GB limit was not applied (WSL still had 11 GB) and VS Code
  was open, so the test did not run under the intended conditions. The rule stays: above 8 tokens/s, and at least
  1.5 GB of Windows RAM free. `scripts/check_moe.sh` decides once, before S3; if it fails, `moe35b` is dropped for good.
- S1b edit tool: ornith9b made exactly one `edit_file` call in all 10 replies and asked for no other tool. It was never
  cut off and used a mean of 10 s of model time against 57 s for `text`, but 4 edits did not apply: twice the wrong
  file, twice `old_text` that is not in the file. The flag stays, default `text`. One reply per prompt, so this is a
  small sample.
- S3 sampling is settled: each model uses its own recommended settings for all 4 samples (through `LLM_SAMPLING`), and
  qwen7b keeps 0.2 then 0.7.
- The dev prompt of django-15388 needed a second build: qwen7b's PLAN replies ran to the token limit the first time.
- `.env` now points both roles at llama-server (port 8080, alias `qwen7b`). It does not set `LLM_CONTEXT`; the
  Phase 4 runs must.
- S2: B2 uses ornith9b's own sampling (0.6, 0.95, 20) for every call, as in S1 and S1b. qwen7b keeps the pipeline's
  temperatures. Both run with `LLM_THINKING=off`; qwen7b has no thinking mode, and `default` would only reserve
  tokens for one.
- `run_batch --infra-retry` does not record an issue that failed because of the model server, Docker or a crash in
  grading. LLM timeouts are recorded as results.
- S2: ornith9b's 4 correct patches were all rejected by our own checks. Two scripts died on their own error before and
  after the patch (django-11099, django-14016); two patches made an existing test newly fail that official grading
  does not count (sympy-12481, django-12184). All 5 patches our checks accepted were wrong.
- S2: invalid JSON in PLAN (a regex backslash that is not escaped) ended one issue per model: django-11099 (B1) and
  sympy-15345 (B2). Left as it is, because it was seen on eval20. Look for it on dev100 before changing the parser.
- `NO PARSEABLE TEST OUTPUT` in grading: in all 4 B1 cases the patch had broken the code so that the tests could not
  start. These are valid "not resolved" results.
- `moe35b` is dropped for good. The final check on 2026-12-30 (WSL at 9 GB, `--n-cpu-moe 22`, direct I/O) gave FAIL:
  Windows fell to 558 MB free while generating (rule: 1,536), the slowest 3 seconds ran at 17.5 tokens/s and WSL swapped
  3.5 GB. The conditions did not hold to the end: VS Code and Docker Desktop were started about 10 seconds after the
  check began, and status commands ran during it. The script checks the conditions only before it starts. It stays
  dropped anyway (human decision, 2026-12-30): a model that struggles as soon as VS Code or Docker opens is not
  practical on this machine.
- Correction to the S2 note above: only 3 of the 4 rejections were mistakes of our checks. On django-12184 the
  rejection was right. The patch drops the first positional URL argument (`match.groups()[1:]`), so `/no_kwargs/42/37/`
  loses `42`. Official grading passes it because it never runs `tests/urlpatterns_reverse`. B2 is therefore
  recorded as "4/20 official, 3 hold up".
- On sympy-12481 the failing test (`test_args`) does expect the old behaviour: it wants a `ValueError` for
  `Permutation([[1], [1, 2]])`, which the issue asks to allow. The official fix removes that line from the test.
- Every attempt of B1 and B2 is graded in `results/s2/attempts.md` (21 more gradings; exact copies share a grade). No
  correct attempt was replaced by a wrong one: "any attempt correct" is also 0/20 and 4/20 official
  (3 hold up: see django-12184 above). The old pipeline already
  submitted its best attempt, not its last. On sympy-12481, django-12184 and django-14016 the agent went on after a
  correct attempt, because our checks had rejected it, and got nothing better.
- Post hoc, for all modes: on 2026-12-30 `extract_json` began to repair backslashes that are invalid in JSON (`\.`, `\w`),
  after two eval20 issues had ended on them in S2. It runs only when the text does not parse as it is, and valid escapes
  stay unchanged. B1 and B2 ran without it.
- D2 choices that the spec left open, made before the 15 issues ran: a script whose only problem is the QUOTE (check 5)
  uses its remaining rewrites and the best grade is kept; a second reading that disagrees (check 6) ends the tries. A
  QUOTE needs at least 10 characters. Comments are removed from BODY before the second reading.
- D2 prompts were tuned in 4 rounds on 5 dev issues outside the 15 (seeded draw: django-13265, django-12286,
  django-15213, django-13028, sympy-21379). Last round: `flip` 2 STRONG, both good; `v1` 4 accepted, 3 good. Two
  small prompt changes followed without another round (quotes around text, an import in the Django block). The 15
  issues did not confirm this, so 5 issues are too few to judge by.
- D2: all 9 accepted `v1` scripts also fail with the gold patch, so `v1` would have rejected a correct patch on each. 7 of
  them die on a mistake of their own. The model fails at writing code that runs: in `flip`, check 2 failed in 32 of 43
  tries, and 10 of 28 rewrites repeated the same answer.
- The 15 issues of D2 have been read closely. If scripts are changed because of them, test the change on other dev issues.
- D2 end to end with `flip` on 3 pilot issues: django-12286 WEAK, `low_confidence`, resolved officially; django-15213 NONE,
  `failed`; sympy-21379 STRONG, but no patch applied, `failed`. So `verified`, `needs_review`, the extra attempt and
  REFLECT under `flip` have run only in unit tests. django-12286 was STRONG in the pilot and WEAK here: the second reading
  answered `'E004'` instead of `[]`. Grades vary between runs.
- D2b (human decision, 2026-12-30): change A, starters written by our code, was narrowed from five repos to Django only.
  This was decided after seeing the crash counts of D2 (7 of 19 setup or import, all setup crashes in Django) and before
  any D2b test. The rule, the 15 new issues and the rest were left as they were.
- D2b test issues: the next in the seed 2027 order of `dev100`, without issues used before. That skips sympy-21379 (D2
  pilot) and django-16400 (S1b prompt).
- D2b choices that the spec left open, made in 3 practice rounds on read issues, before the 15 issues ran. An exception
  counts as the bug only if the issue names its type or quotes its message, because the second reading would accept
  `'no error'` for any crash. A `got` that is no plain value becomes text without memory addresses and with sets and dicts
  sorted, and `flip` scripts run with a fixed hash seed. The crash lookup also gives the import line of a missing name.
- D2b known limit: bugs about dict order are hidden, by the sorting and because equal dicts compare equal in any order.
  Only a program that stores the order itself (`list(d)`, `str(d)`) can show one.
- Human decision, 2026-12-30, before any result of the D2b test was seen: `v1` scripts can no longer accept or reject a
  patch. They are shown in prompts as an unverified hint, and the existing tests decide. Flag `HARNESS_V1_SCRIPT_VETO`:
  `1` is the old behaviour and the default in code, new runs use `0`. Reason: 0 of 9 accepted `v1` scripts were good on the
  15 `dev100` issues of D2. (On the 5 pilot issues, which D2 was tuned on, 3 of 4 were good.) The spec is in
  `docs/DESIGN.md`; not built yet.
- Correction to the note above (human decision, 2026-12-30, before the D2b test was scored): the 5 pilot issues tuned `flip`,
  not `v1`, so they count for `v1`. The reason is therefore 3 of 13 accepted `v1` scripts good, on 20 dev issues. The `v1`
  results of the D2b test are added to that count. Rule: `v1` scripts stay hint-only unless at least 3 in 4 accepted scripts
  are good over all these dev issues, the same bar as for STRONG.
- D2b result: `flip` missed all three parts of the rule (2 good STRONG of 4 needed, 2 of 3 STRONG good, 2 good against 2 for
  `v1`). Its final scripts showed the real bug on 8 of 15 issues against 3 for `v1`, but the model often cannot say exactly
  what the right result is. The 15 issues of `data/dev15b.json` have now been read closely.
- `v1` scripts over all dev issues so far: 5 of 26 accepted were good. They stay hint-only.
- The official patch of sympy-15678 fixes only one of the two complaints in the issue, so a script about the other one fails
  with it.
- Human decision, 2026-12-30, after the D2b result: `flip` cannot judge patches either. The flag became `HARNESS_SCRIPT_VETO`
  (it replaces the planned `HARNESS_V1_SCRIPT_VETO`). With `0` no script, `v1` or `flip`, can accept or reject a patch or give
  the label `verified`. Under `flip` that leaves only `low_confidence` and `failed`: a patch that makes an old test newly
  fail is `failed`, even if the test expects the old behaviour (as on sympy-12481). `run_baselines.sh` is pinned to `1`.
- D2b test, final scripts that showed the real bug: 2 of 3 STRONG, 5 of 5 WEAK, 1 of 7 NONE. That is why D3 also starts from
  WEAK scripts.
- `HARNESS_SCRIPT_VETO=0` ran live on two dev issues (sympy-21379 `v1`, django-12284 `flip`): the script was in the prompt as
  a hint and never ran on a patch. Neither run got an accepted patch, so acceptance by tests alone ran only in unit tests.
- Found there, not fixed: a test file that gives no readable result before and after the patch counts as a new failure if it
  exits with an error. `tests/gis_tests` can never run in the Django images (no GIS database), so whenever it is picked as a
  related test, every patch is rejected. With the veto off the tests are the only judge, so this matters more now.
- D1 tuning half (50 issues), all lines to edit visible: v1 without LLM 27, full v1 35, v2 38, the real v1 prompt of today 32. v2
  was tuned here and v1 got its best of 8 packings here, so these numbers are no evidence. Tried for v2 without a gain:
  other weights for the embeddings, other RRF constants, a file-level ranking, and a boost for files or functions the issue
  names. Only the limit for huge chunks (a third of the budget) helped: 36 to 38.
- D1 times on the tuning half are not valid: runs overlapped and embeddings were cached. Only the check half counts.
- D1 result: `v2` lost 5 issues that full v1 had (sympy-17022, django-12497, pytest-5413, django-12915, sympy-19487) and won 6.
  The +3 of the tuning half shrank to +1. Both check scores were taken once, on the code of commit f6ce1ff.
- D1, post hoc, information only: the real v1 prompt of today shows all lines on 28 of the 50 check issues, against 32 when the
  same v1 result is filled up to 6,000 tokens (tuning half: 32 against 35). It is seldom full: about 3,700 tokens at the
  median on the check half. Full v1 or `v2` had all lines on 38 of 50, but that is two prompts of 6,000 tokens each.
- Both halves of `dev100` have now been used for retrieval. A new retrieval idea has no untouched check set left in it.
- `v2` inside the full pipeline (PLAN after retrieval) ran only in unit tests.
- Bug fix for all modes, no flag (human decision, 2026-12-30): a related test file is run on the unpatched code before it is
  used. It is dropped if no test in it passes there, if it has no tests, or if it does not finish; the next related file
  takes its place, up to 10 drops. The reviewer sees the dropped files (`Attempt.dropped_tests`, `checks_run`). A file that
  passes there without a readable result stays and is judged by its exit status. B1 and B2 ran without this.
- That bug rejected no patch in B1 or B2: no attempt has a new failure from a file that cannot run. Related, also harmless
  there: on django-14016 both picked files were helpers without tests, so the check passed with 0 tests compared.
- The bug was not rare: `tests/gis_tests` ranks first for `django/db/models/expressions.py` and `fields/__init__.py`.
- Found there, not fixed: the parser never sees the result of the last test of a sympy file when it passes (`ok   [OK]` on one
  line). If a patch breaks only that test, it is not counted as a new failure.
- D1b (human decision, 2026-12-30): a prompt budget test on 50 fresh issues of `data/dev_extra.json`; the other 44 stay unused.
  Flag `HARNESS_FILL` (`0`, `v1`, `merge`; default `0`). Before the run, on the used-up `dev100` (tuning / check half), all lines
  visible: (a) 32 / 28, (b) 35 / 32, (c) 43 / 39. These are not evidence.
- Bug fix for all modes, no flag (human request, 2026-12-30): our checks now read the last test of a sympy file too
  (`_parse_statuses`). Before, a patch that broke only that test was not caught, and a file with one test gave no result.
- Official grading uses the same swebench parser and still has the gap; `agent/oracle.py` is unchanged, so that our grades
  stay the official ones. No B1 or B2 result would change: the 14 saved official logs of sympy patches get the same grade,
  and the 9 sympy attempts whose tests ran, run again, get no additional new failure from a last test.
- D1b result: (b) -1 against (a), needed +3; (c) +6 against (b), needed +4. So new runs use `HARNESS_FILL=merge`; the default in
  code stays `0` and `run_baselines.sh` is pinned to `0`. The scripts of new runs must set it.
- D1b caveat: v1 alone filled to 12,000 tokens had 43 of 50, one more than `merge`, without the extra time of `v2`. On the
  used-up `dev100` it was the other way round: `merge` 43 and 39, v1 alone 36 and 34. The rule had no place for this version,
  so choosing it instead would be post hoc.
- D1b: on django-15320 v1's PLAN reply was invalid JSON, which ends the issue in the pipeline. `merge` counts it as visible
  through `v2`, but a real run would not get there. Without it (c) is +5 against (b), and the choice is the same.
- D1b: WSL restarted during the run (35 of 50 `v2` issues done). It was resumed on the same code. The embedding model had been in
  `/tmp`, was lost and downloaded again; 272 vectors made before the restart come out the same. The `v2` times are not
  reliable: a language server took a core and 3.8 GB, and sympy-15346 alone took 713 s for huge generated functions, which
  `v2` embeds although it never shows them. The median is 17 s.
- `merge` inside the full pipeline ran only in unit tests, and no patch was made with a 12,000-token prompt yet.
- D3 is an offline test first (human decision, 2026-12-30): no patches, live pipeline unchanged. The rule and all choices are in
  `docs/DESIGN.md`, D3. 29 dev scripts: 37 to 84,329 line events, median 1,559, none over the limit of 300,000, so the `partial`
  mode ran only in unit tests.
- D3 before the final check: on the 15 dev issues retrieval alone already has the right function in the top 5 on 9 and only 2 of the
  other 6 are within reach of the walk. (c) wins 1 and loses none, and so does the control (d). A gain of +3 is unlikely.
- Up to Python 3.11 an exception can change its identity while it passes through calls, so the recorder follows the traceback
  instead. The unit tests run on 3.11 and did not show this; the real containers did.
- D3 result: (c) +1 against (a), needed +3; 0 lost; equal to the control (d), needed better. So the walk is not used and
  `HARNESS_TRACE` was not built. The 17 new scripts come from `data/dev25.json`; these 25 issues are now used up too. The 44 unused
  issues of `data/dev_extra.json` are still untouched.
- D3, post hoc, information only: the walk cannot see text that is printed into a buffer, and because each line of a call is
  visited once, it follows only the last round of a loop. Retrieval alone missed the top 5 on 9 of 25 issues; the walk had 1 of them.
- `psf__requests-863` failed our gold check (one test that must keep passing failed, in a 120 s run). Its cause was not looked into.
- Human decision, 2026-12-30: D3 is accepted as a miss, the walk is not used for ranking. Keep `record.py` and `walk.py`: D4 will test
  value trails as a hint for the model.
- P0 against P1 (human decision, 2026-12-30): 40 issues of `data/dev40.json`; its 15 `for_d4` issues are for developing D4. Rule: keep
  `merge` if P1 resolves at least as many issues as P0, otherwise go back to `0`.
- The embedding model now also lies in `~/.cache/fastembed`. `run_fill_pairs.sh` uses that copy offline and stops if it is missing.
  Before, the model lay only in `/tmp`, and the code silently takes another model if a download fails.
- P0 against P1 result: 9/40 against 6/40, so new runs use `HARNESS_FILL=0` again. This replaces the D1b choice; the code default was
  always `0`. The difference is small (5 against 2 issues), so it shows no gain, not that `merge` is worse.
- `merge` halved the issues with missing code (6 to 3), but wrong fixes rose from 16 to 23. Visible lines did not predict
  correct patches.
- With scripts as hints only, our tests accepted 11 wrong patches of 16 (P0) and 18 of 22 (P1). A patch without any related test
  file counts as failed (`_attempt_ok`), which lost the correct patch of django-14672 in both runs.
- Our tests rejected one correct patch in each run (django-11815, django-15851). Both failing tests expect the old behaviour, and the
  official fix changes them.
- PLAN of django-15320 fails on invalid JSON every time, because the bad reply is cached: `Expecting ',' delimiter: line 3 column 170`.
  Not fixed.
- Human decision, 2026-12-31: the P0/P1 result is accepted. New runs use `HARNESS_FILL=0` and `HARNESS_SCRIPT_VETO=0`.
- D4, step 1 (`results/d4/signal.md`): "did `got` change" is not used as a signal. Rule, fixed before the run: gold patches change `got`
  in at least 9 of 10 scripts, and at least a third of the wrong patches leave it unchanged. Result on 33 saved STRONG and WEAK scripts
  of the 40 P0/P1 issues: 24 of 33 and 17 of 42. STRONG scripts alone: 9 of 11 and 11 of 16, so they miss it too.
- D4, step 2 (`results/d4/notes.md`): `steps` got rid of edits that do not apply (2 to 0), but wrong fixes rose from 4 to 8 or 9 of 15 and our
  tests accepted most of the wrong patches. No gain seen on practice issues, so there is no final check (human decision, 2026-12-31) and
  `HARNESS_PATCH` stays `v1`. The code stays behind its flag.
- D4: one round of prompt and code fixes was made after the first practice run of B (`results/d4-p1-b/`, commit 7008cf5). B, C and D in the
  table all ran on commit d3e3eb5. `plan_failed` and the limit of 12 calls ran only in unit tests.
- The 15 `for_d4` issues have now been read closely.
- A1 (human decision, 2026-12-31): mini-SWE-agent lies in `~/tools/mini-swe-agent` with its own virtual environment. Rule: 8 or more of the 15
  `for_d4` issues, the agent becomes the new direction; 6 or 7, repeat on the 40 P0/P1 issues; 5 or fewer, it is not better here. The
  ban on tool calls in section 1 is about the pipeline; this agent uses its own native tool calls.
- A1 result: 3/15 against 5/15, so by the rule the agent is not better on this hardware. Only the agent resolved django-13964; only the pipeline
  django-12983, django-15347 and pytest-5227. It reproduced the bug before its first edit on 12 of 15 issues, but 7 patches were
  still wrong fixes, 3 issues got no change and 2 were left unfinished.
- A1: the limit of 60 steps ended 10 of 15 runs, after 7 minutes on average. Whether more steps would help was not tested; raising the limit now
  would be post hoc. It is one run per issue, so 3 against 5 shows no gain, not that the agent is worse.
- A1: the agent looked at the git history on 13 of 15 issues. Any later agent run needs the single commit (`scripts/a1/hide_history.sh`)
  and no network.
- Human decision, 2026-12-31: A1 is accepted, at 60 steps the agent is not better. A2 and A3 are the last two diagnostic experiments; specs and
  rules are in `docs/DESIGN.md`, committed before any run.
- A2, 2026-12-31: Google answers 401 "API key not valid" to the key in `.env`, also on the free call that lists the models. It needs a new key.
- A3 result: 8/20 against 3/20 for P0, so by the fixed rule the shell agent is the new direction. 7 of the 12 patches it submitted itself are
  right, against 1 of the 8 runs that reached a limit. The correct code first appeared after step 60 on 3 of the 8 resolved issues.
- A3 caveats: one run per issue; P0 resolved 6 of the 20 issues that were not drawn, so the draw was hard for P0; on django-11999 the agent quoted
  the official fix from memory. The 20 issues have now been read closely.
- A3: long runs go in circles (75 and 81 exact repeats on sympy-18835 and django-14667). A stop for repeated commands is not built or tested.
- A3b (human decision, 2026-12-31): the other 20 P0/P1 issues, same agent, rule in `docs/DESIGN.md`. The human continues on 2027-01-04; no run
  is started before that. `scripts/a1/run_a3b.sh` runs, grades and reports by itself; its whole path ran only with stand-ins, the report also
  on the data of A3.
- `scripts/a1/report.py` saved a failure of Docker during grading as "not resolved". It now stops instead. No grade of A1 or A3 is affected: every
  graded patch has its test log.
