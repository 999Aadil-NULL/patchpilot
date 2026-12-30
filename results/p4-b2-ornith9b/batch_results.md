Instances: 20  |  model: ornith9b  |  max attempts: 3
Flags: {"HARNESS_LINT": true, "HARNESS_FOCUS": false, "HARNESS_SAMPLES": 1, "HARNESS_SBFL": false, "HARNESS_EDIT_FORMAT": "text", "LLM_THINKING": "off", "LLM_THINKING_JSON": "off", "LLM_THINKING_PATCH": "off", "LLM_SAMPLING": {"ornith9b": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}}, "LLM_CONTEXT": 49152, "LLM_THINK_TOKENS": 6144, "MAX_ATTEMPTS": 3, "planner_model": "ornith9b", "coder_model": "ornith9b"}

| Metric | Result |
|---|---|
| **Resolved (official grading, requests-2317 excluded)** | **4/20** |
| Passed agent verification (repro + regression) | 2/20 (10%) |
| Passed regression only (not counted as verified) | 3/20 (15%) |
| Passed either check but NOT resolved (false positive) | 5 |
| Resolved but not verified (false negative) | 4 |
| Gold file in candidate files | 15/20 (75%) |
| Valid reproduction script | 14/20 (70%) |
| At least one patch applied cleanly | 18/20 (90%) |
| Lint repairs | 0 |
| Crashed / timed out | 0 |
| Mean wall time | 246s |
| Tokens (in + out) | 1,194,004 |

| Instance | Localized | Repro | Applied | Verified | Resolved | Time |
|---|---|---|---|---|---|---|
| django__django-11099 | yes | yes | 1/3 | no | yes | 143s |
| sympy__sympy-12481 | yes | yes | 2/3 | no | yes | 371s |
| pytest-dev__pytest-7432 | yes | yes | 0/3 | no | not graded | 688s |
| django__django-13551 | yes | yes | 3/3 | no | no | 200s |
| django__django-12184 | yes | yes | 1/3 | no | yes | 166s |
| django__django-14016 | yes | yes | 1/3 | no | yes | 335s |
| sympy__sympy-18698 | no | yes | 1/3 | no | no | 238s |
| sympy__sympy-12171 | yes | no | 2/3 | no | no | 141s |
| sympy__sympy-12236 | no | yes | 1/3 | no | no | 153s |
| pytest-dev__pytest-7220 | no | yes | 1/3 | no | no | 146s |
| pytest-dev__pytest-11148 | yes | yes | 2/3 | no | no | 357s |
| pallets__flask-4992 | yes | yes | 1/1 | yes | no | 98s |
| sympy__sympy-21612 | no | no | 1/3 | no | no | 212s |
| pytest-dev__pytest-6116 | yes | yes | 3/3 | no | no | 210s |
| django__django-14155 | yes | yes | 1/3 | yes | no | 202s |
| django__django-11001 | yes | no | 1/3 | no | no | 443s |
| sympy__sympy-15345 | no | no | 0/0 | no | not graded | 29s |
| sympy__sympy-15011 | yes | no | 1/1 | no | no | 134s |
| django__django-16408 | yes | yes | 3/3 | no | no | 483s |
| pytest-dev__pytest-9359 | yes | no | 2/3 | no | no | 167s |
