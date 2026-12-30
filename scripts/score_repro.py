"""D2 and D2b: are the accepted scripts right? Runs each one before and after the gold patch → results/d2b/

uv run python -m scripts.score_repro p4-d2b-v1 p4-d2b-flip [--out results/d2b]

A good script fails on the unpatched code and passes with the gold patch. "Accepted" means the script may reject a
patch: with v1 our old check accepted it, with flip it is STRONG. WEAK scripts are run too and reported apart.
Offline script: it reads the gold patch and runs only after the agent has finished. Scores are kept in scores.json and
reused while the script is unchanged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent.config import CACHE_DIR, ROOT, RUNS_DIR
from agent.dataset import get_raw
from agent.flip import CHECKS, body_line, observe
from agent.localize.trace import trace_body
from agent.sandbox import Sandbox
from agent.schemas import RunState
from scripts.gold_lines import gold_functions

OUT = ROOT / "results" / "d2b"
WORKERS = 4     # containers at a time; each runs one short script


def script_of(s: RunState) -> tuple[str, str]:
    """(kind, script): accepted | weak | none."""
    if s.repro_script:
        return "accepted", s.repro_script
    if s.repro_grade == "WEAK":
        return "weak", next(t.script for t in s.repro_tries if t.grade == "WEAK")
    return "none", ""


def final_parts(s: RunState) -> tuple[str, str]:
    """(setup, body) of the final script: the accepted or WEAK one, otherwise the last try that has a program."""
    tries = [t for t in s.repro_tries if t.body]
    if tries:
        t = next((t for t in tries if t.grade == s.repro_grade != "NONE"), tries[-1])
        return t.setup, t.body
    if s.repro_script:
        return "", s.repro_script
    saved = sorted((RUNS_DIR / s.run_id / "states").glob("*_reproducing_run.json"))
    return "", json.loads(saved[-1].read_text(encoding="utf-8"))["input"]["script"] if saved else ""


def outcome(sb: Sandbox, setup: str, body: str, flip_mode: bool) -> str:
    """What the final script does, in one line: `got` or the exception. Object addresses are removed."""
    if flip_mode:
        o = observe(sb, setup, body)
        text = o.text if not o.crashed else (o.text.splitlines() or [""])[-1]
    else:
        r = sb.run_repro(body)
        text = "passes" if r.passed else (r.failure_summary.splitlines() or [""])[-1]
    return re.sub(r"0x[0-9a-f]+", "0x", text)[:400]


def measure(iid: str, s: RunState, script: str) -> dict:
    """Run the scripts on the unpatched code, then with the gold patch."""
    setup, body = final_parts(s)
    patch = get_raw(iid)["patch"]
    gold = gold_functions(patch, CACHE_DIR / "repos" / iid)
    row: dict = {"gold_functions": sorted(f"{p}::{n}" for p, n, _ in gold)}
    with Sandbox(iid, "d2-score") as sb:
        sb.fixed_hash = bool(s.repro_tries)     # as in the run itself
        if script:
            before = sb.run_repro(script)
            row.update(fails_before=not before.passed, output_before=before.failure_summary[-1500:])
        if body:
            row["final_before"] = outcome(sb, setup, body, bool(s.repro_tries))
            calls, _ = trace_body(sb, setup, body, body_line(setup))
            called = {(c.file_path, c.function, c.line) for c in calls}
            row["calls_gold"] = sorted(f"{p}::{n}" for p, n, ln in gold & called)
        sb.write_file("/tmp/gold.diff", patch)
        r = sb.exec("git apply /tmp/gold.diff", timeout=60)
        if r.exit_code != 0:
            raise RuntimeError(f"{iid}: the gold patch does not apply: {r.stderr[-300:]}")
        if script:
            after = sb.run_repro(script)
            row.update(passes_after=after.passed, good=row["fails_before"] and after.passed,
                       output_after=after.failure_summary[-1500:])
        if body:
            row["final_after"] = outcome(sb, setup, body, bool(s.repro_tries))
            row["shows_bug"] = row["final_before"] != row["final_after"]
    return row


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
    sha = hashlib.sha256(repr((script, final_parts(s))).encode()).hexdigest()[:12]
    row = {"instance_id": iid, "kind": kind, "grade": s.repro_grade, "failure_reason": s.failure_reason,
           "tries": [{k: getattr(t, k) for k in ("failed", "grade", "body", "observed", "crashed", "crash_help", "buggy",
                                                 "expected", "quote", "blind_answer", "judgement", "rejudged", "reason")}
                     for t in s.repro_tries],
           "script": script, "final_body": final_parts(s)[1], "sha": sha, **times(s.run_id)}
    measured = old.get("measured") if old.get("sha") == sha else None
    row["measured"] = measured or measure(iid, s, script)
    return {**row, **row["measured"]}


def table(scores: dict[str, list[dict]]) -> list[str]:
    tags = list(scores)

    def line(name: str, f) -> str:
        return f"| {name} | " + " | ".join(str(f(scores[t])) if scores[t] else "-" for t in tags) + " |"

    def good(kind: str):
        def f(rows: list[dict]) -> str:
            of = [r for r in rows if r["kind"] == kind]
            return f"{sum(r['good'] for r in of)}/{len(of)}" if of else "-"
        return f

    def mean(key: str, unit: str = " s"):
        return lambda rows: f"{sum(r.get(key, 0) for r in rows) / len(rows):.{0 if unit else 1}f}{unit}"

    def count(f):
        return lambda rows: f"{sum(bool(f(r)) for r in rows)}/{len(rows)}"

    return [f"| | {' | '.join(tags)} |", "|---|" + "---|" * len(tags),
            line("Issues", len), line("Accepted scripts", lambda rs: sum(r["kind"] == "accepted" for r in rs)),
            line("**Good scripts** (of the accepted ones)", good("accepted")),
            line("WEAK scripts that are good (not counted above)", good("weak")),
            line("Final script calls a function the gold patch changes", count(lambda r: r.get("calls_gold"))),
            line("- of the issues where the gold patch changes a function",
                 lambda rs: f"{sum(bool(r.get('calls_gold')) for r in rs)}/{sum(bool(r.get('gold_functions')) for r in rs)}"),
            line("Final script behaves differently with the gold patch", count(lambda r: r.get("shows_bug"))),
            line("Model calls in REPRODUCE, mean", mean("repro_calls", "")),
            line("Model time in REPRODUCE, mean per issue", mean("repro_model_s")),
            line("Clock time of REPRODUCE, mean per issue", mean("repro_clock_s")), ""]


def report(scores: dict[str, list[dict]]) -> str:
    tags = list(scores)
    ids = [r["instance_id"] for r in scores[tags[0]]]
    lines = ["# v1 and flip scripts on dev issues", "",
             "Written by `scripts/score_repro.py`. A good script fails before the gold patch and passes after it.", "",
             "## All issues", "", *table(scores)]
    for repo in sorted({i.split("__")[0] for i in ids}):
        lines += [f"## {repo}", "", *table({t: [r for r in scores[t] if r["instance_id"].startswith(repo + "__")]
                                            for t in tags})]
    lines += ["## Checks", ""]
    for t in tags:
        rows = scores[t]
        if not any(r["grade"] for r in rows):
            continue
        grades = Counter(r["grade"] for r in rows)
        checks = Counter(n for r in rows for x in r["tries"] for n in x["failed"])
        lines += [f"**{t}, grades:** " + ", ".join(f"{g} {grades[g]}" for g in ("STRONG", "WEAK", "NONE")), "",
                  f"Failed checks, over all {sum(len(r['tries']) for r in rows)} tries:", "", "| Check | Failed |", "|---|---|",
                  *(f"| {n}: {CHECKS[n]} | {c} |" for n, c in checks.most_common()), ""]
    lines += ["## Issues", "", "| Issue | " + " | ".join(tags) + " |", "|---|" + "---|" * len(tags)]
    for i in ids:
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
    lines += ["", "## Did the final script reach the bug?", "",
              "On the unpatched code. Imports and setup do not count. \"Differs\": the script gives another result with the "
              "gold patch, so the real bug shaped what it did.", "",
              "| Issue | Mode | Kind | Calls a changed function | Differs | Before | With the gold patch |",
              "|---|---|---|---|---|---|---|"]

    def cell(text: str) -> str:
        return "`" + text.replace("|", "\\|").replace("`", "'").replace("\n", " ")[:140] + "`" if text else "-"
    for i in ids:
        for t in tags:
            r = next((r for r in scores[t] if r["instance_id"] == i), {})
            calls = ("yes" if r.get("calls_gold") else "no") if r.get("gold_functions") else "no function changed"
            lines.append(f"| {i} | {t} | {r.get('grade') or r.get('kind', '-')} | {calls} | "
                         f"{'yes' if r.get('shows_bug') else 'no'} | {cell(r.get('final_before', ''))} | "
                         f"{cell(r.get('final_after', ''))} |")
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
    if (out / "practice.md").exists():      # written by hand
        text = text.rstrip("\n") + "\n\n" + (out / "practice.md").read_text(encoding="utf-8")
    (out / "report.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
