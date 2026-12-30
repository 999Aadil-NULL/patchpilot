# S2 follow-up: every attempt graded

Measurement only. The official results stay as they are (`labels.md`); these numbers use grades the agent
never sees. An attempt marked `partial` had apply errors, so its diff holds only some of its edits.

| | p4-b1-qwen7b | p4-b2-ornith9b |
|---|---|---|
| Official: submitted attempt correct | 0/20 | 4/20 official, 3 hold up |
| Any attempt correct | 0/20 | 4/20 official, 3 hold up |
| Correct attempt exists, but another was submitted | 0/20 | 0/20 |
| - of these, an earlier correct attempt was replaced | 0/20 | 0/20 |

p4-b2-ornith9b, django__django-12184: the patch drops the first positional URL argument, and official grading never runs tests/urlpatterns_reverse, where existing tests fail.

## p4-b1-qwen7b

| Issue | Attempts, in order | Submitted |
|---|---|---|
| django__django-11099 | stopped before PATCH | - |
| sympy__sympy-12481 | no change, no change, wrong (partial) | 3 |
| pytest-dev__pytest-7432 | wrong, wrong, wrong | 2 |
| django__django-13551 | wrong | 1 |
| django__django-12184 | wrong (partial), wrong (partial), no change | 2 |
| django__django-14016 | wrong, wrong, wrong (partial) | 2 |
| sympy__sympy-18698 | no change, no change, no change | - |
| sympy__sympy-12171 | wrong, no change, wrong | 3 |
| sympy__sympy-12236 | no change, no change, no change | - |
| pytest-dev__pytest-7220 | wrong | 1 |
| pytest-dev__pytest-11148 | no change, no change, no change | - |
| pallets__flask-4992 | wrong, wrong, wrong | 3 |
| sympy__sympy-21612 | wrong, wrong, wrong (partial) | 2 |
| pytest-dev__pytest-6116 | no change, wrong, wrong | 3 |
| django__django-14155 | wrong, wrong, no change | 2 |
| django__django-11001 | no change, no change, wrong (partial) | 3 |
| sympy__sympy-15345 | no change, wrong (partial), wrong (partial) | 3 |
| sympy__sympy-15011 | no change, no change, no change | - |
| django__django-16408 | wrong, wrong (partial), wrong (partial) | 1 |
| pytest-dev__pytest-9359 | no change, no change, no change | - |

## p4-b2-ornith9b

| Issue | Attempts, in order | Submitted |
|---|---|---|
| django__django-11099 | no change, **correct** (partial), **correct** | 3 |
| sympy__sympy-12481 | no change, **correct**, wrong | 2 |
| pytest-dev__pytest-7432 | no change, no change, no change | - |
| django__django-13551 | wrong, wrong, wrong | 3 |
| django__django-12184 | **correct**, wrong (partial), no change | 1 |
| django__django-14016 | **correct**, no change, no change | 1 |
| sympy__sympy-18698 | no change, no change, wrong | 3 |
| sympy__sympy-12171 | no change, wrong, wrong | 3 |
| sympy__sympy-12236 | no change, no change, wrong | 3 |
| pytest-dev__pytest-7220 | wrong, no change, no change | 1 |
| pytest-dev__pytest-11148 | wrong, wrong (partial), wrong | 1 |
| pallets__flask-4992 | wrong | 1 |
| sympy__sympy-21612 | no change, wrong, no change | 2 |
| pytest-dev__pytest-6116 | wrong, wrong, wrong | 1 |
| django__django-14155 | wrong (partial), wrong (partial), wrong | 3 |
| django__django-11001 | no change, no change, wrong | 3 |
| sympy__sympy-15345 | stopped before PATCH | - |
| sympy__sympy-15011 | wrong | 1 |
| django__django-16408 | wrong, wrong, wrong | 2 |
| pytest-dev__pytest-9359 | no change, wrong, wrong | 3 |
