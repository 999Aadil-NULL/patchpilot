<div align="center">

# PatchPilot

**Can a small model on one laptop fix real GitHub issues? Two systems, one honest scoreboard, graded by tests neither system ever sees.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Sandbox-Docker-2496ED?logo=docker&logoColor=white)
![Benchmark](https://img.shields.io/badge/Benchmark-SWE--bench%20Lite-6E40C9)
![Model](https://img.shields.io/badge/Model-Ornith%201.5%209B%20(local)-FF6F00)
![Tests](https://img.shields.io/badge/unit%20tests-496-2EA44F)

Started as a solo entry to the Meta Global AI Developer Hackathon 2026 (Indie track)

</div>

---

## At a glance

| | |
|---|---|
| **What it does** | Takes a real GitHub issue, finds the code, writes a patch, and has it graded by the official SWE-bench tests in Docker |
| **Two systems** | Our own fixed **pipeline** (`agent/`), and a **shell agent** (the open-source mini-SWE-agent, set up in `scripts/a1/`) that runs the same local model |
| **Hardware** | One laptop: RTX 4060 with 8 GB of video memory, 16 GB of RAM |
| **New model, same pipeline** | From **0/20 to 4/20** resolved (3 of the 4 hold up on closer reading) |
| **Shell agent against the pipeline** | **8/20 against 3/20** on the same 20 issues, with the same model |
| **How sure is this?** | Not very, yet. These are single runs on public issues, and the second half of the last test is still to come |

---

## Results

"Resolved" means that the official SWE-bench tests pass. All issues come from SWE-bench Lite. Every number is a **single run**.

### 1. A better local model: 0/20 to 4/20

Same pipeline, same 20 issues (`data/eval20.json`), up to 3 attempts per issue:

| Model | Resolved |
|---|:---:|
| Qwen2.5-Coder 7B | 0/20 |
| Ornith 1.5 9B | **4/20**, of which **3 hold up** |

The fourth patch (`django__django-12184`) passes the official tests but drops a URL argument, which those tests do not check. We count it in the official
number and say so. Details: [`results/s2/labels.md`](results/s2/labels.md)

### 2. A shell agent instead of the pipeline: 8/20 against 3/20

Same model, same 20 issues (not the 20 above):

| | Shell agent, 250 steps | Pipeline |
|---|:---:|:---:|
| Resolved | **8/20** | 3/20 |
| Resolved only by this one | 5 | 0 |
| Average time per issue | 19 min | about 3 min |

The rule was written down before the run: the agent had to resolve at least 6. An earlier test with a limit of 60 steps, on 15 other
issues, went the other way: agent 3/15, pipeline 5/15. Details: [`results/a1/a3-notes.md`](results/a1/a3-notes.md),
[`results/a1/notes.md`](results/a1/notes.md)

### How to read this honestly

- **The second half is still to come.** The agent has not run on the other 20 of these 40 issues. The pipeline did better there (6/20), so the gap may
  shrink. The rule is fixed: the result counts as confirmed only if the agent resolves at least 6 of them.
- **Single runs.** One issue more or less is 5 points, and single issues change from run to run.
- **Public issues.** SWE-bench issues and their fixes are on the internet and may be in the model's training data. On one issue the agent
  quoted the official fix from memory.
- **These are not leaderboard scores.** 20 issues are a sample, drawn with a fixed seed from a few repositories.

### Ideas that did not help

Each had a rule fixed before the run. None was adopted:

| Idea | Result |
|---|---|
| New code search | Needed code in the prompt on 33 of 50 issues, against 32 |
| Prompt twice as large | 6/40 resolved, against 9/40 |
| Model writes a script that proves the bug | Too few correct scripts, twice |
| Following the running code to find the bug | Right function in the top 5 on 17 of 25 issues, against 16 |
| Patching in small steps | 3/15 resolved, against 5/15 |

All steps in one table, with known problems: [`docs/HANDOFF.md`](docs/HANDOFF.md). Every plan and rule: [`docs/DESIGN.md`](docs/DESIGN.md)

---

## How it works

```mermaid
flowchart LR
    I["<b>GitHub issue</b><br/>text only"] --> P
    I --> A

    subgraph PIPE["Pipeline (agent/)"]
        direction TB
        P["<b>Plan and find the code</b><br/>repo map · BM25 · embeddings"] --> R["<b>Write a test script</b><br/>a hint, it judges nothing"] --> W["<b>Patch</b><br/>search/replace edits"] --> T["<b>Run existing tests</b><br/>nothing may newly fail"]
        T -- "fail, up to 3 attempts" --> W
    end

    subgraph SHELL["Shell agent (scripts/a1/)"]
        direction TB
        A["<b>Model asks for one command</b>"] --> C["<b>Command runs in Docker</b><br/>no network, no git history"]
        C -- "output, up to 250 steps<br/>or 40 minutes" --> A
    end

    T --> G
    C -- "submitted patch" --> G
    H[("Hidden from both<br/>official fix and tests")] -. "read only here" .-> G
    G["<b>Official grading</b><br/>fresh container"]
```

**The pipeline** decides every step in code and calls the model fresh each time:

| Stage | What it does |
|---|---|
| **Plan** | Turns the issue into a hypothesis, steps and search terms, as checked JSON |
| **Localize** | A tree-sitter repo map and BM25 narrow the repo to 40 files, the model picks up to 5, embeddings rank the code in them |
| **Reproduce** | Writes a script that should fail because of the bug. Most of these scripts turned out wrong, so in newer runs they are only shown to the model as a hint |
| **Patch** | Search/replace edits on a fresh copy; the real diff comes from `git diff`; every edited file must compile |
| **Verify** | Existing tests near the change must not newly fail, in Docker without network |
| **Reflect** | The failure output goes into the next attempt |

**The shell agent** gives the model a terminal in the issue's container. It reads, runs and edits until it submits a patch or
reaches a limit. It is mini-SWE-agent v3.1.0, unchanged; our part is the setup, the limits, the isolation and the grading.

A Streamlit dashboard shows pipeline runs: plan, code, attempts, test output, the pipeline's own verdict next to the official one, and an Approve button for
the human.

---

## What makes the numbers trustworthy

1. **Neither system sees the answer.** Only `agent/oracle.py` and offline scoring scripts read the official fix and tests, after the system has
   finished. The shell agent gets no network, and the repo's git history is replaced by a single commit.
2. **Rules come before results.** The pass mark of each experiment is fixed before its run. Later changes are recorded as such.
3. **Separate issue sets.** Tuning happens on development issues. `data/eval20.json` is used only for final comparisons.
4. **The system's own "it works" is not trusted.** In the 40-issue run, the pipeline's tests accepted 16 patches, and 11 of them were wrong.
5. **Failures are published.** See the table above.

---

## Run it

**Requirements:** WSL2 or Linux, Python 3.11, [uv](https://docs.astral.sh/uv/), Docker, and an OpenAI-compatible model server or API key.

```bash
uv sync
cp .env.example .env              # fill in planner/coder base URL, key and model
uv run pytest -q                  # unit tests
uv run python -m scripts.run_one --instance django__django-11099
uv run streamlit run ui/app.py    # dashboard
uv run python -m scripts.run_batch --help
```

`scripts/llama.sh ornith9b` starts the local model with llama.cpp. The shell agent needs mini-SWE-agent v3.1.0 in
`~/tools/mini-swe-agent`. How to run, check and resume everything: [`docs/HANDOFF.md`](docs/HANDOFF.md)

---

## Known limits

- The agent often goes in circles: two of 20 runs repeated one command more than 70 times.
- Neither system reliably knows when its patch is wrong. 5 of the 12 patches the agent submitted were wrong.
- One issue at a time, because the model fills the graphics card.

## Next

- [ ] Second half of the agent test: the other 20 issues
- [ ] If confirmed: stop the agent when it repeats itself, tested on fresh issues
- [ ] Final comparison on `data/eval20.json`

---

## Earlier results (hackathon version)

The first version used qwen2.5-coder 7B. It resolved 0 of 12 gradable issues, and 1 of 4 (`django__django-11099`) with extra techniques switched on. These
numbers are not comparable with the ones above: SWE-bench's `hints_text`, later discussion that can reveal the fix, was part of the prompts for 9 of the 13
issues. The one issue it resolved had no hints. Hints have since been removed from all prompts.

Raw data: [`results/batch_results.md`](results/batch_results.md) · [`results/qwen-v2-full/batch_results.md`](results/qwen-v2-full/batch_results.md) · [`results/ablation.md`](results/ablation.md) · [`results/oracle_gold_check.json`](results/oracle_gold_check.json)

---

## Repository layout

```
agent/                the pipeline
  orchestrator.py     its steps, in order
  localize/           finding the code
  sandbox.py          Docker container for each issue
  patcher.py          search/replace edits
  oracle.py           official grading, the only module here that reads hidden data
  llm.py              client for any OpenAI-compatible model, with a disk cache
scripts/              runners, scoring and reports
  a1/                 the shell agent
ui/app.py             Streamlit dashboard
docs/                 HANDOFF.md, DESIGN.md
data/                 the issue sets
results/              reports of every experiment
tests/                496 unit tests
```

Built with Python, Docker SDK, llama.cpp, tree-sitter, rank-bm25, FastEmbed, Qdrant (in memory), pydantic, Streamlit and the `swebench` grader. No agent
framework in the pipeline.

---

<div align="center">

Built by **Shaik Mohammad Aadil** · B.Tech CSE, IIT Patna

</div>
