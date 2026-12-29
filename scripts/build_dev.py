"""S0: build the Phase 4 development set → data/dev100.json

uv run python -m scripts.build_dev

Seeded draw (seed 2027) of 100 SWE-bench Lite issues from the five repos used so far. Excluded: eval20,
every issue in a saved run, and issues whose gold patch fails our gold check. Reads no gold data.

Saved runs grow over time, so a later rebuild would give a different set: an existing file is only
replaced with --force. The excluded ids are stored in the file.
"""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from pathlib import Path

from agent.config import DATA_DIR, ROOT, RUNS_DIR
from agent.dataset import _load
from scripts.select_instances import REPOS

SEED = 2027
SIZE = 100
OUT = DATA_DIR / "dev100.json"
GOLD_FAILS = {"psf__requests-2317", "psf__requests-1963"}


def saved_run_ids(runs_dir: Path = RUNS_DIR) -> set[str]:
    return {json.loads(p.read_text(encoding="utf-8"))["issue"]["instance_id"] for p in runs_dir.rglob("state.json")}


def draw(repo_by_id: dict[str, str], excluded: set[str], seed: int = SEED, size: int = SIZE) -> list[str]:
    """Sorted before sampling, so the draw does not depend on dataset order."""
    pool = sorted(i for i, repo in repo_by_id.items() if repo in REPOS and i not in excluded)
    return sorted(random.Random(seed).sample(pool, min(size, len(pool))))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="replace an existing data/dev100.json")
    args = ap.parse_args()
    if OUT.exists() and not args.force:
        print(f"{OUT.relative_to(ROOT)} exists; use --force to replace it")
        return 1
    repo_by_id = {r["instance_id"]: r["repo"] for r in _load().values()}
    eval_ids = set(json.loads((DATA_DIR / "eval20.json").read_text(encoding="utf-8"))["ids"])
    saved = saved_run_ids()
    excluded = eval_ids | saved | GOLD_FAILS
    eligible = sum(1 for i, repo in repo_by_id.items() if repo in REPOS and i not in excluded)
    ids = draw(repo_by_id, excluded)
    per_repo = dict(sorted(Counter(repo_by_id[i] for i in ids).items()))
    OUT.write_text(json.dumps({
        "seed": SEED, "repos": sorted(REPOS), "eligible": eligible, "size": len(ids), "per_repo": per_repo,
        "excluded": {"eval20": sorted(eval_ids), "saved_runs": sorted(saved), "gold_fails": sorted(GOLD_FAILS)},
        "ids": ids}, indent=1) + "\n", encoding="utf-8")
    print(f"{len(ids)} of {eligible} eligible issues -> {OUT.relative_to(ROOT)}  {per_repo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
