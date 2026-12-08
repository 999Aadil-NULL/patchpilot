# Coverage — pool-qwen-k8

Instances graded: **9** of 20 in the eval set  |  K = 8  |  coder: qwen2.5-coder:7b  |  planner: qwen2.5-coder:7b
Flags: LINT=True FOCUS=True SBFL=False  temperatures: sample 0 = 0.2, rest = 0.8

Diagnostic evidence on a small set, not a benchmark score. Failed/empty candidates count as incorrect.

| Metric | Result |
|---|---|
| pass@1, sample 0 only (T=0.2) | 0/9 (0%) |
| pass@1 (unbiased, mean over instances) | 2.8% (≈ 0.25 instances) |
| pass@2 (unbiased, mean over instances) | 5.6% (≈ 0.50 instances) |
| pass@4 (unbiased, mean over instances) | 11.1% (≈ 1.00 instances) |
| pass@8 (unbiased, mean over instances) | 22.2% (≈ 2.00 instances) |
| Coverage (any candidate correct) | 2/9 (22%) |
| Phase 2 selector picks a correct candidate | 1/9 (11%) |
| Phase 2 selection recovery (picked correct / coverage) | 1/2 (50%) |
| Mean unique applied diffs per instance | 4.7 of 8 |
| Mean applied candidates per instance | 5.8 of 8 |
| Valid repro | 6/9 (67%) |
| Mean generation wall time | 34.1 min (setup 0.4 min) |
| Mean oracle grading time | 0.7 min (4.9 diffs) |
| Mean tokens per instance (uncached) | 26,063 |

| Instance | Repro | Applied | Repro pass | Unique | Correct | Sample 0 | Phase 2 pick | Gen time | Tokens |
|---|---|---|---|---|---|---|---|---|---|
| django__django-11099 | valid | 3/8 | 0 | 3 | 1/8 | no | #2 ✓ | 7 min | 15,516 |
| sympy__sympy-12481 | valid | 6/8 | 0 | 6 | 1/8 | no | #0 ✗ | 5 min | 26,064 |
| pytest-dev__pytest-7432 | valid | 8/8 | 0 | 7 | 0/8 | no | #0 ✗ | 3 min | 30,590 |
| django__django-13551 | none | 7/8 | 0 | 6 | 0/8 | no | #0 ✗ | 1 min | 8,755 |
| django__django-12184 | valid | 1/8 | 0 | 1 | 0/8 | no | #0 ✗ | 5 min | 20,994 |
| django__django-14016 | valid | 7/8 | 2 | 4 | 0/8 | no | #7 ✗ | 1 min | 14,771 |
| sympy__sympy-18698 | none | 6/8 | 0 | 6 | 0/8 | no | #0 ✗ | 5 min | 36,765 |
| sympy__sympy-12171 | valid | 8/8 | 0 | 3 | 0/8 | no | #0 ✗ | 4 min | 30,582 |
| sympy__sympy-12236 | none | 6/8 | 0 | 6 | 0/8 | no | #5 ✗ | 277 min | 50,531 |

Tokens are uncached only: plan/localize/repro prompts identical to earlier runs replay from the LLM disk cache.
