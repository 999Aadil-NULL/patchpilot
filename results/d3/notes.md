# D3 trace walk, offline test: result and what it means

Numbers and all 25 scripts: `final.md`. Development scripts: `dev.md`. The rule and the choices: `docs/DESIGN.md`, D3.

**Not accepted.** 25 issues, one run, code frozen in commit 9e2fec8. Right function in the top 5:

| | Issues of 25 | STRONG (8) | WEAK (17) |
|---|---|---|---|
| (a) retrieval alone | 16 | 5 | 11 |
| (b) walk alone | 11 | 3 | 8 |
| (c) retrieval, walk raised | 17 | 5 | 12 |
| (d) retrieval, most-called raised (control) | 17 | 4 | 13 |

The rule needed three things: at least +3 for (c) against (a) (got +1), at most 1 issue lost (0 lost), and (c) better than (d)
(equal). In the top 10, (d) has 21 and (c) 19, the same as (a).

**The scripts.** 8 from the D2b test (3 STRONG, 5 WEAK) and 17 of the 25 new ones (5 STRONG, 12 WEAK). 7 of the new ones were NONE,
and django-15320 ended at PLAN with invalid JSON, as in D1b. psf-requests-863 failed the gold check and was replaced by the
next draw, django-15252. No issue was left out: every gold patch changes an existing function.

**Limits and time.** 2 of 25 traces were over 300,000 line events and recorded only in part (sympy-15678 with 1.6 million,
sympy-21171 with 2.6 million). None ran into the 120 s stop. One walk reached the limit of 20,000 visits (sympy-23191). Time per
issue, container and walk together: median 4.0 s, mean 8.2 s, longest 61.8 s (sympy-21171).

## Three value trails

1. **django-11133, useful.** `'utf-8' (charset) -> b'<memory at 0x79e737926c48>' (make_bytes) -> fails in the script`. The trail
   names the function to fix, `make_bytes`, and shows the wrong value it made.
2. **sympy-14817, useful.** `name: 'y' (auto_symbol) -> "Symbol ('y' )*" (stringify_expr) -> fails in sympify`. The text `y*` is
   parsed as code. The function to fix, `_print_MatAdd`, is second on the path.
3. **sympy-23191, a failure.** `2 (_func) -> 263745343847651777 (__hash__) -> -4505242085480707570 (__hash__) -> ... -> fails in the
   script`. The trail follows hash values, which say nothing. The walk hit its visit limit, and the right function is 11th.

6 of 25 scripts have no trail at all, and in 6 others, all sympy, it goes through hash values.

## Why the walk did not help more

- **Little room.** Retrieval alone missed the top 5 on 9 issues. The walk alone had the right function in its top 5 on 1 of
  those 9 (django-12308), and that is the one issue (c) won.
- **The right function ran but is not on the path in 7 issues.** Looked at after the check:
  - django-15819, sympy-16503: the script reads printed text from a buffer. The walk cannot see who wrote into it.
  - django-15789: the script calls `json_script` with an argument that does not exist yet, so the failing call never starts.
  - pytest-5103: the script looks at objects that the code changed in place, and never found a value to report.
  - django-11815: a list is built in a loop. Each line of a call is visited once (step 5 of the walker), so only the last round
    of the loop is followed, and the wrong value came from an earlier one.
  - django-14667, sympy-20639: not looked into.
- **Bugs caused by missing code** are often on no path. The spec already expected this.

These reasons were found after the result. The walker was not changed, and its result was not taken again.

## Not tested live

No patch was made and no prompt was changed, so nothing here says whether a value trail helps the model. `HARNESS_TRACE` does not
exist in the code.
