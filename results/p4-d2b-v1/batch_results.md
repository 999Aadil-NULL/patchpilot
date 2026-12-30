Instances: 15  |  model: ornith9b  |  max attempts: 3
Flags: {"HARNESS_LINT": true, "HARNESS_FOCUS": false, "HARNESS_SAMPLES": 1, "HARNESS_SBFL": false, "HARNESS_EDIT_FORMAT": "text", "HARNESS_REPRO": "v1", "LLM_THINKING": "off", "LLM_THINKING_JSON": "off", "LLM_THINKING_PATCH": "off", "LLM_SAMPLING": {"ornith9b": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}}, "LLM_CONTEXT": 49152, "LLM_THINK_TOKENS": 6144, "MAX_ATTEMPTS": 3, "planner_model": "ornith9b", "coder_model": "ornith9b"}

| Metric | Result |
|---|---|
| **Resolved (official grading, requests-2317 excluded)** | **0/15** |
| Passed agent verification (repro + regression) | 0/15 (0%) |
| Passed regression only (not counted as verified) | 0/15 (0%) |
| Passed either check but NOT resolved (false positive) | 0 |
| Resolved but not verified (false negative) | 0 |
| Gold file in candidate files | 14/15 (93%) |
| Valid reproduction script | 13/15 (87%) |
| At least one patch applied cleanly | 0/15 (0%) |
| Lint repairs | 0 |
| Crashed / timed out | 0 |
| Mean wall time | 86s |
| Tokens (in + out) | 447,310 |

| Instance | Localized | Repro | Applied | Verified | Resolved | Time |
|---|---|---|---|---|---|---|
| sympy__sympy-15678 | yes | yes | 0/0 | no | not graded | 83s |
| django__django-12113 | yes | yes | 0/0 | no | not graded | 96s |
| sympy__sympy-16503 | yes | yes | 0/0 | no | not graded | 101s |
| sympy__sympy-18199 | yes | no | 0/0 | no | not graded | 68s |
| django__django-15347 | yes | yes | 0/0 | no | not graded | 56s |
| django__django-14855 | yes | yes | 0/0 | no | not graded | 78s |
| django__django-11999 | no | yes | 0/0 | no | not graded | 78s |
| django__django-14382 | yes | yes | 0/0 | no | not graded | 56s |
| sympy__sympy-23191 | yes | yes | 0/0 | no | not graded | 127s |
| pytest-dev__pytest-5227 | yes | yes | 0/0 | no | not graded | 68s |
| django__django-13964 | yes | yes | 0/0 | no | not graded | 133s |
| django__django-13230 | yes | no | 0/0 | no | not graded | 103s |
| django__django-13660 | yes | yes | 0/0 | no | not graded | 55s |
| django__django-15819 | yes | yes | 0/0 | no | not graded | 84s |
| django__django-16910 | yes | yes | 0/0 | no | not graded | 109s |
