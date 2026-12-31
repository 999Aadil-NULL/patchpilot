# Did `got` change? The signal test for D4

Written by `scripts/eval_signal.py`. Saved STRONG and WEAK flip scripts, run on the buggy code and with patches.

33 different scripts for 25 of 40 issues. The other issues have no STRONG or WEAK script, so the signal says nothing about them.

How often `got` changes, over all pairs of a script and a patch:

| | Gold patches | Officially correct patches | Wrong patches |
|---|---|---|---|
| **All scripts** | 24/33 | 8/10 | 25/42 |
| STRONG | 9/11 | 2/2 | 5/16 |
| WEAK | 15/22 | 6/8 | 20/26 |
| One script per issue (information only) | 19/25 | 5/6 | 20/32 |

**Rule, fixed before the run:** use the signal if gold patches change `got` in at least 9 of 10 scripts (24 of 33) and at least a third of the wrong patches leave it unchanged (17 of 42). **Not passed.**

- Scripts whose result differs between two runs on the buggy code: none
- Changed only because the script now crashes: p4-d2b-flip-sympy__sympy-16503 with P0, p4-d2b-flip-sympy__sympy-16503 with P1, p4-d2-flip-django__django-14730 with P0, d2b-dev2-flip-django__django-14730 with P0, d2b-dev2-flip-django__django-14730 with P1, p4-d3-flip-django__django-13768 with P1, p4-d3-flip-django__django-15789 with P1, p4-d3-flip-django__django-12308 with P0

| Script | Grade | Gold | P0, P1 | Buggy | With the gold patch |
|---|---|---|---|---|---|
| d2b-dev1 django__django-12284 | STRONG | changed | P0 (wrong) **same**, P1 (wrong) **same** | `'C'` | `'output3'` |
| d2b-dev2 django__django-12284 | STRONG | changed | P0 (wrong) **same**, P1 (wrong) **same** | `'C'` | `'output3'` |
| d3veto django__django-12284 | STRONG | changed | P0 (wrong) **same**, P1 (wrong) **same** | `'C'` | `'output3'` |
| p4-d2 django__django-15851 | WEAK | changed | P0 (wrong) changed, P1 (correct) changed | `['psql', '-U', 'postgres', '-h', 'localhost', '-p', '5432', 'some_database', '-c', 'select` | `['psql', '-U', 'postgres', '-h', 'localhost', '-p', '5432', '-c', 'select * from some_tabl` |
| d2b-dev1 django__django-15851 | WEAK | changed | P0 (wrong) changed, P1 (correct) changed | `['psql', '-U', 'postgres', '-h', 'localhost', '-p', '5432', 'some_database', '-c', 'select` | `['psql', '-U', 'postgres', '-h', 'localhost', '-p', '5432', '-c', 'select * from some_tabl` |
| d2b-dev2 django__django-15851 | WEAK | changed | P0 (wrong) changed, P1 (correct) changed | `['psql', 'somedbname', '-c', 'select * from some_table;']` | `['psql', '-c', 'select * from some_table;', 'somedbname']` |
| d2b-dev3 django__django-15851 | WEAK | changed | P0 (wrong) changed, P1 (correct) changed | `['psql', '-U', 'someuser', '-h', 'somehost', '-p', '5432', 'somedbname', '-c', 'select * f` | `['psql', '-U', 'someuser', '-h', 'somehost', '-p', '5432', '-c', 'select * from some_table` |
| d2b-dev1 django__django-11019 | WEAK | **same** | P0 (wrong) **same** | `[]` | `[]` |
| d2b-dev2 django__django-11019 | STRONG | changed | P0 (wrong) changed | `['text-editor-extras.js', 'color-picker.js', 'text-editor.js']` | `['text-editor.js', 'text-editor-extras.js', 'color-picker.js']` |
| p4-d3 sympy__sympy-14817 | WEAK | changed | P0 (wrong) changed, P1 (wrong) changed | `'SympifyError'` | `None` |
| p4-d2 django__django-15388 | WEAK | **same** | P1 (wrong) **same** | `False` | `False` |
| p4-d3 sympy__sympy-18835 | WEAK | **same** | - | `['T', 'H', 'I', 'S', 'T', 'L', 'E']` | `['T', 'H', 'I', 'S', 'T', 'L', 'E']` |
| d2b-dev3 sympy__sympy-18057 | WEAK | changed | P0 (wrong) changed, P1 (wrong) changed | `'AttributeError'` | `'no error'` |
| p4-d2b sympy__sympy-16503 | WEAK | changed | P0 (wrong) changed, P1 (wrong) changed | `'  ∞        \n ___       \n ╲         \n  ╲   x    \n  ╱     + 3\n ╱         \n ‾‾‾       ` | `'  ∞        \n ___       \n ╲         \n  ╲        \n  ╱   x + 3\n ╱         \n ‾‾‾       ` |
| p4-d3 django__django-14667 | WEAK | **same** | P1 (wrong) changed | `[]` | `[]` |
| d2b-dev2 django__django-14672 | WEAK | **same** | P0/P1 (correct) **same** | `'AttributeError'` | `'AttributeError'` |
| d2b-dev3 django__django-14672 | STRONG | changed | P0/P1 (correct) changed | `'TypeError'` | `'no error'` |
| p4-d2b django__django-11999 | STRONG | changed | P0 (wrong) **same**, P1 (correct) changed | `'foo'` | `'something'` |
| p4-d2 django__django-14730 | WEAK | **same** | P0 (wrong) changed, P1 (wrong) changed | `'no error'` | `'no error'` |
| d2b-dev2 django__django-14730 | WEAK | changed | P0 (wrong) changed, P1 (wrong) changed | `[]` | `'[<Warning: level=30, msg=\'related_name has no effect on ManyToManyField with a symmetric` |
| p4-d2b sympy__sympy-15678 | STRONG | **same** | P0 (wrong) changed, P1 (wrong) changed | `'IndexError'` | `'IndexError'` |
| p4-d2b django__django-16910 | WEAK | changed | P1 (wrong) **same** | `['demo_main"."id', 'demo_main"."main_field_1', 'demo_secondary"."main_id', 'demo_secondary` | `['demo_main"."id', 'demo_main"."main_field_1', 'demo_secondary"."main_id', 'demo_secondary` |
| p4-d3 django__django-13768 | WEAK | **same** | P0 (wrong) **same**, P1 (wrong) changed | `(['boom'], 0)` | `(['boom'], 0)` |
| p4-d3 sympy__sympy-21055 | STRONG | changed | P0 (wrong) **same**, P1 (wrong) **same** | `'arg(a)'` | `'0'` |
| p4-d2b django__django-15819 | WEAK | changed | P0 (wrong) **same**, P1 (wrong) changed | `"#   * Make sure each ForeignKey and OneToOneField has 'on_delete' set to the desired beha` | `"#   * Make sure each ForeignKey and OneToOneField has 'on_delete' set to the desired beha` |
| p4-d3 django__django-15789 | WEAK | changed | P0 (correct) changed, P1 (wrong) changed | `"TypeError: json_script() got an unexpected keyword argument 'encoder'"` | `'<script type="application/json">"custom:1.5"</script>'` |
| p4-d3 sympy__sympy-20212 | STRONG | changed | P0 (wrong) changed | `{'0**-oo': '0', '0**oo': '0'}` | `{'0**-oo': 'zoo', '0**oo': '0'}` |
| p4-d3 django__django-12308 | WEAK | changed | P0 (wrong) changed, P1 (wrong) **same** | `"{'foo': 'bar'}"` | `'{"foo": "bar"}'` |
| p4-d3 django__django-16046 | WEAK | changed | P0/P1 (correct) **same** | `'N,one'` | `'None'` |
| p4-d3 sympy__sympy-21171 | STRONG | changed | P1 (wrong) changed | `'TypeError'` | `'no error'` |
| p4-d3 sympy__sympy-17655 | STRONG | **same** | P0 (wrong) **same**, P1 (wrong) **same** | `'GeometryError'` | `'GeometryError'` |
| p4-d3 django__django-11815 | WEAK | changed | P0 (correct) changed, P1 (wrong) changed | `"models.CharField(default=__main__.Status('Good'), max_length=128)"` | `"models.CharField(default=__main__.Status['GOOD'], max_length=128)"` |
| p4-d2b sympy__sympy-23191 | WEAK | changed | - | `'⎛     ⎛y_C⎞    ⎛  5  ⎞⎞    \n⎜2⋅sin⎜───⎟ i_C⋅cos⎝10 ⋅t⎠⎟\n⎜     ⎜  3⎟           ⎟    \n⎜ ` | `'⎛     ⎛y_C⎞    ⎛  5  ⎞⎞    \n⎜2⋅sin⎜───⎟⋅cos⎝10 ⋅t⎠⎟ i_C\n⎜     ⎜  3⎟           ⎟    \n⎜ ` |
