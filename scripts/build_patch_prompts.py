"""S1: build real PATCH prompts for a few dev issues, to compare models on the same input.

uv run python -m scripts.build_patch_prompts --pick                 # print the seeded ids
uv run python -m scripts.build_patch_prompts --alias qwen7b         # needs Docker and scripts/llama.sh qwen7b

Runs the existing pipeline (PLAN, LOCALIZE, REPRODUCE) up to the first PATCH call, with the Phase 4 flags,
and saves that call's exact messages to runs/s1_dev/prompts/<id>.json. Never touches eval20. Resumable.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time

SEED = 2027
SIZE = 5    # drawn in S1
MORE = 5    # added in S1b, from what the first draw left; the first 5 stay the same


def pick_ids() -> list[str]:
    from agent.config import DATA_DIR
    from agent.dataset import get_issue

    ids = sorted(json.loads((DATA_DIR / "dev100.json").read_text(encoding="utf-8"))["ids"])
    rng = random.Random(SEED)
    while True:  # redraw until at least two repos are covered
        got = rng.sample(ids, SIZE)
        if len({get_issue(i).repo for i in got}) >= 2:
            return got + rng.sample([i for i in ids if i not in got], MORE)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pick", action="store_true")
    ap.add_argument("--alias", default="qwen7b")
    ap.add_argument("--context", default="32768")
    args = ap.parse_args()
    if args.pick:
        print("\n".join(pick_ids()))
        return 0

    # the environment wins over .env, so set it before agent.config is imported
    os.environ.update({"LLM_CONTEXT": args.context, "LLM_THINKING": "off", "HARNESS_LINT": "1", "HARNESS_FOCUS": "0",
                       "HARNESS_SAMPLES": "1", "HARNESS_SBFL": "0"})
    for r in ("PLANNER", "CODER"):
        os.environ.update({f"{r}_BASE_URL": "http://127.0.0.1:8080/v1", f"{r}_API_KEY": "local", f"{r}_MODEL": args.alias})
    from agent import llm, prompts
    from agent.config import RUNS_DIR
    from agent.orchestrator import Orchestrator

    out = RUNS_DIR / "s1_dev" / "prompts"
    out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for iid in pick_ids():
        fp = out / f"{iid}.json"
        if fp.exists():
            print(f"{iid}: saved already", flush=True)
            continue
        t0 = time.time()
        o = Orchestrator(iid, run_id=f"s1_dev/{iid}")
        try:
            plan = o._prepare()
            summary = o.state.repro_base.failure_summary if o.state.repro_base else ""
            messages = [  # what Orchestrator._attempt sends on attempt 1
                {"role": "system", "content": prompts.PATCH_SYSTEM},
                {"role": "user", "content": prompts.patch_user(o.issue, plan, o.patch_context, o.state.repro_script,
                                                               summary, o._history())}]
            tokens = llm._provider_for(llm.role_config("coder")).count_prompt(messages)
            fp.write_text(json.dumps({"instance_id": iid, "built_with": args.alias, "prompt_tokens": tokens,
                                      "repro_valid": bool(o.state.repro_script),
                                      "candidate_files": o.state.context.candidate_files, "messages": messages},
                                     indent=1), encoding="utf-8")
            print(f"{iid}: {tokens} tokens, script {'accepted' if o.state.repro_script else 'none'}, "
                  f"{time.time() - t0:.0f}s", flush=True)
        except Exception as e:
            failed += 1
            print(f"{iid}: FAILED {type(e).__name__}: {e}", flush=True)
        finally:
            if o.sb is not None:
                o.sb.stop()
            o._save()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
