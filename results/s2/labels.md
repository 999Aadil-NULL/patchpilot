# S2: failure labels on eval20

One label per issue, the first that applies. Counts, not percentages: one issue is 5 points.

| | p4-b1-qwen7b | p4-b2-ornith9b |
|---|---|---|
| **resolved** | 0/20 | 4/20 official, 3 hold up |
| wrong_file | 7/20 | 5/20 |
| code_not_shown | 4/20 | 2/20 |
| not_applied | 2/20 | 1/20 |
| wrong_fix | 7/20 | 8/20 |

Also recorded:

| | p4-b1-qwen7b | p4-b2-ornith9b |
|---|---|---|
| Script accepted by our check | 12/20 | 14/20 |
| Agent-verified (old rule: script and tests pass) | 0/20 | 2/20 |
| Passed on tests only, no script | 2/20 | 3/20 |
| **Our checks rejected a correct patch** \* | 0/20 | 4/20 |
| **Our checks accepted a wrong patch** | 2/20 | 5/20 |
| - of these, with a script that passed | 0/20 | 2/20 |
| Stopped before PATCH | 1/20 | 1/20 |
| Grading found no test results (see notes) | 4/20 | 0/20 |
| PATCH prompt tokens, mean | 4,238 | 5,442 |
| Model time per issue, mean | 123 s | 190 s |
| Model time per issue, median | 87 s | 135 s |
| Wall time per issue, mean | 206 s | 246 s |

\* Only the final attempt of a run is graded, so a correct earlier attempt would not be counted.

| Issue | p4-b1-qwen7b | p4-b2-ornith9b | Wall time |
|---|---|---|---|
| django__django-11099 | wrong_file | **resolved** | 18 s / 143 s |
| sympy__sympy-12481 | not_applied | **resolved** | 857 s / 371 s |
| pytest-dev__pytest-7432 | wrong_fix | not_applied | 214 s / 688 s |
| django__django-13551 | wrong_fix | wrong_fix | 83 s / 200 s |
| django__django-12184 | wrong_file | **resolved** | 346 s / 166 s |
| django__django-14016 | code_not_shown | **resolved** | 116 s / 335 s |
| sympy__sympy-18698 | code_not_shown | wrong_file | 335 s / 238 s |
| sympy__sympy-12171 | wrong_fix | wrong_fix | 227 s / 141 s |
| sympy__sympy-12236 | wrong_file | wrong_file | 77 s / 153 s |
| pytest-dev__pytest-7220 | wrong_file | wrong_file | 74 s / 146 s |
| pytest-dev__pytest-11148 | wrong_file | wrong_fix | 76 s / 357 s |
| pallets__flask-4992 | wrong_fix | wrong_fix | 177 s / 98 s |
| sympy__sympy-21612 | wrong_file | wrong_file | 236 s / 212 s |
| pytest-dev__pytest-6116 | wrong_fix | wrong_fix | 227 s / 210 s |
| django__django-14155 | wrong_fix | wrong_fix | 150 s / 202 s |
| django__django-11001 | code_not_shown | code_not_shown | 344 s / 443 s |
| sympy__sympy-15345 | not_applied | wrong_file | 117 s / 29 s |
| sympy__sympy-15011 | code_not_shown | code_not_shown | 140 s / 134 s |
| django__django-16408 | wrong_fix | wrong_fix | 186 s / 483 s |
| pytest-dev__pytest-9359 | wrong_file | wrong_fix | 126 s / 167 s |

Notes:

- p4-b1-qwen7b, django__django-11099: stopped before PATCH; LLMError: complete_json(Plan) failed after repair: no valid JSON object found in response (Invalid \escape: line 8 column 44 (char 657))
- p4-b1-qwen7b, sympy__sympy-12481: NO PARSEABLE TEST OUTPUT
- p4-b1-qwen7b, sympy__sympy-18698: 1 cached calls, so its time is too low
- p4-b1-qwen7b, pytest-dev__pytest-7220: 1 cached calls, so its time is too low
- p4-b1-qwen7b, pytest-dev__pytest-11148: 1 cached calls, so its time is too low
- p4-b1-qwen7b, pytest-dev__pytest-6116: NO PARSEABLE TEST OUTPUT
- p4-b1-qwen7b, django__django-11001: NO PARSEABLE TEST OUTPUT
- p4-b1-qwen7b, django__django-16408: NO PARSEABLE TEST OUTPUT
- p4-b2-ornith9b, sympy__sympy-15345: stopped before PATCH; LLMError: complete_json(Plan) failed after repair: no valid JSON object found in response (Invalid \escape: line 4 column 404 (char 579))
- p4-b2-ornith9b, django__django-12184: resolved officially, but does not hold up: the patch drops the first positional URL argument, and official grading never runs tests/urlpatterns_reverse, where existing tests fail.
