"""T1: grade a candidate pool with the oracle (MEASUREMENT ONLY) and report coverage.

uv run python -m scripts.grade_pool --tag pool-qwen-k8                  # grade every pooled instance (resumable)
uv run python -m scripts.grade_pool --tag pool-qwen-k8 --only <id>      # one instance
uv run python -m scripts.grade_pool --tag pool-qwen-k8 --prune-images   # remove each image after grading it
uv run python -m scripts.grade_pool --tag pool-qwen-k8 --report         # results/<tag>/coverage.md

Integrity (CLAUDE.md §3): grades go to results/<tag>/pool_grades.json and nowhere else. Nothing in the agent
reads them. The Phase 2 selector's choices in the report are computed from pool.json BEFORE grades are loaded.

Dedup: candidates are grouped by normalized-diff hash; within a group each distinct raw diff is graded once.
normalize_diff drops all whitespace, and in Python indentation changes meaning, so two raw diffs in one group
could behave differently. Groups normally hold one raw diff, so this costs little.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from math import comb
from pathlib import Path

from agent.config import ROOT, RUNS_DIR
from agent.schemas import CandidatePool
from agent.select import select

POOL_ROOT = RUNS_DIR / "pool"
RESULTS = ROOT / "results"
KS = (1, 2, 4, 8)


def grades_path(tag: str) -> Path:
    return RESULTS / tag / "pool_grades.json"


def load_pools(tag: str, order: list[str] | None = None) -> dict[str, tuple[CandidatePool, Path]]:
    out = {}
    for pj in sorted((POOL_ROOT / tag).glob("*/pool.json")):
        pool = CandidatePool.model_validate_json(pj.read_text(encoding="utf-8"))
        out[pool.instance_id] = (pool, pj.parent)
    if order:
        out = {i: out[i] for i in order if i in out} | {i: v for i, v in out.items() if i not in order}
    return out


def raw_sha(diff: str) -> str:
    return hashlib.sha256(diff.encode()).hexdigest()[:16]


def gradable(pool: CandidatePool, d: Path) -> list[tuple[int, str]]:
    """(index, diff) of candidates worth grading: applied and non-empty."""
    out = []
    for c in pool.candidates:
        diff = (d / c.diff_path).read_text(encoding="utf-8") if c.diff_path and (d / c.diff_path).exists() else ""
        if c.applied and diff.strip():
            out.append((c.index, diff))
    return out


def prune_image(iid: str) -> None:
    import docker

    from agent.sandbox import image_name

    try:
        docker.from_env(timeout=120).images.remove(image_name(iid))
        print(f"    pruned image for {iid}", flush=True)
    except Exception as e:
        print(f"    could not prune image for {iid}: {type(e).__name__}: {e}", flush=True)


def grade_instance(pool: CandidatePool, d: Path, entry: dict, save) -> dict:
    from agent.oracle import grade  # heavy import; only when grading

    entry.setdefault("diffs", {})
    todo = gradable(pool, d)
    for idx, diff in todo:
        key = raw_sha(diff)
        if key in entry["diffs"]:
            continue
        t0 = time.time()
        r = grade(pool.instance_id, diff)
        ok = lambda m: f"{sum(v == 'PASSED' for v in m.values())}/{len(m)}"  # noqa: E731
        entry["diffs"][key] = {"resolved": r.resolved, "f2p": ok(r.fail_to_pass), "p2p": ok(r.pass_to_pass),
                               "first_index": idx, "seconds": round(time.time() - t0),
                               "log_tail": r.log_tail[-1500:]}
        print(f"    cand {idx} ({key}): resolved={r.resolved} f2p={entry['diffs'][key]['f2p']} "
              f"p2p={entry['diffs'][key]['p2p']} {entry['diffs'][key]['seconds']}s", flush=True)
        save()
    by_index = {idx: raw_sha(diff) for idx, diff in todo}
    entry["candidates"] = [{"index": c.index, "diff_hash": c.diff_hash, "raw_sha": by_index.get(c.index, ""),
                            "resolved": entry["diffs"][by_index[c.index]]["resolved"] if c.index in by_index else None}
                           for c in pool.candidates]
    entry["k"] = pool.k
    entry["pool_error"] = pool.error
    entry["complete"] = True
    save()
    return entry


# ------------------------------------------------------------------ report
def pass_at_k(n: int, c: int, k: int) -> float:
    """Unbiased estimator 1 - C(n-c, k)/C(n, k) (Chen et al. 2021). n < k only happens for errored pools."""
    if c == 0:
        return 0.0
    if n - c < k:
        return 1.0
    return 1.0 - comb(n - c, k) / comb(n, k)


def phase2_choice(pool: CandidatePool, d: Path) -> int | None:
    """The existing H4 selector over agent-visible results only."""
    if not pool.candidates:
        return None
    cands = []
    for c in pool.candidates:
        diff = (d / c.diff_path).read_text(encoding="utf-8") if c.diff_path and (d / c.diff_path).exists() else ""
        cands.append({"diff": diff, "clean_apply": c.applied, "lint_clean": c.lint_ok is not False,
                      "repro_passed": c.repro_pass, "regression_passed": c.regression_ok,
                      "new_failures": c.new_failures})
    return select(cands)[0]


def report(tag: str, order: list[str] | None, eval_n: int | None) -> str:
    pools = load_pools(tag, order)
    # selector choices first, from agent-visible data only ...
    choices = {iid: phase2_choice(p, d) for iid, (p, d) in pools.items()}
    # ... then the grades
    gp = grades_path(tag)
    grades = json.loads(gp.read_text()) if gp.exists() else {}
    rows = []
    for iid, (pool, d) in pools.items():
        g = grades.get(iid)
        if not g or not g.get("complete"):
            continue
        res = [bool(c["resolved"]) for c in g["candidates"]]
        n, c = len(res), sum(res)
        pick = choices[iid]
        rows.append({
            "iid": iid, "n": n, "c": c, "k": pool.k, "first": bool(res and res[0]),
            "phase2": pick is not None and pick < n and res[pick], "phase2_pick": pick,
            "pak": {k: pass_at_k(n, c, k) for k in KS},
            "applied": sum(x.applied for x in pool.candidates),
            "repro_pass": sum(bool(x.repro_pass) for x in pool.candidates),
            "unique": len({x.diff_hash for x in pool.candidates if x.applied}),
            "graded": len(g.get("diffs", {})),
            "grade_s": sum(v.get("seconds", 0) for v in g.get("diffs", {}).values()),
            "repro_valid": pool.repro_valid, "wall_s": pool.wall_s, "setup_s": pool.setup_s,
            "tokens": pool.tokens_in + pool.tokens_out, "cached": pool.llm_cached_calls, "calls": pool.llm_calls,
            "error": pool.error,
        })
    m = len(rows)
    if not m:
        return f"# Coverage — {tag}\n\nNo graded instances yet.\n"
    cov = sum(r["c"] > 0 for r in rows)
    first = sum(r["first"] for r in rows)
    p2 = sum(r["phase2"] for r in rows)
    kmax = max(r["k"] for r in rows)
    any_pool = next(iter(pools.values()))[0]
    rc = any_pool.run_config
    pct = lambda a, b: f"{a}/{b} ({100 * a / b:.0f}%)" if b else "0/0"  # noqa: E731
    mean = lambda key: sum(r[key] for r in rows) / m  # noqa: E731
    lines = [
        f"# Coverage — {tag}", "",
        f"Instances graded: **{m}**" + (f" of {eval_n} in the eval set" if eval_n else "") +
        f"  |  K = {kmax}  |  coder: {rc.get('coder_model', '?')}  |  planner: {rc.get('planner_model', '?')}",
        f"Flags: LINT={rc.get('HARNESS_LINT')} FOCUS={rc.get('HARNESS_FOCUS')} SBFL={rc.get('HARNESS_SBFL')}  "
        f"temperatures: sample 0 = {rc.get('temperatures', ['?'])[0]}, rest = {rc.get('temperatures', ['?', '?'])[-1]}",
        "",
        "Diagnostic evidence on a small set, not a benchmark score. Failed/empty candidates count as incorrect.",
        "",
        "| Metric | Result |", "|---|---|",
        f"| pass@1, sample 0 only (T=0.2) | {pct(first, m)} |",
    ]
    for k in KS:
        if k <= kmax:
            v = sum(r["pak"][k] for r in rows) / m
            lines.append(f"| pass@{k} (unbiased, mean over instances) | {100 * v:.1f}% (≈ {v * m:.2f} instances) |")
    lines += [
        f"| Coverage (any candidate correct) | {pct(cov, m)} |",
        f"| Phase 2 selector picks a correct candidate | {pct(p2, m)} |",
        f"| Phase 2 selection recovery (picked correct / coverage) | {pct(p2, cov) if cov else 'n/a (no coverage)'} |",
        f"| Mean unique applied diffs per instance | {mean('unique'):.1f} of {kmax} |",
        f"| Mean applied candidates per instance | {mean('applied'):.1f} of {kmax} |",
        f"| Valid repro | {pct(sum(r['repro_valid'] for r in rows), m)} |",
        f"| Mean generation wall time | {mean('wall_s') / 60:.1f} min (setup {mean('setup_s') / 60:.1f} min) |",
        f"| Mean oracle grading time | {mean('grade_s') / 60:.1f} min ({mean('graded'):.1f} diffs) |",
        f"| Mean tokens per instance (uncached) | {mean('tokens'):,.0f} |",
        "",
        "| Instance | Repro | Applied | Repro pass | Unique | Correct | Sample 0 | Phase 2 pick | Gen time | Tokens |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    yn = lambda b: "yes" if b else "no"  # noqa: E731
    for r in rows:
        pick = "-" if r["phase2_pick"] is None else f"#{r['phase2_pick']} {'✓' if r['phase2'] else '✗'}"
        lines.append(f"| {r['iid']} | {'valid' if r['repro_valid'] else 'none'} | {r['applied']}/{r['k']} | "
                     f"{r['repro_pass']} | {r['unique']} | {r['c']}/{r['n']} | {yn(r['first'])} | {pick} | "
                     f"{r['wall_s'] / 60:.0f} min | {r['tokens']:,} |" + (f" error: {r['error'][:80]}" if r["error"] else ""))
    lines += ["", "Tokens are uncached only: plan/localize/repro prompts identical to earlier runs replay from the "
                  "LLM disk cache.", ""]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--eval", default="data/eval20.json", help="for ordering and the denominator")
    ap.add_argument("--only", default="")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--prune-images", action="store_true", help="remove each instance image after grading it")
    args = ap.parse_args()

    ev = ROOT / args.eval
    order = json.loads(ev.read_text())["ids"] if ev.exists() else None
    if args.report:
        text = report(args.tag, order, len(order) if order else None)
        out = RESULTS / args.tag / "coverage.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(text)
        return 0

    gp = grades_path(args.tag)
    gp.parent.mkdir(parents=True, exist_ok=True)
    grades = json.loads(gp.read_text()) if gp.exists() else {}

    def save() -> None:
        tmp = gp.with_suffix(".tmp")
        tmp.write_text(json.dumps(grades, indent=1), encoding="utf-8")
        tmp.replace(gp)

    pools = load_pools(args.tag, order)
    if args.only:
        pools = {i: v for i, v in pools.items() if i in set(args.only.split(","))}
    for iid, (pool, d) in pools.items():
        if grades.get(iid, {}).get("complete"):
            print(f"{iid}: graded already", flush=True)
        else:
            n_todo = len({raw_sha(x[1]) for x in gradable(pool, d)})
            print(f"{iid}: grading {n_todo} distinct diffs ({time.strftime('%H:%M:%S')})", flush=True)
            entry = grade_instance(pool, d, grades.setdefault(iid, {}), save)
            c = sum(bool(x["resolved"]) for x in entry["candidates"])
            print(f"    {c}/{len(entry['candidates'])} candidates correct", flush=True)
        if args.prune_images:
            prune_image(iid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
