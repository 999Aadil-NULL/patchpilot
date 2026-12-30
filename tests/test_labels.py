"""S2: gold lines, one fake run per label, and the integrity rule on imports."""
import ast
import json

import pytest

from agent.config import ROOT
from scripts import label_failures as L
from scripts.gold_lines import gold_files, is_shown, missing, targets

HEAD = "diff --git a/pkg/a.py b/pkg/a.py\n--- a/pkg/a.py\n+++ b/pkg/a.py\n"
REMOVED = HEAD + "@@ -1,4 +1,4 @@\n def f():\n-    x = 1\n-    y = 2\n+    x = 3\n     return x\n"
INSERT = HEAD + "@@ -5,4 +5,5 @@ class A:\n     b = 1\n     c = 2\n \n+    d = 3\n     e = 4\n"
TWO = HEAD + "@@ -1,5 +1,5 @@\n import os\n-a = 1\n+a = 2\n b = 1\n+c = 1\n d = 1\n"


# ---------------------------------------------------------------- gold lines
def test_removed_lines_must_appear_in_a_row():
    [t] = targets(REMOVED)
    assert t.lines == ("    x = 1", "    y = 2") and t.kind == "removed"
    assert is_shown(t, "### pkg/a.py\ndef f():\n    x = 1   \n    y = 2\n")           # trailing spaces ignored
    assert not is_shown(t, "### pkg/a.py\n    x = 1\n    z = 0\n    y = 2\n")
    assert not is_shown(t, "### pkg/b.py\n    x = 1\n    y = 2\n")                    # the path is needed too


def test_pure_insertion_uses_the_nearest_non_blank_line_above():
    [t] = targets(INSERT)
    assert t.lines == ("    c = 2",) and t.kind == "insertion"


def test_insertion_at_the_start_of_a_file_uses_the_line_below():
    [t] = targets(HEAD + "@@ -1,2 +1,3 @@\n+import re\n import os\n x = 1\n")
    assert t.lines == ("import os",)


def test_hunk_with_two_separate_changes():
    assert [(t.kind, t.lines) for t in targets(TWO)] == [("removed", ("a = 1",)), ("insertion", ("b = 1",))]
    assert [t.kind for t in missing(TWO, "pkg/a.py\na = 1\n")] == ["insertion"]


def test_several_files_and_code_that_looks_like_a_header():
    second = "diff --git a/b.py b/b.py\n--- a/b.py\n+++ b/b.py\n@@ -1 +1 @@\n--- old\n+++ new\n\\ No newline at end of file\n"
    assert [(t.file_path, t.lines) for t in targets(REMOVED + second)][1] == ("b.py", ("-- old",))
    assert gold_files(REMOVED + second) == ["b.py", "pkg/a.py"]


# ---------------------------------------------------------------- labels
SHOWN = "### pkg/a.py\ndef f():\n    x = 1\n    y = 2\n"
RESULT = {"exec": {"exit_code": 0, "stdout": "", "stderr": "", "duration_s": 1}, "passed": True}


def make_run(d, *, files=("pkg/a.py",), prompt=SHOWN, applied=True, resolved=False, status="failed", script=""):
    att = {"n": 1, "diff": "d" if applied else "", "apply_errors": [] if applied else ["no"], "repro": RESULT if script else None}
    state = {"run_id": "r", "issue": {"instance_id": "a__a-1", "repo": "a/a", "base_commit": "c", "version": "1",
                                      "problem_statement": "p"}, "status": status, "repro_script": script,
             "context": {"candidate_files": list(files), "chunks": []}, "attempts": [att],
             "oracle": {"resolved": resolved} if applied else None}
    (d / "prompts").mkdir(parents=True)
    (d / "state.json").write_text(json.dumps(state))
    (d / "prompts" / "patch_1.json").write_text(json.dumps([{"role": "user", "content": prompt}]))
    evs = [{"stage": "patching", "type": "llm_call", "tokens_in": 77, "model_s": 9.6}]
    evs += [{"stage": "oracle", "type": "start", "attempt": 1}] if applied else []
    (d / "events.jsonl").write_text("\n".join(map(json.dumps, evs)))
    row = {"instance_id": "a__a-1", "run_id": "r", "duration_s": 12, "status": status, "failure_reason": ""}
    return L.analyse(row, d, REMOVED)


@pytest.mark.parametrize("label,kw", [
    ("resolved", dict(resolved=True, files=())),                 # the first label that applies wins
    ("wrong_file", dict(files=("pkg/b.py",), prompt="")),
    ("code_not_shown", dict(prompt="### pkg/a.py\n    x = 1\n")),
    ("not_applied", dict(applied=False)),
    ("wrong_fix", {}),
])
def test_one_run_per_label(tmp_path, label, kw):
    r = make_run(tmp_path / "r", **kw)
    assert r["label"] == label and r["patch_prompt_tokens"] == 77 and r["wall_s"] == 12 and r["model_s"] == 10


def test_correct_but_rejected_and_wrong_but_accepted(tmp_path):
    a = make_run(tmp_path / "a", resolved=True, script="assert 1")
    b = make_run(tmp_path / "b", status="awaiting_review", script="assert 1")
    c = make_run(tmp_path / "c", status="awaiting_review")
    assert a["rejected_correct"] and not a["script_passed_wrong"] and not a["agent_verified"]
    assert b["script_passed_wrong"] and b["agent_verified"] and not b["rejected_correct"]
    assert a["accepted_wrong"] is False and b["accepted_wrong"] and c["accepted_wrong"]
    assert c["regression_only"] and not c["agent_verified"] and not c["script_passed_wrong"]


def test_a_run_without_a_saved_state_is_marked(tmp_path):
    row = {"instance_id": "a__a-1", "run_id": "r", "duration_s": 1, "status": "crashed", "failure_reason": "killed"}
    r = L.analyse(row, tmp_path / "none", REMOVED)
    text = L.report({"t": [r]}, ["a__a-1", "b__b-2"])
    assert r["stopped_before_patch"] and "stopped before PATCH; killed" in text and "| b__b-2 | not run | - |" in text


def test_report_gives_mean_and_median_model_time(tmp_path):
    rows = [{**make_run(tmp_path / str(i)), "model_s": s} for i, s in enumerate((10, 20, 90))]
    text = L.report({"t": rows}, ["a__a-1"])
    assert "| Model time per issue, mean | 40 s |" in text and "| Model time per issue, median | 20 s |" in text


# ---------------------------------------------------------------- integrity
def test_the_agent_imports_no_scripts_and_no_gold_data():
    for p in (ROOT / "agent").rglob("*.py"):
        if p.name == "oracle.py":
            continue
        names = set()
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                names |= {node.module or ""} | {f"{node.module}.{a.name}" for a in node.names}
        bad = {n for n in names if n.split(".")[0] == "scripts" or n == "agent.dataset.get_raw"}
        assert not bad, f"{p} imports {bad}"
