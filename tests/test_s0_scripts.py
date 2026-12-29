import json

from scripts import audit_repro as A
from scripts import build_dev as B


def test_dev_draw_is_seeded_and_respects_exclusions():
    repos = {f"django__django-{i}": "django/django" for i in range(30)} | {"mpl__mpl-1": "matplotlib/matplotlib"}
    excluded = {"django__django-1", "django__django-2"}
    a = B.draw(repos, excluded, size=10)
    assert a == B.draw(dict(reversed(repos.items())), excluded, size=10) and len(set(a)) == 10
    assert not set(a) & excluded
    assert len(B.draw(repos, excluded, size=100)) == 28  # fewer than asked: use all; other repos never qualify


def test_committed_dev_set_never_overlaps_eval20():
    dev = json.loads(B.OUT.read_text())
    ev = set(json.loads((B.DATA_DIR / "eval20.json").read_text())["ids"])
    ids = dev["ids"]
    assert len(ids) == len(set(ids)) == dev["size"] and sum(dev["per_repo"].values()) == len(ids)
    assert not set(ids) & (ev | B.GOLD_FAILS | set(dev["excluded"]["saved_runs"]))


def _run(d, ts, script="", tries=()):
    d.mkdir(parents=True)
    base = {"exec": {"stdout": "out\n", "stderr": "\n".join(f"line {i}" for i in range(20)), "exit_code": 1}}
    (d / "state.json").write_text(json.dumps({"issue": {"instance_id": "a__a-1", "problem_statement": "x" * 400},
                                              "repro_script": script, "repro_base": base if script else None}))
    evs = [{"ts": ts}] + [{"ts": ts, "try_n": i + 1, "script": s, "exit_code": 0, "reason": "exited 0",
                           "output_tail": ""} for i, s in enumerate(tries)]
    (d / "events.jsonl").write_text("\n".join(map(json.dumps, evs)))
    return A.load_run(d / "state.json")


def test_audit_uses_newest_run_and_last_rejected_try(tmp_path):
    old = _run(tmp_path / "old", 1, script="assert 1 == 2\n")
    assert old["output"].splitlines() == [f"line {i}" for i in range(5, 20)] and old["status"] == "accepted (exit 1)"
    new = _run(tmp_path / "new", 2, tries=["first", "second"])
    assert A.newest_per_issue([new, old]) == [new] and new["script"] == "second"
    assert _run(tmp_path / "early", 3) is None  # stopped before REPRODUCE


def test_audit_marks_start_empty_and_survive_a_rerun_only_for_the_same_script(tmp_path):
    e = _run(tmp_path / "r", 1, script="assert 1 == 2\n")
    text = A.render([e, {**e, "id": "b__b-2"}], {})
    assert A.existing_marks(text) == {} and text.count("\nmark:\n") == 2
    head, tail = text.split("## b__b-2")
    marks = A.existing_marks(head + "## b__b-2" + tail.replace("\nmark:\n", "\nmark: wrong\n"))
    assert marks == {("b__b-2", A.script_id(e["script"])): "wrong"}
    assert "mark: wrong" in A.render([{**e, "id": "b__b-2"}], marks)
    assert "mark: wrong" not in A.render([{**e, "id": "b__b-2", "script": "changed"}], marks)
