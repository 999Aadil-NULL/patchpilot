"""A1: the shell agent sees only the issue text and the repo."""
import ast
import json
from pathlib import Path

import pytest
import yaml

from agent.schemas import OracleResult
from scripts.a1 import export_tasks, report, report_a3b

A1 = Path("scripts/a1")
GOLD = ("test_patch", "FAIL_TO_PASS", "PASS_TO_PASS", "hints_text")


def test_the_agent_process_cannot_reach_the_dataset():
    tree = ast.parse((A1 / "run_agent.py").read_text())
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not [m for m in mods if m.split(".")[0] in ("agent", "scripts", "datasets", "swebench")]
    assert not [g for g in GOLD if g in (A1 / "run_agent.py").read_text() + (A1 / "a1.yaml").read_text()]


def test_tasks_hold_only_issue_text_and_image(tmp_path, monkeypatch):
    out = tmp_path / "tasks.json"
    monkeypatch.setattr("sys.argv", ["x", "--set", "for_d4", "--out", str(out)])
    export_tasks.main()
    tasks = json.loads(out.read_text())
    assert len(tasks) == 15 and all(set(t) == {"instance_id", "image", "issue"} for t in tasks)
    assert not set(t["instance_id"] for t in tasks) & set(json.loads(Path("data/eval20.json").read_text())["ids"])


def test_limits_and_no_network():
    cfg = yaml.safe_load((A1 / "a1.yaml").read_text())
    assert cfg["agent"]["step_limit"] == 60 and cfg["agent"]["wall_time_limit_seconds"] == 2400
    assert cfg["environment"]["interpreter"][:4] == ["timeout", "-k", "5", "60"]
    args = cfg["environment"]["run_args"]
    assert args[args.index("--network") + 1] == "none"


def test_a3_draw_is_fixed_and_uses_no_reserved_issue():
    ids = export_tasks.issue_ids("a3")
    assert ids[:3] == ["django__django-13230", "sympy__sympy-14817", "django__django-12308"] and len(ids) == 20
    dev40 = json.loads(Path("data/dev40.json").read_text())
    assert set(ids) <= set(dev40["ids"]) and not set(ids) & set(dev40["for_d4"])
    assert not set(ids) & set(json.loads(Path("data/eval20.json").read_text())["ids"])


def test_a3b_is_the_untouched_other_half():
    ids = export_tasks.issue_ids("a3b")
    dev40 = json.loads(Path("data/dev40.json").read_text())
    assert len(ids) == 20 and set(ids) | set(export_tasks.issue_ids("a3")) == set(dev40["ids"])
    assert not set(ids) & set(export_tasks.issue_ids("a3")) and not set(ids) & set(dev40["for_d4"])
    assert not set(ids) & set(json.loads(Path("data/eval20.json").read_text())["ids"])


def _second_half(tmp_path, monkeypatch, resolved: int, first: int = 8):
    """report_a3b.main() on made-up runs; the grade of a patch is written in the patch itself. Returns (exit code, report)."""
    out, runs = tmp_path / "out", tmp_path / "runs"
    out.mkdir(parents=True), (runs / "a3b").mkdir(parents=True)
    monkeypatch.setattr(report, "OUT", out), monkeypatch.setattr(report, "RUNS", runs)
    monkeypatch.setattr(report.oracle, "grade", lambda i, p: OracleResult(resolved="good" in p, log_tail="ORACLE ERROR: x" if "docker" in p else ""))
    (out / "a3.json").write_text(json.dumps([{"instance_id": i, "resolved": n < first} for n, i in enumerate(export_tasks.issue_ids("a3"))]))
    say = [{"role": "assistant", "content": "Let me look at the actual Django fix", "extra": {"actions": [{"command": "ls"}]}}] * 3
    for n, i in enumerate(export_tasks.issue_ids("a3b")):
        row = {"instance_id": i, "thinking": "off", "exit": "Submitted" if n < 15 else "TimeExceeded", "steps": 9, "seconds": 60.0, "model_s": 50.0,
               "max_context": 1, "summaries": 0, "command_timeouts": 0, "format_errors": 0, "patch_from": "submission" if n < 19 else "none"}
        (runs / "a3b" / f"{i}.json").write_text(json.dumps(row))
        (runs / "a3b" / f"{i}.patch").write_text("" if n == 19 else "good" if n < resolved else "bad")
        (runs / "a3b" / f"{i}.traj.json").write_text(json.dumps({"messages": [{"role": "system"}, {"role": "user"}] + say}))
    return out, runs


def test_a3b_applies_the_fixed_rule(tmp_path, monkeypatch):
    for resolved, verdict, total in ((5, "is NOT confirmed", "13/40"), (6, "is confirmed", "14/40")):
        out, _ = _second_half(tmp_path / str(resolved), monkeypatch, resolved)
        assert report_a3b.main() == 0
        text = (out / "a3b-notes.md").read_text()
        assert verdict in text and f"| **All** | **{total}** | **9/40** |" in text
        assert ("On this half alone the agent is not better" in text) == (resolved == 6)
        assert "1 no change" in text and "4 not finished at a limit" in text and "On 20 of 20 issues" in text


def test_a3b_writes_no_report_before_everything_is_graded(tmp_path, monkeypatch):
    out, runs = _second_half(tmp_path, monkeypatch, 6)
    broken = runs / "a3b" / f"{export_tasks.issue_ids('a3b')[3]}.patch"
    broken.write_text("docker is down")
    with pytest.raises(SystemExit):
        report_a3b.main()
    assert len(json.loads((out / "a3b.json").read_text())) == 3    # a failure of Docker is not saved as a grade
    broken.write_text("good")
    last = export_tasks.issue_ids("a3b")[-1]
    (runs / "a3b" / f"{last}.json").rename(tmp_path / "away")
    assert report_a3b.main() == 1 and not (out / "a3b-notes.md").exists()
    (tmp_path / "away").rename(runs / "a3b" / f"{last}.json")
    assert report_a3b.main() == 0 and (out / "a3b-notes.md").exists()


def test_a3b_runs_the_agent_of_the_first_half():
    script = (A1 / "run_a3b.sh").read_text()
    assert "FROZEN=ef16840" in script and "A1_STEPS=250 scripts/a1/run_a1.sh a3b off a3b" in script
