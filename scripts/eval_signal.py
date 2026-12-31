"""D4, step 1: does `got` change when a patch is applied? No model. Reads gold patches and official grades.

uv run python -m scripts.eval_signal          # results/d4/signal.md

Every saved STRONG or WEAK flip script of the 40 issues of data/dev40.json runs on the buggy code (twice), with the gold
patch, and with the final patches of P0 and P1. Counting rules, fixed before the run: the same program for the same issue
counts once, the same patch from P0 and P1 counts once, and a program that newly crashes counts as changed.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from agent.config import ROOT, RUNS_DIR
from agent.dataset import get_raw
from agent.flip import observe
from agent.sandbox import Sandbox
from agent.schemas import RunState
from scripts.compare_fill import IDS_FILE, P0, P1
from scripts.run_batch import load_ids
from scripts.score_repro import final_parts

OUT = ROOT / "results" / "d4"
CRASH = "crash: "


def saved_scripts(ids: list[str]) -> dict[str, list[dict]]:
    """Issue -> its distinct programs, the most recent run last."""
    out: dict[str, dict[tuple, dict]] = defaultdict(dict)
    for p in sorted(RUNS_DIR.glob("*/state.json"), key=lambda p: p.stat().st_mtime):
        raw = json.loads(p.read_text(encoding="utf-8"))
        iid = raw["issue"]["instance_id"]
        if iid in ids and raw.get("repro_grade") in ("STRONG", "WEAK"):
            parts = final_parts(RunState.model_validate(raw))
            out[iid].pop(parts, None)
            out[iid][parts] = {"run": p.parent.name, "grade": raw["repro_grade"], "parts": parts}
    return {i: list(d.values()) for i, d in out.items()}


def patches(iid: str) -> list[dict]:
    """The submitted patches of P0 and P1 with their official grade; one that both wrote counts once."""
    out: dict[str, dict] = {}
    for name, tag in (("P0", P0), ("P1", P1)):
        s = RunState.model_validate_json((RUNS_DIR / f"{tag}-{iid}" / "state.json").read_text(encoding="utf-8"))
        events = [json.loads(ln) for ln in (RUNS_DIR / f"{tag}-{iid}" / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        n = next((e["attempt"] for e in events if e["stage"] == "oracle" and e["type"] == "start"), None)
        diff = next((a.diff for a in s.attempts if a.n == n), "")
        if diff.strip() and s.oracle:
            row = out.setdefault(diff, {"by": [], "diff": diff, "correct": s.oracle.resolved})
            row["by"].append(name)
    return list(out.values())


def see(sb: Sandbox, parts: tuple[str, str]) -> str:
    """`got` as text, or the last line of the crash. Memory addresses are removed."""
    o = observe(sb, *parts)
    text = o.text if not o.crashed else CRASH + (o.text.splitlines() or [""])[-1]
    return re.sub(r"0x[0-9a-f]+", "0x", text)


def run_issue(iid: str, scripts: list[dict]) -> list[dict]:
    todo = [("gold", {"diff": get_raw(iid)["patch"]})] + [("/".join(p["by"]), p) for p in patches(iid)]
    rows = [{"iid": iid, "run": s["run"], "grade": s["grade"], "patches": []} for s in scripts]
    with Sandbox(iid, "d4-signal") as sb:
        sb.fixed_hash = True            # as when the scripts were made
        for row, s in zip(rows, scripts):
            row["buggy"] = see(sb, s["parts"])
            row["stable"] = see(sb, s["parts"]) == row["buggy"]
        for name, p in todo:
            sb.reset()
            sb.write_file("/tmp/signal.diff", p["diff"])
            r = sb.exec("git apply /tmp/signal.diff", timeout=60)
            if r.exit_code != 0:
                raise RuntimeError(f"{iid}: the {name} patch does not apply: {r.stderr[-300:]}")
            for row, s in zip(rows, scripts):
                after = see(sb, s["parts"])
                row["patches"].append({"by": name, "kind": "gold" if name == "gold" else "correct" if p["correct"] else "wrong",
                                       "after": after, "changed": after != row["buggy"]})
    return rows


def tally(rows: list[dict], kind: str) -> tuple[int, int]:
    """(changed, all) over pairs of a script and a patch."""
    found = [p["changed"] for r in rows for p in r["patches"] if p["kind"] == kind]
    return sum(found), len(found)


def decide(rows: list[dict]) -> dict:
    """The rule, fixed before the run."""
    (gold, n_gold), (wrong, n_wrong) = tally(rows, "gold"), tally(rows, "wrong")
    return {"gold": gold, "n_gold": n_gold, "same": n_wrong - wrong, "n_wrong": n_wrong,
            "use": bool(n_gold and n_wrong) and 10 * gold >= 9 * n_gold and 3 * (n_wrong - wrong) >= n_wrong}


def report(rows: list[dict], n_issues: int) -> str:
    d = decide(rows)
    last = list({r["iid"]: r for r in rows}.values())        # the most recent script of each issue
    out = ["# Did `got` change? The signal test for D4", "",
           "Written by `scripts/eval_signal.py`. Saved STRONG and WEAK flip scripts, run on the buggy code and with patches.", "",
           f"{len(rows)} different scripts for {len({r['iid'] for r in rows})} of {n_issues} issues. The other issues have no STRONG or "
           "WEAK script, so the signal says nothing about them.", "", "How often `got` changes, over all pairs of a script and a patch:", "",
           "| | Gold patches | Officially correct patches | Wrong patches |", "|---|---|---|---|"]
    for name, part in (("**All scripts**", rows), ("STRONG", [r for r in rows if r["grade"] == "STRONG"]),
                       ("WEAK", [r for r in rows if r["grade"] == "WEAK"]), ("One script per issue (information only)", last)):
        out.append(f"| {name} | " + " | ".join("{}/{}".format(*tally(part, k)) for k in ("gold", "correct", "wrong")) + " |")
    crashes = [f"{r['run']} with {p['by']}" for r in rows for p in r["patches"] if p["changed"] and p["after"].startswith(CRASH)
               and not r["buggy"].startswith(CRASH)]
    out += ["", f"**Rule, fixed before the run:** use the signal if gold patches change `got` in at least 9 of 10 scripts ({d['gold']} of "
            f"{d['n_gold']}) and at least a third of the wrong patches leave it unchanged ({d['same']} of {d['n_wrong']}). "
            f"**{'Passed' if d['use'] else 'Not passed'}.**", "",
            f"- Scripts whose result differs between two runs on the buggy code: {', '.join(r['run'] for r in rows if not r['stable']) or 'none'}",
            f"- Changed only because the script now crashes: {', '.join(crashes) or 'none'}", "",
            "| Script | Grade | Gold | P0, P1 | Buggy | With the gold patch |", "|---|---|---|---|---|---|"]
    cell = lambda t: "`" + t.replace("|", "\\|").replace("`", "'").replace("\n", " ")[:90] + "`"  # noqa: E731
    word = lambda p: "changed" if p["changed"] else "**same**"  # noqa: E731
    for r in rows:
        gold, *rest = r["patches"]
        out.append(f"| {r['run'].replace('-flip-', ' ')} | {r['grade']} | {word(gold)} | "
                   f"{', '.join(p['by'] + ' (' + p['kind'] + ') ' + word(p) for p in rest) or '-'} | {cell(r['buggy'])} | {cell(gold['after'])} |")
    return "\n".join(out) + "\n"


def main() -> int:
    ids = load_ids(IDS_FILE)
    scripts = saved_scripts(ids)
    with ThreadPoolExecutor(4) as pool:
        rows = [r for got in pool.map(lambda i: run_issue(i, scripts[i]), [i for i in ids if i in scripts]) for r in got]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "signal.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    (OUT / "signal.md").write_text(text := report(rows, len(ids)), encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
