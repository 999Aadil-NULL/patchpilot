Instances: 40  |  model: ornith9b  |  max attempts: 3
Flags: {"HARNESS_LINT": true, "HARNESS_FOCUS": false, "HARNESS_SAMPLES": 1, "HARNESS_SBFL": false, "HARNESS_EDIT_FORMAT": "text", "HARNESS_REPRO": "v1", "HARNESS_SCRIPT_VETO": false, "HARNESS_RETRIEVAL": "v1", "RETRIEVAL_TOKENS": 6000, "HARNESS_FILL": "merge", "LLM_THINKING": "off", "LLM_THINKING_JSON": "off", "LLM_THINKING_PATCH": "off", "LLM_SAMPLING": {"ornith9b": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}}, "LLM_CONTEXT": 49152, "LLM_THINK_TOKENS": 6144, "MAX_ATTEMPTS": 3, "planner_model": "ornith9b", "coder_model": "ornith9b"}

| Metric | Result |
|---|---|
| **Resolved (official grading, requests-2317 excluded)** | **6/40** |
| Passed agent verification (repro + regression) | 0/40 (0%) |
| Passed regression only (not counted as verified) | 22/40 (55%) |
| Passed either check but NOT resolved (false positive) | 18 |
| Resolved but not verified (false negative) | 6 |
| Gold file in candidate files | 36/40 (90%) |
| Valid reproduction script | 34/40 (85%) |
| At least one patch applied cleanly | 32/40 (80%) |
| Lint repairs | 0 |
| Crashed / timed out | 0 |
| Mean wall time | 213s |
| Tokens (in + out) | 2,035,431 |

| Instance | Localized | Repro | Applied | Verified | Resolved | Time |
|---|---|---|---|---|---|---|
| django__django-12284 | yes | yes | 2/3 | no | no | 328s |
| django__django-15851 | yes | yes | 2/3 | no | yes | 338s |
| django__django-12113 | yes | yes | 0/3 | no | no | 232s |
| django__django-11019 | yes | yes | 0/3 | no | not graded | 150s |
| sympy__sympy-14817 | yes | yes | 2/2 | no | no | 163s |
| django__django-14855 | yes | no | 1/1 | no | no | 121s |
| django__django-15388 | yes | yes | 1/1 | no | no | 86s |
| sympy__sympy-13471 | yes | yes | 1/3 | no | yes | 307s |
| django__django-13315 | yes | yes | 1/2 | no | no | 98s |
| sympy__sympy-18835 | yes | yes | 0/3 | no | not graded | 83s |
| sympy__sympy-18057 | yes | yes | 1/2 | no | no | 310s |
| django__django-15252 | yes | yes | 1/1 | no | no | 170s |
| sympy__sympy-11897 | yes | yes | 2/3 | no | no | 325s |
| sympy__sympy-16503 | yes | yes | 1/3 | no | no | 563s |
| django__django-14667 | no | yes | 1/2 | no | no | 221s |
| django__django-14672 | yes | yes | 3/3 | no | yes | 74s |
| django__django-11999 | no | yes | 1/1 | no | yes | 70s |
| django__django-15202 | yes | no | 1/1 | no | no | 89s |
| django__django-14730 | yes | yes | 1/1 | no | no | 80s |
| sympy__sympy-15678 | yes | yes | 1/3 | no | no | 302s |
| django__django-14382 | yes | yes | 0/3 | no | no | 204s |
| django__django-16910 | yes | yes | 1/1 | no | no | 79s |
| django__django-15790 | yes | yes | 1/1 | no | no | 106s |
| django__django-13768 | yes | yes | 0/3 | no | no | 95s |
| sympy__sympy-21055 | yes | yes | 1/1 | no | no | 194s |
| django__django-15320 | no | no | 0/0 | no | not graded | 4s |
| django__django-15819 | yes | yes | 3/3 | no | no | 201s |
| django__django-13230 | yes | no | 1/1 | no | no | 138s |
| django__django-15789 | yes | no | 2/3 | no | no | 281s |
| sympy__sympy-20212 | yes | yes | 0/3 | no | not graded | 672s |
| django__django-12308 | yes | yes | 1/3 | no | no | 263s |
| django__django-13321 | yes | yes | 1/1 | no | no | 103s |
| django__django-16046 | yes | yes | 1/1 | no | yes | 84s |
| sympy__sympy-21171 | yes | yes | 1/2 | no | no | 321s |
| django__django-16041 | yes | yes | 1/2 | no | yes | 290s |
| sympy__sympy-16281 | yes | yes | 2/3 | no | no | 555s |
| sympy__sympy-17655 | yes | yes | 1/1 | no | no | 125s |
| django__django-16229 | no | no | 1/1 | no | no | 185s |
| django__django-11815 | yes | yes | 2/3 | no | no | 354s |
| sympy__sympy-23191 | yes | yes | 0/3 | no | not graded | 150s |
