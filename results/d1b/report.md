# How much code the prompt shows: extra, 50 issues

Written by `scripts/eval_retrieval.py --fill-report`. The last column is for information only.

|  | (a) v1 today | (b) v1 filled | (c) v1 and v2 merged | v1 filled to 12,000 |
|---|---|---|---|---|
| Gold file found | 43/50 | 43/50 | 48/50 | 43/50 |
| Gold function found | 37/50 | 38/50 | 43/50 | 43/50 |
| **All lines to edit visible** | 37/50 | 36/50 | 42/50 | 43/50 |
| Tokens of code, median | 3442 | 5988 | 11991 | 11979 |
| Tokens of code, largest | 7474 | 6000 | 12000 | 12000 |
| Retrieval time per issue, mean of 50 | 56.9 s | 56.9 s | 96.4 s | 56.9 s |

(b) against (a): -1, needed +3. (c) against (b): +6, needed +4. By the rule: `HARNESS_FILL=merge`.

- django (25 issues), all lines visible: (a) v1 today 20, (b) v1 filled 19, (c) v1 and v2 merged 22, v1 filled to 12,000 20
- psf (1 issues), all lines visible: (a) v1 today 1, (b) v1 filled 1, (c) v1 and v2 merged 1, v1 filled to 12,000 1
- pytest-dev (3 issues), all lines visible: (a) v1 today 2, (b) v1 filled 2, (c) v1 and v2 merged 2, v1 filled to 12,000 3
- sympy (21 issues), all lines visible: (a) v1 today 14, (b) v1 filled 14, (c) v1 and v2 merged 17, v1 filled to 12,000 19

**(b) v1 filled against (a) v1 today:** won 1 (sympy__sympy-15308); lost 2 (django__django-13768, sympy__sympy-21055)

**(c) v1 and v2 merged against (b) v1 filled:** won 6 (django__django-13925, django__django-14667, django__django-15320, sympy__sympy-14308, sympy__sympy-21055, sympy__sympy-23262); lost 0 (none)

**v1 ended with an error (1):** django__django-15320: PLAN: complete_json(Plan) failed after repair: no valid JSON object found in response (Expecting ',' delimiter: line 3 column 170 (char 187))

| Issue | (a) v1 today | (b) v1 filled | (c) v1 and v2 merged | v1 filled to 12,000 |
|---|---|---|---|---|
| django__django-11133 | lines | lines | lines | lines |
| django__django-11283 | lines | lines | lines | lines |
| django__django-11630 | lines | lines | lines | lines |
| django__django-11742 | lines | lines | lines | lines |
| django__django-11797 | - | - | - | - |
| django__django-11815 | lines | lines | lines | lines |
| django__django-12308 | lines | lines | lines | lines |
| django__django-12589 | lines | lines | lines | lines |
| django__django-12983 | lines | lines | lines | lines |
| django__django-13401 | lines | lines | lines | lines |
| django__django-13757 | lines | lines | lines | lines |
| django__django-13768 | lines | function | function | lines |
| django__django-13925 | - | - | lines | - |
| django__django-14667 | - | - | lines | - |
| django__django-14787 | lines | lines | lines | lines |
| django__django-14999 | lines | lines | lines | lines |
| django__django-15252 | lines | lines | lines | lines |
| django__django-15320 | - | - | lines | - |
| django__django-15789 | lines | lines | lines | lines |
| django__django-15790 | lines | lines | lines | lines |
| django__django-16041 | lines | lines | lines | lines |
| django__django-16046 | lines | lines | lines | lines |
| django__django-16229 | - | - | - | - |
| django__django-16595 | lines | lines | lines | lines |
| django__django-16816 | lines | lines | lines | lines |
| psf__requests-863 | lines | lines | lines | lines |
| pytest-dev__pytest-5103 | file | file | file | lines |
| pytest-dev__pytest-5221 | lines | lines | lines | lines |
| pytest-dev__pytest-5495 | lines | lines | lines | lines |
| sympy__sympy-11897 | file | file | file | lines |
| sympy__sympy-13043 | lines | lines | lines | lines |
| sympy__sympy-13480 | lines | lines | lines | lines |
| sympy__sympy-13773 | file | file | file | lines |
| sympy__sympy-14308 | file | file | lines | lines |
| sympy__sympy-14817 | lines | lines | lines | lines |
| sympy__sympy-15308 | file | lines | lines | lines |
| sympy__sympy-15346 | - | - | file | - |
| sympy__sympy-15609 | lines | lines | lines | lines |
| sympy__sympy-16988 | lines | lines | lines | lines |
| sympy__sympy-17655 | lines | lines | lines | lines |
| sympy__sympy-18835 | lines | lines | lines | lines |
| sympy__sympy-20212 | file | file | file | lines |
| sympy__sympy-20442 | lines | lines | lines | lines |
| sympy__sympy-20639 | lines | lines | lines | lines |
| sympy__sympy-21055 | lines | function | lines | lines |
| sympy__sympy-21171 | lines | lines | lines | lines |
| sympy__sympy-21847 | lines | lines | lines | lines |
| sympy__sympy-22714 | lines | lines | lines | lines |
| sympy__sympy-23262 | - | - | lines | - |
| sympy__sympy-24213 | lines | lines | lines | lines |
