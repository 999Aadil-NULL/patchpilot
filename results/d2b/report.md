# v1 and flip scripts on dev issues

Written by `scripts/score_repro.py`. A good script fails before the gold patch and passes after it.

## All issues

| | p4-d2b-v1 | p4-d2b-flip |
|---|---|---|
| Issues | 15 | 15 |
| Accepted scripts | 13 | 3 |
| **Good scripts** (of the accepted ones) | 2/13 | 2/3 |
| WEAK scripts that are good (not counted above) | - | 1/5 |
| Final script calls a function the gold patch changes | 5/15 | 11/15 |
| - of the issues where the gold patch changes a function | 5/14 | 11/14 |
| Final script behaves differently with the gold patch | 3/15 | 8/15 |
| Model calls in REPRODUCE, mean | 1.5 | 5.9 |
| Model time in REPRODUCE, mean per issue | 18 s | 58 s |
| Clock time of REPRODUCE, mean per issue | 20 s | 65 s |

## django

| | p4-d2b-v1 | p4-d2b-flip |
|---|---|---|
| Issues | 10 | 10 |
| Accepted scripts | 9 | 2 |
| **Good scripts** (of the accepted ones) | 1/9 | 2/2 |
| WEAK scripts that are good (not counted above) | - | 1/3 |
| Final script calls a function the gold patch changes | 3/10 | 7/10 |
| - of the issues where the gold patch changes a function | 3/10 | 7/10 |
| Final script behaves differently with the gold patch | 2/10 | 5/10 |
| Model calls in REPRODUCE, mean | 1.3 | 6.3 |
| Model time in REPRODUCE, mean per issue | 17 s | 51 s |
| Clock time of REPRODUCE, mean per issue | 20 s | 57 s |

## pytest-dev

| | p4-d2b-v1 | p4-d2b-flip |
|---|---|---|
| Issues | 1 | 1 |
| Accepted scripts | 1 | 0 |
| **Good scripts** (of the accepted ones) | 1/1 | - |
| WEAK scripts that are good (not counted above) | - | - |
| Final script calls a function the gold patch changes | 0/1 | 0/1 |
| - of the issues where the gold patch changes a function | 0/0 | 0/0 |
| Final script behaves differently with the gold patch | 1/1 | 0/1 |
| Model calls in REPRODUCE, mean | 1.0 | 5.0 |
| Model time in REPRODUCE, mean per issue | 10 s | 141 s |
| Clock time of REPRODUCE, mean per issue | 10 s | 149 s |

## sympy

| | p4-d2b-v1 | p4-d2b-flip |
|---|---|---|
| Issues | 4 | 4 |
| Accepted scripts | 3 | 1 |
| **Good scripts** (of the accepted ones) | 0/3 | 0/1 |
| WEAK scripts that are good (not counted above) | - | 0/2 |
| Final script calls a function the gold patch changes | 2/4 | 4/4 |
| - of the issues where the gold patch changes a function | 2/4 | 4/4 |
| Final script behaves differently with the gold patch | 0/4 | 3/4 |
| Model calls in REPRODUCE, mean | 2.2 | 5.2 |
| Model time in REPRODUCE, mean per issue | 20 s | 54 s |
| Clock time of REPRODUCE, mean per issue | 24 s | 64 s |

## Checks

**p4-d2b-flip, grades:** STRONG 3, WEAK 5, NONE 7

Failed checks, over all 44 tries:

| Check | Failed |
|---|---|
| 7: JUDGE says that the result is the bug from the issue | 26 |
| 2: BODY runs on the buggy code and leaves a plain value in `got` | 6 |
| 6: a second reading of the issue gives the same EXPECTED | 5 |
| 1: BUGGY and EXPECTED are different literals | 2 |
| 5: QUOTE is in the issue | 1 |
| 0: the reply has all its parts | 1 |

## Issues

| Issue | p4-d2b-v1 | p4-d2b-flip |
|---|---|---|
| sympy__sympy-15678 | accepted, **not good**: fails with the gold patch too | STRONG, **not good**: fails with the gold patch too |
| django__django-12113 | accepted, **not good**: fails with the gold patch too | none (failed checks [[7], [7], [7], [7]]) |
| sympy__sympy-16503 | accepted, **not good**: fails with the gold patch too | WEAK, **not good**: fails with the gold patch too |
| sympy__sympy-18199 | none | none (failed checks [[7], [7], [7], [7]]) |
| django__django-15347 | accepted, **not good**: fails with the gold patch too | STRONG, good |
| django__django-14855 | accepted, **not good**: fails with the gold patch too | none (failed checks [[7], [7], [7], [7]]) |
| django__django-11999 | accepted, good | STRONG, good |
| django__django-14382 | accepted, **not good**: fails with the gold patch too | none (failed checks [[7], [7], [7], [7]]) |
| sympy__sympy-23191 | accepted, **not good**: fails with the gold patch too | WEAK, **not good**: fails with the gold patch too |
| pytest-dev__pytest-5227 | accepted, good | none (failed checks [[2], [2], [0], [7]]) |
| django__django-13964 | accepted, **not good**: fails with the gold patch too | none (failed checks [[2], [7], [7], [7]]) |
| django__django-13230 | none | none (failed checks [[7], [7], [7], [7]]) |
| django__django-13660 | accepted, **not good**: fails with the gold patch too | WEAK, **not good**: fails with the gold patch too |
| django__django-15819 | accepted, **not good**: fails with the gold patch too | WEAK, **not good**: fails with the gold patch too |
| django__django-16910 | accepted, **not good**: fails with the gold patch too | WEAK, good |

## Did the final script reach the bug?

On the unpatched code. Imports and setup do not count. "Differs": the script gives another result with the gold patch, so the real bug shaped what it did.

| Issue | Mode | Kind | Calls a changed function | Differs | Before | With the gold patch |
|---|---|---|---|---|---|---|
| sympy__sympy-15678 | p4-d2b-v1 | accepted | yes | no | `AssertionError: idiff(Eq(...)) raised 'IndexError': list index out of range` | `AssertionError: idiff(Eq(...)) raised 'IndexError': list index out of range` |
| sympy__sympy-15678 | p4-d2b-flip | STRONG | yes | no | `'IndexError'` | `'IndexError'` |
| django__django-12113 | p4-d2b-v1 | accepted | yes | no | `TypeError: User() got an unexpected keyword argument 'using'` | `TypeError: User() got an unexpected keyword argument 'using'` |
| django__django-12113 | p4-d2b-flip | NONE | no | no | `RecursionError: maximum recursion depth exceeded in comparison` | `RecursionError: maximum recursion depth exceeded in comparison` |
| sympy__sympy-16503 | p4-d2b-v1 | accepted | no | no | `TypeError: pretty() takes 1 positional argument but 2 were given` | `TypeError: pretty() takes 1 positional argument but 2 were given` |
| sympy__sympy-16503 | p4-d2b-flip | WEAK | yes | yes | `'  ∞        \n ___       \n ╲         \n  ╲   x    \n  ╱     + 3\n ╱         \n ‾‾‾       \nx = 1      \n\n---\n  ∞    \n ___   \n ╲     \n ` | `'  ∞        \n ___       \n ╲         \n  ╲        \n  ╱   x + 3\n ╱         \n ‾‾‾       \nx = 1      \n\n---\n  ∞    \n ___   \n ╲     \n ` |
| sympy__sympy-18199 | p4-d2b-v1 | none | yes | no | `passes` | `passes` |
| sympy__sympy-18199 | p4-d2b-flip | NONE | yes | yes | `0` | `[0]` |
| django__django-15347 | p4-d2b-v1 | accepted | yes | yes | `AssertionError: extra_tags round-trip failed: '' -> None` | `django.core.exceptions.ImproperlyConfigured: The session-based temporary message storage requires session middleware to be installed, and co` |
| django__django-15347 | p4-d2b-flip | STRONG | yes | yes | `['', None]` | `['', '']` |
| django__django-14855 | p4-d2b-v1 | accepted | no | no | `TypeError: 'DefaultAdminSite' object is not callable` | `TypeError: 'DefaultAdminSite' object is not callable` |
| django__django-14855 | p4-d2b-flip | NONE | no | no | `AttributeError: 'ArticleAdmin' object has no attribute 'get_empty_value_display'` | `AttributeError: 'ArticleAdmin' object has no attribute 'get_empty_value_display'` |
| django__django-11999 | p4-d2b-v1 | accepted | yes | yes | `AssertionError: get_foo_bar_display() clobbered by metaclass: got 'foo', expected 'something'` | `passes` |
| django__django-11999 | p4-d2b-flip | STRONG | yes | yes | `'foo'` | `'something'` |
| django__django-14382 | p4-d2b-v1 | accepted | no | no | `/opt/miniconda3/envs/testbed/bin/python: can't open file 'manage.py': [Errno 2] No such file or directory` | `/opt/miniconda3/envs/testbed/bin/python: can't open file 'manage.py': [Errno 2] No such file or directory` |
| django__django-14382 | p4-d2b-flip | NONE | no | no | `TypeError: Unknown option(s) for startapp command: run_from_argv. Valid options are: directory, extension, extensions, files, force_color, h` | `TypeError: Unknown option(s) for startapp command: run_from_argv. Valid options are: directory, extension, extensions, files, force_color, h` |
| sympy__sympy-23191 | p4-d2b-v1 | accepted | no | no | `AttributeError: 'CoordSys3D' object has no attribute 'xhat'` | `AttributeError: 'CoordSys3D' object has no attribute 'xhat'` |
| sympy__sympy-23191 | p4-d2b-flip | WEAK | yes | yes | `'⎛     ⎛y_C⎞    ⎛  5  ⎞⎞    \n⎜2⋅sin⎜───⎟ i_C⋅cos⎝10 ⋅t⎠⎟\n⎜     ⎜  3⎟           ⎟    \n⎜     ⎝10 ⎠           ⎟    \n⎜─────────────────────⎟` | `'⎛     ⎛y_C⎞    ⎛  5  ⎞⎞    \n⎜2⋅sin⎜───⎟⋅cos⎝10 ⋅t⎠⎟ i_C\n⎜     ⎜  3⎟           ⎟    \n⎜     ⎝10 ⎠           ⎟    \n⎜─────────────────────⎟` |
| pytest-dev__pytest-5227 | p4-d2b-v1 | accepted | no function changed | yes | `AssertionError: Default log format should include the logger name, got: mymodule.py                 42 DEBUG    test message` | `passes` |
| pytest-dev__pytest-5227 | p4-d2b-flip | NONE | no function changed | no | `'dummypath                   10 \x1b[32mINFO    \x1b[0m Test Message'` | `'dummypath                   10 \x1b[32mINFO    \x1b[0m Test Message'` |
| django__django-13964 | p4-d2b-v1 | accepted | no | no | `RuntimeError: Settings already configured.` | `RuntimeError: Settings already configured.` |
| django__django-13964 | p4-d2b-flip | NONE | yes | no | `__main__.DoesNotExist: Product matching query does not exist.` | `__main__.DoesNotExist: Product matching query does not exist.` |
| django__django-13230 | p4-d2b-v1 | none | no | no | `ModuleNotFoundError: No module named 'django.contrib.syndication.feeds'` | `ModuleNotFoundError: No module named 'django.contrib.syndication.feeds'` |
| django__django-13230 | p4-d2b-flip | NONE | yes | no | `AttributeError: 'NoneType' object has no attribute 'get_host'` | `AttributeError: 'NoneType' object has no attribute 'get_host'` |
| django__django-13660 | p4-d2b-v1 | accepted | no | no | `AssertionError: Expected django.__version__ to be printed via -c command. Got: ''` | `AssertionError: Expected django.__version__ to be printed via -c command. Got: ''` |
| django__django-13660 | p4-d2b-flip | WEAK | yes | yes | `"NameError: name 'django' is not defined"` | `'3.2'` |
| django__django-15819 | p4-d2b-v1 | accepted | no | no | `UnboundLocalError: local variable 'Shared' referenced before assignment` | `UnboundLocalError: local variable 'Shared' referenced before assignment` |
| django__django-15819 | p4-d2b-flip | WEAK | yes | yes | `"#   * Make sure each ForeignKey and OneToOneField has 'on_delete' set to the desired behavior\n    author = models.ForeignKey(DemoAuthor, m` | `"#   * Make sure each ForeignKey and OneToOneField has 'on_delete' set to the desired behavior\n    author = models.ForeignKey(DemoAuthor, m` |
| django__django-16910 | p4-d2b-v1 | accepted | no | no | `RuntimeError: Settings already configured.` | `RuntimeError: Settings already configured.` |
| django__django-16910 | p4-d2b-flip | WEAK | yes | yes | `['demo_main"."id', 'demo_main"."main_field_1', 'demo_secondary"."main_id', 'demo_secondary"."secondary_field_1', 'demo_secondary"."secondary` | `['demo_main"."id', 'demo_main"."main_field_1', 'demo_secondary"."main_id', 'demo_secondary"."secondary_field_1']` |

## Practice rounds

There were 3 practice rounds, all with `flip` only, on dev issues that had been read before. **These results are not
evidence.** The prompts and the code were changed after each round because of what these same issues showed, so they say
nothing about new issues. Only the 15 test issues count for the rule.

| | Issues | STRONG | good STRONG | WEAK | good WEAK | NONE |
|---|---|---|---|---|---|---|
| Round 1 | 10 | 2 | 2 | 4 | 0 | 4 |
| Round 2 | 20 | 4 | 3 | 7 | 2 | 9 |
| Round 3 | 20 | 5 | 4 | 4 | 3 | 11 |

Round 1 used 10 of the 20 issues. On those same 10:

| | Issues | STRONG | good STRONG | WEAK | good WEAK | NONE |
|---|---|---|---|---|---|---|
| Round 1 | 10 | 2 | 2 | 4 | 0 | 4 |
| Round 2 | 10 | 4 | 3 | 2 | 1 | 4 |
| Round 3 | 10 | 3 | 2 | 3 | 2 | 4 |

- Grades vary a lot between rounds: only django-12284 was STRONG in all three.
- Code changed during round 1, so its issues did not all run with the same version.
- Round 3 was started twice. The first start was stopped after 5 issues, without reading their results, to add the stable
  text of `got` (no memory addresses, sorted sets and dicts). The second start ran all 20.
- After round 3 one clear bug was fixed: a program without a `got` line was rejected without being run, although a program
  that shows an exception may have none. The two programs rejected this way in round 3 would not have shown the bug.
- Before the freeze, no round 3 issue was found that failed because dict order is hidden (see `notes.md`).
