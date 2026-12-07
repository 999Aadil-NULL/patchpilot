import json

import pytest

from agent.schemas import Attempt, Candidate, CandidatePool, Issue, Plan, RunState
from scripts import gen_pool, grade_pool
from scripts.gen_pool import PoolOrchestrator, diff_hash, diff_lines
from scripts.grade_pool import pass_at_k, phase2_choice, report


def diff(*changes):
    return "diff --git a/f.py b/f.py\n--- a/f.py\n+++ b/f.py\n@@ -1 +1 @@\n context\n" + "\n".join(changes) + "\n"


def test_pass_at_k_matches_formula():
    assert pass_at_k(8, 0, 1) == 0.0
    assert pass_at_k(8, 8, 1) == 1.0
    assert pass_at_k(8, 1, 1) == pytest.approx(1 / 8)
    assert pass_at_k(8, 1, 8) == 1.0
    assert pass_at_k(8, 2, 4) == pytest.approx(1 - 15 / 70)   # 1 - C(6,4)/C(8,4)
    assert pass_at_k(0, 0, 4) == 0.0                         # errored pool, no candidates


def test_diff_lines_and_hash():
    a = diff("-x = 1", "+x = 2")
    assert diff_lines(a) == 2
    assert diff_hash(a) == diff_hash(diff("-x = 1", "+x  =  2   # same"))
    assert diff_hash(a) != diff_hash(diff("-x = 1", "+x = 3"))
    assert diff_hash("") == ""


def _write_pool(tmp_path, cands, diffs, iid="r__r-1", tag="t"):
    d = tmp_path / "pool" / tag / iid
    (d / "candidates").mkdir(parents=True)
    for i, txt in enumerate(diffs):
        (d / "candidates" / f"{i}.diff").write_text(txt)
    pool = CandidatePool(instance_id=iid, tag=tag, k=len(cands), candidates=cands, repro_valid=True,
                         run_config={"coder_model": "m", "temperatures": [0.2, 0.8]})
    (d / "pool.json").write_text(pool.model_dump_json())
    return pool, d


def _cand(i, **kw):
    base = dict(index=i, sample_idx=i, temperature=0.2 if i == 0 else 0.8, applied=True, lint_ok=True,
                repro_pass=False, regression_ok=None, new_failures=None, diff_path=f"candidates/{i}.diff")
    return Candidate(**{**base, **kw})


def test_phase2_choice_uses_agent_visible_results(tmp_path):
    diffs = [diff("-x = 1", "+x = 2"), diff("-x = 1", "+x = 3"), ""]
    cands = [_cand(0), _cand(1, repro_pass=True, regression_ok=True, new_failures=0), _cand(2, applied=False)]
    pool, d = _write_pool(tmp_path, cands, diffs)
    assert phase2_choice(pool, d) == 1


def test_report_joins_choices_with_grades(tmp_path, monkeypatch):
    diffs = [diff("-x = 1", "+x = 2"), diff("-x = 1", "+x = 3")]
    cands = [_cand(0), _cand(1, repro_pass=True, regression_ok=True, new_failures=0)]
    _write_pool(tmp_path, cands, diffs)
    monkeypatch.setattr(grade_pool, "POOL_ROOT", tmp_path / "pool")
    monkeypatch.setattr(grade_pool, "RESULTS", tmp_path / "results")
    g = tmp_path / "results" / "t" / "pool_grades.json"
    g.parent.mkdir(parents=True)
    g.write_text(json.dumps({"r__r-1": {"complete": True, "diffs": {}, "candidates": [
        {"index": 0, "resolved": False}, {"index": 1, "resolved": True}]}}))
    text = report("t", None, 20)
    assert "| pass@1, sample 0 only (T=0.2) | 0/1 (0%) |" in text
    assert "| Coverage (any candidate correct) | 1/1 (100%) |" in text
    assert "| Phase 2 selection recovery (picked correct / coverage) | 1/1 (100%) |" in text
    assert "pass@2 (unbiased, mean over instances) | 100.0%" in text


class _FakeSandbox:
    def reset(self):
        pass

    def stop(self):
        pass


def test_generate_k_candidates_with_temperatures(tmp_path, monkeypatch):
    monkeypatch.setattr(gen_pool, "POOL_ROOT", tmp_path)
    issue = Issue(instance_id="r__r-1", repo="r/r", base_commit="abc", version="1", problem_statement="bug")
    orch = PoolOrchestrator.__new__(PoolOrchestrator)
    orch.issue, orch.k, orch.tag = issue, 3, "t"
    orch.dir = tmp_path / "t" / issue.instance_id
    orch.state = RunState(run_id="pool/t/r__r-1", issue=issue)
    orch.patch_context, orch.sb = "ctx", _FakeSandbox()
    orch._reflections = {}
    seen = []

    def fake_candidate(i, n, messages, temperature=None):
        seen.append((i, n, temperature, messages[1]["content"]))
        d = diff("-x = 1", f"+x = {i % 2}") if i < 2 else ""
        att = Attempt(n=n, diff=d, apply_errors=[] if d else ["Edits produced no change to the code."])
        return att, {"clean_apply": bool(d), "lint_clean": True, "repro_passed": None, "regression_passed": True,
                     "new_failures": 0, "apply_errors": att.apply_errors}

    monkeypatch.setattr(orch, "_candidate", fake_candidate)
    monkeypatch.setattr(orch, "_save", lambda: None)
    pool = CandidatePool(instance_id=issue.instance_id, tag="t", k=3)
    plan = Plan(kind="bug", summary="s", hypothesis="h", steps=[], acceptance_criteria=[], search_terms=[])
    orch._generate(plan, pool)
    assert [(s[0], s[1], s[2]) for s in seen] == [(0, 1, 0.2), (1, 2, 0.8), (2, 3, 0.8)]
    assert len({s[3] for s in seen}) == 1                       # same PATCH prompt for every sample
    assert [c.applied for c in pool.candidates] == [True, True, False]
    assert pool.candidates[2].lint_ok is None and pool.candidates[2].diff_hash == ""
    assert (orch.dir / "candidates" / "1.diff").read_text().endswith("+x = 1\n")
