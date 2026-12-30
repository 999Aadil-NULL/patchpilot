# D3 trace walk, offline: dev scripts

Written by `scripts/eval_walk.py`. One row is one saved flip script.

Scripts: 29. Left out because the gold patch changes no existing function: 0.

**All scripts: 29**

| Right function in the | (a) retrieval alone | (b) walk alone | (c) retrieval, walk raised | (d) retrieval, most-called raised |
|---|---|---|---|---|
| top 1 | 4 | 6 | 9 | 9 |
| top 3 | 15 | 8 | 14 | 14 |
| top 5 | 17 | 17 | 20 | 20 |
| top 10 | 17 | 18 | 20 | 20 |
| top 20 | 23 | 19 | 26 | 23 |

**STRONG: 11**

| Right function in the | (a) retrieval alone | (b) walk alone | (c) retrieval, walk raised | (d) retrieval, most-called raised |
|---|---|---|---|---|
| top 1 | 2 | 1 | 4 | 2 |
| top 3 | 5 | 3 | 5 | 5 |
| top 5 | 6 | 8 | 9 | 9 |
| top 10 | 6 | 9 | 9 | 9 |
| top 20 | 9 | 9 | 10 | 9 |

**WEAK: 18**

| Right function in the | (a) retrieval alone | (b) walk alone | (c) retrieval, walk raised | (d) retrieval, most-called raised |
|---|---|---|---|---|
| top 1 | 2 | 5 | 5 | 7 |
| top 3 | 10 | 5 | 9 | 9 |
| top 5 | 11 | 9 | 11 | 11 |
| top 10 | 11 | 9 | 11 | 11 |
| top 20 | 14 | 10 | 16 | 14 |

The dev scripts repeat issues and were used to tune the walk, so these numbers are not evidence.

(c) against (a), top 5: +3, needed +3. Won: django__django-12284, django__django-12284, django__django-12284. Lost: none (at most 1). (c) 20 against (d) 20, needed more. **By the rule: not accepted.**

- The right function ran in 22 of 29 scripts and was somewhere on the path in 21.
- Traces over 300,000 line events (partial): 0. Stopped after 120 s: 0. Walks that hit the visit limit: 0.
- Line events: 37 to 84,329, median 1,559.
- Time per script: container start median 0.8 s, longest 1.4 s; both runs of the recorder median 2.2 s, longest 5.9 s; walk median 0.2 s, longest 2.0 s.

| Script | Grade | Start | Line events | Functions called | On the path | Right function ran | a | b | c | d |
|---|---|---|---|---|---|---|---|---|---|---|
| d2b-dev1 django__django-11019 | WEAK | got | 632 | 23 | 16 | no | 1 | - | 3 | 3 |
| d2b-dev1 django__django-12284 | STRONG | got | 1,559 | 68 | 15 | yes | 12 | 5 | 5 | 4 |
| d2b-dev1 django__django-12286 | STRONG | got | 7,641 | 195 | 5 | yes | 2 | 3 | 1 | 3 |
| d2b-dev1 django__django-13265 | WEAK | got | 520 | 21 | 10 | no | 87 | - | 93 | 93 |
| d2b-dev1 django__django-15851 | WEAK | got | 53 | 1 | 1 | yes | 3 | 1 | 1 | 1 |
| d2b-dev1 sympy__sympy-21379 | WEAK | exception | 78,635 | 368 | 143 | yes | - | 4 | 17 | - |
| d2b-dev2 django__django-11019 | STRONG | got | 676 | 25 | 18 | yes | 1 | 1 | 1 | 1 |
| d2b-dev2 django__django-12284 | STRONG | got | 1,559 | 68 | 15 | yes | 12 | 5 | 5 | 4 |
| d2b-dev2 django__django-12470 | WEAK | got | 3,040 | 168 | 103 | yes | 11 | 32 | 14 | 17 |
| d2b-dev2 django__django-14672 | WEAK | exception | 1,062 | 63 | 2 | no | 2 | - | 2 | 2 |
| d2b-dev2 django__django-14730 | WEAK | got | 7,834 | 162 | 74 | yes | 13 | 26 | 17 | 20 |
| d2b-dev2 django__django-15213 | WEAK | got | 2,699 | 193 | 80 | no | 234 | - | 240 | 236 |
| d2b-dev2 django__django-15851 | WEAK | got | 37 | 1 | 1 | yes | 3 | 1 | 1 | 1 |
| d2b-dev2 django__django-17051 | WEAK | exception | 2,468 | 176 | 109 | yes | 5 | 14 | 5 | 5 |
| d2b-dev2 sympy__sympy-18057 | WEAK | exception | 593 | 18 | 13 | yes | 3 | 4 | 2 | 1 |
| d2b-dev2 sympy__sympy-19254 | STRONG | exception | 1,297 | 48 | 39 | yes | 1 | 4 | 1 | 1 |
| d2b-dev2 sympy__sympy-21379 | STRONG | exception | 78,022 | 351 | 143 | yes | - | 4 | 17 | - |
| d2b-dev3 django__django-12284 | STRONG | got | 1,558 | 68 | 15 | yes | 12 | 6 | 5 | 4 |
| d2b-dev3 django__django-12286 | STRONG | got | 271 | 23 | 5 | yes | 2 | 3 | 1 | 3 |
| d2b-dev3 django__django-13028 | WEAK | exception | 4,298 | 203 | 30 | yes | 1 | 1 | 1 | 1 |
| d2b-dev3 django__django-14672 | STRONG | exception | 13,190 | 237 | 92 | yes | 2 | 4 | 2 | 2 |
| d2b-dev3 django__django-15213 | STRONG | got | 3,584 | 191 | 70 | no | 234 | - | 241 | 236 |
| d2b-dev3 django__django-15851 | WEAK | got | 42 | 1 | 1 | yes | 3 | 1 | 1 | 1 |
| d2b-dev3 django__django-17051 | STRONG | got | 2,464 | 164 | 38 | yes | 5 | - | 5 | 5 |
| d2b-dev3 sympy__sympy-18057 | WEAK | exception | 593 | 18 | 13 | yes | 3 | 4 | 2 | 1 |
| d2b-dev3 sympy__sympy-21379 | WEAK | exception | 84,329 | 361 | 148 | yes | - | 4 | 17 | - |
| p4-d2 django__django-14730 | WEAK | got | 2,789 | 92 | 2 | no | 13 | - | 15 | 20 |
| p4-d2 django__django-15388 | WEAK | got | 326 | 30 | 20 | no | 3 | - | 4 | 4 |
| p4-d2 django__django-15851 | WEAK | got | 45 | 1 | 1 | yes | 3 | 1 | 1 | 1 |

`-` means that the function is not in the list at all.

## Value trails

- d2b-dev1 django__django-11019: `(none)`
- d2b-dev1 django__django-12284: `value: None (__init__) -> 'field_foo' (set_attributes_from_name) -> 'C' (_get_FIELD_display) -> fails in the script`
- d2b-dev1 django__django-12286: `value: '?: (translation.E004) You have provided a value for the LANGUAGE_CODE setting th' (__str__) -> fails in the script`
- d2b-dev1 django__django-13265: `value: 'LookImage' (__init__) -> fails in the script`
- d2b-dev1 django__django-15851: `user: 'postgres' (settings_to_cmd_args_env) -> fails in the script`
- d2b-dev1 sympy__sympy-21379: `value: 'pi' (_print) -> fails in _parallel_poly_from_expr`
- d2b-dev2 django__django-11019: `value: False (__init__) -> fails in the script`
- d2b-dev2 django__django-12284: `value: None (__init__) -> 'field_foo' (set_attributes_from_name) -> 'C' (_get_FIELD_display) -> fails in the script`
- d2b-dev2 django__django-12470: `is_ref: 'demo_parent' (find_ordering_name) -> False (get_order_by) -> 'SELECT "demo_parent"."id", "demo_child"."parent_ptr_id" FROM "demo_child" INNER ' (__str__) -> fails in the script`
- d2b-dev2 django__django-14672: `module: '__main__' (__new__) -> fails in ProxyParent`
- d2b-dev2 django__django-14730: `(none)`
- d2b-dev2 django__django-15213: `value: None (_new_instance) -> 'AND' (__init__) -> fails in the script`
- d2b-dev2 django__django-15851: `dbname: 'somedbname' (settings_to_cmd_args_env) -> fails in the script`
- d2b-dev2 django__django-17051: `value: None (_execute_with_wrappers) -> False (execute) -> fails in execute`
- d2b-dev2 sympy__sympy-18057: `name: 'y' (auto_symbol) -> "Symbol ('x' ).y " (stringify_expr) -> fails in eval_expr`
- d2b-dev2 sympy__sympy-19254: `value: 6499158144467496985 (__hash__) -> fails in abs`
- d2b-dev2 sympy__sympy-21379: `value: 'pi' (_print) -> fails in _parallel_poly_from_expr`
- d2b-dev3 django__django-12284: `value: None (__init__) -> 'field_foo' (set_attributes_from_name) -> 'C' (_get_FIELD_display) -> fails in the script`
- d2b-dev3 django__django-12286: `value: '?: (translation.E004) You have provided a value for the LANGUAGE_CODE setting th' (__str__) -> fails in the script`
- d2b-dev3 django__django-13028: `(none)`
- d2b-dev3 django__django-14672: `module: '__main__' (__new__) -> True (__init__) -> fails in __hash__`
- d2b-dev3 django__django-15213: `value: None (__init__) -> 'AND' (__init__) -> fails in the script`
- d2b-dev3 django__django-15851: `user: 'someuser' (settings_to_cmd_args_env) -> fails in the script`
- d2b-dev3 django__django-17051: `value: 'MyModel' (contribute_to_class) -> 'my model' (camel_case_to_spaces) -> 'demo' (contribute_to_class) -> ... -> None (__init__) -> 'id' (set_attributes_from_name) -> None (_get_pk_val) -> fails in the script`
- d2b-dev3 sympy__sympy-18057: `name: 'y' (auto_symbol) -> "Symbol ('x' ).y " (stringify_expr) -> fails in eval_expr`
- d2b-dev3 sympy__sympy-21379: `value: 'pi' (_print) -> fails in _parallel_poly_from_expr`
- p4-d2 django__django-14730: `module: '__main__' (__new__) -> fails in the script`
- p4-d2 django__django-15388: `value: 'templates' (get_dirs) -> fails in the script`
- p4-d2 django__django-15851: `user: 'postgres' (settings_to_cmd_args_env) -> fails in the script`
