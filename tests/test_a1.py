"""A1: the shell agent sees only the issue text and the repo."""
import ast
import json
from pathlib import Path

import yaml

from scripts.a1 import export_tasks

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
