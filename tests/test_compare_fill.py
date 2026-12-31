"""P0 against P1: the draw, the fixed rule and the report."""
import json

from agent.config import DATA_DIR
from agent.schemas import Attempt, ExecResult, TestResult
from scripts import compare_fill as cf
from scripts.run_batch import load_ids


def test_the_draw_is_fixed_and_leaves_15_for_d4():
    saved = json.loads(cf.IDS_FILE.read_text(encoding="utf-8"))
    assert saved == cf.draw() and len(set(saved["ids"])) == 40 and len(saved["for_d4"]) == 15
    assert not set(saved["ids"]) & set(saved["for_d4"])
    assert not set(saved["ids"] + saved["for_d4"]) & set(load_ids(DATA_DIR / "eval20.json"))


def test_the_rule():
    assert cf.decide(5, 5) == "merge" and cf.decide(5, 6) == "merge" and cf.decide(5, 4) == "0" and cf.decide(0, 0) == "merge"


def row(iid, label, **kw):
    return {"instance_id": iid, "label": label, **kw}


def more(**kw):
    return {"wall_s": 100, "model_s": 50, "cached": 0, "unknown": 0, "filled": False, "plan_error": "", "why": "", "by_tests": False, **kw}


def test_the_report():
    got = {cf.P0: [row("a", "resolved", rejected_correct=True), row("b", "wrong_fix", accepted_wrong=True), row("c", "wrong_file")],
           cf.P1: [row("a", "resolved"), row("b", "resolved"), row("c", "wrong_file")]}
    info = {cf.P0: {"a": more(why="1 newly failing: t1", by_tests=True), "b": more(), "c": more(plan_error="LLMError: no JSON\n(char 3)")},
            cf.P1: {"a": more(filled=True), "b": more(filled=True, wall_s=200), "c": more(plan_error="LLMError: no JSON")}}
    text = cf.report(got, info, 3)
    assert "P0 1/3, P1 2/3" in text and "`HARNESS_FILL=merge`.**" in text
    assert "- Only P0: none" in text and "- Only P1: b" in text and "- Resolved by both: a" in text
    assert "accepted: 1, of which wrong: 1 (b)" in text and "  - a: 1 newly failing: t1" in text
    assert "did not accept: 1, of which our tests rejected 1" in text
    assert "`LLMError: no JSON (char 3)`" in text and text.count("wrong kind of prompt: none") == 2
    assert "| Clock time, mean | 100 s | 133 s |" in text
    assert "not complete" in cf.report(got, info, 40)


def test_why_a_correct_patch_was_not_accepted():
    ok = ExecResult(exit_code=0, stdout="", stderr="", duration_s=1)
    tests = lambda passed: TestResult(exec=ok, passed=passed)  # noqa: E731
    assert "did not apply" in cf.why_rejected(Attempt(n=1, apply_errors=["x"]), [])
    assert "no related test file" in cf.why_rejected(Attempt(n=1, diff="d"), [])
    assert cf.why_rejected(Attempt(n=1, diff="d", regression=tests(False)), ["t1", "t2"]) == "2 newly failing: t1, t2"
    assert cf.why_rejected(Attempt(n=1, diff="d", regression=tests(True)), []) == "accepted"
