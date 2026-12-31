# A3: the shell agent with 250 steps against P0

Numbers per issue: `a3.md`, written by `scripts/a1/report.py`. Patches: `a3.json`. Setup and rule: `docs/DESIGN.md`, A3. The full
transcripts are in `runs/a1/a3/` and are not in git.

**The agent resolved 8 of 20 issues, P0 3 of 20. The fixed rule needed at least 6, so the agent becomes the new direction.**

mini-SWE-agent v3.1.0, ornith9b, thinking off, 250 steps, 40 minutes per issue. One run per issue, graded officially.

| Issue | Agent | P0 | Steps | Time | What went wrong for the agent | Failure label of P0 |
|---|---|---|---|---|---|---|
| django-11019 | no | no | 151 | 40 min limit | no change: 151 steps of tracing the merge logic | code not shown |
| django-11999 | **resolved** | no | 123 | 847 s | | wrong file |
| django-12308 | **resolved** | no | 58 | 279 s | | wrong fix |
| django-13230 | **resolved** | **resolved** | 130 | 711 s | | |
| django-13321 | no | no | 47 | 299 s | wrong fix: no crash any more, but the required log warning is missing | wrong fix |
| django-13768 | no | no | 51 | 170 s | wrong fix: logs the exception, but not with the text the test wants | wrong fix |
| django-14382 | **resolved** | **resolved** | 29 | 141 s | | |
| django-14667 | no | no | step limit | 1,804 s | not finished: 81 steps repeated the step before | wrong file |
| django-15789 | **resolved** | **resolved** | step limit | 1,582 s | | |
| django-15790 | **resolved** | no | 135 | 1,117 s | | wrong fix |
| django-15819 | no | no | 106 | 888 s | wrong fix: only for relations to the same table | wrong fix |
| django-16229 | no | no | 233 | 40 min limit | no change: wrote the old code back again and again | wrong file |
| sympy-14817 | **resolved** | no | 90 | 460 s | | wrong fix |
| sympy-16281 | no | no | step limit | 2,233 s | not finished: was drawing a new product sign | wrong fix |
| sympy-16503 | no | no | 223 | 40 min limit | no change: 223 steps of debug scripts | wrong fix |
| sympy-17655 | no | no | step limit | 1,598 s | not finished: wrote the official fix at step 9 and took it out again | wrong fix |
| sympy-18057 | no | no | 103 | 504 s | wrong fix: catches the error, but `x` still equals an object that prints as `x` | wrong fix |
| sympy-18835 | no | no | 211 | 40 min limit | not finished: breaks generators; 75 steps repeated the step before | edit not applied |
| sympy-21055 | **resolved** | no | 59 | 366 s | | wrong fix |
| sympy-21171 | no | no | 34 | 232 s | wrong fix: no crash any more, but the brackets are not placed as the test wants | edit not applied |

- **Resolved by one side only.** Agent: django-11999, django-12308, django-15790, sympy-14817, sympy-21055. P0: none.
- **Time.** 19.0 minutes per issue on average (median 14.5), 6.3 hours in all. P0: 186 s (median 142 s), which is too low because some
  replies came from its cache. So the agent needs roughly six times as long.
- **Steps.** 139 on average (median 126). 14 of 20 issues went past 60.

**How the agent failed (12 issues)**

1. **Wrong fix, submitted as finished, 5 issues:** django-13321, django-13768, django-15819, sympy-18057, sympy-21171.
2. **Not finished when a limit came, 4 issues:** django-14667, sympy-16281, sympy-17655, sympy-18835. The change that existed was graded.
3. **No change at all, 3 issues:** django-11019, django-16229, sympy-16503.

P0's 17 failures: 11 wrong fix, 3 wrong file, 2 edit not applied, 1 code not shown.

**What is behind the result**

- **A submitted patch is a useful sign.** 7 of the 12 patches the agent submitted itself are right, against 1 of the 8 runs that reached a limit.
  P0's own tests accepted 8 patches on these issues, of which 1 is right.
- **The higher limit helped.** The correct code first appeared by step 53 on five of the 8 issues, and at step 70 or later on
  django-11999, django-15789 and django-15790. This was read from the transcripts afterwards; it is not a second run with 60 steps.
- **Long runs mostly go in circles.** Of the 8 runs that reached a limit, two spent 75 and 81 steps on exact repeats, and on django-16229 the
  agent wrote "I'm clearly stuck in a loop" several times and went on. These 8 took 4.7 of the 6.3 hours and gave 1 resolved issue.
  A stop for repeated commands could save much of that time; not tested.
- **The correct patches look right beyond official grading.** All 8 were read next to the official fix. Two were also tested: on
  sympy-14817, 23 expressions print exactly as with the official fix, and on django-15789, 3,248 related tests give the same result as
  with it. The other 6 were only read.

**Limits of this result**

- **Training data.** SWE-bench issues and their fixes are public and may be in ornith9b's training data. On 11 of 20 issues the agent wrote about "the
  actual fix", often with a ticket number. On django-11999 it quoted the official condition from memory at step 44, before it changed
  anything. What it recalled was often wrong too: 3 of these 11 are resolved, against 5 of the other 9. P0 uses the same
  model, so this does not explain the difference by itself, but the agent has far more chances to recall something.
- **One run per issue.** 8 against 3 is a difference of 5 issues. Single issues change between runs.
- **The draw was hard for P0.** P0 resolved 3 of these 20 and 6 of the other 20 of its 40 issues. The agent did not run on those. The draw and both
  counts were written down before the run.
- **Two failures are close.** On django-13768 and sympy-21171 the tests ask for an exact text that the issue does not give. They count as not
  resolved, for both sides.
- **All 20 issues have now been read closely** and are no longer untouched.
