import pytest

from scripts.check_moe import verdict


@pytest.mark.parametrize("tps,mb,want,reasons", [
    (8.1, 1536, "PASS", 0),
    (8.0, 1536, "FAIL", 1),     # "above 8"
    (36.5, 1535, "FAIL", 1),    # "at least 1.5 GB"
    (4.0, 400, "FAIL", 2),
])
def test_rule(tps, mb, want, reasons):
    got, why = verdict(tps, mb)
    assert got == want and len(why) == reasons
