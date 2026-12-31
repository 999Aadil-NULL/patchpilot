# A1: the shell agent against the pipeline

Numbers per issue: `main.md`, written by `scripts/a1/report.py`. Patches: `main.json`. Setup and rule: `docs/DESIGN.md`, A1. The full
transcripts are in `runs/a1/main/` and are not in git.

**The agent resolved 3 of 15 issues, the pipeline 5 of 15. By the fixed rule (5 or fewer) the agent is not better on this hardware.**

| Issue | Agent | Pipeline | Steps | Time | Bug reproduced before the first edit | What went wrong for the agent |
|---|---|---|---|---|---|---|
| django-11133 | **resolved** | **resolved** | 33 | 179 s | yes | |
| django-11797 | no | no | limit | 433 s | yes, but never edited | still looking for the cause |
| django-12470 | no | no | limit | 756 s | yes | wrong fix; it saw an existing test fail and had no steps left |
| django-12983 | no | **resolved** | 46 | 208 s | yes | wrong fix: replaces every underscore, not only those at the ends |
| django-13660 | **resolved** | **resolved** | 25 | 134 s | yes | |
| django-13964 | **resolved** | no | limit | 669 s | yes | |
| django-15347 | no | **resolved** | limit | 533 s | yes | wrong fix: `None` becomes `''`; it saw this and had no steps left |
| django-16816 | no | no | limit | 701 s | yes | wrong fix: both target tests still fail |
| django-17051 | no | no | limit | 224 s | yes, but never edited | read code for 48 steps, then ran out |
| pytest-5103 | no | no | limit | 541 s | yes | unfinished: the new code has no effect |
| pytest-5227 | no | **resolved** | 57 | 238 s | no | wrong fix: not the format that the issue spells out |
| sympy-13043 | no | no | limit | 404 s | no | worked on another function with the same name |
| sympy-18199 | no | no | 55 | 444 s | yes, with another input | wrong fix: only prime moduli, the official test also needs composite ones |
| sympy-19254 | no | no | limit | 500 s | no, the issue asks for a new formula | unfinished: the module can no longer be imported |
| sympy-20639 | no | no | limit | 347 s | yes | wrong fix: breaks an existing test; it saw this and had no steps left |

- **Limits.** 10 of 15 reached 60 steps. None reached 40 minutes, and no command was stopped after 60 s. Five replies
  were cut off at 8,192 tokens. For those 10 the change that
  existed was graded; 3 had none and 1 was correct.
- **Steps and time.** 54.5 steps per issue on average (median 60). 421 s per issue on average (median 433 s), against 139 s (130 s) for the
  pipeline. The pipeline's time in `main.md` is lower because some of its replies came from the cache; 139 s is from `results/d4/practice.md`.
- **Reproducing.** It reproduced the bug before its first edit on 12 of 15 issues, two of which it never edited. Reproducing
  was not enough: of the other 10, 3 are resolved.

**The three most common ways it failed (12 issues)**

1. **Wrong fix, 7 issues:** django-12470, django-12983, django-15347, django-16816, pytest-5227, sympy-18199, sympy-20639. On three of
   them it had already seen that the patch was wrong when its steps ran out. The three that it submitted itself it believed to be right.
2. **No change at all, 3 issues:** django-11797, django-17051, sympy-13043. All steps went into reading and debugging.
3. **Unfinished code, 2 issues:** pytest-5103, sympy-19254.

**Also seen**

- **Single issues change between runs.** In the trial, with the same settings, sympy-13043 was edited in the right function. In this run the
  agent never found it. With one run per issue, 3 against 5 is a small difference; it shows no gain, not that the agent is worse.
- **Steps were the limit, not the hardware.** The agent used 7 of its 40 minutes on average. Whether more steps would help was
  not tested. The limit was fixed before the run, so raising it now would be post hoc.
- **It often looks for the real fix.** It ran `git log`, `git show` or `git blame` on 13 of 15 issues and found one commit each time. On sympy-13043 it
  repeated "let me look at the actual SymPy fix" for 25 steps and named a pull request from memory. Hiding the history was needed.
- **Summaries did not help.** Three issues reached 70% of the context. The summary was complete each time, but the next step was "I'll start
  by exploring the codebase".
- Two issues have 61 model calls, because the summary is counted after the limit is checked.
