"""D3 offline test: does the trace walk rank the function that the gold patch changes higher? Reads gold patches.

uv run python -m scripts.eval_walk --set dev --record      # traces in Docker, 4 at a time, resumable
uv run python -m scripts.eval_walk --set dev --report

Uses saved STRONG and WEAK flip scripts only and changes nothing in the pipeline. For each script four rankings of
functions: (a) retrieval as HARNESS_FILL=merge fills the prompt, (b) the walk, (c) retrieval with the walk's first
functions raised, (d) the same with the most-called functions. The final set refuses to run on code that is not committed.
"""
from __future__ import annotations

import argparse
import ast
import gzip
import json
import statistics
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache
from itertools import chain, zip_longest
from pathlib import Path

from agent.config import ROOT, RUNS_DIR
from agent.dataset import get_raw
from agent.flip import body_line
from agent.localize import record as rec
from agent.localize.repomap import chunk_file
from agent.localize.trace import TracedCall, top_functions
from agent.localize.walk import Walk, walk
from agent.sandbox import Sandbox
from agent.schemas import RunState
from scripts.eval_retrieval import repo_of
from scripts.gold_lines import gold_functions
from scripts.score_repro import final_parts

OUT = RUNS_DIR / "d3"
RUNS = {"dev": ["d2b-dev1-flip-*", "d2b-dev2-flip-*", "d2b-dev3-flip-*", "p4-d2-flip-*"],
        "final": ["p4-d2b-flip-*", "p4-d3-flip-*"]}
RAISED = 10              # functions of the walk, or most-called ones, that are raised
WEIGHT, K = 0.5, 5       # best top 5 of the walk on the dev scripts, without losing an issue; the control uses the same
Key = tuple[str, int]    # file, first line of the chunk


# ------------------------------------------------------------------ scripts and traces
def scripts_of(which: str) -> list[Path]:
    """Run folders whose final flip script is STRONG or WEAK."""
    out = []
    for pattern in RUNS[which]:
        for d in sorted(RUNS_DIR.glob(pattern)):
            state = d / "state.json"
            if state.exists() and json.loads(state.read_text(encoding="utf-8")).get("repro_grade") in ("STRONG", "WEAK"):
                out.append(d)
    return out


def load_state(d: Path) -> RunState:
    return RunState.model_validate_json((d / "state.json").read_text(encoding="utf-8"))


def record_one(which: str, d: Path) -> str:
    path = OUT / which / f"{d.name}.json.gz"
    if path.exists():
        return f"{d.name}: there"
    state = load_state(d)
    setup, body = final_parts(state)
    t0 = time.time()
    with Sandbox(state.issue.instance_id, f"d3-{d.name}"[:60]) as sandbox:
        t1 = time.time()
        trace = rec.record(sandbox, setup, body, body_line(setup), state.context.candidate_files)
    row = {"trace": trace.__dict__, "container_s": round(t1 - t0, 2), "record_s": round(time.time() - t1, 2)}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=4) as f:
        json.dump(row, f)
    tmp.replace(path)
    return (f"{d.name}: {state.repro_grade} {trace.n_lines} lines {trace.n_calls} calls partial={trace.partial} "
            f"stopped={trace.stopped} {row['record_s']}s {trace.error}")


# ------------------------------------------------------------------ one name for each function
@lru_cache(maxsize=None)
def _chunks(iid: str, path: str) -> list:
    return [c for c in chunk_file(repo_of(iid), path) if c.kind in ("function", "method")]


@lru_cache(maxsize=None)
def _def_lines(iid: str, path: str) -> dict[int, int]:
    """First line with decorators -> line of `def`."""
    try:
        tree = ast.parse((repo_of(iid) / path).read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError, ValueError):
        return {}
    return {min([n.lineno, *(d.lineno for d in n.decorator_list)]): n.lineno for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def key_of(iid: str, path: str, line: int) -> Key:
    """The retrieval chunk that holds a function. A function inside another one counts as the outer one."""
    line = _def_lines(iid, path).get(line, line)
    found = [c for c in _chunks(iid, path) if c.start_line <= line <= c.end_line]
    return (path, min(found, key=lambda c: c.end_line - c.start_line).start_line) if found else (path, line)


def name_of(iid: str, key: Key) -> str:
    return next((c.symbol for c in _chunks(iid, key[0]) if c.start_line == key[1]), f"line {key[1]}")


def unique(keys) -> list[Key]:
    return list(dict.fromkeys(keys))


# ------------------------------------------------------------------ the rankings
def retrieval_parts(iid: str) -> tuple[dict, dict]:
    for half in ("tune", "check", "extra"):
        paths = [RUNS_DIR / "d1" / half / v / f"{iid}.json" for v in ("v1-full", "v2")]
        if all(p.exists() for p in paths):
            return tuple(json.loads(p.read_text(encoding="utf-8")) for p in paths)
    raise FileNotFoundError(iid)


def retrieval_lists(iid: str) -> tuple[list[Key], list[Key]]:
    """Functions in the order of v1 (what it chose, then the rest of its files) and of v2."""
    a, b = retrieval_parts(iid)
    keys = lambda ds: unique((d["file_path"], d["start_line"]) for d in ds if d["kind"] in ("function", "method"))  # noqa: E731
    return keys(a["chunks"] + [d for d in a["ranked"] if d["file_path"] in a["files"][:5]]), keys(b["ranked"])


def rrf(*lists: list[Key], k: int = K, weights: tuple = ()) -> list[Key]:
    score: dict[Key, float] = {}
    for n, keys in enumerate(lists):
        for i, key in enumerate(keys):
            score[key] = score.get(key, 0.0) + (weights[n] if weights else 1.0) / (k + i + 1)
    return sorted(score, key=lambda x: -score[x])


def retrieval(iid: str, how: str = "in turn") -> list[Key]:
    """`merge` has no single order of functions. Taking v1 and v2 in turn was best on 81 issues of dev100."""
    v1, v2 = retrieval_lists(iid)
    if how == "v1 first":
        return unique(v1[:8] + v2 + v1)
    if how == "in turn":
        return unique(x for x in chain.from_iterable(zip_longest(v1, v2)) if x)
    return rrf(v1, v2)


def raise_(base: list[Key], first: list[Key]) -> list[Key]:
    """`first` gets extra points by its own order. Nothing is removed."""
    return rrf(base, first[:RAISED], weights=(1.0, WEIGHT))


def rank(keys: list[Key], gold: set[Key]) -> int | None:
    return next((i for i, k in enumerate(keys, 1) if k in gold), None)


def script_row(which: str, d: Path) -> dict:
    """Everything the report needs about one script."""
    state = load_state(d)
    iid = state.issue.instance_id
    with gzip.open(OUT / which / f"{d.name}.json.gz", "rt", encoding="utf-8") as f:
        saved = json.load(f)
    trace = rec.Trace(**saved["trace"])
    t0 = time.time()
    w: Walk = walk(trace, repo_of(iid))
    walk_s = time.time() - t0
    gold = {key_of(iid, p, line) for p, _, line in gold_functions(get_raw(iid)["patch"], repo_of(iid))}
    counts: dict[tuple, int] = {}
    for c in trace.calls:
        path = trace.files[c[2]]
        if path != rec.SCRIPT and not c[1].startswith("<"):
            counts[path, c[1], c[3]] = counts.get((path, c[1], c[3]), 0) + 1
    calls = [TracedCall(*k, n) for k, n in counts.items()]
    most = unique(key_of(iid, c.file_path, c.line) for c in top_functions(calls, state.context.candidate_files, 10**6))
    path_ = unique(key_of(iid, f, line) for f, _, line, _ in w.functions)
    base = retrieval(iid)
    ranks = {"a": rank(base, gold), "b": rank(path_, gold), "c": rank(raise_(base, path_), gold),
             "d": rank(raise_(base, most), gold)}
    return {"run": d.name, "iid": iid, "grade": state.repro_grade, "gold": sorted(name_of(iid, g) for g in gold),
            "ran": any(g in set(most) for g in gold), "ranks": ranks, "start": w.start, "trail": w.trail,
            "path": [name_of(iid, k) for k in path_[:RAISED]], "n_path": len(path_), "n_called": len(most),
            "visits": w.visits, "walk_stopped": w.stopped, "lines": trace.n_lines, "calls": trace.n_calls,
            "partial": trace.partial, "stopped": trace.stopped, "error": trace.error,
            "container_s": saved["container_s"], "record_s": saved["record_s"], "walk_s": round(walk_s, 2)}


# ------------------------------------------------------------------ report
def in_top(row: dict, which: str, n: int = 5) -> bool:
    r = row["ranks"][which]
    return r is not None and r <= n


def decide(rows: list[dict]) -> dict:
    """The rule, fixed before the final check: (c) has the right function in the top 5 on at least 3 more issues than (a),
    loses it on at most 1, and does better than (d)."""
    n = {k: sum(in_top(r, k) for r in rows) for k in "abcd"}
    won = [r["iid"] for r in rows if in_top(r, "c") and not in_top(r, "a")]
    lost = [r["iid"] for r in rows if in_top(r, "a") and not in_top(r, "c")]
    return {"top5": n, "won": won, "lost": lost,
            "accepted": n["c"] >= n["a"] + 3 and len(lost) <= 1 and n["c"] > n["d"]}


def guard() -> None:
    """The final set runs once, on committed code."""
    git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, timeout=30).stdout.strip()  # noqa: E731
    if git("status", "--porcelain", "--", "agent", "scripts"):
        sys.exit("STOP: commit the code before the final check runs")
    now, mark = git("rev-parse", "HEAD:agent") + git("rev-parse", "HEAD:scripts"), OUT / "final" / "code"
    mark.parent.mkdir(parents=True, exist_ok=True)
    if not mark.exists():
        mark.write_text(now)
    elif mark.read_text() != now:
        sys.exit("STOP: the final check was started with other code")


NAMES = {"a": "(a) retrieval alone", "b": "(b) walk alone", "c": "(c) retrieval, walk raised",
         "d": "(d) retrieval, most-called raised"}


def table(rows: list[dict], title: str) -> list[str]:
    out = [f"**{title}: {len(rows)}**", "", "| Right function in the | " + " | ".join(NAMES.values()) + " |", "|---|---|---|---|---|"]
    out += [f"| top {n} | " + " | ".join(str(sum(in_top(r, k, n) for r in rows)) for k in NAMES) + " |" for n in (1, 3, 5, 10, 20)]
    return out + [""]


def report(which: str, every: list[dict]) -> str:
    rows = [r for r in every if r["gold"]]
    left_out = [r["run"] for r in every if not r["gold"]]
    d = decide(rows)
    mid = lambda k: f"median {statistics.median(r[k] for r in every):.1f} s, longest {max(r[k] for r in every):.1f} s"  # noqa: E731
    out = [f"# D3 trace walk, offline: {which} scripts", "", "Written by `scripts/eval_walk.py`. One row is one saved flip script.", "",
           f"Scripts: {len(every)}. Left out because the gold patch changes no existing function: {len(left_out)}"
           f"{' (' + ', '.join(left_out) + ')' if left_out else ''}.", ""]
    out += table(rows, "All scripts")
    for grade in ("STRONG", "WEAK"):
        out += table([r for r in rows if r["grade"] == grade], grade)
    if which == "dev":
        out += ["The dev scripts repeat issues and were used to tune the walk, so these numbers are not evidence.", ""]
    out += [f"(c) against (a), top 5: {d['top5']['c'] - d['top5']['a']:+d}, needed +3. Won: {', '.join(d['won']) or 'none'}. "
            f"Lost: {', '.join(d['lost']) or 'none'} (at most 1). (c) {d['top5']['c']} against (d) {d['top5']['d']}, needed more. "
            f"**By the rule: {'accepted' if d['accepted'] else 'not accepted'}.**", "",
            f"- The right function ran in {sum(r['ran'] for r in rows)} of {len(rows)} scripts and was somewhere on the path in "
            f"{sum(r['ranks']['b'] is not None for r in rows)}.",
            f"- Traces over {rec.LINE_LIMIT:,} line events (partial): {sum(r['partial'] for r in every)}. Stopped after "
            f"{rec.RUN_SECONDS} s: {sum(r['stopped'] for r in every)}. Walks that hit the visit limit: {sum(r['walk_stopped'] for r in every)}.",
            f"- Line events: {min(r['lines'] for r in every):,} to {max(r['lines'] for r in every):,}, median "
            f"{statistics.median(r['lines'] for r in every):,.0f}.",
            f"- Time per script: container start {mid('container_s')}; both runs of the recorder {mid('record_s')}; walk {mid('walk_s')}.",
            "", "| Script | Grade | Start | Line events | Functions called | On the path | Right function ran | a | b | c | d |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['run'].replace('-flip-', ' ')} | {r['grade']} | {r['start']} | {r['lines']:,} | {r['n_called']} | {r['n_path']} | "
                   f"{'yes' if r['ran'] else 'no'} | " + " | ".join(str(r["ranks"][k] or "-") for k in "abcd") + " |")
    out += ["", "`-` means that the function is not in the list at all.", "", "## Value trails", ""]
    out += [f"- {r['run'].replace('-flip-', ' ')}: `{r['trail'] or '(none)'}`" for r in every]
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=RUNS, required=True, dest="which")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    if args.which == "final":
        guard()
    found = scripts_of(args.which)
    failed = 0
    if args.record:
        with ThreadPoolExecutor(4) as pool:
            for d, job in [(d, pool.submit(record_one, args.which, d)) for d in found]:
                try:
                    print(job.result(), flush=True)
                except Exception as e:  # noqa: BLE001  (the others go on; run again to retry)
                    failed += 1
                    print(f"{d.name}: FAILED {type(e).__name__}: {e}"[:300], flush=True)
    if args.report and not failed:
        with ProcessPoolExecutor(4) as pool:
            rows = list(pool.map(script_row, [args.which] * len(found), found))
        folder = ROOT / "results" / "d3"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{args.which}.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
        text = report(args.which, rows)
        (folder / f"{args.which}.md").write_text(text, encoding="utf-8")
        print(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
