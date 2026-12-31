"""The second half of A3: grade the 20 patches officially, apply the fixed rule, write the report. Offline, after the agent has finished.

    .venv/bin/python -m scripts.a1.report_a3b        # writes results/a1/a3b.json, a3b.md and a3b-notes.md

scripts/a1/run_a3b.sh starts it. Resumable: what has its grade already is not graded again. The report holds only what code can
tell. Why a patch is wrong has to be read in the transcripts.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import mean, median

from scripts.a1 import report
from scripts.a1.export_tasks import issue_ids

NEEDED = 6          # of the 20 in this half; with the 8 of the first half that is 14 of 40
PIPELINE = "p4-p0-fill0"
REAL_FIX = re.compile(r"\b(actual|real|upstream|official)\b[^.\n]{0,40}\bfix|ticket #?\d{4,}", re.I)


def transcript(run: str, iid: str) -> tuple[int, bool]:
    """How many commands are an exact copy of the one before, and whether the agent wrote about the real fix."""
    messages = json.loads((report.RUNS / run / f"{iid}.traj.json").read_text())["messages"][2:]
    commands = [a["command"] for m in messages for a in (m.get("extra") or {}).get("actions") or []]
    said = any(m["role"] == "assistant" and REAL_FIX.search(str(m.get("content") or "")) for m in messages)
    return sum(a == b for a, b in zip(commands, commands[1:])), said


def failure(row: dict) -> str:
    if row["resolved"]:
        return ""
    if not row["patch"].strip():
        return "no change"
    return "wrong fix, submitted" if row["exit"] == "Submitted" else "not finished at a limit"


def notes(rows: list[dict], first: list[dict], pipe: dict[str, dict], labels: dict[str, str], seen: dict[str, tuple[int, bool]]) -> str:
    n, ids = len(rows), [r["instance_id"] for r in rows]
    a, p = {r["instance_id"] for r in rows if r["resolved"]}, {i for i in ids if pipe[i]["resolved"]}
    ids1 = [r["instance_id"] for r in first]
    a1, p1 = sum(r["resolved"] for r in first), sum(pipe[i]["resolved"] for i in ids1)
    assert not set(ids) & set(ids1)
    ok, both = len(a) >= NEEDED, n + len(first)
    sent = [r for r in rows if r["exit"] == "Submitted"]
    names = lambda s: ", ".join(i.split("__")[1] for i in ids if i in s) or "none"  # noqa: E731
    count = lambda c: ", ".join(f"{v} {k}" for k, v in c.most_common()) or "none"  # noqa: E731
    out = ["# A3, second half: the shell agent on the other 20 P0/P1 issues", "",
           "Written by `scripts/a1/report_a3b.py`. Nobody has read the transcripts for this report yet. Spec and rule: `docs/DESIGN.md`, A3b. "
           "More numbers: `a3b.md`. Patches: `a3b.json`.", "",
           f"**The agent resolved {len(a)} of {n} issues, P0 {len(p)} of {n}. The fixed rule needed at least {NEEDED}, so the result of the first "
           f"half is {'confirmed' if ok else 'NOT confirmed'}.**", "",
           "| Officially resolved | Agent | P0 |", "|---|---|---|",
           f"| First half | {a1}/{len(first)} | {p1}/{len(first)} |", f"| Second half | {len(a)}/{n} | {len(p)}/{n} |",
           f"| **All** | **{a1 + len(a)}/{both}** | **{p1 + len(p)}/{both}** |", ""]
    if ok and len(a) <= len(p):
        out += [f"On this half alone the agent is not better than P0 ({len(a)} against {len(p)}). The rule is met because of the lead of the first half.", ""]
    out += ["| Issue | Agent | P0 | End | Steps | Exact repeats | Time | How the agent failed | Failure label of P0 |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        i = r["instance_id"]
        yes = lambda x: "**resolved**" if x else "no"  # noqa: E731
        out.append(f"| {i.split('__')[1]} | {yes(r['resolved'])}{' (' + r['grade_note'] + ')' if r['grade_note'] else ''} | {yes(i in p)} | {r['exit']} | "
                   f"{r['steps']} | {seen[i][0]} | {r['seconds']:.0f} s | {failure(r)} | {'' if i in p else labels[i].replace('_', ' ')} |")
    out += ["", f"- **Resolved by one side only.** Agent: {names(a - p)}. P0: {names(p - a)}.",
            f"- **Time.** {mean(r['seconds'] for r in rows) / 60:.1f} minutes per issue on average (median {median(r['seconds'] for r in rows) / 60:.1f}), "
            f"{sum(r['seconds'] for r in rows) / 3600:.1f} hours in all. P0: {mean(pipe[i]['duration_s'] for i in ids):.0f} s on average, which can be too low "
            "because some replies came from its cache.",
            f"- **How the runs ended.** {count(Counter(r['exit'] for r in rows))}.",
            f"- **How the agent failed.** {count(Counter(failure(r) for r in rows if not r['resolved']))}.",
            f"- **How P0 failed.** {count(Counter(labels[i].replace('_', ' ') for i in ids if i not in p))}.",
            f"- **Submitted patches.** {sum(r['resolved'] for r in sent)} of {len(sent)} are right. Of the other {n - len(sent)} runs, "
            f"{sum(r['resolved'] for r in rows) - sum(r['resolved'] for r in sent)}.",
            "", "**Limits of this result**", "",
            f"- SWE-bench issues and their fixes are public and may be in the model's training data. On {sum(s for _, s in seen.values())} of {n} issues the "
            "agent wrote about the real fix or a ticket number (found by a text search, so roughly).",
            "- One run per issue. Single issues change between runs.",
            "- The categories come from code: a patch that was not finished and a patch that is wrong can look the same."]
    return "\n".join(out) + "\n"


def main() -> int:
    sys.argv = ["report", "--run", "a3b", "--set", "a3b", "--pipeline", PIPELINE]
    report.main()
    ids = issue_ids("a3b")
    graded = {r["instance_id"]: r for r in json.loads((report.OUT / "a3b.json").read_text())} if (report.OUT / "a3b.json").exists() else {}
    if set(graded) != set(ids) or not all((report.RUNS / "a3b" / f"{i}.json").exists() for i in ids):
        print("not all 20 issues are finished and graded: no report")
        return 1
    first = json.loads((report.OUT / "a3.json").read_text())
    pipe = {r["instance_id"]: r for r in json.loads(Path(f"results/{PIPELINE}/batch_results.json").read_text())}
    labels = {r["instance_id"]: r["label"] for r in json.loads(Path(f"results/{PIPELINE}/labels.json").read_text())}
    text = notes([graded[i] for i in ids], first, pipe, labels, {i: transcript("a3b", i) for i in ids})
    (report.OUT / "a3b-notes.md").write_text(text, encoding="utf-8")
    print("\n".join(text.splitlines()[4:11]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
