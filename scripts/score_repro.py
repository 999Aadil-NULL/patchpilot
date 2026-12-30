"""D2: are the accepted scripts right? Runs each one before and after the gold patch → results/d2/

uv run python -m scripts.score_repro p4-d2-v1 p4-d2-flip [--out results/d2]

A good script fails on the unpatched code and passes with the gold patch. "Accepted" means the script may reject a
patch: with v1 our old check accepted it, with flip it is STRONG. WEAK scripts are run too and reported apart.
Offline script: it reads the gold patch and runs only after the agent has finished. Scores are kept in scores.json and
reused while the script is unchanged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent.config import ROOT, RUNS_DIR
from agent.dataset import get_raw
from agent.flip import CHECKS
from agent.sandbox import Sandbox
from agent.schemas import RunState

OUT = ROOT / "results" / "d2"
WORKERS = 4     # containers at a time; each runs one short script


def script_of(s: RunState) -> tuple[str, str]:
    """(kind, script): accepted | weak | none."""
    if s.repro_script:
        return "accepted", s.repro_script
    if s.repro_grade == "WEAK":
        return "weak", next(t.script for t in s.repro_tries if t.grade == "WEAK")
    return "none", ""


def run_both(iid: str, script: str) -> dict:
    """The script on the unpatched code, then with the gold patch."""
    with Sandbox(iid, "d2-score") as sb:
        before = sb.run_repro(script)
        sb.write_file("/tmp/gold.diff", get_raw(iid)["patch"])
        r = sb.exec("git apply /tmp/gold.diff", timeout=60)
        if r.exit_code != 0:
            raise RuntimeError(f"{iid}: the gold patch does not apply: {r.stderr[-300:]}")
        after = sb.run_repro(script)
    return {"fails_before": not before.passed, "passes_after": after.passed, "good": not before.passed and after.passed,
            "output_before": before.failure_summary[-1500:], "output_after": after.failure_summary[-1500:]}


def times(run_id: str) -> dict:
    """Model seconds per stage (cached replies cost nothing) and the clock time of REPRODUCE."""
    out: Counter = Counter()
    start = 0.0
    for line in (RUNS_DIR / run_id / "events.jsonl").read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e["type"] == "llm_call" and not e.get("cached"):
            out["repro_model_s" if e["stage"] == "reproducing" else "other_model_s"] += e.get("model_s") or 0
        if e["type"] == "llm_call" and e["stage"] == "reproducing":
            out["repro_calls"] += 1
        if e["stage"] == "reproducing" and e["type"] == "start":
            start = e["ts"]
        if e["stage"] == "reproducing" and e["type"] == "end":
            out["repro_clock_s"] += e["ts"] - start
    return {k: round(v, 1) for k, v in out.items()}


def score(tag: str, iid: str, old: dict) -> dict:
    s = RunState.model_validate_json((RUNS_DIR / f"{tag}-{iid}" / "state.json").read_text(encoding="utf-8"))
    kind, script = script_of(s)
    row = {"instance_id": iid, "kind": kind, "grade": s.repro_grade, "failure_reason": s.failure_reason,
           "tries": [{"failed": t.failed, "reason": t.reason[:300], "buggy": t.buggy, "expected": t.expected,
                      "blind_answer": t.blind_answer, "quote": t.quote, "grade": t.grade} for t in s.repro_tries],
           "script": script, "sha": hashlib.sha256(script.encode()).hexdigest()[:12], **times(s.run_id)}
    if script:
        same = old if old.get("sha") == row["sha"] else None
        row.update({k: same[k] for k in ("fails_before", "passes_after", "good", "output_before", "output_after")}
                   if same else run_both(iid, script))
    return row


def report(scores: dict[str, list[dict]]) -> str:
    tags = list(scores)

    def line(name: str, f) -> str:
        return f"| {name} | " + " | ".join(str(f(scores[t])) for t in tags) + " |"

    def good(rows: list[dict], kind: str) -> str:
        of = [r for r in rows if r["kind"] == kind]
        return f"{sum(r['good'] for r in of)}/{len(of)}" if of else "-"

    def mean(key: str):
        return lambda rows: f"{sum(r.get(key, 0) for r in rows) / len(rows):.0f} s"

    lines = ["# D2: v1 and flip scripts on dev issues", "",
             "Written by `scripts/score_repro.py`. A good script fails before the gold patch and passes after it.", "",
             f"| | {' | '.join(tags)} |", "|---|" + "---|" * len(tags),
             line("Issues", len), line("Accepted scripts", lambda rs: sum(r["kind"] == "accepted" for r in rs)),
             line("**Good scripts** (of the accepted ones)", lambda rs: good(rs, "accepted")),
             line("WEAK scripts that are good (not counted above)", lambda rs: good(rs, "weak")),
             line("Model calls in REPRODUCE, mean", lambda rs: f"{sum(r.get('repro_calls', 0) for r in rs) / len(rs):.1f}"),
             line("Model time in REPRODUCE, mean per issue", mean("repro_model_s")),
             line("Clock time of REPRODUCE, mean per issue", mean("repro_clock_s")), ""]
    for t in tags:
        rows = scores[t]
        if not any(r["grade"] for r in rows):
            continue
        grades = Counter(r["grade"] for r in rows)
        checks = Counter(n for r in rows for x in r["tries"] for n in x["failed"])
        lines += [f"**{t}, grades:** " + ", ".join(f"{g} {grades[g]}" for g in ("STRONG", "WEAK", "NONE")), "",
                  f"Failed checks, over all {sum(len(r['tries']) for r in rows)} tries:", "", "| Check | Failed |", "|---|---|",
                  *(f"| {n}: {CHECKS[n]} | {c} |" for n, c in checks.most_common()), ""]
    lines += ["| Issue | " + " | ".join(tags) + " |", "|---|" + "---|" * len(tags)]
    for i in [r["instance_id"] for r in scores[tags[0]]]:
        cells = []
        for t in tags:
            r = next((r for r in scores[t] if r["instance_id"] == i), None)
            if r is None:
                cells.append("not run")
                continue
            text = {"accepted": r["grade"] or "accepted", "weak": "WEAK"}.get(r["kind"], "none")
            if r["kind"] != "none":
                text += ", good" if r["good"] else (", **not good**: fails with the gold patch too" if not r["passes_after"]
                                                    else ", **not good**: does not fail before")
            elif r["tries"]:
                text += f" (failed checks {[x['failed'] for x in r['tries']]})"
            cells.append(text)
        lines.append(f"| {i} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tags", nargs="+")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "scores.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    scores: dict[str, list[dict]] = {}
    for tag in args.tags:
        rows = json.loads((ROOT / "results" / tag / "batch_results.json").read_text(encoding="utf-8"))
        prior = {r["instance_id"]: r for r in old.get(tag, [])}
        with ThreadPoolExecutor(WORKERS) as pool:
            scores[tag] = list(pool.map(lambda i: score(tag, i, prior.get(i, {})), [r["instance_id"] for r in rows]))
        path.write_text(json.dumps({**old, **scores}, indent=1) + "\n", encoding="utf-8")
    text = report(scores)
    (out / "report.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
