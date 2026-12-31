"""A2: the pipeline with gemini-helium on the 15 for_d4 issues (docs/DESIGN.md, A2). Run it in tmux:

    tmux new-session -d -s a2 ".venv/bin/python -m scripts.a2.run_a2 --no-billing"

--no-billing is your word that the key's project has no billing account: code cannot check that. Results in results/a2-helium.
Resumable: start it again and recorded issues are skipped. When the free quota of the day is used up, it sleeps until the reset. An
issue during which the provider failed is not recorded; its earlier replies come from the cache.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import dotenv_values

from scripts.a2.relay import MODEL, Relay

TAG = "a2-helium"
DIR = Path("runs/a2")
# setting A of scripts/run_d4.sh; what differs for this model is explained in docs/DESIGN.md
SETTINGS = {
    "HARNESS_LINT": "1", "HARNESS_FOCUS": "0", "HARNESS_SAMPLES": "1", "HARNESS_SBFL": "0", "HARNESS_EDIT_FORMAT": "text",
    "MAX_ATTEMPTS": "3", "HARNESS_RETRIEVAL": "v1", "RETRIEVAL_TOKENS": "6000", "HARNESS_SCRIPT_VETO": "0", "HARNESS_FILL": "0",
    "HARNESS_PATCH": "v1", "HARNESS_REPRO": "v1", "HARNESS_TRACE": "0", "LLM_TIMEOUT_S": "900", "LLM_CACHE": "1",
    "LLM_THINKING": "default", "LLM_THINKING_JSON": "", "LLM_THINKING_PATCH": "", "LLM_CONTEXT": "", "LLM_SAMPLING": "{}",
    "LLM_MAX_TOKENS_FLOOR": "65536", "HF_HUB_OFFLINE": "1", "FASTEMBED_CACHE_PATH": str(Path.home() / ".cache/fastembed"),
}
TIMEOUT_S = 3 * 3600


def say(text: str) -> None:
    line = f"{datetime.now():%F %T}  {text}"
    print(line, flush=True)
    with (DIR / "a2.log").open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def check_key(key: str) -> str:
    """Free: lists the models. Returns the problem, if there is one."""
    r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models", params={"pageSize": 1000},
                  headers={"x-goog-api-key": key}, timeout=30)
    if r.status_code != 200:
        return f"Google answers {r.status_code} to the key"
    return "" if any(m["name"] == f"models/{MODEL}" for m in r.json().get("models", [])) else f"{MODEL} is not offered to this key"


def provider_error(events: Path) -> str:
    """The first model call of a run that failed for good because of the provider. An empty reply is the model's own result."""
    for line in events.read_text(encoding="utf-8").splitlines() if events.exists() else []:
        e = json.loads(line)
        if e.get("type") == "llm_call" and e.get("error") and not e["error"].startswith("empty response"):
            return e["error"][:200]
    return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-billing", action="store_true", help="the key's project has no billing account")
    ap.add_argument("--first", action="store_true", help="only the first issue")
    args = ap.parse_args()
    DIR.mkdir(parents=True, exist_ok=True)
    if not args.no_billing:
        print("Check in AI Studio that the key's project is on the free tier, then add --no-billing.")
        return 2
    lock = open("runs/a1/lock", "a")   # the same lock as run_a1.sh: one run at a time
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("An agent run (A1, A3) or A2 is still running.")
        return 1
    os.set_inheritable(lock.fileno(), False)
    key = (dotenv_values(".env").get("GEMINI_API_KEY") or "").strip()
    problem = check_key(key) if key else "no GEMINI_API_KEY in .env"
    if problem:
        say(f"STOP: {problem}")
        return 1
    relay = Relay(key, DIR / "relay.log")
    url = relay.serve()
    os.environ.update(SETTINGS)
    for role in ("PLANNER", "CODER"):
        os.environ.update({f"{role}_BASE_URL": url, f"{role}_API_KEY": "local", f"{role}_MODEL": MODEL, f"{role}_REASONING_EFFORT": ""})
    os.environ["GEMINI_API_KEY"] = "local"        # so the pipeline's processes never see the real one

    from scripts import run_batch                 # after the settings: it reads them on import
    ids = json.loads(Path("data/dev40.json").read_text())["for_d4"]
    assert len(ids) == 15
    ids = ids[:1] if args.first else ids
    out, _ = run_batch.paths(TAG)
    say(f"=== started, {MODEL}, {len(ids)} issues")
    tries: dict[str, int] = {}
    while True:
        rows = json.loads(out.read_text()) if out.exists() else []
        todo = [i for i in ids if i not in {r["instance_id"] for r in rows} and tries.get(i, 0) < 3]
        if not todo:
            break
        if (wait := relay.quota_back_at - time.time()) > 0:
            say(f"the free quota of the day is used up, {len(todo)} issues left; waiting until {datetime.fromtimestamp(relay.quota_back_at):%F %T}")
            time.sleep(wait)
        iid = todo[0]
        row = run_batch.run_instance(iid, TAG, TIMEOUT_S)
        problem = provider_error(run_batch.RUNS_DIR / row["run_id"] / "events.jsonl") or run_batch.infra_problem(row)
        if relay.fatal:
            say(f"STOP at {iid}: {relay.fatal}")
            return 1
        if problem:
            if relay.quota_back_at < time.time():      # a used-up day is no failed try
                tries[iid] = tries.get(iid, 0) + 1
            say(f"{iid}: not recorded: {problem}")
            continue
        run_batch.save(rows + [row], TAG)
        say(f"[{len(rows) + 1}/{len(ids)}] {iid}: {row['duration_s']} s  status={row['status']} resolved={row['resolved']} "
            f"attempts={row['attempts_applied']}/{row['attempts']}")
    say(f"=== all done, {len(ids) - len(rows)} issues left")
    return 0


if __name__ == "__main__":
    sys.exit(main())
