# D4: practice runs on the 15 `for_d4` issues

Written by `scripts/compare_d4.py`. **Practice numbers: prompts and code were changed because of these issues, so this is no evidence.** ornith9b, one run per issue and setting, `HARNESS_FILL=0`, `HARNESS_SCRIPT_VETO=0`.

- **A**: current pipeline
- **B**: `steps`
- **C**: `steps`, `flip` scripts
- **D**: `steps`, `flip` scripts, value trail

| | A | B | C | D |
|---|---|---|---|---|
| **Officially resolved** | 5/15 | 3/15 | 3/15 | 3/15 |
| Accepted by our tests | 6/15 | 11/15 | 11/15 | 13/15 |
| - of these, wrong | 2/15 | 9/15 | 8/15 | 10/15 |
| Correct, but not accepted | 1/15 | 1/15 | 0/15 | 0/15 |
| Label `wrong_file` | 2/15 | 2/15 | 2/15 | 2/15 |
| Label `code_not_shown` | 2/15 | 1/15 | 2/15 | 2/15 |
| Label `not_applied` | 2/15 | 0/15 | 0/15 | 0/15 |
| Label `wrong_fix` | 4/15 | 9/15 | 8/15 | 8/15 |
| Model calls per issue, mean (all / from PATCH on) | 7.9 / 3.1 | 9.6 / 4.7 | 13.9 / 4.3 | 13.6 / 3.5 |
| Rounds per issue, mean | 2.3 | 1.9 | 1.9 | 1.5 |
| Clock time, median | 130 s | 150 s | 203 s | 169 s |
| Clock time, mean | 139 s | 167 s | 213 s | 175 s |
| Model time, median | 99 s | 88 s | 146 s | 124 s |
| Model time, mean | 95 s | 114 s | 154 s | 123 s |

The time of a reply that came from the cache is the time it took when it was made.

Per issue: official result, our label, model calls (all), clock time.

| Issue | A | B | C | D |
|---|---|---|---|---|
| django__django-11133 | **resolved**, accepted, 5, 104 s | **resolved**, accepted, 6, 103 s | **resolved**, low_confidence, 16, 147 s | **resolved**, low_confidence, 16, 160 s |
| django__django-11797 | wrong_file, failed, 7, 130 s | wrong_file, accepted, 7, 113 s | wrong_file, low_confidence, 15, 245 s | wrong_file, low_confidence, 14, 168 s |
| django__django-12470 | wrong_file, failed, 12, 176 s | wrong_file, accepted, 8, 104 s | wrong_file, low_confidence, 14, 88 s | wrong_file, low_confidence, 14, 89 s |
| django__django-12983 | **resolved**, accepted, 5, 68 s | wrong_fix, accepted, 6, 77 s | wrong_fix, low_confidence, 8, 91 s | wrong_fix, low_confidence, 14, 174 s |
| django__django-13660 | **resolved**, accepted, 5, 84 s | wrong_fix, accepted, 6, 81 s | **resolved**, low_confidence, 12, 130 s | **resolved**, low_confidence, 12, 130 s |
| django__django-13964 | wrong_fix, failed, 9, 150 s | wrong_fix, accepted, 15, 326 s | wrong_fix, low_confidence, 14, 165 s | wrong_fix, low_confidence, 14, 169 s |
| django__django-15347 | **resolved**, accepted, 5, 83 s | **resolved**, accepted, 7, 90 s | **resolved**, low_confidence, 9, 92 s | **resolved**, low_confidence, 8, 89 s |
| django__django-16816 | not_applied, failed, 9, 132 s | wrong_fix, accepted, 12, 190 s | wrong_fix, low_confidence, 15, 199 s | wrong_fix, failed, 17, 227 s |
| django__django-17051 | not_applied, failed, 8, 127 s | wrong_fix, accepted, 12, 331 s | wrong_fix, low_confidence, 14, 205 s | wrong_fix, low_confidence, 13, 184 s |
| pytest-dev__pytest-5103 | code_not_shown, failed, 8, 203 s | wrong_fix, accepted, 8, 150 s | wrong_fix, low_confidence, 16, 303 s | wrong_fix, low_confidence, 16, 307 s |
| pytest-dev__pytest-5227 | **resolved**, failed, 9, 112 s | **resolved**, failed, 12, 130 s | code_not_shown, failed, 16, 560 s | code_not_shown, low_confidence, 13, 117 s |
| sympy__sympy-13043 | wrong_fix, accepted, 8, 129 s | wrong_fix, failed, 11, 203 s | wrong_fix, failed, 12, 203 s | wrong_fix, low_confidence, 8, 120 s |
| sympy__sympy-18199 | code_not_shown, accepted, 7, 181 s | code_not_shown, accepted, 9, 209 s | code_not_shown, low_confidence, 13, 276 s | code_not_shown, low_confidence, 13, 269 s |
| sympy__sympy-19254 | wrong_fix, failed, 11, 196 s | wrong_fix, failed, 14, 182 s | wrong_fix, failed, 17, 218 s | wrong_fix, failed, 18, 221 s |
| sympy__sympy-20639 | wrong_fix, failed, 11, 209 s | wrong_fix, failed, 11, 216 s | wrong_fix, failed, 18, 268 s | wrong_fix, low_confidence, 14, 202 s |

## What happened in each round

### B

- django__django-11133: 1. `HttpResponseBase.make_bytes`, function: passed
- django__django-11797: 1. `Query.set_group_by`, function: passed
- django__django-12470: 1. `Options.__init__`, function: passed
- django__django-12983: 1. `slugify`, function: passed
- django__django-13660: 1. `Command.handle`, function: passed
- django__django-13964: 1. `ForwardManyToOneDescriptor.__set__`, function: Your version of `__set__` is the same as the current code. It must hold the change that the diagnosis asks for.; 2. `ForwardManyToOneDescriptor.__set__`, function: Your version of `__set__` is the same as the current code. It must hold the change that the diagnosis asks for.; 3. `Model._save_table`, function: passed
- django__django-15347: 1. `MessageEncoder.default`, function: passed
- django__django-16816: 1. `ModelAdminChecks._check_list_display_item`, function: some newly failing; 2. `ModelAdminChecks._check_list_display_item`, function: passed
- django__django-17051: 1. `SQLCompiler.as_sql`, function: Your version of `as_sql` is the same as the current code. It must hold the change that the diagnosis asks for.; 2. `SQLCompiler.as_sql`, function: some newly failing; 3. `SQLCompiler.as_sql`, function: passed
- pytest-dev__pytest-5103: 1. `AssertionRewriter.visit_Call_35`, function: passed
- pytest-dev__pytest-5227: 1. `DEFAULT_LOG_FORMAT`, text: some newly failing; 2. `module level`, text: this is the same patch as in round 1, which did not pass. Fix the bug in another way.; 3. `module level`, text: this is the same patch as in round 1, which did not pass. Fix the bug in another way.
- sympy__sympy-13043: 1. `decompose`, function: some newly failing; 2. `decompose`, function: some newly failing; 3. `decompose`, function: some newly failing
- sympy__sympy-18199: 1. `nthroot_mod`, function: passed
- sympy__sympy-19254: 1. `dup_zz_mignotte_bound`, function: some newly failing; 2. `dup_zz_mignotte_bound`, function: There is no complete ```python block with `def dup_zz_mignotte_bound` in your reply. Return the whole new version of `dup_zz_mignotte_bound`; 3. `dup_zz_mignotte_bound`, function: some newly failing
- sympy__sympy-20639: 1. `PrettyPrinter._print_Pow`, function: some newly failing; 2. `PrettyPrinter._print_Pow`, function: some newly failing; 3. `PrettyPrinter._print_Pow`, function: some newly failing

Events: plan_failed 0, diagnosis_redo 6, write_redo 15, edit_off_diagnosis 0, diagnosis_off_path 0

### C

- django__django-11133 NONE: 1. `HttpResponseBase.make_bytes`, function: passed
- django__django-11797 WEAK: 1. `Query.set_group_by`, function: There is no complete ```python block with `def set_group_by` in your reply. Return the whole new version of `set_group_by` in one ```python ; 2. `Query.get_aggregation`, function: passed
- django__django-12470 NONE: 1. `Options.__init__`, function: passed
- django__django-12983 STRONG: 1. `slugify`, function: passed
- django__django-13660 WEAK: 1. `Command.handle`, function: passed
- django__django-13964 NONE: 1. `Model._save_parents`, function: passed
- django__django-15347 STRONG: 1. `MessageEncoder.default`, function: passed
- django__django-16816 NONE: 1. `ModelAdminChecks._check_list_display_item`, function: 4 newly failing; 2. `ModelAdminChecks._check_list_display_item`, function: passed
- django__django-17051 STRONG: 1. `SQLCompiler.as_sql`, function: 4 newly failing; 2. `SQLInsertCompiler.as_sql`, function: 4 newly failing; 3. `SQLInsertCompiler.as_sql`, function: passed
- pytest-dev__pytest-5103 NONE: 1. `AssertionRewriter.visit_Call_legacy`, function: The block must hold only `visit_Call_legacy`: put new imports and helper functions inside it. Return the whole new version of `visit_Call_le; 2. `AssertionRewriter.visit_Assert`, function: passed
- pytest-dev__pytest-5227 NONE: 1. `LoggingPlugin`, text: 5 newly failing; 2. `module level`, text: 4 newly failing; 3. `module level`, text: this is the same patch as in round 1, which did not pass. Fix the bug in another way.
- sympy__sympy-13043 WEAK: 1. `decompose`, function: 1 newly failing; 2. `decompose`, function: 1 newly failing; 3. `decompose`, function: 1 newly failing
- sympy__sympy-18199 NONE: 1. `nthroot_mod`, function: passed
- sympy__sympy-19254 NONE: 1. `dup_zz_mignotte_bound`, function: 1 newly failing; 2. `dup_zz_mignotte_bound`, function: 1 newly failing; 3. `dup_zz_mignotte_bound`, function: 1 newly failing
- sympy__sympy-20639 WEAK: 1. `-`, -: DIAGNOSE: no valid JSON object found in response (no braces); 2. `PrettyPrinter._print_Pow`, function: 2 newly failing; 3. `PrettyPrinter._print_Pow`, function: 2 newly failing

Events: plan_failed 0, diagnosis_redo 5, write_redo 8, edit_off_diagnosis 1, diagnosis_off_path 0

### D

- django__django-11133 NONE: 1. `HttpResponseBase.make_bytes`, function: passed
- django__django-11797 WEAK: 1. `Query.get_filterable_value`, -: DIAGNOSE: `Query.get_filterable_value` is not defined in django/db/models/sql/query.py. Similar names there: Query.check_filterable, Query.s; 2. `Query.add_filter`, function: passed Trail: `alias: None (join) -> 'auth_user' (table_alias) -> '' (as_sql) -> '"auth_user"' (compile) -> 'default' (sql_with_params) -> 'SELECT "auth_user"."id", "auth_user"."password", "auth_user"."last_login", "auth' (__str__) -> fails in the script`
- django__django-12470 NONE: 1. `Options.__init__`, function: passed
- django__django-12983 NONE: 1. `slugify`, function: passed
- django__django-13660 WEAK: 1. `Command.handle`, function: passed Trail: `value: 'django.core' (call_command) -> None (__getattr__) -> fails in the script`
- django__django-13964 NONE: 1. `Model._save_parents`, function: passed
- django__django-15347 STRONG: 1. `MessageEncoder.default`, function: passed Trail: `value: 10 (__init__) -> None (process_messages) -> fails in the script`
- django__django-16816 NONE: 1. `ModelAdminChecks._check_list_display_item`, function: 4 newly failing; 2. `ModelAdminChecks._check_list_display_item`, function: 4 newly failing; 3. `ModelAdminChecks._check_list_display_item`, function: 1 newly failing
- django__django-17051 STRONG: 1. `SQLInsertCompiler.as_sql`, function: Your version of `as_sql` is the same as the current code. It must hold the change that the diagnosis asks for.; 2. `SQLInsertCompiler.as_sql`, function: passed Trail: `value: 'MyModel' (contribute_to_class) -> 'my model' (camel_case_to_spaces) -> 'demo' (contribute_to_class) -> ... -> None (__init__) -> 'id' (set_attributes_from_name) -> None (_get_pk_val) -> fails in the script`
- pytest-dev__pytest-5103 NONE: 1. `AssertionRewriter.visit_Call_legacy`, function: The block must hold only `visit_Call_legacy`: put new imports and helper functions inside it. Return the whole new version of `visit_Call_le; 2. `AssertionRewriter.visit_Assert`, function: passed
- pytest-dev__pytest-5227 NONE: 1. `LoggingPlugin`, text: 5 newly failing; 2. `module level`, text: passed
- sympy__sympy-13043 WEAK: 1. `decompose`, function: passed Trail: `value: 3 (__mul__) -> fails in the script`
- sympy__sympy-18199 NONE: 1. `nthroot_mod`, function: passed
- sympy__sympy-19254 NONE: 1. `dup_zz_mignotte_bound`, function: 1 newly failing; 2. `dup_zz_mignotte_bound`, function: 1 newly failing; 3. `dup_zz_mignotte_bound`, function: 1 newly failing
- sympy__sympy-20639 WEAK: 1. `PrettyPrinter._print_Pow`, function: passed Trail: `value: '╲╱ π ' (<genexpr>) -> 5 (line_width) -> '-1___\n╲╱ π ' (render) -> fails in the script`

Events: plan_failed 0, diagnosis_redo 4, write_redo 7, edit_off_diagnosis 1, diagnosis_off_path 1
