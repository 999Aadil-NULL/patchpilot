"""P0 (HARNESS_FILL=0) against P1 (merge) on data/dev40.json: labels, the fixed rule and the differences. Offline.

uv run python -m scripts.compare_fill          # results/p0p1/labels.md and results/p0p1/report.md
uv run python -m scripts.compare_fill --draw   # once: 40 of the 55 gold-checked issues of D2, D2b and D3 -> data/dev40.json

Only issues that both runs have finished are compared. Reads gold patches, after the runs.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from statistics import mean, median

from agent.config import DATA_DIR, ROOT, RUNS_DIR
from agent.schemas import RunState
from scripts import label_failures as labels
from scripts.run_batch import load_ids

SEED, N = 2027, 40
SETS = ("dev15", "dev15b", "dev25")
P0, P1 = "p4-p0-fill0", "p4-p1-merge"
IDS_FILE = DATA_DIR / "dev40.json"
OUT = ROOT / "results" / "p0p1"


def draw() -> dict:
    pool = sorted({i for name in SETS for i in load_ids(DATA_DIR / f"{name}.json")})
    ids = random.Random(SEED).sample(pool, N)
    return {"seed": SEED, "from": [f"data/{name}.json" for name in SETS], "ids": ids,
            "for_d4": [i for i in pool if i not in ids]}


def decide(resolved0: int, resolved1: int) -> str:
    """The rule, fixed before the run: keep merge if P1 resolves at least as many issues as P0."""
    return "merge" if resolved1 >= resolved0 else "0"


def events(run: Path) -> list[dict]:
    p = run / "events.jsonl"
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()] if p.exists() else []


def original_times() -> dict[str, float]:
    """Model time of each reply when it was made. A cached reply only stores its key."""
    out: dict[str, float] = {}
    for p in RUNS_DIR.glob("*/events.jsonl"):
        for line in p.read_text(encoding="utf-8").splitlines():
            if '"llm_call"' in line:
                e = json.loads(line)
                if not e.get("cached") and e.get("model_s") and e.get("cache_key"):
                    out[e["cache_key"]] = e["model_s"]
    return out


def why_rejected(a, failing: list[str]) -> str:
    """Why our checks did not accept an attempt."""
    if a is None:
        return "no attempt was graded"
    if a.apply_errors:
        return "one of its edits did not apply, so no test ran"
    if a.regression is None:
        return "no related test file was found, so no test ran"
    if a.regression.passed:
        return "accepted"
    return f"{len(failing)} newly failing: {', '.join(failing[:5])}" if failing else "the tests failed"


def details(row: dict, times: dict[str, float]) -> dict:
    """What the report needs besides the label."""
    run = RUNS_DIR / row["run_id"]
    state = run / "state.json"
    s = RunState.model_validate_json(state.read_text(encoding="utf-8")) if state.exists() else None
    evs = events(run)
    calls = [e for e in evs if e["type"] == "llm_call"]
    cached = [e for e in calls if e.get("cached")]
    graded_n = next((e["attempt"] for e in evs if e["stage"] == "oracle" and e["type"] == "start"), None)
    graded = next((a for a in s.attempts if a.n == graded_n), None) if s else None
    failing = next((e.get("new_failures") or [] for e in evs if e.get("check") == "regression" and e.get("attempt") == graded_n), [])
    return {"wall_s": row["duration_s"] + sum(times.get(e.get("cache_key", ""), 0) for e in cached),
            "cached": len(cached), "unknown": sum(e.get("cache_key", "") not in times for e in cached),
            "model_s": sum(e.get("model_s") or times.get(e.get("cache_key", ""), 0) for e in calls),
            "filled": any(e.get("message") == "prompt_filled" for e in evs),
            "plan_error": (s.failure_reason if s else row["failure_reason"]) if s is None or s.plan is None else "",
            "why": why_rejected(graded, failing), "by_tests": bool(graded and graded.regression and not graded.regression.passed),
            "flags": row["run_config"]}


def report(got: dict[str, list[dict]], more: dict[str, dict[str, dict]], total: int) -> str:
    """`got`: labels per tag, for the same issues. `more`: details per tag and issue."""
    by = {t: {r["instance_id"]: r for r in rows} for t, rows in got.items()}
    ids = list(by[P0])
    solved = {t: [i for i in ids if by[t][i]["label"] == "resolved"] for t in by}
    n0, n1 = len(solved[P0]), len(solved[P1])
    names = {P0: "P0 (`HARNESS_FILL=0`)", P1: "P1 (`HARNESS_FILL=merge`)"}
    out = ["# P0 against P1: does the larger prompt lead to more correct patches?", "",
           "Written by `scripts/compare_fill.py`. ornith9b, scripts are hints only, everything else as in B2. "
           f"{len(ids)} of {total} issues finished with both settings.", "",
           f"**Officially resolved: P0 {n0}/{len(ids)}, P1 {n1}/{len(ids)}.** Rule, fixed before the run: keep `merge` if P1 "
           f"resolves at least as many. "
           + (f"**So new runs use `HARNESS_FILL={decide(n0, n1)}`.**" if len(ids) == total else
              "The run is not complete, so the rule is not applied yet."), "",
           f"- Resolved by both: {', '.join(i for i in ids if i in solved[P0] and i in solved[P1]) or 'none'}",
           f"- Only P0: {', '.join(i for i in ids if i in solved[P0] and i not in solved[P1]) or 'none'}",
           f"- Only P1: {', '.join(i for i in ids if i in solved[P1] and i not in solved[P0]) or 'none'}", "",
           "Labels per issue: `labels.md`.", ""]
    for t in (P0, P1):
        wrong = [i for i in ids if by[t][i].get("accepted_wrong")]
        good = [i for i in ids if by[t][i].get("rejected_correct")]
        accepted = len(wrong) + len(solved[t]) - len(good)
        out += [f"## {names[t]}", "", f"- Patches our tests accepted: {accepted}, of which wrong: {len(wrong)}"
                f"{' (' + ', '.join(wrong) + ')' if wrong else ''}",
                f"- Correct patches we did not accept: {len(good)}, of which our tests rejected {sum(more[t][i]['by_tests'] for i in good)}"]
        out += [f"  - {i}: {more[t][i]['why']}" for i in good]
        plan = [i for i in ids if more[t][i]["plan_error"]]
        out.append(f"- Stopped at PLAN: {len(plan)}")
        out += [f"  - {i}: `{' '.join(more[t][i]['plan_error'].split())}`" for i in plan]
        odd = [i for i in ids if more[t][i]["filled"] != (t == P1) and not more[t][i]["plan_error"]]
        out += [f"- Runs with the wrong kind of prompt: {', '.join(odd) or 'none'}", ""]
    stat = lambda t, k, f: f"{f([more[t][i][k] for i in ids]):.0f} s"  # noqa: E731
    out += ["## Time per issue", "", "| | P0 | P1 |", "|---|---|---|"]
    for name, k in (("Clock time", "wall_s"), ("Model time", "model_s")):
        out += [f"| {name}, {what} | {stat(P0, k, f)} | {stat(P1, k, f)} |" for what, f in (("median", median), ("mean", mean))]
    cached = {t: sum(more[t][i]["cached"] for i in ids) for t in by}
    unknown = sum(more[t][i]["unknown"] for t in by for i in ids)
    out += ["", f"P1 reuses P0's PLAN and LOCALIZE replies, and both reuse replies of earlier runs (P0 {cached[P0]}, P1 {cached[P1]}). "
            f"The original model time of each reused reply is added here; it is unknown for {unknown}. The embeddings of these "
            "issues were already on disk, so the time P1 needs for retrieval is too low.", ""]
    return "\n".join(out)


def main() -> int:
    if "--draw" in sys.argv[1:]:
        if IDS_FILE.exists():
            print(f"{IDS_FILE.relative_to(ROOT)} exists; it is fixed")
            return 1
        IDS_FILE.write_text(json.dumps(draw(), indent=1) + "\n", encoding="utf-8")
        return 0
    ids = load_ids(IDS_FILE)
    rows = {t: {r["instance_id"]: r for r in json.loads((ROOT / "results" / t / "batch_results.json").read_text())}
            for t in (P0, P1)}
    both = [i for i in ids if i in rows[P0] and i in rows[P1]]
    got = {t: [r for r in sorted(labels.label_tag(t), key=lambda r: ids.index(r["instance_id"])) if r["instance_id"] in both]
           for t in (P0, P1)}
    times = original_times()
    more = {t: {i: details(rows[t][i], times) for i in both} for t in (P0, P1)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "labels.md").write_text(labels.report(got, both, "P0 against P1: failure labels on data/dev40.json"), encoding="utf-8")
    text = report(got, more, len(ids))
    (OUT / "report.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
