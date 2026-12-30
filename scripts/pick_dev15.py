"""D2: pick the 15 development issues used to compare v1 and flip scripts → data/dev15.json

uv run python -m scripts.pick_dev15

Seeded draw (seed 2027) from data/dev100.json. Each issue must pass the oracle gold check: resolved with the gold
patch, not resolved with an empty one. A failing issue is replaced by the next draw. Resumable: finished checks are
kept in data/dev15.partial.json (not committed). Offline script: the gold patch is read only for the gold check.
"""
from __future__ import annotations

import json
import random
from concurrent.futures import ThreadPoolExecutor

import docker

from agent.config import DATA_DIR, ROOT
from agent.sandbox import ensure_image, image_name
from scripts.build_eval import gold_check

SEED = 2027
N = 15
SPARE = 6          # replacements available; with 100 ids the first 15 of a draw of 21 equal a draw of 15
OUT = DATA_DIR / "dev15.json"
PARTIAL = DATA_DIR / "dev15.partial.json"


def order() -> list[str]:
    ids = sorted(json.loads((DATA_DIR / "dev100.json").read_text(encoding="utf-8"))["ids"])
    drawn = random.Random(SEED).sample(ids, N + SPARE)
    assert drawn[:N] == random.Random(SEED).sample(ids, N)
    return drawn


def pull(iid: str) -> None:
    ensure_image(docker.from_env(timeout=3600), image_name(iid))
    print(f"image ready: {iid}", flush=True)


def main() -> int:
    if OUT.exists():
        print(f"{OUT.relative_to(ROOT)} exists; it is fixed")
        return 1
    draws = order()
    checks: dict[str, dict] = json.loads(PARTIAL.read_text()) if PARTIAL.exists() else {}
    with ThreadPoolExecutor(2) as pool:                      # downloads overlap with the checks
        pulls = {i: pool.submit(pull, i) for i in draws[:N]}
        picked: list[str] = []
        for iid in draws:
            if len(picked) == N:
                break
            if iid not in checks:
                pulls[iid].result() if iid in pulls else pull(iid)
                checks[iid] = gold_check(iid)
                PARTIAL.write_text(json.dumps(checks, indent=1))
            c = checks[iid]
            print(f"{iid}: passed={c['passed']} f2p={c['gold_f2p']} p2p={c['gold_p2p']} {c['seconds']}s {c['note'][-200:]}",
                  flush=True)
            if c["passed"]:
                picked.append(iid)
    if len(picked) < N:
        print(f"only {len(picked)} issues passed")
        return 1
    rejected = [{"instance_id": i, **checks[i]} for i in draws[:draws.index(picked[-1]) + 1] if not checks[i]["passed"]]
    OUT.write_text(json.dumps({"seed": SEED, "from": "data/dev100.json", "ids": picked,
                               "gold_checks": {i: checks[i] for i in picked}, "rejected_draws": rejected}, indent=1) + "\n",
                   encoding="utf-8")
    print(f"{len(picked)} ids -> {OUT.relative_to(ROOT)}, {len(rejected)} rejected")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
