"""T0: build the 20-instance Phase 3 eval set → data/eval20.json

uv run python -m scripts.build_eval

12 gradable instances of qwen-v1 (psf__requests-2317 excluded) + 8 new ones drawn with seed 1337
from SWE-bench Lite under the same filter as select_instances.py (repo set, gold touches 1 file,
<15 changed lines). Each new one must pass the oracle gold check: grade(id, gold) resolved and
grade(id, "") not resolved; failures are replaced by the next draw.

Offline script: the gold patch is read only for the size filter and the gold check. The output
holds ids, repos, the seed and check results — no hidden fields.
"""
from __future__ import annotations

import argparse
import json
import random
import time

from agent.config import DATA_DIR, ROOT
from agent.dataset import _load, get_raw
from scripts.select_instances import MAX_CHANGED, REPOS, patch_stats

SEED = 1337
N_NEW = 8
OUT = DATA_DIR / "eval20.json"
PARTIAL = DATA_DIR / "eval20.partial.json"   # gold-check results so far, for resuming
OLD_GOLD_CHECK = ROOT / "results" / "oracle_gold_check.json"
EXCLUDED = {"psf__requests-2317"}            # its gold patch fails: tests need live httpbin


def old_ids() -> list[str]:
    return [i for i in json.loads((DATA_DIR / "batch_ids.json").read_text()) if i not in EXCLUDED]


def eligible(exclude: set[str]) -> list[str]:
    """Same filter as select_instances.py, sorted so the seeded shuffle is reproducible."""
    out = []
    for r in _load().values():
        if r["repo"] not in REPOS or r["instance_id"] in exclude:
            continue
        nfiles, changed = patch_stats(r["patch"])
        if nfiles == 1 and changed < MAX_CHANGED:
            out.append(r["instance_id"])
    return sorted(out)


def draw_order(exclude: set[str], seed: int = SEED) -> list[str]:
    pool = eligible(exclude)
    random.Random(seed).shuffle(pool)
    return pool


def gold_check(iid: str) -> dict:
    from agent.oracle import grade  # heavy import (swebench, docker)

    t0 = time.time()
    gold = grade(iid, get_raw(iid)["patch"])
    empty = grade(iid, "")
    ok = gold.resolved and not empty.resolved
    f2p = lambda r: f"{sum(v == 'PASSED' for v in r.fail_to_pass.values())}/{len(r.fail_to_pass)}"  # noqa: E731
    p2p = lambda r: f"{sum(v == 'PASSED' for v in r.pass_to_pass.values())}/{len(r.pass_to_pass)}"  # noqa: E731
    return {"gold_resolved": gold.resolved, "empty_resolved": empty.resolved, "passed": ok,
            "gold_f2p": f2p(gold), "gold_p2p": p2p(gold), "empty_f2p": f2p(empty),
            "seconds": round(time.time() - t0),
            "note": "" if ok else (gold.log_tail[-300:] if not gold.resolved else "empty patch already resolves")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="print the draw order only, no grading")
    args = ap.parse_args()

    old = old_ids()
    order = draw_order(set(old) | EXCLUDED)
    if args.dry_run:
        print("\n".join(order[:20]))
        return 0

    checks: dict[str, dict] = json.loads(PARTIAL.read_text()) if PARTIAL.exists() else {}
    new: list[str] = []
    for iid in order:
        if len(new) == N_NEW:
            break
        if iid not in checks:
            print(f"gold check {iid} ...", flush=True)
            checks[iid] = gold_check(iid)
            PARTIAL.write_text(json.dumps(checks, indent=1))
        c = checks[iid]
        print(f"  {iid}: passed={c['passed']} gold={c['gold_f2p']}/{c['gold_p2p']} empty_f2p={c['empty_f2p']} "
              f"{c['seconds']}s", flush=True)
        if c["passed"]:
            new.append(iid)
    if len(new) < N_NEW:
        print(f"only {len(new)} new instances passed the gold check")
        return 1

    prior = {r["instance_id"]: r for r in json.loads(OLD_GOLD_CHECK.read_text())}
    rows = [{"instance_id": i, "repo": get_raw(i)["repo"], "source": "qwen-v1",
             "gold_check": {"gold_resolved": prior[i]["gold_resolved"], "gold_f2p": prior[i]["f2p"],
                            "gold_p2p": prior[i]["p2p"], "passed": prior[i]["gold_resolved"],
                            "note": "from results/oracle_gold_check.json (v1); empty-patch check not re-run"}}
            for i in old]
    rows += [{"instance_id": i, "repo": get_raw(i)["repo"], "source": f"seed-{SEED}", "gold_check": checks[i]}
             for i in new]
    rejected = [{"instance_id": i, **checks[i]} for i in order[:order.index(new[-1]) + 1]
                if i in checks and not checks[i]["passed"]]
    OUT.write_text(json.dumps({"seed": SEED, "filter": {"repos": sorted(REPOS), "gold_files": 1,
                                                        "max_changed_lines_exclusive": MAX_CHANGED},
                               "excluded": sorted(EXCLUDED), "ids": [r["instance_id"] for r in rows],
                               "instances": rows, "rejected_draws": rejected}, indent=1) + "\n")
    print(f"{len(rows)} ids -> {OUT.relative_to(ROOT)}  ({len(rejected)} draws rejected)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
