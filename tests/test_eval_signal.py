"""D4, step 1: the fixed rule and the counting."""
from scripts import eval_signal as es


def row(gold, wrong=(), correct=(), iid="a", grade="WEAK"):
    patches = [("gold", gold)] + [("wrong", x) for x in wrong] + [("correct", x) for x in correct]
    return {"iid": iid, "run": f"t-flip-{iid}", "grade": grade, "buggy": "1", "stable": True,
            "patches": [{"by": k, "kind": k, "after": "2" if c else "1", "changed": c} for k, c in patches]}


def test_the_rule():
    good = [row(True, [False]), *[row(True, [True]) for _ in range(2)], *[row(True) for _ in range(6)]]
    assert es.decide([*good, row(False)])["use"]                          # 9 of 10, 1 of 3
    assert not es.decide([*good[:8], row(False)])["use"]                  # 8 of 9
    assert not es.decide([*good, row(True, [True])])["use"]               # 1 of 4 unchanged
    assert not es.decide([row(True)])["use"]                              # no wrong patch: nothing shown


def test_the_report_counts_pairs_and_one_script_per_issue():
    rows = [row(False, [True, False], grade="STRONG"), row(True, [False], [True]), row(True, iid="b")]
    text = es.report(rows, 40)
    assert "| **All scripts** | 2/3 | 1/1 | 1/3 |" in text and "| STRONG | 0/1 | 0/0 | 1/2 |" in text
    assert "| One script per issue (information only) | 2/2 | 1/1 | 0/1 |" in text and "3 different scripts for 2 of 40" in text
