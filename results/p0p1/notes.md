# P0 against P1: what the result means

Numbers: `report.md` and `labels.md`, written by `scripts/compare_fill.py`. Rule and design: `docs/DESIGN.md`, "P0 against P1".

**By the fixed rule new runs go back to `HARNESS_FILL=0`.** P0 resolved 9 of 40 issues, P1 (`merge`) 6 of 40.

- **How strong this is.** 7 issues were resolved by only one of the two: 5 by P0, 2 by P1. If both were equally good, a split at
  least this uneven would come up in about 45% of tests. So this does not show that `merge` is worse. It shows no gain, and the rule
  asked for "at least as many".
- **More code was shown, but fewer patches were right.** The needed code was missing from the prompt in 6 issues with P0 and in 3
  with P1, as D1b predicted. But wrong fixes rose from 16 to 23. On the 5 issues that only P0 resolved, P1's prompt did show the
  code to change; it wrote a wrong fix on 4 and an edit that did not apply on 1.
- **Our tests accept too much.** With scripts as hints only, 11 of the 16 patches they accepted in P0 were wrong, and 18 of 22 in
  P1.
- **Correct patches that we did not accept.** Our tests rejected one in each run, django-11815 (P0) and django-15851 (P1). Both times
  the failing test expects the old behaviour, and the official fix changes that test. The others were never tested: on
  django-14672 (both runs) no related test file was found, and on django-13230 and django-15789 (P0) one of several edits did not
  apply, although the rest was enough.
- **PLAN.** django-15320 stopped there in both runs, on the same cached reply: `Expecting ',' delimiter: line 3 column 170 (char 187)`.
  It also stopped there in D1b and D3.
- **Grading without test results:** django-12284 (both runs) and django-14730 (P0). Counted as not resolved, as in S2.

The first version of `report.md` said "0 newly failing" for the correct patches we did not accept, because it read an empty field.
Only that text was corrected after the run. No count changed.

## Limits

One run per setting, at temperature 0.6. All 40 issues were used before in D2, D2b or D3, for scripts and rankings. Few of them had ever
been patched. The time P1 needs for retrieval is too low in the table, because its embeddings were already on disk (D1b: median 17 s).
