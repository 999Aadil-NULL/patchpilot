# S1b: one PATCH reply per setup on 10 dev issues

Format check only; no patch was graded. Times are model time, not clock time.

| Setup | Usable edits | Thinking ended by itself | Output tokens (mean) | Model time (mean) | Pauses |
|---|---|---|---|---|---|
| C: ornith9b, thinking off | 6/10 | - | 2230 | 57 s | none |
| T: ornith9b tool, thinking off | 6/10 | - | 319 | 10 s | none |
| D: qwen7b, thinking default | 6/10 | - | 531 | 14 s | none |

| Issue | C: ornith9b | T: ornith9b tool | D: qwen7b | Usable |
|---|---|---|---|---|
| django__django-11019 | **usable** | **usable** | **usable** | 3/3 |
| django__django-12284 | cut off | **usable** | **usable** | 2/3 |
| django__django-12470 | **usable** | **usable** | does not apply | 2/3 |
| django__django-13590 | **usable** | **usable** | no edit, prose only | 2/3 |
| django__django-15388 | cut off | does not apply | **usable** | 1/3 |
| django__django-15738 | no edit, prose only | **usable** | no edit, prose only | 1/3 |
| django__django-16400 | **usable** | does not apply | does not apply | 1/3 |
| django__django-17051 | **usable** | does not apply | **usable** | 2/3 |
| sympy__sympy-18057 | no edit, prose only | **usable** | **usable** | 2/3 |
| sympy__sympy-18532 | **usable** | does not apply | **usable** | 2/3 |

| Setup | Issue | Usable | What it wrote instead | Thinking tokens | Ended | Output tokens | Model s | Pause s |
|---|---|---|---|---|---|---|---|---|
| C | django__django-11019 | yes | - | 0 | - | 1502 | 41.3 | 0.0 |
| C | django__django-12284 | no | cut off | 0 | - | 8192 | 202.7 | 0.0 |
| C | django__django-12470 | yes | - | 0 | - | 888 | 23.7 | 0.0 |
| C | django__django-13590 | yes | - | 0 | - | 379 | 10.5 | 0.0 |
| C | django__django-15388 | no | cut off | 0 | - | 8192 | 203.4 | 0.0 |
| C | django__django-15738 | no | no edit, prose only | 0 | - | 8 | 3.3 | 0.0 |
| C | django__django-16400 | yes | - | 0 | - | 191 | 8.0 | 0.0 |
| C | django__django-17051 | yes | - | 0 | - | 385 | 14.1 | 0.0 |
| C | sympy__sympy-18057 | no | no edit, prose only | 0 | - | 2142 | 55.6 | 0.0 |
| C | sympy__sympy-18532 | yes | - | 0 | - | 417 | 11.5 | 0.0 |
| T | django__django-11019 | yes | - | 0 | - | 775 | 23.6 | 0.0 |
| T | django__django-12284 | yes | - | 0 | - | 218 | 6.2 | 0.0 |
| T | django__django-12470 | yes | - | 0 | - | 157 | 5.7 | 0.0 |
| T | django__django-13590 | yes | - | 0 | - | 332 | 9.2 | 0.0 |
| T | django__django-15388 | no | does not apply | 0 | - | 159 | 6.1 | 0.0 |
| T | django__django-15738 | yes | - | 0 | - | 340 | 11.2 | 0.0 |
| T | django__django-16400 | no | does not apply | 0 | - | 505 | 15.6 | 0.1 |
| T | django__django-17051 | no | does not apply | 0 | - | 204 | 9.8 | 0.0 |
| T | sympy__sympy-18057 | yes | - | 0 | - | 234 | 8.7 | 0.0 |
| T | sympy__sympy-18532 | no | does not apply | 0 | - | 267 | 8.3 | 0.0 |
| D | django__django-11019 | yes | - | 0 | - | 366 | 11.7 | 0.1 |
| D | django__django-12284 | yes | - | 0 | - | 407 | 9.1 | 0.0 |
| D | django__django-12470 | no | does not apply | 0 | - | 177 | 4.9 | 0.0 |
| D | django__django-13590 | no | no edit, prose only | 0 | - | 224 | 6.6 | 0.2 |
| D | django__django-15388 | yes | - | 0 | - | 90 | 3.4 | 0.0 |
| D | django__django-15738 | no | no edit, prose only | 0 | - | 394 | 11.0 | 0.0 |
| D | django__django-16400 | no | does not apply | 0 | - | 69 | 4.2 | 0.0 |
| D | django__django-17051 | yes | - | 0 | - | 1105 | 30.3 | 0.0 |
| D | sympy__sympy-18057 | yes | - | 0 | - | 729 | 18.7 | 0.0 |
| D | sympy__sympy-18532 | yes | - | 0 | - | 1748 | 39.8 | 0.0 |

Rule (fixed before the runs): ornith9b uses `tool` only with at least 2 more usable edits than `text`. text 6/10, tool 6/10: use **text**.
