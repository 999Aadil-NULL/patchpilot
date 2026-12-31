"""D4 practice runs next to each other: resolved, labels, model calls and time on the 15 for_d4 issues. Offline.

uv run python -m scripts.compare_d4 --out results/d4/practice.md A=d4-base-a B=d4-final-b C=d4-final-c D=d4-final-d

Reads gold patches, after the runs. These issues were used for development, so the numbers are no evidence.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from statistics import mean, median

from agent.config import DATA_DIR, ROOT, RUNS_DIR
from agent.schemas import RunState
from scripts import label_failures as labels
from scripts.compare_fill import details, events, original_times

WHAT = {"A": "current pipeline", "B": "`steps`", "C": "`steps`, `flip` scripts", "D": "`steps`, `flip` scripts, value trail"}
PATCH_STAGES = ("patching", "diagnosing", "writing", "verifying")     # REFLECT runs in the stage "verifying"


def facts(row: dict, times: dict[str, float]) -> dict:
    run = RUNS_DIR / row["run_id"]
    s = RunState.model_validate_json((run / "state.json").read_text(encoding="utf-8"))
    evs = events(run)
    calls = [e for e in evs if e["type"] == "llm_call"]
    said = Counter(e.get("message") for e in evs if e.get("message"))
    accepted = s.status == "awaiting_review"
    d = details(row, times)
    return {"ours": s.result_label or ("accepted" if accepted else "failed"), "accepted": accepted,
            "resolved": bool(s.oracle and s.oracle.resolved), "calls": len(calls),
            "patch_calls": sum(e["stage"] in PATCH_STAGES for e in calls), "rounds": len(s.attempts),
            "wall_s": d["wall_s"], "model_s": d["model_s"], "why": d["why"], "trail": s.value_trail, "grade": s.repro_grade,
            "no_plan": s.plan is None, "said": said,
            "rounds_text": [(a.diagnosis.symbol or "module level" if a.diagnosis else "-", a.edit_kind or "-",
                             " ".join(a.apply_errors)[:140].replace("\n", " ") if a.apply_errors else
                             "no related test" if a.regression is None else "passed" if a.regression.passed else
                             f"{len(a.new_failures) or 'some'} newly failing") for a in s.attempts]}


def report(ids: list[str], label: dict[str, dict[str, str]], got: dict[str, dict[str, dict]]) -> str:
    arms = list(got)
    head = f"| | {' | '.join(arms)} |\n|---|" + "---|" * len(arms)

    def line(name: str, f) -> str:
        return f"| {name} | " + " | ".join(str(f(a)) for a in arms) + " |"

    def count(name: str, key) -> str:
        return line(name, lambda a: f"{sum(bool(key(got[a][i], label[a][i])) for i in ids)}/{len(ids)}")

    out = ["# D4: practice runs on the 15 `for_d4` issues", "",
           "Written by `scripts/compare_d4.py`. **Practice numbers: prompts and code were changed because of these issues, so this "
           "is no evidence.** ornith9b, one run per issue and setting, `HARNESS_FILL=0`, `HARNESS_SCRIPT_VETO=0`.", "",
           *(f"- **{a}**: {WHAT.get(a, a)}" for a in arms), "", head,
           count("**Officially resolved**", lambda g, _: g["resolved"]),
           count("Accepted by our tests", lambda g, _: g["accepted"]),
           count("- of these, wrong", lambda g, _: g["accepted"] and not g["resolved"]),
           count("Correct, but not accepted", lambda g, _: g["resolved"] and not g["accepted"]),
           *(count(f"Label `{x}`", lambda g, lab, x=x: lab == x) for x in labels.LABELS[1:]),
           line("Model calls per issue, mean (all / from PATCH on)", lambda a: f"{mean(got[a][i]['calls'] for i in ids):.1f} / "
                f"{mean(got[a][i]['patch_calls'] for i in ids):.1f}"),
           line("Rounds per issue, mean", lambda a: f"{mean(got[a][i]['rounds'] for i in ids):.1f}"),
           *(line(f"{name}, {w}", lambda a, k=k, f=f: f"{f([got[a][i][k] for i in ids]):.0f} s")
             for name, k in (("Clock time", "wall_s"), ("Model time", "model_s")) for w, f in (("median", median), ("mean", mean))),
           "", "The time of a reply that came from the cache is the time it took when it was made.", "",
           "Per issue: official result, our label, model calls (all), clock time.", "",
           f"| Issue | {' | '.join(arms)} |", "|---|" + "---|" * len(arms)]
    for i in ids:
        out.append(f"| {i} | " + " | ".join(
            f"{'**resolved**' if got[a][i]['resolved'] else label[a][i]}, {got[a][i]['ours']}, {got[a][i]['calls']}, "
            f"{got[a][i]['wall_s']:.0f} s" for a in arms) + " |")
    out += ["", "## What happened in each round", ""]
    for a in arms:
        if a == "A":
            continue
        out += [f"### {a}", ""]
        for i in ids:
            g = got[a][i]
            trail = f" Trail: `{g['trail']}`" if g["trail"] else ""
            out.append(f"- {i}{' (no plan)' if g['no_plan'] else ''}{' ' + g['grade'] if g['grade'] else ''}: " + "; ".join(
                f"{n}. `{sym}`, {kind}: {end}" for n, (sym, kind, end) in enumerate(g["rounds_text"], 1)) + trail)
        total = sum((g["said"] for g in got[a].values()), Counter())
        out += ["", "Events: " + ", ".join(f"{k} {total[k]}" for k in (
            "plan_failed", "diagnosis_redo", "write_redo", "edit_off_diagnosis", "diagnosis_off_path")), ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="setting=tag")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    tags = dict(r.split("=", 1) for r in args.runs)
    rows = {a: {r["instance_id"]: r for r in json.loads((ROOT / "results" / t / "batch_results.json").read_text())}
            for a, t in tags.items()}
    every = json.loads((DATA_DIR / "dev40.json").read_text())["for_d4"]
    ids = [i for i in every if all(i in r for r in rows.values())]
    times = original_times()
    label = {a: {r["instance_id"]: r["label"] for r in labels.label_tag(t)} for a, t in tags.items()}
    text = report(ids, label, {a: {i: facts(rows[a][i], times) for i in ids} for a in tags})
    if len(ids) < len(every):
        text = f"**Only {len(ids)} of {len(every)} issues are finished in every run.**\n\n" + text
    if args.out:
        (ROOT / args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
