"""S1: load one model with scripts/llama.sh, time it, and check that our client works with it.

uv run python -m scripts.smoke_models ornith9b --context 49152 --thinking on
uv run python -m scripts.smoke_models ornith9b --context 49152 --probe     # load only: report VRAM and RAM

Runs 3 short completions, one complete_json and one real saved PATCH prompt (sympy__sympy-12481 from the
Phase 3 pool, an issue without hints), then stops the server. Writes results/s1/<alias>-<thinking>.json.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request

ROLES = ("PLANNER", "CODER")
URL = "http://127.0.0.1:8080"
LOAD_TIMEOUT_S = 600


def gpu_mib() -> tuple[int, int]:
    """(used, free)"""
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.free", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, timeout=20, check=True).stdout
    used, free = out.strip().split(",")
    return int(used), int(free)


def ram_mib() -> dict:
    kv = {ln.split(":")[0]: int(ln.split()[1]) // 1024 for ln in open("/proc/meminfo")}
    vm = dict(ln.split() for ln in open("/proc/vmstat"))
    return {"available": kv["MemAvailable"], "swap_used": kv["SwapTotal"] - kv["SwapFree"],
            "swap_in_total": int(vm["pswpin"]) // 256, "swap_out_total": int(vm["pswpout"]) // 256}


def rss_mib(pid: int) -> dict:
    kv = dict(ln.split(":", 1) for ln in open(f"/proc/{pid}/status") if ":" in ln)
    return {k: int(kv[k].split()[0]) // 1024 for k in ("VmRSS", "RssAnon", "RssFile", "VmSwap")}


def start(alias: str, context: int, log_path) -> tuple[subprocess.Popen, float]:
    if subprocess.run(["pgrep", "-x", "llama-server"], capture_output=True, timeout=10).returncode == 0:
        raise RuntimeError("a llama-server is already running; stop it first, or its answers would be used")
    t0 = time.time()
    p = subprocess.Popen(["scripts/llama.sh", alias], stdout=open(log_path, "w"), stderr=subprocess.STDOUT,
                         env={**os.environ, "LLAMA_CTX": str(context)}, start_new_session=True)
    while time.time() - t0 < LOAD_TIMEOUT_S:
        if p.poll() is not None:
            raise RuntimeError(f"llama-server exited with {p.returncode}; see {log_path}")
        try:
            with urllib.request.urlopen(f"{URL}/health", timeout=2) as r:
                if r.status == 200:
                    load_s = time.time() - t0
                    with urllib.request.urlopen(f"{URL}/v1/models", timeout=10) as m:
                        served = json.load(m)["data"][0]["id"]
                    if served != alias:
                        raise RuntimeError(f"port 8080 serves {served}, not {alias}")
                    return p, load_s
        except OSError:
            pass
        time.sleep(0.5)
    stop(p)
    raise RuntimeError(f"not ready after {LOAD_TIMEOUT_S}s; see {log_path}")


def stop(p: subprocess.Popen) -> None:
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGTERM)
        try:
            p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()


def saved_patch_prompt() -> list[dict]:
    """The exact first PATCH prompt of the pool run, rebuilt from its saved state and checked by cache key."""
    from agent import llm, prompts
    from agent.config import CACHE_DIR, RUNS_DIR, RoleConfig
    from agent.localize.focus import Location, focus_context
    from agent.localize.repomap import build_repomap
    from agent.schemas import RunState

    iid = "sympy__sympy-12481"
    d = RUNS_DIR / "pool" / "pool-qwen-k8" / iid
    s = RunState.model_validate_json((d / "state.json").read_text(encoding="utf-8"))
    assert not s.issue.hints_text and s.context and s.plan and s.repro_base
    repo = CACHE_DIR / "repos" / iid
    locs = [Location(file_path=x.split("::")[0], symbol=x.split("::")[1]) for x in s.context.edit_locations]
    missing = [ln for ln in s.context.notes.splitlines() if ln.startswith("DOES NOT EXIST:")]
    facts = "## Verified facts\n" + "\n".join(missing) + "\n\n" if missing else ""
    ctx = focus_context(repo, build_repomap(repo, cache_key=iid), locs, s.context.chunks) + facts
    msgs = [{"role": "system", "content": prompts.PATCH_SYSTEM},
            {"role": "user", "content": prompts.patch_user(s.issue, s.plan, ctx, s.repro_script,
                                                           s.repro_base.failure_summary, "")}]
    from agent import config
    context, thinking = config.LLM_CONTEXT, config.LLM_THINKING
    config.LLM_CONTEXT, config.LLM_THINKING = 0, "default"
    key = llm._cache_key(RoleConfig("http://localhost:11434/v1", "ollama", "qwen2.5-coder:7b"), msgs, 0.2, 8192)[:12]
    config.LLM_CONTEXT, config.LLM_THINKING = context, thinking
    assert key in (d / "events.jsonl").read_text(encoding="utf-8"), "prompt differs from the saved call"
    return msgs


def run_checks(run_id: str, only: set[str], samples: int = 1) -> list[dict]:
    from agent import llm
    from agent.config import RUNS_DIR
    from agent.events import read_events
    from agent.patcher import parse_edits
    from agent.schemas import Plan

    llm.set_run_context(run_id, "smoke")
    out = []

    def check(name, fn):
        if only and name not in only:
            return
        n = len(read_events(run_id))
        t0 = time.time()
        try:
            good, note = fn()
        except llm.LLMError as e:
            good, note = False, f"{type(e).__name__}: {e}"[:300]
        evs = read_events(run_id)[n:]
        calls = [e for e in evs if e["type"] == "llm_call"]
        truncated = sum(c.get("finish_reason") == "length" for c in calls)
        good = good and not truncated
        row = {"check": name, "ok": good, "seconds": round(time.time() - t0, 1), "note": note, "truncated": truncated,
               "calls": [{k: c.get(k) for k in ("tokens_in", "tokens_out", "thinking_tokens", "finish_reason",
                                                "prompt_tps", "output_tps", "latency_s")} for c in calls],
               "events": [e["message"] for e in evs if e.get("message")]}
        print(json.dumps(row), flush=True)
        out.append(row)

    def short(q, want):
        def fn():
            r = llm.complete("coder", [{"role": "user", "content": q}], max_tokens=512)
            return want in r, r.strip()[:80]
        return fn

    check("short 1", short("Reply with exactly: OK", "OK"))
    check("short 2", short("What is 17 + 25? Reply with the number only.", "42"))
    check("short 3", short("Name the Python keyword that defines a function. One word only.", "def"))

    def as_json():
        p = llm.complete_json("planner", [{"role": "user", "content":
            "Issue: `sympy.sqrt(-1)` should return `I` but raises ValueError in sympy/core/power.py. "
            "Produce a fix plan."}], Plan)
        return bool(p.steps and p.search_terms), f"kind={p.kind} steps={len(p.steps)}"
    check("json", as_json)

    def patch():
        r = llm.complete("coder", saved_patch_prompt(), max_tokens=8192)
        (RUNS_DIR / run_id / f"patch_reply_{len(out)}.txt").write_text(r, encoding="utf-8")
        edits = parse_edits(r)
        return bool(edits), f"{len(edits)} edit block(s): {[e.file_path for e in edits]}"
    for i in range(samples):
        check("patch", patch)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("alias", choices=["qwen7b", "ornith9b", "moe35b"])
    ap.add_argument("--context", type=int, required=True)
    ap.add_argument("--thinking", choices=["on", "off", "default"], default="off")
    ap.add_argument("--only", default="", help="comma-separated checks, e.g. patch (does not write results/)")
    ap.add_argument("--samples", type=int, default=1, help="PATCH replies to request")
    ap.add_argument("--probe", action="store_true", help="load, report memory, stop")
    args = ap.parse_args()

    # before agent.config is imported; the environment wins over .env
    os.environ.update({"LLM_CONTEXT": str(args.context), "LLM_THINKING": args.thinking, "LLM_CACHE": "0"})
    for r in ROLES:
        os.environ.update({f"{r}_BASE_URL": f"{URL}/v1", f"{r}_API_KEY": "local", f"{r}_MODEL": args.alias})
    from agent.config import ROOT, RUNS_DIR

    os.chdir(ROOT)
    name = f"{args.alias}-{args.thinking}"
    run_id = f"_s1_{name}_{int(time.time())}"
    (RUNS_DIR / run_id).mkdir(parents=True)
    before = {"gpu_used": gpu_mib()[0], **ram_mib()}
    p, load_s = start(args.alias, args.context, RUNS_DIR / run_id / "server.log")
    res = {"alias": args.alias, "thinking": args.thinking, "context": args.context,
           "n_cpu_moe": os.getenv("LLAMA_NCMOE", "23") if args.alias == "moe35b" else None, "load_s": round(load_s, 1), "before": before}
    try:
        used, free = gpu_mib()
        res["loaded"] = {"gpu_used": used, "gpu_free": free, "model_gpu": used - before["gpu_used"],
                         **ram_mib(), **rss_mib(p.pid)}
        print(json.dumps(res), flush=True)
        if not args.probe:
            res["checks"] = run_checks(run_id, set(filter(None, args.only.split(","))), args.samples)
            used, free = gpu_mib()
            res["after"] = {"gpu_used": used, "gpu_free": free, **ram_mib(), **rss_mib(p.pid)}
            print(json.dumps(res["after"]), flush=True)
            out = ROOT / "results" / "s1" / f"{name}.json"
            if not args.only:
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    finally:
        stop(p)
    return 0 if args.probe or all(c["ok"] for c in res["checks"]) else 1


if __name__ == "__main__":
    sys.exit(main())
