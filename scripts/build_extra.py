"""Prompt budget test: the eligible issues that dev100 did not use → data/dev_extra.json

uv run python -m scripts.build_extra

Same rules as scripts/build_dev.py (five repos; without eval20, saved runs and gold check failures), minus dev100. A seeded
draw (seed 2027) takes 50 for the test; the rest stays unused. Reads no gold data.
"""
from __future__ import annotations

import json
import random
from collections import Counter

from agent.config import DATA_DIR, ROOT
from agent.dataset import _load
from scripts.build_dev import GOLD_FAILS, saved_run_ids
from scripts.select_instances import REPOS

SEED = 2027
SIZE = 50
OUT = DATA_DIR / "dev_extra.json"


def split(repo_by_id: dict[str, str], excluded: set[str]) -> tuple[list[str], list[str]]:
    """(test, unused), both sorted; sorted before the draw, so it does not depend on dataset order."""
    pool = sorted(i for i, repo in repo_by_id.items() if repo in REPOS and i not in excluded)
    test = set(random.Random(SEED).sample(pool, SIZE))
    return sorted(test), [i for i in pool if i not in test]


def main() -> int:
    if OUT.exists():
        print(f"{OUT.relative_to(ROOT)} exists; it is fixed")
        return 1
    read = lambda name: json.loads((DATA_DIR / name).read_text(encoding="utf-8"))  # noqa: E731
    repo_by_id = {r["instance_id"]: r["repo"] for r in _load().values()}
    test, unused = split(repo_by_id, set(read("eval20.json")["ids"]) | set(read("dev100.json")["ids"])
                         | saved_run_ids() | GOLD_FAILS)
    count = lambda ids: dict(sorted(Counter(repo_by_id[i] for i in ids).items()))  # noqa: E731
    OUT.write_text(json.dumps({"seed": SEED, "per_repo": {"test": count(test), "unused": count(unused)},
                               "test": test, "unused": unused}, indent=1) + "\n", encoding="utf-8")
    print(f"{len(test)} for the test {count(test)}, {len(unused)} unused {count(unused)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
