# D2: notes on the 15 dev issues

Written by hand after reading every accepted script and every flip try. The counts are in `report.md`.

**Result: `flip` is not accepted.** The rule, fixed before the runs, needs more good scripts than `v1` and at least 3 in 4
STRONG scripts good. Both modes gave 0 good accepted scripts, and there was no STRONG script to judge.

## Why the 9 accepted v1 scripts are not good

| Issue | Reason |
|---|---|
| django-17051, django-12284, django-15851 | The script imports itself (as an app or a module), so `settings.configure()` runs twice: `RuntimeError` before and after the fix |
| django-11019 | Uses `media.js`, which does not exist: `AttributeError` before and after |
| django-13315 | Creates models with `models.Model(...)`: `AttributeError` before and after |
| django-14672 | Defines models before the apps are loaded: `AppRegistryNotReady` before and after |
| sympy-18057 | Shows the real bug first, but later uses `sympify` without importing it: `NameError` after the fix |
| sympy-16281 | Checks the return value of `pprint`, which is always `None` |
| sympy-13471 | Pickles a string and expects a `Float`: never touches the bug |

With these scripts, `v1` would have rejected a correct patch on all 9 issues.

## Why flip gave no STRONG script

- Check 2 failed in 32 of 43 tries. In 19 the script stopped with an error of its own, in 9 `got` had another value than
  the model predicted, and in 4 it already had the EXPECTED value, so the bug was not triggered.
- In 10 of the 28 rewrites the model gave the same values again and failed for the same reason.
- 5 replies ran to the token limit, and 4 tries lacked a part.
- The 3 WEAK scripts: django-15851 is good, but the second reading answered `'-c'` instead of the list. django-15388
  tests its own guess about the cause, and the second reading rightly disagreed. django-14730 expects a `ValueError` that
  the fix does not raise; its quote came from the plan, not from the issue, and check 5 caught it.
- No bad script was accepted.

## Time

Model time in REPRODUCE per issue: `v1` mean 19 s, median 16 s; `flip` mean 54 s, median 32 s. PLAN and LOCALIZE add about
30 s to both; `flip` took them from the cache.
