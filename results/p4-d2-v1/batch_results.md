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
| Valid reproduction script | 9/15 (60%) |
| At least one patch applied cleanly | 0/15 (0%) |
| Lint repairs | 0 |
| Crashed / timed out | 0 |
| Mean wall time | 81s |
| Tokens (in + out) | 452,392 |

| Instance | Localized | Repro | Applied | Verified | Resolved | Time |
|---|---|---|---|---|---|---|
| django__django-12470 | no | no | 0/0 | no | not graded | 72s |
| django__django-17051 | yes | yes | 0/0 | no | not graded | 69s |
| django__django-12284 | yes | yes | 0/0 | no | not graded | 93s |
| django__django-11019 | yes | yes | 0/0 | no | not graded | 52s |
| sympy__sympy-18057 | yes | yes | 0/0 | no | not graded | 60s |
| django__django-15202 | yes | no | 0/0 | no | not graded | 77s |
| django__django-15851 | yes | yes | 0/0 | no | not graded | 74s |
| sympy__sympy-16281 | yes | yes | 0/0 | no | not graded | 99s |
| django__django-13321 | yes | no | 0/0 | no | not graded | 75s |
| django__django-15388 | yes | no | 0/0 | no | not graded | 74s |
| sympy__sympy-13471 | yes | yes | 0/0 | no | not graded | 89s |
| django__django-13315 | yes | yes | 0/0 | no | not graded | 94s |
| django__django-14672 | yes | yes | 0/0 | no | not graded | 71s |
| django__django-14730 | yes | no | 0/0 | no | not graded | 105s |
| sympy__sympy-19254 | yes | no | 0/0 | no | not graded | 117s |
