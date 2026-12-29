<div align="center">

# PatchPilot

**An autonomous software-engineering agent that turns a real GitHub issue into a tested patch, graded by tests it never sees.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Sandbox-Docker-2496ED?logo=docker&logoColor=white)
![Benchmark](https://img.shields.io/badge/Benchmark-SWE--bench%20Lite-6E40C9)
![Model](https://img.shields.io/badge/Model-qwen2.5--coder%207B%20(local)-FF6F00)
![Tests](https://img.shields.io/badge/unit%20tests-108-2EA44F)

Solo entry · Meta Global AI Developer Hackathon 2026 (Indie track)

</div>

---

## At a glance

| | |
|---|---|
| **What it does** | Reads an issue, plans a fix, finds the code, writes a failing reproduction, patches the repo, tests it in Docker, retries on failure, and hands a verified diff to a human for approval |
| **What makes it trustworthy** | A separate oracle grades every patch with the official SWE-bench tests. The agent never sees them, and its own verdict is shown next to the official one |
| **Headline result** | A **7B model on an 8 GB laptop GPU** resolved Django PR 11099 (`django__django-11099`) under official SWE-bench grading |
| **Honesty check that worked** | The oracle caught **3 patches the agent wrongly believed were correct**, which led to a stricter definition of "verified" |
| **Built with** | Python, Docker SDK, tree-sitter, BM25 + FastEmbed + Qdrant, pydantic, Streamlit, any OpenAI-compatible LLM |

---

## Why this project

A SWE-bench score measures a **model and its harness together**, never the model alone. Given only the issue text, a raw LLM cannot find the right file in a large repository, cannot run code, and cannot learn that its patch broke something. The harness supplies all of that, so **the harness is this project's contribution**.

The thesis: **structural harness engineering**, not prompt tricks tuned to one model, can make a small local model measurably more capable. The same harness then runs unchanged on any stronger model.

---

## Architecture

```mermaid
flowchart TB
    subgraph SETUP[" "]
        direction LR
        A["<b>Plan</b><br/>issue → hypothesis,<br/>steps, search terms"] --> B["<b>Localize</b><br/>repo map · BM25 ·<br/>embeddings · grep"] --> C["<b>Reproduce</b><br/>script must fail<br/>on the base commit"]
    end

    subgraph LOOP["Patch loop · up to 3 attempts"]
        direction RL
        D["<b>Patch</b><br/>SEARCH/REPLACE<br/>on a fresh tree"] --> E["<b>Lint</b><br/>compile check,<br/>one free repair"] --> F["<b>Verify in Docker</b><br/>repro passes +<br/>no new test failures"]
        F -- "fail → reflect on the error" --> D
    end

    C --> D
    F -- "pass, or last attempt" --> G
    H[("Hidden from the agent<br/>gold patch · official tests")] -. "read only here" .-> G
    G["<b>Oracle</b><br/>official SWE-bench grading<br/>in a fresh container"] --> R["<b>Human review</b><br/>both verdicts side by side<br/>· Approve"]

    style G fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px
    style H fill:#fff,stroke:#999,stroke-dasharray:4 4
    style SETUP fill:none,stroke:none
```

| Stage | What it does |
|---|---|
| **Plan** | Turns the issue into a hypothesis, steps, acceptance criteria and search terms, returned as validated JSON |
| **Localize** | A tree-sitter repo map and BM25 narrow the repo to 40 files → the LLM picks ≤5 → FastEmbed + in-memory Qdrant rank code chunks → a bounded `read_symbol` / `grep` loop (≤3 turns) fills gaps |
| **Reproduce** | Writes `repro_issue.py`, which must fail on the base commit with the issue's real error. Import, syntax and configuration errors are rejected as invalid |
| **Patch** | SEARCH/REPLACE edits on a fresh tree each attempt, applied exact → whitespace-normalized → fuzzy; the real diff comes from `git diff` |
| **Verify** | The repro must pass and related existing tests must not newly fail, in the instance's Docker image with networking disabled |
| **Reflect** | The trimmed failure output feeds the next attempt (up to 3) |
| **Oracle** | Fresh container, official test patch, official SWE-bench grading |
| **Review** | Streamlit dashboard: live stage timeline, plan, retrieved code, repro, every attempt's diff and test output, both verdicts side by side, and an **Approve** button |

---

## Key design decisions

1. **Integrity by construction.** The agent pipeline never reads the gold patch, the official test patch or the FAIL_TO_PASS / PASS_TO_PASS lists. Only `agent/oracle.py` touches them, in a fresh container.
2. **Reproduce before patching.** For an untested bug or a feature request, the existing suite passes before *and* after any patch, so "tests pass" proves nothing. The agent first writes a script that fails on the original code; a patch counts only if that script then passes.
3. **Self-verification is not trusted.** The agent's own "it passes" is always reported next to the official grade. In the baseline run, the oracle rejected 3 patches the agent believed were correct. All three were *regression-only* passes with no valid reproduction, and the dashboard now labels such runs honestly instead of showing a green PASS.
4. **SEARCH/REPLACE edits, not unified diffs.** Model-written diffs often break on hunk line numbers. The model writes exact search/replace blocks; the code applies them and produces the real diff.
5. **Model-agnostic.** Every provider is reached through one OpenAI-compatible client. Switching models is a `.env` change, or one adapter class if a provider isn't OpenAI-compatible.
6. **Measured, not claimed.** Each harness technique sits behind a feature flag, so it can be turned off and compared on the same instances.
7. **Replayable.** With `LLM_CACHE=1`, every model response is cached on disk, so a finished run replays exactly.

### Harness techniques (feature-flagged)

Each idea is borrowed from a published system and kept structural, so it applies to any model.

| Flag | Technique | Inspired by |
|---|---|---|
| `HARNESS_LINT` | Compile-check every edited file; one cheap repair turn that doesn't use up an attempt | SWE-agent's agent–computer interface; Aider's lint-after-edit |
| `HARNESS_FOCUS` | Model picks ≤3 edit locations first; the patch prompt shows only those full functions | Agentless hierarchical localization |
| `HARNESS_SAMPLES` | K candidate patches per attempt, selected by repro + regression results, then majority over normalized diffs | Agentless |
| `HARNESS_SBFL` | Trace which repository functions the failing repro executes, and add them to the context | AutoCodeRover fault localization |

Candidate selection uses only signals the agent is allowed to see. The oracle is never consulted.

---

## Results

All results use **qwen2.5-coder:7b running locally** (Ollama, 32k context, RTX 4060 laptop GPU, 8 GB) on SWE-bench Lite instances from Django, SymPy, Requests, pytest and Flask, with at most 3 attempts per instance.

**Earlier prompts included hints.** SWE-bench's `hints_text` (later discussion from the issue, which can reveal the fix) was part of the prompts whenever an issue had it: 9 of 13 issues in v1, and 6 of the 9 issues finished in the later candidate-pool run. The issues that got a correct patch (`django__django-11099`, and `sympy__sympy-12481` in the pool) had none. Hints have since been removed from all prompts.

**The grader was validated first.** Applying each gold patch through the oracle resolves 12 of 13 instances. Requests PR 2317 (`psf__requests-2317`) fails even with the gold patch, because its tests need live network access, so it is excluded from every denominator.

| Metric | v1 baseline<br/>(13 instances) | v1 on the same 5 | **v2, all flags**<br/>(5 instances) |
|---|:---:|:---:|:---:|
| **Resolved (official grading)** | - | - | **1 / 4** |
| Agent-verified (repro + regression) | 0 † | 0 | 0 |
| Regression-only passes (rejected by oracle) | 3 | 1 | 1 |
| Gold file among candidates | 9 / 13 | 5 / 5 | 5 / 5 |
| Valid reproduction | 8 / 13 | 4 / 5 | 4 / 5 |
| At least one clean patch apply | 10 / 13 | 5 / 5 | 5 / 5 |
| Crashes / time-outs | 0 | 0 | 0 |
| Mean wall time per instance | 274 s | 322 s | 422 s |
| Tokens (input + output) | 585,464 | – | 190,642 |

† The v1 run originally reported 3 agent-verified patches. Under the stricter rule they are reclassified as regression-only, and the official grader rejected all three.

> **Highlight:** Django PR 11099 (`django__django-11099`) is resolved under official SWE-bench grading by a 7B model running on a laptop (629 s end to end). This is the first resolve on this model.

**How to read this honestly**
- The v2 run covered the first 5 of the 13 instances before the deadline, so the fair comparison is the middle and right columns. On those, the harness flags left localization, reproduction and patch application unchanged and added the one resolve.
- 4 gradable instances is a diagnostic sample, not a benchmark score: one resolve moves the rate by 25 points.
- Per-flag ablations were not run in time, so the gain cannot yet be attributed to a single technique.
- 4 of the 13 instances were chosen because their Docker images were already pulled; the other 9 were a seeded random draw.

Raw data: [`results/batch_results.md`](results/batch_results.md) · [`results/qwen-v2-full/batch_results.md`](results/qwen-v2-full/batch_results.md) · [`results/ablation.md`](results/ablation.md) · [`results/oracle_gold_check.json`](results/oracle_gold_check.json)

---

## Model choice

Development and every reported result use a local open model, so the whole system runs offline on a laptop. Meta Model API access did not arrive before the deadline. Because every model is reached through the same client, Meta's models (or any stronger model) drop in through `.env`, with one adapter class in `agent/llm.py` if the API isn't OpenAI-compatible. No other code changes.

---

## Tech stack

| Area | Tools |
|---|---|
| Models | `openai` SDK against any OpenAI-compatible endpoint (Ollama, Gemini, Groq) |
| Contracts | pydantic v2 schemas shared by every module; tenacity for retries |
| Code search | tree-sitter, rank-bm25, FastEmbed, Qdrant (in memory) |
| Sandbox & grading | Docker SDK on per-instance SWE-bench images; `swebench` harness; Hugging Face `datasets` |
| Interface | Streamlit dashboard; Rich terminal output |
| Quality | pytest (108 unit tests); every run traced to `runs/<id>/events.jsonl` |

No agent framework: prompts, parsing and control flow are written directly, so every step is visible and testable.

---

## Run it

**Requirements:** WSL2 or Linux, Python 3.11, [uv](https://docs.astral.sh/uv/), Docker, and either a local Ollama install or any OpenAI-compatible API key.

```bash
uv sync
cp .env.example .env              # fill planner/coder base URL, key, model
scripts/ollama.sh                 # local model only: starts Ollama with a 32k context
uv run pytest -q                  # unit tests
uv run python -m scripts.run_one --instance django__django-11099
uv run streamlit run ui/app.py    # dashboard
uv run python -m scripts.run_batch --help
```

---

## Limitations

- Patch quality is the bottleneck for the 7B model: localization and reproduction succeed far more often than patches resolve.
- A reproduction can count as valid without exercising the actual bug site. This is detected in logs but not yet prevented.
- K-sample selection multiplies runtime (up to ~21 min on one instance locally).
- Runs are sequential because of local memory limits.

## Future work

- [ ] Finish the v2 run on all 13 instances
- [ ] Per-technique ablation on 50+ instances, to estimate each technique's gain with real confidence intervals
- [ ] Reject reproductions that never reach the localized code
- [ ] Repeat the ablation on Meta's hosted models, or another stronger model, through the same client

---

## Repository layout

```
agent/
  orchestrator.py     state machine (plan → localize → reproduce → patch loop → oracle)
  localize/           repo map, AST index, hybrid retrieval, focus, SBFL trace
  sandbox.py          Docker container over each SWE-bench instance image
  patcher.py          SEARCH/REPLACE parsing and 3-tier application
  guards.py           post-edit compile checks
  select.py           candidate-patch selection (agent-visible signals only)
  oracle.py           the only module that reads hidden test data
  llm.py              provider-agnostic client, JSON extraction, disk cache
  schemas.py          pydantic contracts shared by every module
scripts/              run_one, run_batch, select_instances, audit_context, ollama.sh
ui/app.py             Streamlit dashboard
tests/                108 unit tests
results/              grader check and batch results per run tag
```

---

<div align="center">

Built by **Shaik Mohammad Aadil** · B.Tech CSE, IIT Patna

</div>
