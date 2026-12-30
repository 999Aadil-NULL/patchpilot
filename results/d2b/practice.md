## Practice rounds

There were 3 practice rounds, all with `flip` only, on dev issues that had been read before. **These results are not
evidence.** The prompts and the code were changed after each round because of what these same issues showed, so they say
nothing about new issues. Only the 15 test issues count for the rule.

| | Issues | STRONG | good STRONG | WEAK | good WEAK | NONE |
|---|---|---|---|---|---|---|
| Round 1 | 10 | 2 | 2 | 4 | 0 | 4 |
| Round 2 | 20 | 4 | 3 | 7 | 2 | 9 |
| Round 3 | 20 | 5 | 4 | 4 | 3 | 11 |

Round 1 used 10 of the 20 issues. On those same 10:

| | Issues | STRONG | good STRONG | WEAK | good WEAK | NONE |
|---|---|---|---|---|---|---|
| Round 1 | 10 | 2 | 2 | 4 | 0 | 4 |
| Round 2 | 10 | 4 | 3 | 2 | 1 | 4 |
| Round 3 | 10 | 3 | 2 | 3 | 2 | 4 |

- Grades vary a lot between rounds: only django-12284 was STRONG in all three.
- Code changed during round 1, so its issues did not all run with the same version.
- Round 3 was started twice. The first start was stopped after 5 issues, without reading their results, to add the stable
  text of `got` (no memory addresses, sorted sets and dicts). The second start ran all 20.
- After round 3 one clear bug was fixed: a program without a `got` line was rejected without being run, although a program
  that shows an exception may have none. The two programs rejected this way in round 3 would not have shown the bug.
- Before the freeze, no round 3 issue was found that failed because dict order is hidden (see `notes.md`).
