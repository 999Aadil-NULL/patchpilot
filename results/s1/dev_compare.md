# S1: one PATCH reply per setup on 5 dev issues

Format check only; no patch was graded. Times are model time, not clock time.

| Setup | Usable edits | Thinking ended by itself | Output tokens (mean) | Model time (mean) | Pauses |
|---|---|---|---|---|---|
| A: ornith9b, thinking on 6144 | 2/5 | 1/5 | 8335 | 214 s | none |
| B: ornith9b, thinking on 12288 | 2/5 | 0/5 | 14279 | 366 s | none |
| C: ornith9b, thinking off | 3/5 | - | 2622 | 67 s | none |
| D: qwen7b, thinking default | 4/5 | - | 557 | 15 s | none |

| Issue | A: ornith9b | B: ornith9b | C: ornith9b | D: qwen7b | Usable |
|---|---|---|---|---|---|
| django__django-11019 | **usable** | **usable** | **usable** | **usable** | 4/4 |
| django__django-12284 | tool call | **usable** | cut off | **usable** | 2/4 |
| django__django-12470 | does not apply | tool call | **usable** | does not apply | 1/4 |
| django__django-17051 | cut off | does not apply | **usable** | **usable** | 2/4 |
| sympy__sympy-18057 | **usable** | cut off | no edit, prose only | **usable** | 2/4 |

| Setup | Issue | Usable | What it wrote instead | Thinking tokens | Ended | Output tokens | Model s | Pause s |
|---|---|---|---|---|---|---|---|---|
| A | django__django-11019 | yes | - | 6143 | no | 7530 | 200.3 | 0.0 |
| A | django__django-12284 | no | tool call | 6143 | no | 6193 | 152.9 | 0.0 |
| A | django__django-12470 | no | does not apply | 6143 | no | 6942 | 173.0 | 0.0 |
| A | django__django-17051 | no | cut off | 874 | yes | 14336 | 376.1 | 0.0 |
| A | sympy__sympy-18057 | yes | - | 6143 | no | 6672 | 170.0 | 0.0 |
| B | django__django-11019 | yes | - | 12287 | no | 13182 | 341.9 | 0.0 |
| B | django__django-12284 | yes | - | 12287 | no | 12526 | 314.4 | 0.0 |
| B | django__django-12470 | no | tool call | 12287 | no | 12381 | 309.2 | 0.0 |
| B | django__django-17051 | no | does not apply | 12287 | no | 12825 | 335.6 | 0.0 |
| B | sympy__sympy-18057 | no | cut off | 12287 | no | 20480 | 526.9 | 0.0 |
| C | django__django-11019 | yes | - | 0 | - | 1502 | 41.3 | 0.0 |
| C | django__django-12284 | no | cut off | 0 | - | 8192 | 202.7 | 0.0 |
| C | django__django-12470 | yes | - | 0 | - | 888 | 23.7 | 0.0 |
| C | django__django-17051 | yes | - | 0 | - | 385 | 14.1 | 0.0 |
| C | sympy__sympy-18057 | no | no edit, prose only | 0 | - | 2142 | 55.6 | 0.0 |
| D | django__django-11019 | yes | - | 0 | - | 366 | 11.7 | 0.1 |
| D | django__django-12284 | yes | - | 0 | - | 407 | 9.1 | 0.0 |
| D | django__django-12470 | no | does not apply | 0 | - | 177 | 4.9 | 0.0 |
| D | django__django-17051 | yes | - | 0 | - | 1105 | 30.3 | 0.0 |
| D | sympy__sympy-18057 | yes | - | 0 | - | 729 | 18.7 | 0.0 |
