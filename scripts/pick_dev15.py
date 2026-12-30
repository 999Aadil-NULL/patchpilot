"""D2, D2b, D3: pick development issues that pass the gold check → data/dev15.json, data/dev15b.json, data/dev25.json

uv run python -m scripts.pick_dev15 [--second | --d3]

--d3 draws 25 (same seed) from the 50 issues that the prompt budget test used; the 44 unused ones are never touched.
Seeded draw (seed 2027) from data/dev100.json; --second takes the next 15 that were not used before. Each issue must pass
the oracle gold check: resolved with the gold patch, not resolved with an empty one. A failing issue is replaced by the
next draw. Resumable: finished checks are kept in data/<name>.partial.json (not committed). Offline script: the gold
patch is read only for the gold check.
"""
from __future__ import annotations

import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor

import docker

from agent.config import DATA_DIR, ROOT
from agent.sandbox import ensure_image, image_name
from scripts.build_eval import gold_check

SEED = 2027
N = 15
# used before D2b, apart from data/dev15.json: the D2 pilot, and the S1b prompts
USED = {"django__django-13265", "django__django-12286", "django__django-15213", "django__django-13028",
        "sympy__sympy-21379", "django__django-16400", "django__django-15738", "django__django-13590",
        "sympy__sympy-18532"}


def order(second: bool = False) -> list[str]:
    """All of dev100 in drawn order. Its first 15 are the ones random.sample(ids, 15) gave for D2."""
    ids = sorted(json.loads((DATA_DIR / "dev100.json").read_text(encoding="utf-8"))["ids"])
    rng = random.Random(SEED)
    drawn = list(dict.fromkeys(ids[rng.randrange(len(ids))] for _ in range(5000)))
    assert drawn[:N] == random.Random(SEED).sample(ids, N) and len(drawn) == len(ids)
    if not second:
        return drawn
    first = set(json.loads((DATA_DIR / "dev15.json").read_text(encoding="utf-8"))["ids"])
    return [i for i in drawn if i not in first | USED]


def order_d3() -> list[str]:
    """The 50 issues of the prompt budget test in drawn order."""
    ids = sorted(json.loads((DATA_DIR / "dev_extra.json").read_text(encoding="utf-8"))["test"])
    return random.Random(SEED).sample(ids, len(ids))


def pull(iid: str) -> None:
    ensure_image(docker.from_env(timeout=3600), image_name(iid))
    print(f"image ready: {iid}", flush=True)


def main() -> int:
    second, d3 = "--second" in sys.argv[1:], "--d3" in sys.argv[1:]
    out = DATA_DIR / ("dev25.json" if d3 else "dev15b.json" if second else "dev15.json")
    n = 25 if d3 else N
    partial = out.with_suffix(".partial.json")
    if out.exists():
        print(f"{out.relative_to(ROOT)} exists; it is fixed")
        return 1
    draws = order_d3() if d3 else order(second)
    checks: dict[str, dict] = json.loads(partial.read_text()) if partial.exists() else {}
    with ThreadPoolExecutor(2) as pool:                      # downloads overlap with the checks
        pulls = {i: pool.submit(pull, i) for i in draws[:n]}
        picked: list[str] = []
        for iid in draws:
            if len(picked) == n:
                break
            if iid not in checks:
                pulls[iid].result() if iid in pulls else pull(iid)
                checks[iid] = gold_check(iid)
                partial.write_text(json.dumps(checks, indent=1))
            c = checks[iid]
            print(f"{iid}: passed={c['passed']} f2p={c['gold_f2p']} p2p={c['gold_p2p']} {c['seconds']}s {c['note'][-200:]}",
                  flush=True)
            if c["passed"]:
                picked.append(iid)
    if len(picked) < n:
        print(f"only {len(picked)} issues passed")
        return 1
    rejected = [{"instance_id": i, **checks[i]} for i in draws[:draws.index(picked[-1]) + 1] if not checks[i]["passed"]]
    out.write_text(json.dumps({"seed": SEED, "from": "data/dev_extra.json, test" if d3 else "data/dev100.json", "ids": picked,
                               "gold_checks": {i: checks[i] for i in picked}, "rejected_draws": rejected}, indent=1) + "\n",
                   encoding="utf-8")
    print(f"{len(picked)} ids -> {out.relative_to(ROOT)}, {len(rejected)} rejected")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
