# A1: mini-SWE-agent with ornith9b against the pipeline, 15 issues

Written by `scripts/a1/report.py`. Run `main`, thinking off; pipeline run `d4-base-a`. One run each, graded officially.

| | Agent | Pipeline |
|---|---|---|
| **Officially resolved** | 3/15 | 5/15 |
| Resolved only here | 1 | 3 |
| Clock time, mean / median | 421 / 433 s | 98 / 92 s |
| Steps, mean / median / most | 54.5 / 60 / 61 | |

How the agent ended: LimitsExceeded 10, Submitted 5.
Where the patch came from: tree 7, submission 5, none 3.

The pipeline's time is `duration_s` of its batch; replies that came from its cache make it too low.

| Issue | Agent | Pipeline | End | Steps | Time | Model time | Largest context | Summaries | Commands stopped | Format errors | Patch |
|---|---|---|---|---|---|---|---|---|---|---|---|
| django__django-11133 | **resolved** | **resolved** | Submitted | 33 | 179 s | 145 s | 15086 | 0 | 0 | 0 | submission |
| django__django-11797 | no (no patch) | no | LimitsExceeded | 61 | 433 s | 400 s | 36211 | 1 | 0 | 0 | none |
| django__django-12470 | no | no | LimitsExceeded | 60 | 756 s | 721 s | 41246 | 0 | 0 | 1 | tree |
| django__django-12983 | no | **resolved** | Submitted | 46 | 208 s | 188 s | 17853 | 0 | 0 | 0 | submission |
| django__django-13660 | **resolved** | **resolved** | Submitted | 25 | 134 s | 116 s | 11872 | 0 | 0 | 0 | submission |
| django__django-13964 | **resolved** | no | LimitsExceeded | 61 | 669 s | 633 s | 35800 | 1 | 0 | 1 | tree |
| django__django-15347 | no | **resolved** | LimitsExceeded | 60 | 533 s | 503 s | 31566 | 0 | 0 | 0 | tree |
| django__django-16816 | no | no | LimitsExceeded | 60 | 701 s | 671 s | 33614 | 0 | 0 | 1 | tree |
| django__django-17051 | no (no patch) | no | LimitsExceeded | 60 | 224 s | 197 s | 30576 | 0 | 0 | 0 | none |
| pytest-dev__pytest-5103 | no | no | LimitsExceeded | 60 | 541 s | 522 s | 37317 | 1 | 0 | 1 | tree |
| pytest-dev__pytest-5227 | no | **resolved** | Submitted | 57 | 238 s | 202 s | 26108 | 0 | 0 | 0 | submission |
| sympy__sympy-13043 | no (no patch) | no | LimitsExceeded | 60 | 404 s | 372 s | 27611 | 0 | 0 | 0 | none |
| sympy__sympy-18199 | no | no | Submitted | 55 | 444 s | 408 s | 34164 | 0 | 0 | 0 | submission |
| sympy__sympy-19254 | no (NO PARSEABLE TEST OUTPUT) | no | LimitsExceeded | 60 | 500 s | 477 s | 24601 | 0 | 0 | 1 | tree |
| sympy__sympy-20639 | no | no | LimitsExceeded | 60 | 347 s | 303 s | 25508 | 0 | 0 | 0 | tree |
