# P0 against P1: does the larger prompt lead to more correct patches?

Written by `scripts/compare_fill.py`. ornith9b, scripts are hints only, everything else as in B2. 40 of 40 issues finished with both settings.

**Officially resolved: P0 9/40, P1 6/40.** Rule, fixed before the run: keep `merge` if P1 resolves at least as many. **So new runs use `HARNESS_FILL=0`.**

- Resolved by both: sympy__sympy-13471, django__django-14672, django__django-16046, django__django-16041
- Only P0: django__django-14855, django__django-14382, django__django-13230, django__django-15789, django__django-11815
- Only P1: django__django-15851, django__django-11999

Labels per issue: `labels.md`.

## P0 (`HARNESS_FILL=0`)

- Patches our tests accepted: 16, of which wrong: 11 (django__django-15851, django__django-11019, django__django-13315, sympy__sympy-18057, django__django-15252, django__django-11999, sympy__sympy-15678, django__django-15790, sympy__sympy-21055, django__django-12308, django__django-13321)
- Correct patches we did not accept: 4, of which our tests rejected 1
  - django__django-14672: no related test file was found, so no test ran
  - django__django-13230: one of its edits did not apply, so no test ran
  - django__django-15789: one of its edits did not apply, so no test ran
  - django__django-11815: 2 newly failing: tests/migrations/test_writer.py::test_serialize_class_based_validators (migrations.test_writer.WriterTests): FAILED, tests/migrations/test_writer.py::test_serialize_enums (migrations.test_writer.WriterTests): FAILED
- Stopped at PLAN: 1
  - django__django-15320: `LLMError: complete_json(Plan) failed after repair: no valid JSON object found in response (Expecting ',' delimiter: line 3 column 170 (char 187))`
- Runs with the wrong kind of prompt: none

## P1 (`HARNESS_FILL=merge`)

- Patches our tests accepted: 22, of which wrong: 18 (sympy__sympy-14817, django__django-14855, django__django-15388, django__django-13315, sympy__sympy-18057, django__django-15252, sympy__sympy-11897, django__django-14667, django__django-15202, django__django-14730, django__django-16910, django__django-15790, sympy__sympy-21055, django__django-13230, django__django-13321, sympy__sympy-21171, sympy__sympy-17655, django__django-16229)
- Correct patches we did not accept: 2, of which our tests rejected 1
  - django__django-15851: 1 newly failing: tests/dbshell/test_postgresql.py::test_parameters (dbshell.test_postgresql.PostgreSqlDbshellCommandTestCase): FAILED
  - django__django-14672: no related test file was found, so no test ran
- Stopped at PLAN: 1
  - django__django-15320: `LLMError: complete_json(Plan) failed after repair: no valid JSON object found in response (Expecting ',' delimiter: line 3 column 170 (char 187))`
- Runs with the wrong kind of prompt: none

## Time per issue

| | P0 | P1 |
|---|---|---|
| Clock time, median | 178 s | 210 s |
| Clock time, mean | 230 s | 243 s |
| Model time, median | 98 s | 116 s |
| Model time, mean | 147 s | 169 s |

P1 reuses P0's PLAN and LOCALIZE replies, and both reuse replies of earlier runs (P0 182, P1 147). The original model time of each reused reply is added here; it is unknown for 0. The embeddings of these issues were already on disk, so the time P1 needs for retrieval is too low.
