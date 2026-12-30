"""D3 scoring: the fixed rule, the combination of rankings and the draw of the final issues."""
import json

from agent.config import DATA_DIR
from scripts import eval_walk as ew
from scripts.pick_dev15 import order_d3


def rows(*ranks):
    return [{"iid": f"i{n}", "ranks": dict(zip("abcd", r))} for n, r in enumerate(ranks)]


WIN, SAME, LOSS = (9, 1, 2, 9), (1, 1, 1, 1), (3, None, 6, 3)


def test_the_rule():
    assert ew.decide(rows(WIN, WIN, WIN, SAME))["accepted"]
    assert not ew.decide(rows(WIN, WIN, SAME))["accepted"]                          # +2
    assert not ew.decide(rows(WIN, WIN, WIN, LOSS))["accepted"]                     # +2 after a loss
    assert ew.decide(rows(WIN, WIN, WIN, WIN, LOSS))["accepted"]
    assert not ew.decide(rows(*[WIN] * 5, LOSS, LOSS))["accepted"]                  # +3, but 2 lost
    assert not ew.decide(rows(*[(9, 1, 2, 2)] * 3))["accepted"]                     # the control is as good
    d = ew.decide(rows(WIN, LOSS))
    assert d["won"] == ["i0"] and d["lost"] == ["i1"] and d["top5"] == {"a": 1, "b": 1, "c": 1, "d": 1}


def test_raising_keeps_every_function():
    base = [("f.py", n) for n in range(1, 30)]
    out = ew.raise_(base, [("f.py", 9), ("g.py", 1)])
    assert set(out) == {*base, ("g.py", 1)} and out.index(("f.py", 9)) < 5
    assert ew.raise_(base, []) == base
    many = [("p.py", n) for n in range(40)]
    assert len(set(ew.raise_(base, many)) - set(base)) == ew.RAISED


def test_the_final_issues_come_from_the_used_half():
    extra = json.loads((DATA_DIR / "dev_extra.json").read_text(encoding="utf-8"))
    drawn = order_d3()
    assert sorted(drawn) == sorted(extra["test"]) and not set(drawn) & set(extra["unused"])
    assert drawn == order_d3()
