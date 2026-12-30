# Retrieval on the check half of dev100 (50 issues)

Written by `scripts/eval_retrieval.py`. All versions fill 6,000 tokens, except the last column, which is the real v1 prompt without that limit (information only).

| | v1 without LLM | full v1 | v2 | v1 prompt today |
|---|---|---|---|---|
| Gold file found | 35/50 | 43/50 | 44/50 | 43/50 |
| Gold function found | 29/47 | 35/47 | 34/47 | 30/47 |
| **All lines to edit visible** | 28/50 | 32/50 | 33/50 | 28/50 |
| Time per issue, mean of 47 without cached model replies | 21.8 s | 44.2 s | 32.8 s | |
| - of it model time | 0 s | 30.2 s | 0 s | |

`v2` against full v1, all lines visible: +1. Rule on the check half: at least +4.

- django (27 issues), all lines visible: v1-nollm 17, v1-full 20, v2 20, v1-today 18
- pallets (2 issues), all lines visible: v1-nollm 1, v1-full 1, v2 1, v1-today 1
- psf (1 issues), all lines visible: v1-nollm 0, v1-full 0, v2 0, v1-today 0
- pytest-dev (5 issues), all lines visible: v1-nollm 2, v1-full 3, v2 4, v1-today 3
- sympy (15 issues), all lines visible: v1-nollm 8, v1-full 8, v2 8, v1-today 6

**Lost by v2, visible with full v1 (5):** sympy__sympy-17022, django__django-12497, pytest-dev__pytest-5413, django__django-12915, sympy__sympy-19487

**Won by v2 (6):** sympy__sympy-20049, django__django-15498, pytest-dev__pytest-5692, django__django-11910, sympy__sympy-19007, pytest-dev__pytest-8906

**Full v1 ended with an error (0):** none

| Issue | v1 without LLM | full v1 | v2 | v1 prompt today |
|---|---|---|---|---|
| django__django-14580 | - | - | - | - |
| sympy__sympy-13437 | lines | lines | lines | lines |
| sympy__sympy-17022 | lines | lines | - | file |
| sympy__sympy-11870 | - | - | file | - |
| sympy__sympy-22840 | lines | lines | lines | lines |
| pallets__flask-5063 | function | function | function | function |
| django__django-13658 | lines | lines | lines | lines |
| django__django-11848 | lines | lines | lines | lines |
| django__django-12497 | lines | lines | file | lines |
| pytest-dev__pytest-7373 | lines | lines | lines | lines |
| django__django-11583 | lines | lines | lines | file |
| sympy__sympy-13031 | - | file | - | file |
| django__django-12708 | lines | lines | lines | lines |
| django__django-16873 | lines | lines | lines | lines |
| django__django-10924 | - | lines | lines | lines |
| django__django-15213 | - | - | - | - |
| pytest-dev__pytest-5413 | - | lines | file | lines |
| pallets__flask-4045 | lines | lines | lines | lines |
| django__django-13590 | lines | lines | lines | lines |
| django__django-14017 | lines | lines | lines | lines |
| sympy__sympy-13647 | lines | lines | lines | lines |
| sympy__sympy-20049 | lines | file | lines | file |
| sympy__sympy-18532 | lines | lines | lines | lines |
| django__django-13028 | lines | lines | lines | lines |
| django__django-15695 | lines | lines | lines | lines |
| django__django-14915 | - | lines | lines | file |
| psf__requests-2148 | file | function | function | function |
| django__django-12747 | lines | lines | lines | lines |
| django__django-16820 | - | file | file | file |
| sympy__sympy-20154 | lines | lines | lines | lines |
| django__django-15498 | lines | - | lines | - |
| sympy__sympy-12454 | lines | lines | lines | lines |
| django__django-15902 | lines | lines | lines | lines |
| pytest-dev__pytest-5692 | function | function | lines | function |
| django__django-13448 | lines | lines | lines | lines |
| django__django-14752 | lines | lines | lines | lines |
| django__django-13265 | file | file | file | file |
| django__django-11905 | - | function | file | function |
| pytest-dev__pytest-7490 | lines | lines | lines | lines |
| django__django-12915 | lines | lines | function | lines |
| django__django-11910 | - | - | lines | - |
| sympy__sympy-20322 | - | - | - | - |
| django__django-14238 | - | lines | lines | lines |
| django__django-11049 | - | lines | lines | lines |
| django__django-16527 | lines | lines | lines | lines |
| sympy__sympy-19007 | - | function | lines | file |
| pytest-dev__pytest-8906 | file | file | lines | file |
| sympy__sympy-19487 | file | lines | file | file |
| sympy__sympy-20590 | - | - | - | - |
| sympy__sympy-16106 | file | file | file | file |
