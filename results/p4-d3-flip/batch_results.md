Instances: 25  |  model: ornith9b  |  max attempts: 3
Flags: {"HARNESS_LINT": true, "HARNESS_FOCUS": false, "HARNESS_SAMPLES": 1, "HARNESS_SBFL": false, "HARNESS_EDIT_FORMAT": "text", "HARNESS_REPRO": "flip", "HARNESS_SCRIPT_VETO": false, "HARNESS_RETRIEVAL": "v1", "RETRIEVAL_TOKENS": 6000, "HARNESS_FILL": "merge", "LLM_THINKING": "off", "LLM_THINKING_JSON": "off", "LLM_THINKING_PATCH": "off", "LLM_SAMPLING": {"ornith9b": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}}, "LLM_CONTEXT": 49152, "LLM_THINK_TOKENS": 6144, "MAX_ATTEMPTS": 3, "planner_model": "ornith9b", "coder_model": "ornith9b"}

| Metric | Result |
|---|---|
| **Resolved (official grading, requests-2317 excluded)** | **0/25** |
| Passed agent verification (repro + regression) | 0/25 (0%) |
| Passed regression only (not counted as verified) | 0/25 (0%) |
| Passed either check but NOT resolved (false positive) | 0 |
| Resolved but not verified (false negative) | 0 |
| Gold file in candidate files | 21/25 (84%) |
| Valid reproduction script | 5/25 (20%) |
| At least one patch applied cleanly | 0/25 (0%) |
| Lint repairs | 0 |
| Crashed / timed out | 0 |
| Mean wall time | 80s |
| Tokens (in + out) | 884,681 |

| Instance | Localized | Repro | Applied | Verified | Resolved | Time |
|---|---|---|---|---|---|---|
| django__django-12308 | yes | no | 0/0 | no | not graded | 52s |
| sympy__sympy-11897 | yes | no | 0/0 | no | not graded | 123s |
| django__django-11815 | yes | no | 0/0 | no | not graded | 49s |
| django__django-11133 | yes | yes | 0/0 | no | not graded | 122s |
| sympy__sympy-20212 | yes | yes | 0/0 | no | not graded | 55s |
| django__django-16041 | yes | no | 0/0 | no | not graded | 67s |
| sympy__sympy-18835 | yes | no | 0/0 | no | not graded | 65s |
| django__django-13768 | yes | no | 0/0 | no | not graded | 66s |
| sympy__sympy-20639 | yes | no | 0/0 | no | not graded | 44s |
| sympy__sympy-21171 | yes | yes | 0/0 | no | not graded | 70s |
| django__django-16229 | no | no | 0/0 | no | not graded | 129s |
| sympy__sympy-17655 | yes | yes | 0/0 | no | not graded | 42s |
| django__django-15320 | no | no | 0/0 | no | not graded | 12s |
| django__django-15789 | yes | no | 0/0 | no | not graded | 83s |
| django__django-11797 | no | no | 0/0 | no | not graded | 97s |
| django__django-16046 | yes | no | 0/0 | no | not graded | 57s |
| django__django-15790 | yes | no | 0/0 | no | not graded | 95s |
| sympy__sympy-14817 | yes | no | 0/0 | no | not graded | 68s |
| django__django-12983 | yes | no | 0/0 | no | not graded | 49s |
| django__django-16816 | yes | no | 0/0 | no | not graded | 87s |
| pytest-dev__pytest-5103 | yes | no | 0/0 | no | not graded | 181s |
| sympy__sympy-21055 | yes | yes | 0/0 | no | not graded | 107s |
| sympy__sympy-13043 | yes | no | 0/0 | no | not graded | 103s |
| django__django-14667 | no | no | 0/0 | no | not graded | 72s |
| django__django-15252 | yes | no | 0/0 | no | not graded | 109s |
