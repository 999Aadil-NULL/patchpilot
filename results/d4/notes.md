# D4: what the practice runs show

Table and details per issue: `practice.md`, written by `scripts/compare_d4.py`. These are practice numbers on 15 issues that the prompts
and code were changed for, so they are no evidence. No final check was run (human decision, 2026-12-31).

- **No gain seen.** Officially resolved: the current pipeline (A) 5 of 15, `steps` (B) 3, with `flip` scripts (C) 3, with the value trail
  as well (D) 3. The gap is two issues, too small to call `steps` worse.
- **Patches apply now, but they are wrong.** `not_applied` fell from 2 to 0. Wrong fixes rose from 4 to 8 or 9. Our tests accepted
  9 (B), 8 (C) and 10 (D) wrong patches, against 2 with A.
- **The rounds seldom help.** 16 of the 27 wrong patches that our tests accepted passed in their first round, so no later round
  started. When the existing tests pass, nothing in the pipeline can tell a wrong patch from a right one.
- **The trail changed nothing in the count.** 6 of 15 issues had a trail in D. Two of them were resolved, and C resolved the same two.
- **Cost.** 9.6 (B) to 13.9 (C) model calls per issue against 7.9, and 114 to 154 s of model time against 95 s.

Before the last fixes, a first round of B (`results/d4-p1-b/`) also resolved 3 of 15, but not the same three: django-12983 instead of
pytest-5227. So single issues change between runs.

Ran only in unit tests: going on without a plan (`plan_failed` never happened), and the limit of 12 calls.
