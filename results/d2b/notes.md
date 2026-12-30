# D2b: notes

## Result: `flip` misses the rule and stays off

| Part of the rule | Needed | Got | |
|---|---|---|---|
| Issues with a good STRONG script | at least 4 of 15 | 2 of 15 | missed |
| STRONG scripts that are good | at least 3 in 4 | 2 of 3 | missed |
| Good accepted scripts, against `v1` | more than `v1` | 2 against 2 | missed |

The test ran once, on code frozen in commit 587be7b. Nothing under `agent/`, `scripts/`, `tests/` or `data/` changed
after it started. Tables, in total and per repo: `report.md`. There were 3 practice rounds; their results are not evidence.

- Good STRONG scripts: django-11999 and django-15347.
- **Bad STRONG script: sympy-15678.** The script puts both complaints of the issue into one program. It stops at the first,
  `idiff(Eq(...))`, with an `IndexError`. The official patch fixes only the second complaint, so the script still fails with
  it. The script is also wrong by itself: its next line adds a string to an expression, a `TypeError` even after a full
  fix. If it counted as good, the first part of the rule would still be missed (3 of 15).
- The check that failed most often is check 7, "JUDGE says this is the bug": 26 of 44 tries. 7 of the 26 were rejected by
  code, because the issue does not name the exception.

## Did the final script reach the bug?

`flip` reaches the changed code much more often than `v1` (11 against 5 of 15 issues). Its result changes with the gold
patch, so was caused by the real bug, on 8 against 3 issues:

| Mode | Issues whose final script failed or gave the wrong result because of the real bug |
|---|---|
| `flip` | STRONG: django-11999, django-15347. WEAK: django-16910 (good), django-13660, django-15819, sympy-16503, sympy-23191. NONE: sympy-18199 |
| `v1` | django-11999 (good), pytest-5227 (good), django-15347 (then stops on its own setup error with the gold patch) |

So the new steps do find bugs more often. They mostly fail at the next step: saying exactly what the right result is. All 5
WEAK scripts show the real bug, but the second reading gave another EXPECTED, and in 4 of them EXPECTED was really wrong.
On sympy-18199 JUDGE rejected a result that did show the bug.

## Other observations

- django-12113: the model copied the starter into its program although it is told not to. The copy patches the app lookup a
  second time and it calls itself without end. This cost 3 of 4 tries. It is a weakness of our starter.
- `v1`: 10 of its 11 bad accepted scripts fail with the gold patch on a mistake or a missing setup of their own. The other
  is sympy-15678, where the official patch leaves the first complaint unfixed.
- Model time in REPRODUCE: 58 s per issue for `flip`, 18 s for `v1`.

## Known limits

- **Bugs about dict order are hidden.** When code turns `got` into text, it sorts dicts (and sets), so a wrong order looks
  the same as the right one, and the script cannot become STRONG. A `got` that is a plain dict has the same limit without
  any sorting: two dicts with the same items are equal in Python, whatever their order. Only a program that stores the
  order itself, such as `list(d)` or `str(d)`, can still show such a bug.
- Issues that failed for this reason: none in round 3. None in the 15 test issues either: no program there stored a dict in `got`.
  The new text form of `got` was not needed in any test try, so it was tested only in unit tests and one container.
