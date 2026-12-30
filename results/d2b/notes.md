# D2b: notes

## Known limits

- **Bugs about dict order are hidden.** When code turns `got` into text, it sorts dicts (and sets), so a wrong order looks
  the same as the right one, and the script cannot become STRONG. A `got` that is a plain dict has the same limit without
  any sorting: two dicts with the same items are equal in Python, whatever their order. Only a program that stores the
  order itself, such as `list(d)` or `str(d)`, can still show such a bug.
- Issues that failed for this reason: none in round 3. Test issues: to be filled in after the test.
