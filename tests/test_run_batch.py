import json
from datetime import datetime

from scripts import run_batch
from scripts.run_batch import IST, compare, metrics, normalize, report, seconds_until

OLD_ROW = {"instance_id": "a__b-1", "repo": "a", "run_id": "r", "duration_s": 100, "note": "", "status": "awaiting_review",
           "verified": True, "resolved": False, "oracle_ran": True, "gold_file_found": True, "repro_valid": False,
           "attempts": 1, "attempts_applied": 1, "tokens_in": 10, "tokens_out": 5, "failure_reason": ""}


def test_pre_h1_row_is_rescored():
    r = normalize(OLD_ROW)
    assert r["verified"] is False and r["regression_only_pass"] is True


def test_pre_h1_row_with_a_repro_stays_verified():
    assert normalize({**OLD_ROW, "repro_valid": True})["verified"] is True


def test_new_row_is_left_alone():
    row = {**OLD_ROW, "verified": False, "regression_only_pass": False}
    assert normalize(row) == row


def test_report_tolerates_rows_missing_newer_fields():
    assert "Lint repairs | 0" in report([{"instance_id": "x__y-1"}, OLD_ROW])


def test_excluded_instance_is_out_of_the_resolved_denominator():
    m = metrics([{**OLD_ROW, "instance_id": "psf__requests-2317", "resolved": True}, OLD_ROW])
    assert (m["resolved"], m["fair_n"], m["n"]) == (0, 1, 2)


def test_false_positive_includes_regression_only_pass():
    assert metrics([OLD_ROW])["false_positives"] == 1


def test_false_negative():
    row = {**OLD_ROW, "status": "failed", "verified": False, "regression_only_pass": False, "resolved": True}
    assert metrics([row])["false_negatives"] == 1


def test_compare_lists_each_tag(tmp_path):
    for tag in ("qwen-v1", "qwen-v2-full"):
        (tmp_path / tag).mkdir()
        (tmp_path / tag / "batch_results.json").write_text(json.dumps([OLD_ROW]))
    text = compare(tmp_path)
    assert "| qwen-v1 | 1 |" in text and "| qwen-v2-full | 1 |" in text and "predates" in text


def test_seconds_until_rolls_to_next_day():
    now = datetime(2026, 11, 5, 1, 0, tzinfo=IST)
    assert seconds_until("04:15", now) == 3.25 * 3600
    assert seconds_until("00:30", now) == 23.5 * 3600


def test_tag_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(run_batch, "OUT_DIR", tmp_path)
    assert run_batch.paths("t")[0] == tmp_path / "t" / "batch_results.json"
    assert run_batch.paths(None)[1] == tmp_path / "batch_results.md"


def test_timeout_min_reaches_the_instance_and_defaults_to_40(monkeypatch, tmp_path):
    seen = []
    ids = tmp_path / "ids.json"
    ids.write_text(json.dumps(["a__b-1"]))
    monkeypatch.setattr(run_batch, "IDS_PATH", ids)
    monkeypatch.setattr(run_batch, "OUT_DIR", tmp_path)
    monkeypatch.setattr(run_batch, "run_instance", lambda iid, tag, timeout_s, stop_after: seen.append(timeout_s) or dict(OLD_ROW))
    for i, extra in enumerate([[], ["--timeout-min", "90"]]):
        monkeypatch.setattr("sys.argv", ["run_batch", "--tag", f"t{i}", *extra])
        assert run_batch.main() == 0
    assert seen == [2400, 5400]


# ---------------------------------------------------------------- S2
def _main(monkeypatch, tmp_path, rows, *extra):
    """Run main() with fake issues; returns (exit code, saved ids)."""
    monkeypatch.setattr(run_batch, "OUT_DIR", tmp_path)
    monkeypatch.setattr(run_batch, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(run_batch, "run_instance", lambda iid, tag, t, stop_after: {**OLD_ROW, **rows[iid], "instance_id": iid})
    monkeypatch.setattr("sys.argv", ["run_batch", "--tag", "t", *extra])
    rc = run_batch.main()
    out = tmp_path / "t" / "batch_results.json"
    return rc, [r["instance_id"] for r in json.loads(out.read_text())] if out.exists() else []


def test_ids_file_takes_a_list_or_an_object(monkeypatch, tmp_path):
    f = tmp_path / "ids.json"
    for data in (["x-1", "x-2"], {"ids": ["x-1", "x-2"], "seed": 1}):
        f.write_text(json.dumps(data))
        assert run_batch.load_ids(f) == ["x-1", "x-2"]
    rc, ids = _main(monkeypatch, tmp_path, {"x-1": {}, "x-2": {}}, "--ids-file", str(f), "--only", "x-2")
    assert (rc, ids) == (0, ["x-2"])


def test_infrastructure_failures_are_not_recorded_with_infra_retry(monkeypatch, tmp_path):
    f = tmp_path / "ids.json"
    f.write_text('["x-1", "x-2"]')
    rows = {"x-1": {"status": "failed", "failure_reason": "LLMError: coder call to m failed: APIConnectionError: x"},
            "x-2": {"status": "failed", "failure_reason": "no attempt passed verification after 3 attempt(s)"}}
    rc, ids = _main(monkeypatch, tmp_path, rows, "--ids-file", str(f), "--infra-retry")
    assert (rc, ids) == (run_batch.INFRA_EXIT, ["x-2"])
    rc, ids = _main(monkeypatch, tmp_path, rows, "--ids-file", str(f))      # the default records everything
    assert (rc, sorted(ids)) == (0, ["x-1", "x-2"])


def test_a_grading_crash_counts_as_infrastructure_even_when_the_agent_passed(monkeypatch, tmp_path):
    from agent.schemas import Issue, OracleResult, RunState
    monkeypatch.setattr(run_batch, "RUNS_DIR", tmp_path)
    (tmp_path / "r").mkdir()
    issue = Issue(instance_id="i", repo="a/a", base_commit="c", version="1", problem_statement="p")
    for tail, bad in (("ORACLE ERROR: X: y", True), ("3 failed", False)):
        s = RunState(run_id="r", issue=issue, status="awaiting_review", oracle=OracleResult(resolved=False, log_tail=tail))
        (tmp_path / "r" / "state.json").write_text(s.model_dump_json())
        assert bool(run_batch.infra_problem(OLD_ROW)) is bad


def test_an_unfinished_run_is_moved_aside(monkeypatch, tmp_path):
    monkeypatch.setattr(run_batch, "RUNS_DIR", tmp_path)
    (tmp_path / "t-x").mkdir()
    (tmp_path / "t-x" / "events.jsonl").write_text("{}\n")
    run_batch.set_aside("t-x")
    assert not (tmp_path / "t-x").exists() and len(list((tmp_path / "interrupted").glob("t-x-*/events.jsonl"))) == 1
    run_batch.set_aside("t-x")    # nothing there: nothing happens
