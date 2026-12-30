"""D1: does the prompt show the lines that the gold patch edits? Offline: reads gold patches, runs after retrieval.

uv run python -m scripts.eval_retrieval --checkout                  # one worktree per dev100 issue in cache/dev_repos
uv run python -m scripts.eval_retrieval --half tune --run v1-nollm v2
scripts/run_retrieval_test.sh tune                                   # v1-full: needs the model server
uv run python -m scripts.eval_retrieval --half tune --report

Each version stores what it retrieved, per issue, in runs/d1/<half>/<version>/<id>.json (resumable). Scoring reads only
those files. The check half remembers the commit it started with and refuses any other code.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent import config, llm, prompts
from agent.config import CACHE_DIR, DATA_DIR, RUNS_DIR
from agent.dataset import get_issue, get_raw
from agent.localize import fill, retrieve, v2
from agent.localize.ast_index import rank_chunks
from agent.localize.repomap import build_repomap
from agent.orchestrator import CODER_CHUNK_CHARS, CONTEXT_MAX_CHARS, FULL_FILE_MAX_LINES
from agent.schemas import CodeChunk, Plan
from scripts.gold_lines import gold_edit_lines, gold_functions
from scripts.pick_dev15 import order

REPOS = CACHE_DIR / "dev_repos"
OUT = RUNS_DIR / "d1"
HALF = 50
Span = tuple[str, int, int]


def ids_of(half: str) -> list[str]:
    if half == "extra":
        return json.loads((DATA_DIR / "dev_extra.json").read_text(encoding="utf-8"))["test"]
    ids = order()
    return ids[:HALF] if half == "tune" else ids[HALF:]


def repo_of(iid: str) -> Path:
    return REPOS / iid


# ------------------------------------------------------------------ repos
def checkout(iid: str) -> str:
    issue = get_issue(iid)
    path = repo_of(iid)
    if (path / ".git").exists():
        return "there"
    git = REPOS / "_git" / f"{issue.repo.replace('/', '__')}.git"
    r = subprocess.run(["git", "-C", str(git), "worktree", "add", "-q", "--detach", "-f", str(path), issue.base_commit],
                       capture_output=True, text=True, timeout=600)
    return "ok" if r.returncode == 0 else f"FAILED {r.stderr.strip()[-200:]}"


# ------------------------------------------------------------------ retrieval, one issue
def dump(chunks: list[CodeChunk]) -> list[dict]:
    return [c.model_dump(exclude={"code"}) for c in chunks]


def run_v1(iid: str, plan: Plan | None) -> dict:
    """What v1 retrieves, plus the ranking of every chunk in its candidate files. Without a plan, no LLM is used."""
    issue, repo = get_issue(iid), repo_of(iid)
    if plan is None:
        empty = Plan(kind="bug", summary="", hypothesis="", steps=[], acceptance_criteria=[], search_terms=[])
        ranked = retrieve.bm25_files(issue, empty, build_repomap(repo, cache_key=iid))
        files = [f for f, _ in ranked[:retrieve.MAX_FILES]]
        everything = rank_chunks(repo, files, issue.problem_statement, top_k=10**5)
        return {"files": files, "chunks": [], "ranked": dump(everything)}
    bundle = retrieve.localize(issue, plan, repo, run_id=f"d1-{iid}")
    query = f"{plan.summary}\n{plan.hypothesis}\n{' '.join(plan.search_terms)}"
    return {"files": bundle.candidate_files, "chunks": dump(bundle.chunks),
            "ranked": dump(rank_chunks(repo, bundle.candidate_files, query, top_k=10**5))}


def run_v1_full(iid: str) -> dict:
    run_id = f"d1-{iid}"
    llm.set_run_context(run_id, "planning")
    events = RUNS_DIR / run_id / "events.jsonl"
    events.unlink(missing_ok=True)
    try:
        plan = llm.complete_json("planner", [{"role": "system", "content": prompts.PLAN_SYSTEM},
                                             {"role": "user", "content": prompts.plan_user(get_issue(iid))}], Plan)
    except llm.QuotaExhausted:
        raise
    except llm.LLMError as e:       # the pipeline ends the issue here too
        return {"files": [], "chunks": [], "ranked": [], "error": f"PLAN: {e}"[:300]}
    llm.set_run_context(run_id, "localizing")
    out = run_v1(iid, plan)
    calls = [e for e in map(json.loads, events.read_text(encoding="utf-8").splitlines()) if e["type"] == "llm_call"]
    out.update(plan=plan.model_dump(), llm_calls=len(calls), cached_calls=sum(bool(e.get("cached")) for e in calls),
               model_s=round(sum(e.get("model_s") or 0 for e in calls if not e.get("cached")), 1))
    return out


def run_v2(iid: str) -> dict:
    r = v2.rank(get_issue(iid).problem_statement, repo_of(iid))
    return {"ranked": dump(r.chunks), "n_chunks": r.n_chunks, "traced": r.traced}


RUN = {"v1-nollm": lambda iid: run_v1(iid, None), "v1-full": run_v1_full, "v2": run_v2}


def guard(half: str) -> None:
    """The check half and the fresh issues run once, on committed code."""
    if half == "tune":
        return
    git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, timeout=30).stdout.strip()  # noqa: E731
    if git("status", "--porcelain", "--", "agent", "scripts"):
        sys.exit("STOP: commit the code before the check half runs")
    now = git("rev-parse", "HEAD:agent") + git("rev-parse", "HEAD:scripts")
    mark = OUT / half / "code"
    mark.parent.mkdir(parents=True, exist_ok=True)
    if not mark.exists():
        mark.write_text(now)
    elif mark.read_text() != now:
        sys.exit("STOP: the check half was started with other code")


def run(half: str, versions: list[str], only: list[str], force: bool) -> None:
    for version in versions:
        folder = OUT / half / version
        folder.mkdir(parents=True, exist_ok=True)
        todo = [i for i in ids_of(half) if (not only or i in only) and (force or not (folder / f"{i}.json").exists())]
        for n, iid in enumerate(todo, 1):
            t0 = time.time()
            out = RUN[version](iid)
            out["seconds"] = round(time.time() - t0, 2)
            (folder / f"{iid}.json").write_text(json.dumps(out), encoding="utf-8")
            print(f"{version} [{n}/{len(todo)}] {iid} {out['seconds']}s {out.get('error', '')}", flush=True)


# ------------------------------------------------------------------ what a prompt shows
def _load(d: dict, iid: str, cut: int | None) -> CodeChunk:
    """A stored chunk with its code; `cut` ends it after that many characters, as the v1 prompt does."""
    lines = (repo_of(iid) / d["file_path"]).read_text(encoding="utf-8", errors="replace").splitlines()
    code = "\n".join(lines[d["start_line"] - 1:d["end_line"]])
    if cut and len(code) > cut:
        code = code[:cut]
        d = {**d, "end_line": d["start_line"] + code.count("\n")}
    return CodeChunk(**{**d, "code": code})


def spans(chunks: list[CodeChunk]) -> list[Span]:
    return [(c.file_path, c.start_line, c.end_line) for c in chunks]


def v1_chunks(out: dict, iid: str, files_first: bool, explored_first: bool, n_files: int, max_chars: int,
              fill: bool = True) -> list[CodeChunk]:
    """v1's own order: whole small files, its 8 best chunks, the explored ones; then its next best chunks."""
    files = out["files"][:n_files]
    key = lambda d: (d["file_path"], d["start_line"])  # noqa: E731
    top = {key(d) for d in out["ranked"][:retrieve.TOP_CHUNKS]}
    explored = [d for d in out["chunks"] if key(d) not in top]
    best = [d for d in out["ranked"] if d["file_path"] in files]
    head, tail = best[:retrieve.TOP_CHUNKS], best[retrieve.TOP_CHUNKS:] if fill else []
    order_ = explored + head + tail if explored_first else head + explored + tail
    whole: list[CodeChunk] = []
    if files_first:
        left = max_chars
        for f in files[:2]:
            src = (repo_of(iid) / f).read_text(encoding="utf-8", errors="replace")
            n = len(src.splitlines())
            if n <= FULL_FILE_MAX_LINES and len(src) < left // 2:
                whole.append(CodeChunk(file_path=f, symbol="<file>", kind="module", start_line=1, end_line=n, code=src))
                left -= len(src)
    done, out_ = {c.file_path for c in whole}, []
    seen: set = set()
    for d in order_:
        if d["file_path"] not in done and key(d) not in seen:
            seen.add(key(d))
            out_.append(_load(d, iid, CODER_CHUNK_CHARS))
    return whole + out_


def shown(version: str, out: dict, iid: str, packing: tuple = (False, True, 5)) -> list[Span]:
    if version == "v2":
        return spans(v2.pack([_load(d, iid, None) for d in out["ranked"]], config.RETRIEVAL_TOKENS))
    if version == "v1-today":       # the real prompt, without the 6,000-token limit
        chunks = v1_chunks(out, iid, True, False, 10**6, CONTEXT_MAX_CHARS, fill=False)
        return spans(v2.pack(chunks, int(CONTEXT_MAX_CHARS / v2.CHARS_PER_TOKEN)))
    files_first, explored_first, n_files = packing
    chunks = v1_chunks(out, iid, files_first, explored_first, n_files, int(config.RETRIEVAL_TOKENS * v2.CHARS_PER_TOKEN))
    return spans(v2.pack(chunks, config.RETRIEVAL_TOKENS))


def score(iid: str, view: list[Span]) -> dict:
    patch, repo = get_raw(iid)["patch"], repo_of(iid)
    need = gold_edit_lines(patch, repo)
    funcs = gold_functions(patch, repo)

    def sees(path: str, line: int) -> bool:
        return any(p == path and a <= line <= b for p, a, b in view)
    return {"file": all(any(p == f for p, _, _ in view) for f in need),
            "function": all(sees(p, line) for p, _, line in funcs) if funcs else None,
            "lines": all(sees(f, n) for f, ns in need.items() for n in ns)}


def scores(half: str, version: str, packing: tuple = (False, True, 5)) -> dict[str, dict]:
    folder = OUT / half / ("v1-full" if version == "v1-today" else version)
    out = {}
    for iid in ids_of(half):
        p = folder / f"{iid}.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            out[iid] = {**score(iid, shown(version, d, iid, packing)), "seconds": d["seconds"],
                        "model_s": d.get("model_s", 0), "cached": d.get("cached_calls", 0), "error": d.get("error", "")}
    return out


def count(rows: dict[str, dict], key: str) -> str:
    vals = [r[key] for r in rows.values() if r[key] is not None]
    return f"{sum(vals)}/{len(vals)}"


PACKINGS = [(f, e, n) for f in (False, True) for e in (False, True) for n in (3, 5)]     # tried on the tuning half
V1_PACKING = {"v1-nollm": (True, False, 5), "v1-full": (True, False, 5)}


def packing_table(half: str) -> list[str]:
    out = ["| Version | small files whole first | explored chunks first | files | file | function | all lines |",
           "|---|---|---|---|---|---|---|"]
    for version in ("v1-nollm", "v1-full"):
        for p in PACKINGS:
            rows = scores(half, version, p)
            out.append(f"| {version} | {p[0]} | {p[1]} | {p[2]} | " +
                       " | ".join(count(rows, k) for k in ("file", "function", "lines")) + " |")
    return out


def report(half: str) -> str:
    s = {v: scores(half, v, V1_PACKING.get(v, ())) for v in ("v1-nollm", "v1-full", "v2", "v1-today")}
    ids = [i for i in ids_of(half) if all(i in rows for rows in s.values())]
    s = {v: {i: rows[i] for i in ids} for v, rows in s.items()}
    full, new = s["v1-full"], s["v2"]
    diff = sum(r["lines"] for r in new.values()) - sum(r["lines"] for r in full.values())
    timed = [i for i in ids if not full[i]["cached"]]       # a cached model reply says nothing about time
    mean = lambda v, k: f"{sum(s[v][i][k] for i in timed) / max(1, len(timed)):.1f} s"  # noqa: E731
    lines = [f"# Retrieval on the {half} half of dev100 ({len(ids)} issues)", "",
             "Written by `scripts/eval_retrieval.py`. All versions fill 6,000 tokens, except the last column, which is the "
             "real v1 prompt without that limit (information only).", "",
             "| | v1 without LLM | full v1 | v2 | v1 prompt today |", "|---|---|---|---|---|"]
    names = {"file": "Gold file found", "function": "Gold function found", "lines": "**All lines to edit visible**"}
    for k, name in names.items():
        lines.append(f"| {name} | " + " | ".join(count(s[v], k) for v in s) + " |")
    lines += [f"| Time per issue, mean of {len(timed)} without cached model replies | {mean('v1-nollm', 'seconds')} | {mean('v1-full', 'seconds')} | "
              f"{mean('v2', 'seconds')} | |",
              f"| - of it model time | 0 s | {mean('v1-full', 'model_s')} | 0 s | |", "",
              f"`v2` against full v1, all lines visible: {diff:+d}. Rule on the check half: at least +4.", ""]
    for repo in sorted({i.split("__")[0] for i in ids}):
        part = [i for i in ids if i.startswith(repo + "__")]
        lines.append(f"- {repo} ({len(part)} issues), all lines visible: " + ", ".join(
            f"{v} {sum(rows[i]['lines'] for i in part)}" for v, rows in s.items()))
    lost = [i for i in ids if full[i]["lines"] and not new[i]["lines"]]
    won = [i for i in ids if new[i]["lines"] and not full[i]["lines"]]
    lines += ["", f"**Lost by v2, visible with full v1 ({len(lost)}):** {', '.join(lost) or 'none'}", "",
              f"**Won by v2 ({len(won)}):** {', '.join(won) or 'none'}", ""]
    errors = [f"{i}: {r['error']}" for i, r in full.items() if r["error"]]
    lines += [f"**Full v1 ended with an error ({len(errors)}):** {'; '.join(errors) or 'none'}", "",
              "| Issue | v1 without LLM | full v1 | v2 | v1 prompt today |", "|---|---|---|---|---|"]
    word = lambda r: "lines" if r["lines"] else "function" if r["function"] else "file" if r["file"] else "-"  # noqa: E731
    lines += [f"| {i} | " + " | ".join(word(s[v][i]) for v in s) + " |" for i in ids]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ prompt budget test (HARNESS_FILL)
def fill_chunks(which: str, iid: str, v1_out: dict, v2_out: dict) -> list[CodeChunk]:
    """The prompt's chunks, from the pipeline's own code. `v1x2` is only for information: v1 alone in the budget of merge."""
    get = lambda ds: [_load(d, iid, None) for d in ds]  # noqa: E731
    args, n = (v1_out["files"], get(v1_out["chunks"]), get(v1_out["ranked"])), config.RETRIEVAL_TOKENS
    if which == "merge":
        return fill.merge(*args, get(v2_out["ranked"]), repo_of(iid), n)
    return fill.fill_v1(*args, repo_of(iid), 2 * n if which == "v1x2" else n)


def choose(old: int, filled: int, merged: int) -> str:
    """The rule, fixed before the run."""
    if merged >= filled + 4:
        return "merge"
    return "v1" if filled >= old + 3 else "0"


def fill_report(half: str) -> str:
    """(a) the v1 prompt as it is, (b) filled to 6,000 tokens, (c) merged with v2, 12,000 tokens."""
    names = {"0": "(a) v1 today", "v1": "(b) v1 filled", "merge": "(c) v1 and v2 merged", "v1x2": "v1 filled to 12,000"}
    s: dict[str, dict[str, dict]] = {k: {} for k in names}
    sizes: dict[str, list[float]] = {k: [] for k in names}
    runs = {}
    for iid in ids_of(half):
        paths = [OUT / half / v / f"{iid}.json" for v in ("v1-full", "v2")]
        if not all(p.exists() for p in paths):
            continue
        a, b = runs[iid] = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
        for k in names:
            if k == "0":
                chunks = v2.pack(v1_chunks(a, iid, True, False, 10**6, CONTEXT_MAX_CHARS, fill=False),
                                 int(CONTEXT_MAX_CHARS / v2.CHARS_PER_TOKEN))
            else:
                chunks = fill_chunks(k, iid, a, b)
            s[k][iid] = score(iid, spans(chunks))
            sizes[k].append(sum(v2._size(c) for c in chunks) / v2.CHARS_PER_TOKEN)
    ids = list(runs)
    n = {k: sum(r["lines"] for r in s[k].values()) for k in names}
    timed = [i for i in ids if not runs[i][0].get("cached_calls")] or ids
    t1, t2 = (sum(runs[i][j]["seconds"] for i in timed) / max(1, len(timed)) for j in (0, 1))
    row = lambda name, f: f"| {name} | " + " | ".join(f(k) for k in names) + " |"  # noqa: E731
    out = [f"# How much code the prompt shows: {half}, {len(ids)} issues", "",
           "Written by `scripts/eval_retrieval.py --fill-report`. The last column is for information only.", "",
           row("", lambda k: names[k]), "|---|" + "---|" * len(names),
           row("Gold file found", lambda k: count(s[k], "file")),
           row("Gold function found", lambda k: count(s[k], "function")),
           row("**All lines to edit visible**", lambda k: count(s[k], "lines")),
           row("Tokens of code, median", lambda k: f"{sorted(sizes[k])[len(ids) // 2]:.0f}"),
           row("Tokens of code, largest", lambda k: f"{max(sizes[k]):.0f}"),
           row(f"Retrieval time per issue, mean of {len(timed)}", lambda k: f"{t1 + t2 * (k == 'merge'):.1f} s"), "",
           f"(b) against (a): {n['v1'] - n['0']:+d}, needed +3. (c) against (b): {n['merge'] - n['v1']:+d}, needed +4. "
           f"By the rule: `HARNESS_FILL={choose(n['0'], n['v1'], n['merge'])}`.", ""]
    for repo in sorted({i.split("__")[0] for i in ids}):
        part = [i for i in ids if i.startswith(repo + "__")]
        out.append(f"- {repo} ({len(part)} issues), all lines visible: "
                   + ", ".join(f"{names[k]} {sum(s[k][i]['lines'] for i in part)}" for k in names))
    out.append("")
    for new, old in (("v1", "0"), ("merge", "v1")):
        won = [i for i in ids if s[new][i]["lines"] and not s[old][i]["lines"]]
        lost = [i for i in ids if s[old][i]["lines"] and not s[new][i]["lines"]]
        out += [f"**{names[new]} against {names[old]}:** won {len(won)} ({', '.join(won) or 'none'}); "
                f"lost {len(lost)} ({', '.join(lost) or 'none'})", ""]
    errors = [f"{i}: {runs[i][0]['error']}" for i in ids if runs[i][0].get("error")]
    out += [f"**v1 ended with an error ({len(errors)}):** {'; '.join(errors) or 'none'}", "",
            row("Issue", lambda k: names[k]), "|---|" + "---|" * len(names)]
    word = lambda r: "lines" if r["lines"] else "function" if r["function"] else "file" if r["file"] else "-"  # noqa: E731
    out += [row(i, lambda k: word(s[k][i])) for i in ids]
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--half", choices=["tune", "check", "extra"], default="tune")
    ap.add_argument("--checkout", action="store_true")
    ap.add_argument("--run", nargs="+", choices=list(RUN), default=[])
    ap.add_argument("--only", nargs="+", default=[])
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--packings", action="store_true", help="v1 packings, tuning half only")
    ap.add_argument("--fill-report", nargs="?", const="-", help="prompt budget test: old v1, filled v1, v1 and v2 merged")
    ap.add_argument("--report", nargs="?", const="-", help="print the tables, or write them to this file")
    args = ap.parse_args()
    if args.checkout:
        with ThreadPoolExecutor(4) as ex:
            ids = ids_of("extra") if args.half == "extra" else order()
            for iid, r in zip(ids, ex.map(checkout, ids)):
                if r != "there":
                    print(iid, r, flush=True)
        return 0
    guard(args.half)
    if args.run:
        run(args.half, args.run, args.only, args.force and args.half == "tune")
    if args.packings:
        print("\n".join(packing_table("tune")))
    if args.report:
        text = report(args.half)
        print(text) if args.report == "-" else Path(args.report).write_text(text, encoding="utf-8")
    if args.fill_report:
        text = fill_report(args.half)
        print(text) if args.fill_report == "-" else Path(args.fill_report).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
