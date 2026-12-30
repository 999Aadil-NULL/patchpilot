# D2: v1 and flip scripts on dev issues

Written by `scripts/score_repro.py`. A good script fails before the gold patch and passes after it.

| | p4-d2-v1 | p4-d2-flip |
|---|---|---|
| Issues | 15 | 15 |
| Accepted scripts | 9 | 0 |
| **Good scripts** (of the accepted ones) | 0/9 | - |
| WEAK scripts that are good (not counted above) | - | 1/3 |
| Model calls in REPRODUCE, mean | 1.9 | 3.3 |
| Model time in REPRODUCE, mean per issue | 19 s | 54 s |
| Clock time of REPRODUCE, mean per issue | 23 s | 60 s |

**p4-d2-flip, grades:** STRONG 0, WEAK 3, NONE 12

Failed checks, over all 43 tries:

| Check | Failed |
|---|---|
| 2: the passing script exits 0 on the buggy code | 32 |
| 6: a second reading of the issue gives the same EXPECTED | 5 |
| 0: the reply has all five parts | 4 |
| 5: QUOTE is in the issue | 4 |
| 1: BUGGY and EXPECTED are different literals | 1 |

| Issue | p4-d2-v1 | p4-d2-flip |
|---|---|---|
| django__django-12470 | none | none (failed checks [[2], [2], [2]]) |
| django__django-17051 | accepted, **not good**: fails with the gold patch too | none (failed checks [[0], [2], [2]]) |
| django__django-12284 | accepted, **not good**: fails with the gold patch too | none (failed checks [[0], [2], [2]]) |
| django__django-11019 | accepted, **not good**: fails with the gold patch too | none (failed checks [[2], [2], [2]]) |
| sympy__sympy-18057 | accepted, **not good**: fails with the gold patch too | none (failed checks [[5, 6], [5, 6], [5, 6]]) |
| django__django-15202 | none | none (failed checks [[2], [2], [2]]) |
| django__django-15851 | accepted, **not good**: fails with the gold patch too | WEAK, good |
| sympy__sympy-16281 | accepted, **not good**: fails with the gold patch too | none (failed checks [[2], [2], [2]]) |
| django__django-13321 | none | none (failed checks [[2], [1], [2]]) |
| django__django-15388 | none | WEAK, **not good**: fails with the gold patch too |
| sympy__sympy-13471 | accepted, **not good**: fails with the gold patch too | none (failed checks [[2], [2], [2]]) |
| django__django-13315 | accepted, **not good**: fails with the gold patch too | none (failed checks [[2], [2], [2]]) |
| django__django-14672 | accepted, **not good**: fails with the gold patch too | none (failed checks [[2], [2], [0]]) |
| django__django-14730 | none | WEAK, **not good**: fails with the gold patch too |
| sympy__sympy-19254 | none | none (failed checks [[2], [2], [2]]) |
