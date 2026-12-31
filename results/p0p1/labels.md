# P0 against P1: failure labels on data/dev40.json

One label per issue, the first that applies. Counts, not percentages: one issue is 2.5 points.

| | p4-p0-fill0 | p4-p1-merge |
|---|---|---|
| **resolved** | 9/40 | 6/40 |
| wrong_file | 4/40 | 3/40 |
| code_not_shown | 6/40 | 3/40 |
| not_applied | 5/40 | 5/40 |
| wrong_fix | 16/40 | 23/40 |

Also recorded:

| | p4-p0-fill0 | p4-p1-merge |
|---|---|---|
| Script accepted by our check | 0/40 | 0/40 |
| Agent-verified (old rule: script and tests pass) | 0/40 | 0/40 |
| Passed on tests only, no script | 16/40 | 22/40 |
| **Our checks rejected a correct patch** \* | 4/40 | 2/40 |
| **Our checks accepted a wrong patch** | 11/40 | 18/40 |
| - of these, with a script that passed | 0/40 | 0/40 |
| Stopped before PATCH | 1/40 | 1/40 |
| Grading found no test results (see notes) | 2/40 | 1/40 |
| PATCH prompt tokens, mean | 4,968 | 12,182 |
| Model time per issue, mean | 106 s | 138 s |
| Model time per issue, median | 55 s | 90 s |
| Wall time per issue, mean | 189 s | 213 s |

\* Only the final attempt of a run is graded, so a correct earlier attempt would not be counted.

| Issue | p4-p0-fill0 | p4-p1-merge | Wall time |
|---|---|---|---|
| django__django-12284 | code_not_shown | wrong_fix | 234 s / 328 s |
| django__django-15851 | wrong_fix | **resolved** | 84 s / 338 s |
| django__django-12113 | not_applied | not_applied | 59 s / 232 s |
| django__django-11019 | code_not_shown | not_applied | 87 s / 150 s |
| sympy__sympy-14817 | wrong_fix | wrong_fix | 168 s / 163 s |
| django__django-14855 | **resolved** | wrong_fix | 135 s / 121 s |
| django__django-15388 | not_applied | wrong_fix | 85 s / 86 s |
| sympy__sympy-13471 | **resolved** | **resolved** | 182 s / 307 s |
| django__django-13315 | wrong_fix | wrong_fix | 71 s / 98 s |
| sympy__sympy-18835 | not_applied | not_applied | 65 s / 83 s |
| sympy__sympy-18057 | wrong_fix | wrong_fix | 679 s / 310 s |
| django__django-15252 | wrong_fix | wrong_fix | 236 s / 170 s |
| sympy__sympy-11897 | code_not_shown | code_not_shown | 480 s / 325 s |
| sympy__sympy-16503 | wrong_fix | wrong_fix | 161 s / 563 s |
| django__django-14667 | wrong_file | wrong_file | 241 s / 221 s |
| django__django-14672 | **resolved** | **resolved** | 52 s / 74 s |
| django__django-11999 | wrong_file | **resolved** | 268 s / 70 s |
| django__django-15202 | not_applied | wrong_fix | 76 s / 89 s |
| django__django-14730 | wrong_fix | wrong_fix | 291 s / 80 s |
| sympy__sympy-15678 | wrong_fix | wrong_fix | 337 s / 302 s |
| django__django-14382 | **resolved** | not_applied | 277 s / 204 s |
| django__django-16910 | code_not_shown | wrong_fix | 295 s / 79 s |
| django__django-15790 | wrong_fix | wrong_fix | 78 s / 106 s |
| django__django-13768 | wrong_fix | code_not_shown | 93 s / 95 s |
| sympy__sympy-21055 | wrong_fix | wrong_fix | 151 s / 194 s |
| django__django-15320 | wrong_file | wrong_file | 5 s / 4 s |
| django__django-15819 | wrong_fix | wrong_fix | 117 s / 201 s |
| django__django-13230 | **resolved** | wrong_fix | 291 s / 138 s |
| django__django-15789 | **resolved** | wrong_fix | 375 s / 281 s |
| sympy__sympy-20212 | code_not_shown | code_not_shown | 449 s / 672 s |
| django__django-12308 | wrong_fix | wrong_fix | 58 s / 263 s |
| django__django-13321 | wrong_fix | wrong_fix | 72 s / 103 s |
| django__django-16046 | **resolved** | **resolved** | 85 s / 84 s |
| sympy__sympy-21171 | not_applied | wrong_fix | 58 s / 321 s |
| django__django-16041 | **resolved** | **resolved** | 76 s / 290 s |
| sympy__sympy-16281 | wrong_fix | wrong_fix | 240 s / 555 s |
| sympy__sympy-17655 | wrong_fix | wrong_fix | 134 s / 125 s |
| django__django-16229 | wrong_file | wrong_file | 101 s / 185 s |
| django__django-11815 | **resolved** | wrong_fix | 185 s / 354 s |
| sympy__sympy-23191 | code_not_shown | not_applied | 434 s / 150 s |

Notes:

- p4-p0-fill0, django__django-12284: NO PARSEABLE TEST OUTPUT; 6 cached calls, so its time is too low
- p4-p0-fill0, django__django-15851: 5 cached calls, so its time is too low
- p4-p0-fill0, django__django-12113: 7 cached calls, so its time is too low
- p4-p0-fill0, django__django-11019: 4 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-14817: 3 cached calls, so its time is too low
- p4-p0-fill0, django__django-14855: 4 cached calls, so its time is too low
- p4-p0-fill0, django__django-15388: 8 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-13471: 6 cached calls, so its time is too low
- p4-p0-fill0, django__django-13315: 6 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-18835: 3 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-18057: 4 cached calls, so its time is too low
- p4-p0-fill0, django__django-15252: 3 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-11897: 3 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-16503: 6 cached calls, so its time is too low
- p4-p0-fill0, django__django-14667: 4 cached calls, so its time is too low
- p4-p0-fill0, django__django-14672: 4 cached calls, so its time is too low
- p4-p0-fill0, django__django-11999: 5 cached calls, so its time is too low
- p4-p0-fill0, django__django-15202: 6 cached calls, so its time is too low
- p4-p0-fill0, django__django-14730: NO PARSEABLE TEST OUTPUT; 7 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-15678: 4 cached calls, so its time is too low
- p4-p0-fill0, django__django-14382: 4 cached calls, so its time is too low
- p4-p0-fill0, django__django-16910: 6 cached calls, so its time is too low
- p4-p0-fill0, django__django-15790: 4 cached calls, so its time is too low
- p4-p0-fill0, django__django-13768: 3 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-21055: 3 cached calls, so its time is too low
- p4-p0-fill0, django__django-15320: stopped before PATCH; LLMError: complete_json(Plan) failed after repair: no valid JSON object found in response (Expecting ',' delimiter: line 3 column 170 (char 187)); 2 cached calls, so its time is too low
- p4-p0-fill0, django__django-15819: 6 cached calls, so its time is too low
- p4-p0-fill0, django__django-13230: 6 cached calls, so its time is too low
- p4-p0-fill0, django__django-15789: 3 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-20212: 3 cached calls, so its time is too low
- p4-p0-fill0, django__django-12308: 3 cached calls, so its time is too low
- p4-p0-fill0, django__django-13321: 6 cached calls, so its time is too low
- p4-p0-fill0, django__django-16046: 4 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-21171: 3 cached calls, so its time is too low
- p4-p0-fill0, django__django-16041: 5 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-16281: 7 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-17655: 3 cached calls, so its time is too low
- p4-p0-fill0, django__django-16229: 3 cached calls, so its time is too low
- p4-p0-fill0, django__django-11815: 4 cached calls, so its time is too low
- p4-p0-fill0, sympy__sympy-23191: 6 cached calls, so its time is too low
- p4-p1-merge, django__django-12284: NO PARSEABLE TEST OUTPUT; 6 cached calls, so its time is too low
- p4-p1-merge, django__django-15851: 4 cached calls, so its time is too low
- p4-p1-merge, django__django-12113: 5 cached calls, so its time is too low
- p4-p1-merge, django__django-11019: 3 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-14817: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-14855: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-15388: 5 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-13471: 5 cached calls, so its time is too low
- p4-p1-merge, django__django-13315: 4 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-18835: 3 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-18057: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-15252: 3 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-11897: 3 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-16503: 4 cached calls, so its time is too low
- p4-p1-merge, django__django-14667: 4 cached calls, so its time is too low
- p4-p1-merge, django__django-14672: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-11999: 4 cached calls, so its time is too low
- p4-p1-merge, django__django-15202: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-14730: 4 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-15678: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-14382: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-16910: 5 cached calls, so its time is too low
- p4-p1-merge, django__django-15790: 4 cached calls, so its time is too low
- p4-p1-merge, django__django-13768: 3 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-21055: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-15320: stopped before PATCH; LLMError: complete_json(Plan) failed after repair: no valid JSON object found in response (Expecting ',' delimiter: line 3 column 170 (char 187)); 2 cached calls, so its time is too low
- p4-p1-merge, django__django-15819: 5 cached calls, so its time is too low
- p4-p1-merge, django__django-13230: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-15789: 4 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-20212: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-12308: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-13321: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-16046: 4 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-21171: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-16041: 5 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-16281: 5 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-17655: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-16229: 3 cached calls, so its time is too low
- p4-p1-merge, django__django-11815: 5 cached calls, so its time is too low
- p4-p1-merge, sympy__sympy-23191: 3 cached calls, so its time is too low
