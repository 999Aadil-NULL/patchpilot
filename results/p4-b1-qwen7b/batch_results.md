Instances: 20  |  model: qwen7b  |  max attempts: 3
Flags: {"HARNESS_LINT": true, "HARNESS_FOCUS": false, "HARNESS_SAMPLES": 1, "HARNESS_SBFL": false, "HARNESS_EDIT_FORMAT": "text", "LLM_THINKING": "off", "LLM_THINKING_JSON": "off", "LLM_THINKING_PATCH": "off", "LLM_SAMPLING": {}, "LLM_CONTEXT": 32768, "LLM_THINK_TOKENS": 6144, "MAX_ATTEMPTS": 3, "planner_model": "qwen7b", "coder_model": "qwen7b"}

| Metric | Result |
|---|---|
| **Resolved (official grading, requests-2317 excluded)** | **0/20** |
| Passed agent verification (repro + regression) | 0/20 (0%) |
| Passed regression only (not counted as verified) | 2/20 (10%) |
| Passed either check but NOT resolved (false positive) | 2 |
| Resolved but not verified (false negative) | 0 |
| Gold file in candidate files | 13/20 (65%) |
| Valid reproduction script | 12/20 (60%) |
| At least one patch applied cleanly | 10/20 (50%) |
| Lint repairs | 0 |
| Crashed / timed out | 0 |
| Mean wall time | 206s |
| Tokens (in + out) | 1,034,716 |

| Instance | Localized | Repro | Applied | Verified | Resolved | Time |
|---|---|---|---|---|---|---|
| django__django-11099 | no | no | 0/0 | no | not graded | 18s |
| sympy__sympy-12481 | yes | no | 0/3 | no | no | 857s |
| pytest-dev__pytest-7432 | yes | yes | 3/3 | no | no | 214s |
| django__django-13551 | yes | no | 1/1 | no | no | 83s |
| django__django-12184 | no | yes | 0/3 | no | no | 346s |
| django__django-14016 | yes | yes | 2/3 | no | no | 116s |
| sympy__sympy-18698 | yes | no | 0/3 | no | not graded | 335s |
| sympy__sympy-12171 | yes | yes | 2/3 | no | no | 227s |
| sympy__sympy-12236 | no | yes | 0/3 | no | not graded | 77s |
| pytest-dev__pytest-7220 | no | no | 1/1 | no | no | 74s |
| pytest-dev__pytest-11148 | no | no | 0/3 | no | not graded | 76s |
| pallets__flask-4992 | yes | yes | 3/3 | no | no | 177s |
| sympy__sympy-21612 | no | no | 2/3 | no | no | 236s |
| pytest-dev__pytest-6116 | yes | yes | 2/3 | no | no | 227s |
| django__django-14155 | yes | yes | 2/3 | no | no | 150s |
| django__django-11001 | yes | yes | 0/3 | no | no | 344s |
| sympy__sympy-15345 | yes | yes | 0/3 | no | no | 117s |
| sympy__sympy-15011 | yes | yes | 0/3 | no | not graded | 140s |
| django__django-16408 | yes | no | 1/3 | no | no | 186s |
| pytest-dev__pytest-9359 | no | yes | 0/3 | no | not graded | 126s |
