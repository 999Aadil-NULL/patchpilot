Instances: 40  |  model: ornith9b  |  max attempts: 3
Flags: {"HARNESS_LINT": true, "HARNESS_FOCUS": false, "HARNESS_SAMPLES": 1, "HARNESS_SBFL": false, "HARNESS_EDIT_FORMAT": "text", "HARNESS_REPRO": "v1", "HARNESS_SCRIPT_VETO": false, "HARNESS_RETRIEVAL": "v1", "RETRIEVAL_TOKENS": 6000, "HARNESS_FILL": "0", "LLM_THINKING": "off", "LLM_THINKING_JSON": "off", "LLM_THINKING_PATCH": "off", "LLM_SAMPLING": {"ornith9b": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}}, "LLM_CONTEXT": 49152, "LLM_THINK_TOKENS": 6144, "MAX_ATTEMPTS": 3, "planner_model": "ornith9b", "coder_model": "ornith9b"}

| Metric | Result |
|---|---|
| **Resolved (official grading, requests-2317 excluded)** | **9/40** |
| Passed agent verification (repro + regression) | 0/40 (0%) |
| Passed regression only (not counted as verified) | 16/40 (40%) |
| Passed either check but NOT resolved (false positive) | 11 |
| Resolved but not verified (false negative) | 9 |
| Gold file in candidate files | 36/40 (90%) |
| Valid reproduction script | 32/40 (80%) |
| At least one patch applied cleanly | 27/40 (68%) |
| Lint repairs | 1 |
| Crashed / timed out | 0 |
| Mean wall time | 189s |
| Tokens (in + out) | 876,919 |

| Instance | Localized | Repro | Applied | Verified | Resolved | Time |
|---|---|---|---|---|---|---|
| django__django-12284 | yes | yes | 1/3 | no | no | 234s |
| django__django-15851 | yes | yes | 2/2 | no | no | 84s |
| django__django-12113 | yes | yes | 0/3 | no | not graded | 59s |
| django__django-11019 | yes | yes | 1/2 | no | no | 87s |
| sympy__sympy-14817 | yes | yes | 3/3 | no | no | 168s |
| django__django-14855 | yes | yes | 1/1 | no | yes | 135s |
| django__django-15388 | yes | no | 0/3 | no | not graded | 85s |
| sympy__sympy-13471 | yes | yes | 1/2 | no | yes | 182s |
| django__django-13315 | yes | yes | 1/2 | no | no | 71s |
| sympy__sympy-18835 | yes | yes | 0/3 | no | not graded | 65s |
| sympy__sympy-18057 | yes | yes | 2/3 | no | no | 679s |
| django__django-15252 | yes | yes | 1/2 | no | no | 236s |
| sympy__sympy-11897 | yes | yes | 0/3 | no | not graded | 480s |
| sympy__sympy-16503 | yes | yes | 1/3 | no | no | 161s |
| django__django-14667 | no | yes | 0/3 | no | not graded | 241s |
| django__django-14672 | yes | yes | 3/3 | no | yes | 52s |
| django__django-11999 | no | yes | 1/1 | no | no | 268s |
| django__django-15202 | yes | no | 0/3 | no | not graded | 76s |
| django__django-14730 | yes | no | 2/3 | no | no | 291s |
| sympy__sympy-15678 | yes | yes | 2/3 | no | no | 337s |
| django__django-14382 | yes | yes | 2/2 | no | yes | 277s |
| django__django-16910 | yes | yes | 0/3 | no | not graded | 295s |
| django__django-15790 | yes | yes | 1/1 | no | no | 78s |
| django__django-13768 | yes | yes | 1/3 | no | no | 93s |
| sympy__sympy-21055 | yes | yes | 1/1 | no | no | 151s |
| django__django-15320 | no | no | 0/0 | no | not graded | 5s |
| django__django-15819 | yes | yes | 3/3 | no | no | 117s |
| django__django-13230 | yes | no | 0/3 | no | yes | 291s |
| django__django-15789 | yes | no | 0/3 | no | yes | 375s |
| sympy__sympy-20212 | yes | yes | 1/3 | no | no | 449s |
| django__django-12308 | yes | yes | 1/1 | no | no | 58s |
| django__django-13321 | yes | no | 1/1 | no | no | 72s |
| django__django-16046 | yes | yes | 1/1 | no | yes | 85s |
| sympy__sympy-21171 | yes | yes | 0/3 | no | not graded | 58s |
| django__django-16041 | yes | yes | 1/1 | no | yes | 76s |
| sympy__sympy-16281 | yes | yes | 3/3 | no | no | 240s |
| sympy__sympy-17655 | yes | yes | 2/3 | no | no | 134s |
| django__django-16229 | no | no | 0/3 | no | not graded | 101s |
| django__django-11815 | yes | yes | 2/3 | no | yes | 185s |
| sympy__sympy-23191 | yes | yes | 0/3 | no | not graded | 434s |
