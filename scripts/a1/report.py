"""A1: grade the agent's patches officially and put them next to the pipeline's results. Offline, after the agent has finished.

    .venv/bin/python -m scripts.a1.report --run NAME --set for_d4 --pipeline d4-base-a      # writes results/a1/NAME.md and .json
    .venv/bin/python -m scripts.a1.report --run NAME --show ID                              # what the agent did, step by step

Resumable: a patch that has its grade already is not graded again.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median

from agent import oracle
from scripts.a1.export_tasks import SIZES, issue_ids

RUNS, OUT = Path("runs/a1"), Path("results/a1")


def show(run: str, iid: str) -> None:
    step = 0
    for m in json.loads((RUNS / run / f"{iid}.traj.json").read_text())["messages"][2:]:
        extra, text = m.get("extra") or {}, str(m.get("content") or "")
        if m["role"] == "assistant":
            step += 1
            print(f"\n[{step}] {text[:700]}")
            for a in extra.get("actions", []):
                print("  $ " + a["command"][:1500].replace("\n", "\n    "))
        else:
            print(f"  ({m['role']}) " + text[:500].replace("\n", "\n    "))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--set", choices=list(SIZES), default="for_d4")
    ap.add_argument("--pipeline", default="d4-base-a", help="results/<name>/batch_results.json to compare with")
    ap.add_argument("--show", metavar="ID")
    args = ap.parse_args()
    if args.show:
        return show(args.run, args.show)

    ids = issue_ids(args.set)
    pipe = {r["instance_id"]: r for r in json.loads(Path(f"results/{args.pipeline}/batch_results.json").read_text())}
    OUT.mkdir(parents=True, exist_ok=True)
    saved = OUT / f"{args.run}.json"
    old = {r["instance_id"]: r for r in json.loads(saved.read_text())} if saved.exists() else {}
    rows = []
    for iid in ids:
        f = RUNS / args.run / f"{iid}.json"
        if not f.exists():
            print(f"{iid}: not finished yet, no report")
            return None
        row = {k: v for k, v in json.loads(f.read_text()).items() if k not in ("tree_diff", "calls")}
        row["patch"] = (RUNS / args.run / f"{iid}.patch").read_bytes().decode("utf-8")
        key = hashlib.sha256(row["patch"].encode()).hexdigest()[:16]
        if old.get(iid, {}).get("patch_key") == key:
            row["resolved"], row["grade_note"] = old[iid]["resolved"], old[iid]["grade_note"]
        elif not row["patch"].strip():
            row["resolved"], row["grade_note"] = False, "no patch"
        else:
            g = oracle.grade(iid, row["patch"])
            if g.log_tail.startswith("ORACLE ERROR"):   # Docker or the grader failed: this says nothing about the patch
                raise SystemExit(f"{iid}: not graded, start this again: {g.log_tail[:300]}")
            row["resolved"] = bool(g.resolved)
            row["grade_note"] = "" if g.resolved or not g.log_tail.startswith(("PATCH", "EVAL", "NO PARS")) else g.log_tail.split("\n")[0]
        row["patch_key"] = key
        rows.append(row)
        print(f"{iid}: resolved={row['resolved']} {row['grade_note']}", flush=True)
        done = {r["instance_id"] for r in rows}
        saved.write_text(json.dumps(rows + [r for i, r in old.items() if i not in done], indent=1), encoding="utf-8")

    n = len(ids)
    a, p = {r["instance_id"] for r in rows if r["resolved"]}, {i for i in ids if pipe[i]["resolved"]}
    limits = Counter(r["exit"] for r in rows)
    out = [f"# mini-SWE-agent with ornith9b against the pipeline, {n} issues", "",
           f"Written by `scripts/a1/report.py`. Run `{args.run}`, thinking {rows[0]['thinking']}; pipeline run `{args.pipeline}`. One run each, "
           "graded officially.", "",
           "| | Agent | Pipeline |", "|---|---|---|",
           f"| **Officially resolved** | {len(a)}/{n} | {len(p)}/{n} |",
           f"| Resolved only here | {len(a - p)} | {len(p - a)} |",
           f"| Clock time, mean / median | {mean(r['seconds'] for r in rows):.0f} / {median(r['seconds'] for r in rows):.0f} s | "
           f"{mean(pipe[i]['duration_s'] for i in ids):.0f} / {median(pipe[i]['duration_s'] for i in ids):.0f} s |",
           f"| Steps, mean / median / most | {mean(r['steps'] for r in rows):.1f} / {median(r['steps'] for r in rows):.0f} / "
           f"{max(r['steps'] for r in rows)} | |", "",
           "How the agent ended: " + ", ".join(f"{k} {v}" for k, v in limits.most_common()) + ".",
           "Where the patch came from: " + ", ".join(f"{k} {v}" for k, v in Counter(r["patch_from"] for r in rows).most_common()) + ".", "",
           "The pipeline's time is `duration_s` of its batch; replies that came from its cache make it too low.", "",
           "| Issue | Agent | Pipeline | End | Steps | Time | Model time | Largest context | Summaries | Commands stopped | Format errors | Patch |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        i = r["instance_id"]
        out.append(f"| {i} | {'**resolved**' if r['resolved'] else 'no'}{' (' + r['grade_note'] + ')' if r['grade_note'] else ''} | "
                   f"{'**resolved**' if pipe[i]['resolved'] else 'no'} | {r['exit']} | {r['steps']} | {r['seconds']:.0f} s | {r['model_s']:.0f} s | "
                   f"{r['max_context']} | {r['summaries']} | {r['command_timeouts']} | {r['format_errors']} | {r['patch_from']} |")
    (OUT / f"{args.run}.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out[4:14]))
    return None


if __name__ == "__main__":
    main()
