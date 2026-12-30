# D3 trace walk, offline: final scripts

Written by `scripts/eval_walk.py`. One row is one saved flip script.

Scripts: 25. Left out because the gold patch changes no existing function: 0.

**All scripts: 25**

| Right function in the | (a) retrieval alone | (b) walk alone | (c) retrieval, walk raised | (d) retrieval, most-called raised |
|---|---|---|---|---|
| top 1 | 12 | 6 | 14 | 12 |
| top 3 | 14 | 9 | 15 | 15 |
| top 5 | 16 | 11 | 17 | 17 |
| top 10 | 19 | 12 | 19 | 21 |
| top 20 | 22 | 14 | 22 | 23 |

**STRONG: 8**

| Right function in the | (a) retrieval alone | (b) walk alone | (c) retrieval, walk raised | (d) retrieval, most-called raised |
|---|---|---|---|---|
| top 1 | 3 | 1 | 3 | 3 |
| top 3 | 3 | 1 | 3 | 3 |
| top 5 | 5 | 3 | 5 | 4 |
| top 10 | 6 | 4 | 6 | 7 |
| top 20 | 6 | 5 | 7 | 7 |

**WEAK: 17**

| Right function in the | (a) retrieval alone | (b) walk alone | (c) retrieval, walk raised | (d) retrieval, most-called raised |
|---|---|---|---|---|
| top 1 | 9 | 5 | 11 | 9 |
| top 3 | 11 | 8 | 12 | 12 |
| top 5 | 11 | 8 | 12 | 13 |
| top 10 | 13 | 8 | 13 | 14 |
| top 20 | 16 | 9 | 15 | 16 |

(c) against (a), top 5: +1, needed +3. Won: django__django-12308. Lost: none (at most 1). (c) 17 against (d) 17, needed more. **By the rule: not accepted.**

- The right function ran in 23 of 25 scripts and was somewhere on the path in 16.
- Traces over 300,000 line events (partial): 2. Stopped after 120 s: 0. Walks that hit the visit limit: 1.
- Line events: 13 to 2,561,715, median 1,150.
- Time per script: container start median 0.8 s, longest 2.3 s; both runs of the recorder median 2.8 s, longest 23.5 s; walk median 0.3 s, longest 37.5 s.

| Script | Grade | Start | Line events | Functions called | On the path | Right function ran | a | b | c | d |
|---|---|---|---|---|---|---|---|---|---|---|
| p4-d2b django__django-11999 | STRONG | got | 1,022 | 63 | 13 | yes | 37 | 6 | 12 | 44 |
| p4-d2b django__django-13660 | WEAK | got | 360 | 25 | 13 | yes | 2 | 1 | 1 | 2 |
| p4-d2b django__django-15347 | STRONG | got | 25 | 4 | 4 | yes | 1 | 4 | 1 | 1 |
| p4-d2b django__django-15819 | WEAK | got | 15,750 | 176 | 0 | yes | 15 | - | 15 | 4 |
| p4-d2b django__django-16910 | WEAK | got | 5,538 | 204 | 119 | yes | 18 | 82 | 25 | 11 |
| p4-d2b sympy__sympy-15678 | STRONG | exception | 1,616,971 | 616 | 13 | yes | 1 | 1 | 1 | 1 |
| p4-d2b sympy__sympy-16503 | WEAK | got | 98,330 | 500 | 0 | yes | 1 | - | 1 | 1 |
| p4-d2b sympy__sympy-23191 | WEAK | got | 221,219 | 553 | 296 | yes | 15 | 11 | 20 | 20 |
| p4-d3 django__django-11133 | STRONG | got | 126 | 11 | 11 | yes | 5 | 4 | 4 | 4 |
| p4-d3 django__django-11815 | WEAK | got | 394 | 17 | 11 | yes | 1 | - | 1 | 1 |
| p4-d3 django__django-12308 | WEAK | got | 73 | 5 | 5 | yes | 8 | 1 | 2 | 2 |
| p4-d3 django__django-12983 | WEAK | got | 13 | 2 | 2 | yes | 1 | 2 | 1 | 1 |
| p4-d3 django__django-13768 | WEAK | got | 86 | 8 | 6 | yes | 1 | 1 | 1 | 1 |
| p4-d3 django__django-14667 | WEAK | got | 2,211 | 128 | 29 | yes | 6 | - | 7 | 6 |
| p4-d3 django__django-15789 | WEAK | exception | 60 | 8 | 0 | yes | 1 | - | 1 | 1 |
| p4-d3 django__django-16046 | WEAK | got | 99 | 4 | 4 | yes | 2 | 1 | 1 | 1 |
| p4-d3 pytest-dev__pytest-5103 | WEAK | got | 1,150 | 16 | 2 | yes | 22 | - | 23 | 31 |
| p4-d3 sympy__sympy-13043 | WEAK | got | 8,180 | 153 | 84 | yes | 1 | 2 | 1 | 1 |
| p4-d3 sympy__sympy-14817 | WEAK | exception | 1,547 | 78 | 30 | yes | 1 | 2 | 1 | 2 |
| p4-d3 sympy__sympy-17655 | STRONG | exception | 3,331 | 108 | 49 | no | 4 | - | 4 | 6 |
| p4-d3 sympy__sympy-18835 | WEAK | got | 88 | 1 | 1 | yes | 1 | 1 | 1 | 1 |
| p4-d3 sympy__sympy-20212 | STRONG | got | 373 | 31 | 29 | yes | 55 | 18 | 65 | 7 |
| p4-d3 sympy__sympy-20639 | WEAK | got | 3,702 | 126 | 44 | yes | 1 | - | 1 | 1 |
| p4-d3 sympy__sympy-21055 | STRONG | got | 8,485 | 142 | 37 | no | 8 | - | 8 | 10 |
| p4-d3 sympy__sympy-21171 | STRONG | exception | 2,561,715 | 887 | 91 | yes | 1 | 21 | 1 | 1 |

`-` means that the function is not in the list at all.

## Value trails

- p4-d2b django__django-11999: `value: None (__init__) -> 'foo_bar' (set_attributes_from_name) -> 'foo' (_get_FIELD_display) -> fails in the script`
- p4-d2b django__django-13660: `value: 'django.core' (call_command) -> None (__getattr__) -> fails in the script`
- p4-d2b django__django-15347: `value: 10 (__init__) -> None (process_messages) -> fails in the script`
- p4-d2b django__django-15819: `(none)`
- p4-d2b django__django-16910: `value: None (create) -> 'AND' (__init__) -> fails in the script`
- p4-d2b sympy__sympy-15678: `(none)`
- p4-d2b sympy__sympy-16503: `(none)`
- p4-d2b sympy__sympy-23191: `value: 2 (_func) -> 263745343847651777 (__hash__) -> -4505242085480707570 (__hash__) -> 957243899581827487 (__hash__) -> 7544606580228095711 (__hash__) -> fails in the script`
- p4-d3 django__django-11133: `value: 'utf-8' (charset) -> b'<memory at 0x79e737926c48>' (make_bytes) -> fails in the script`
- p4-d3 django__django-11815: `value: 'Bad' (gettext) -> False (__eq__) -> fails in the script`
- p4-d3 django__django-12308: `value: "{'foo': 'bar'}" (display_for_value) -> fails in the script`
- p4-d3 django__django-12983: `value: '___this-is-a-test-' (slugify) -> fails in the script`
- p4-d3 django__django-13768: `(none)`
- p4-d3 django__django-14667: `value: None (__init__) -> 'objects' (contribute_to_class) -> fails in the script`
- p4-d3 django__django-15789: `(none)`
- p4-d3 django__django-16046: `value: 'N,one' (format) -> fails in the script`
- p4-d3 pytest-dev__pytest-5103: `(none)`
- p4-d3 sympy__sympy-13043: `value: 4389694118518841139 (__hash__) -> -7202702903462422143 (__hash__) -> -5300729728929514657 (__hash__) -> fails in the script`
- p4-d3 sympy__sympy-14817: `name: 'y' (auto_symbol) -> "Symbol ('y' )*" (stringify_expr) -> fails in sympify`
- p4-d3 sympy__sympy-17655: `value: 1 (__hash__) -> 8389048192121911274 (__hash__) -> fails in __add__`
- p4-d3 sympy__sympy-18835: `value: 'E' (uniq) -> fails in the script`
- p4-d3 sympy__sympy-20212: `value: 0 (__hash__) -> fails in the script`
- p4-d3 sympy__sympy-20639: `value: -846936251792134530 (__hash__) -> 9057741206041051343 (__hash__) -> fails in the script`
- p4-d3 sympy__sympy-21055: `value: -846936251792134530 (__hash__) -> fails in the script`
- p4-d3 sympy__sympy-21171: `value: None (_print) -> fails in _print`
