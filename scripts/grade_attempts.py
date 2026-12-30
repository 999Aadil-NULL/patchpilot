"""S2 follow-up: grade every attempt of saved runs, not only the one the pipeline submitted. MEASUREMENT ONLY.

uv run python -m scripts.grade_attempts p4-b1-qwen7b p4-b2-ornith9b            # needs Docker, no model; resumable
uv run python -m scripts.grade_attempts p4-b1-qwen7b p4-b2-ornith9b --report   # rebuild the report only

Writes results/s2/attempt_grades.json and attempts.md. The official results stay in results/<tag>/ and are not changed.
Attempts with apply errors are graded too when they changed something: such a diff holds only part of the edits.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from agent.config import ROOT, RUNS_DIR
from agent.schemas import RunState
from scripts.label_failures import OFFICIAL_BUT_WRONG, hold_up

OUT = ROOT / "results" / "s2" / "attempt_grades.json"
WORKERS = 2      # no model is loaded while grading; more would not fit in memory
NOT_A_GRADE = ("ORACLE ERROR", "EVAL TIMED OUT")   # our problem or too slow: never saved as "not resolved"


def key_of(iid: str, diff: str) -> str:
    return f"{iid}:{hashlib.sha256(diff.encode()).hexdigest()[:16]}"


def attempts(tag: str) -> list[dict]:
    """One row per issue, with every attempt that changed something and which one was submitted for grading."""
    out = []
    for r in json.loads((ROOT / "results" / tag / "batch_results.json").read_text(encoding="utf-8")):
        run = RUNS_DIR / r["run_id"]
        s = RunState.model_validate_json((run / "state.json").read_text(encoding="utf-8"))
        events = [json.loads(ln) for ln in (run / "events.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
        submitted = next((e["attempt"] for e in events if e["stage"] == "oracle" and e["type"] == "start"), None)
        out.append({"instance_id": r["instance_id"], "submitted": submitted,
                    "official": bool(s.oracle and s.oracle.resolved), "total": len(s.attempts),
                    "attempts": [{"n": a.n, "diff": a.diff, "partial": bool(a.apply_errors),
                                  "script": a.repro.passed if a.repro else None,
                                  "tests": a.regression.passed if a.regression else None}
                                 for a in s.attempts if a.diff.strip()]})
    return out


def verdict(row: dict, attempt: dict, grades: dict[str, dict]) -> bool | None:
    """The official grade for the submitted diff and for exact copies of it, else ours; None = not graded."""
    if any(a["n"] == row["submitted"] and a["diff"] == attempt["diff"] for a in row["attempts"]):
        return row["official"]
    g = grades.get(key_of(row["instance_id"], attempt["diff"]))
    return g["resolved"] if g else None


def summarise(rows: list[dict], grades: dict[str, dict]) -> dict:
    """`replaced`: a correct attempt came before the submitted one, which was wrong. `missed`: any correct attempt
    although the submitted one was wrong."""
    res = {"official": [], "any": [], "replaced": [], "missed": [], "ungraded": []}
    for r in rows:
        iid, good = r["instance_id"], []
        for a in r["attempts"]:
            ok = verdict(r, a, grades)
            if ok is None:
                res["ungraded"].append((iid, a["n"]))
            elif ok:
                good.append(a["n"])
        if r["official"]:
            res["official"].append(iid)
        if good:
            res["any"].append(iid)
        if good and not r["official"]:
            res["missed"].append((iid, good, r["submitted"]))
            if min(good) < r["submitted"]:
                res["replaced"].append((iid, good, r["submitted"]))
    return res


def grade_all(rows: list[dict]) -> None:
    from agent.oracle import grade

    grades = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    todo = {}
    for r in rows:
        done = {key_of(r["instance_id"], a["diff"]) for a in r["attempts"] if a["n"] == r["submitted"]}
        for a in r["attempts"]:
            k = key_of(r["instance_id"], a["diff"])
            if k not in grades and k not in done:
                todo[k] = (r["instance_id"], a["diff"])
    print(f"{len(todo)} different diffs to grade", flush=True)
    lock = threading.Lock()

    def one(item) -> None:
        k, (iid, diff) = item
        t0 = time.time()
        g = grade(iid, diff)
        if g.log_tail.startswith(NOT_A_GRADE):
            print(f"  {k}: NOT GRADED: {g.log_tail.splitlines()[0][:200]}", flush=True)
            return
        count = lambda m: f"{sum(v == 'PASSED' for v in m.values())}/{len(m)}"  # noqa: E731
        with lock:
            grades[k] = {"resolved": g.resolved, "f2p": count(g.fail_to_pass), "p2p": count(g.pass_to_pass),
                         "seconds": round(time.time() - t0), "first_line": (g.log_tail.splitlines() or [""])[0][:200]}
            OUT.parent.mkdir(parents=True, exist_ok=True)
            OUT.write_text(json.dumps(grades, indent=1) + "\n", encoding="utf-8")
            print(f"  [{len(grades)}] {k}: resolved={g.resolved} f2p={grades[k]['f2p']} p2p={grades[k]['p2p']} "
                  f"{grades[k]['seconds']}s", flush=True)

    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(one, todo.items()))


def report(got: dict[str, list[dict]], grades: dict[str, dict]) -> str:
    lines = ["# S2 follow-up: every attempt graded", "",
             "Measurement only. The official results stay as they are (`labels.md`); these numbers use grades the agent",
             "never sees. An attempt marked `partial` had apply errors, so its diff holds only some of its edits.", "",
             "| | " + " | ".join(got) + " |", "|---|" + "---|" * len(got)]
    sums = {t: summarise(rows, grades) for t, rows in got.items()}
    for name, k in (("Official: submitted attempt correct", "official"), ("Any attempt correct", "any"),
                    ("Correct attempt exists, but another was submitted", "missed"),
                    ("- of these, an earlier correct attempt was replaced", "replaced")):
        lines.append(f"| {name} | " + " | ".join(f"{len(sums[t][k])}/{len(got[t])}" + (hold_up(t, sums[t][k])
                     if k in ("official", "any") else "") for t in got) + " |")
    lines += [""] + [f"{t}, {i}: {why}." for (t, i), why in OFFICIAL_BUT_WRONG.items() if t in got]
    for t, rows in got.items():
        lines += ["", f"## {t}", "", "| Issue | Attempts, in order | Submitted |", "|---|---|---|"]
        for r in rows:
            by, cells = {a["n"]: a for a in r["attempts"]}, []
            for n in range(1, r["total"] + 1):
                if n not in by:
                    cells.append("no change")
                    continue
                ok = verdict(r, by[n], grades)
                cells.append(("not graded" if ok is None else "**correct**" if ok else "wrong")
                             + (" (partial)" if by[n]["partial"] else ""))
            lines.append(f"| {r['instance_id']} | {', '.join(cells) or 'stopped before PATCH'} | {r['submitted'] or '-'} |")
        if sums[t]["ungraded"]:
            lines += ["", f"Not graded: {sums[t]['ungraded']}"]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tags", nargs="+")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    got = {t: attempts(t) for t in args.tags}
    if not args.report:
        grade_all([r for rows in got.values() for r in rows])
    grades = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    text = report(got, grades)
    OUT.with_name("attempts.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
