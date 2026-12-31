Instances: 15  |  model: ornith9b  |  max attempts: 3
Flags: {"HARNESS_LINT": true, "HARNESS_FOCUS": false, "HARNESS_SAMPLES": 1, "HARNESS_SBFL": false, "HARNESS_EDIT_FORMAT": "text", "HARNESS_REPRO": "v1", "HARNESS_SCRIPT_VETO": false, "HARNESS_RETRIEVAL": "v1", "RETRIEVAL_TOKENS": 6000, "HARNESS_FILL": "0", "LLM_THINKING": "off", "LLM_THINKING_JSON": "off", "LLM_THINKING_PATCH": "off", "LLM_SAMPLING": {"ornith9b": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}}, "LLM_CONTEXT": 49152, "LLM_THINK_TOKENS": 6144, "MAX_ATTEMPTS": 3, "planner_model": "ornith9b", "coder_model": "ornith9b"}

| Metric | Result |
|---|---|
| **Resolved (official grading, requests-2317 excluded)** | **5/15** |
| Passed agent verification (repro + regression) | 0/15 (0%) |
| Passed regression only (not counted as verified) | 6/15 (40%) |
| Passed either check but NOT resolved (false positive) | 2 |
| Resolved but not verified (false negative) | 5 |
| Gold file in candidate files | 13/15 (87%) |
| Valid reproduction script | 11/15 (73%) |
| At least one patch applied cleanly | 11/15 (73%) |
| Lint repairs | 0 |
| Crashed / timed out | 0 |
| Mean wall time | 98s |
| Tokens (in + out) | 309,511 |

| Instance | Localized | Repro | Applied | Verified | Resolved | Time |
|---|---|---|---|---|---|---|
| django__django-11133 | yes | yes | 1/1 | no | yes | 74s |
| django__django-11797 | no | yes | 0/3 | no | not graded | 98s |
| django__django-12470 | no | no | 3/3 | no | no | 127s |
| django__django-12983 | yes | yes | 1/1 | no | yes | 49s |
| django__django-13660 | yes | yes | 1/1 | no | yes | 52s |
| django__django-13964 | yes | yes | 1/3 | no | no | 85s |
| django__django-15347 | yes | yes | 1/1 | no | yes | 49s |
| django__django-16816 | yes | no | 0/3 | no | not graded | 95s |
| django__django-17051 | yes | yes | 0/3 | no | not graded | 82s |
| pytest-dev__pytest-5103 | yes | yes | 0/3 | no | not graded | 170s |
| pytest-dev__pytest-5227 | yes | yes | 2/3 | no | yes | 72s |
| sympy__sympy-13043 | yes | yes | 2/2 | no | no | 92s |
| sympy__sympy-18199 | yes | no | 1/1 | no | no | 136s |
| sympy__sympy-19254 | yes | no | 1/3 | no | no | 118s |
| sympy__sympy-20639 | yes | yes | 3/3 | no | no | 169s |
