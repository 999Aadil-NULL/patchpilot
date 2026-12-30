# Retrieval on the tune half of dev100 (50 issues)

Written by `scripts/eval_retrieval.py`. All versions fill 6,000 tokens, except the last column, which is the real v1 prompt without that limit (information only).

| | v1 without LLM | full v1 | v2 | v1 prompt today |
|---|---|---|---|---|
| Gold file found | 32/50 | 41/50 | 45/50 | 40/50 |
| Gold function found | 29/48 | 37/48 | 37/48 | 33/48 |
| **All lines to edit visible** | 27/50 | 35/50 | 38/50 | 32/50 |
| Time per issue, mean of 18 without cached model replies | 7.9 s | 69.4 s | 4.2 s | |
| - of it model time | 0 s | 32.1 s | 0 s | |

`v2` against full v1, all lines visible: +3. Rule on the check half: at least +4.

- django (34 issues), all lines visible: v1-nollm 19, v1-full 24, v2 28, v1-today 23
- pytest-dev (2 issues), all lines visible: v1-nollm 0, v1-full 1, v2 1, v1-today 1
- sympy (14 issues), all lines visible: v1-nollm 8, v1-full 10, v2 9, v1-today 8

**Lost by v2, visible with full v1 (5):** django__django-15388, sympy__sympy-23191, django__django-15819, sympy__sympy-21614, pytest-dev__pytest-7168

**Won by v2 (8):** django__django-12470, django__django-12284, django__django-11019, django__django-11999, pytest-dev__pytest-5227, django__django-12453, sympy__sympy-24066, django__django-15814

**Full v1 ended with an error (0):** none

| Issue | v1 without LLM | full v1 | v2 | v1 prompt today |
|---|---|---|---|---|
| django__django-12470 | - | - | lines | - |
| django__django-17051 | lines | lines | lines | lines |
| django__django-12284 | - | file | lines | file |
| django__django-11019 | function | function | lines | function |
| sympy__sympy-18057 | lines | lines | lines | lines |
| django__django-15202 | lines | lines | lines | lines |
| django__django-15851 | - | lines | lines | lines |
| sympy__sympy-16281 | - | lines | lines | lines |
| django__django-13321 | lines | lines | lines | lines |
| django__django-15388 | - | lines | file | lines |
| sympy__sympy-13471 | lines | lines | lines | lines |
| django__django-13315 | lines | lines | lines | lines |
| django__django-14672 | lines | lines | lines | lines |
| django__django-14730 | lines | lines | lines | file |
| sympy__sympy-19254 | lines | lines | lines | lines |
| sympy__sympy-15678 | lines | lines | lines | lines |
| django__django-12113 | - | lines | lines | lines |
| sympy__sympy-16503 | lines | lines | lines | lines |
| sympy__sympy-18199 | function | function | function | function |
| django__django-15347 | lines | lines | lines | lines |
| django__django-14855 | lines | lines | lines | lines |
| django__django-11999 | - | - | lines | - |
| django__django-14382 | lines | lines | lines | lines |
| sympy__sympy-23191 | - | lines | file | file |
| django__django-16400 | - | - | - | - |
| pytest-dev__pytest-5227 | file | file | lines | file |
| django__django-13964 | lines | lines | lines | lines |
| django__django-13230 | lines | lines | lines | lines |
| sympy__sympy-21379 | - | - | - | - |
| django__django-13660 | lines | lines | lines | lines |
| django__django-15819 | - | lines | file | lines |
| django__django-16910 | - | lines | lines | file |
| django__django-15781 | lines | lines | lines | lines |
| django__django-15738 | - | - | file | - |
| sympy__sympy-21614 | - | lines | file | - |
| django__django-14997 | - | - | - | - |
| django__django-12700 | lines | lines | lines | lines |
| sympy__sympy-24102 | lines | lines | lines | lines |
| django__django-13447 | lines | lines | lines | lines |
| sympy__sympy-24152 | lines | lines | lines | lines |
| django__django-11964 | lines | lines | lines | lines |
| django__django-17087 | - | - | - | - |
| django__django-14411 | lines | lines | lines | lines |
| pytest-dev__pytest-7168 | - | lines | - | lines |
| django__django-12453 | function | function | lines | lines |
| sympy__sympy-24066 | lines | - | lines | - |
| django__django-16255 | lines | lines | lines | lines |
| django__django-15814 | file | - | lines | - |
| sympy__sympy-12419 | - | file | file | file |
| django__django-12286 | lines | lines | lines | lines |
