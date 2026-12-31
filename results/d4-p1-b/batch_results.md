Instances: 15  |  model: ornith9b  |  max attempts: 3
Flags: {"HARNESS_LINT": true, "HARNESS_FOCUS": false, "HARNESS_SAMPLES": 1, "HARNESS_SBFL": false, "HARNESS_EDIT_FORMAT": "text", "HARNESS_REPRO": "v1", "HARNESS_SCRIPT_VETO": false, "HARNESS_RETRIEVAL": "v1", "RETRIEVAL_TOKENS": 6000, "HARNESS_FILL": "0", "HARNESS_PATCH": "steps", "HARNESS_TRACE": false, "LLM_THINKING": "off", "LLM_THINKING_JSON": "off", "LLM_THINKING_PATCH": "off", "LLM_SAMPLING": {"ornith9b": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}}, "LLM_CONTEXT": 49152, "LLM_THINK_TOKENS": 6144, "MAX_ATTEMPTS": 3, "planner_model": "ornith9b", "coder_model": "ornith9b"}

| Metric | Result |
|---|---|
| **Resolved (official grading, requests-2317 excluded)** | **3/15** |
| Passed agent verification (repro + regression) | 0/15 (0%) |
| Passed regression only (not counted as verified) | 8/15 (53%) |
| Passed either check but NOT resolved (false positive) | 5 |
| Resolved but not verified (false negative) | 3 |
| Gold file in candidate files | 13/15 (87%) |
| Valid reproduction script | 11/15 (73%) |
| At least one patch applied cleanly | 13/15 (87%) |
| Lint repairs | 0 |
| Crashed / timed out | 0 |
| Mean wall time | 165s |
| Tokens (in + out) | 420,797 |

| Instance | Localized | Repro | Applied | Verified | Resolved | Time |
|---|---|---|---|---|---|---|
| django__django-11133 | yes | yes | 1/3 | no | yes | 111s |
| django__django-11797 | no | yes | 1/3 | no | no | 169s |
| django__django-12470 | no | no | 2/3 | no | no | 513s |
| django__django-12983 | yes | yes | 1/1 | no | yes | 42s |
| django__django-13660 | yes | yes | 2/2 | no | no | 66s |
| django__django-13964 | yes | yes | 1/3 | no | no | 348s |
| django__django-15347 | yes | yes | 1/1 | no | yes | 53s |
| django__django-16816 | yes | no | 2/2 | no | no | 96s |
| django__django-17051 | yes | yes | 1/2 | no | no | 234s |
| pytest-dev__pytest-5103 | yes | yes | 0/3 | no | not graded | 235s |
| pytest-dev__pytest-5227 | yes | yes | 3/3 | no | no | 94s |
| sympy__sympy-13043 | yes | yes | 1/3 | no | no | 185s |
| sympy__sympy-18199 | yes | no | 1/1 | no | no | 148s |
| sympy__sympy-19254 | yes | no | 2/3 | no | no | 172s |
| sympy__sympy-20639 | yes | yes | 0/0 | no | not graded | 16s |
