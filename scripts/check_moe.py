"""The measurement behind scripts/check_moe.sh. Start that script, not this module: it checks the conditions first.

Generates 2 x 1,500 tokens on the longest dev prompt and records the slowest 3-second speed, WSL swap and the lowest
free Windows RAM. Writes results/s1/moe35b-check.json. No Docker, no grading.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import openai

from scripts.smoke_models import URL, gpu_mib, ram_mib, rss_mib, start, stop

ROOT = Path(__file__).resolve().parent.parent
RESULT = ROOT / "results" / "s1" / "moe35b-check.json"
MIN_TPS = 8.0            # every 3-second window must be above this
MIN_WINDOWS_MB = 1536    # 1.5 GB, while generating
CONTEXT = 32768
REPLIES, TOKENS = 2, 1500
SETTLE_S = 15            # after loading, so that the drop while loading is not counted as generating
SPEED_RE = re.compile(r"tg_3s =\s+([\d.]+)")
WATCH = ("while($true){$o=Get-CimInstance Win32_OperatingSystem; [int]($o.FreePhysicalMemory/1024); "
         "Start-Sleep -Milliseconds 1000}")


def verdict(slowest_tps: float, windows_free_min: int) -> tuple[str, list[str]]:
    why = []
    if slowest_tps <= MIN_TPS:
        why.append(f"slowest 3-second speed {slowest_tps} tokens/s, not above {MIN_TPS}")
    if windows_free_min < MIN_WINDOWS_MB:
        why.append(f"Windows RAM fell to {windows_free_min} MB free, below {MIN_WINDOWS_MB}")
    return ("FAIL" if why else "PASS"), why


class WindowsRam:
    """Free Windows RAM in MB, sampled every second. WSL's own numbers do not show when Windows runs out."""

    def __enter__(self):
        self.samples: list[tuple[float, int]] = []
        self.p = subprocess.Popen(["powershell.exe", "-NoProfile", "-Command", WATCH], stdout=subprocess.PIPE, text=True)
        threading.Thread(target=self._read, daemon=True).start()
        t0 = time.time()
        while not self.samples:
            if time.time() - t0 > 60:
                self.p.kill()
                raise SystemExit("no free-memory reading from Windows within 60 s; nothing was tested")
            time.sleep(0.2)
        return self

    def _read(self):
        for line in self.p.stdout:
            if line.strip().isdigit():
                self.samples.append((time.time(), int(line)))

    def low(self, since: float = 0, until: float = float("inf")) -> int:
        return min(v for t, v in self.samples if since <= t <= until)

    def __exit__(self, *exc):
        self.p.kill()


def longest_prompt() -> dict:
    prompts = [json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "runs/s1_dev/prompts").glob("*.json")]
    return max(prompts, key=lambda d: d["prompt_tokens"])


def measure(alias: str, log: Path) -> dict:
    from agent import llm
    from agent.config import RoleConfig

    prompt = longest_prompt()
    r: dict = {"alias": alias, "verdict": "FAIL", "reasons": [],
               "rule": f"above {MIN_TPS:g} tokens/s in every 3-second window; Windows RAM at least {MIN_WINDOWS_MB} MB "
                       "free while generating", "date": time.strftime("%Y-%m-%d %H:%M"),
               "load_mode": os.environ.get("LLAMA_LOAD"), "n_cpu_moe": os.environ.get("LLAMA_NCMOE"),
               "wsl_total_mb": int(open("/proc/meminfo").readline().split()[1]) // 1024,
               "prompt": prompt["instance_id"], "replies": []}
    server = None
    with WindowsRam() as win:
        r["windows_free_before"], r["wsl_before"] = win.samples[-1][1], ram_mib()
        try:
            t0 = time.time()
            server, load_s = start(alias, CONTEXT, log)
            loaded = time.time()
            r.update(load_s=round(load_s, 1), windows_free_min_loading=win.low(t0, loaded), gpu_free=gpu_mib()[1],
                     rss=rss_mib(server.pid), wsl_loaded=ram_mib())
            print(f"loaded in {load_s:.0f}s; Windows free {win.samples[-1][1]} MB; VRAM free {r['gpu_free']} MB", flush=True)
            time.sleep(SETTLE_S)
            settled = time.time()
            r["windows_free_min_settling"] = win.low(loaded, settled)
            provider = llm.OpenAICompatProvider(RoleConfig(f"{URL}/v1", "local", alias))
            for _ in range(REPLIES):   # __wrapped__: no retries
                t = time.time()
                c = provider.complete.__wrapped__(provider, prompt["messages"], 0.2, TOKENS, thinking="off",
                                                  sampling={"ignore_eos": True, "cache_prompt": False})
                r["replies"].append({"tokens_in": c.tokens_in, "tokens_out": c.tokens_out,
                                     "output_tps": round(c.output_tps, 1), "model_s": round(c.model_s, 1),
                                     "clock_s": round(time.time() - t, 1)})
                print(f"  {r['replies'][-1]}; Windows free {win.samples[-1][1]} MB", flush=True)
            r["windows_free_min_generating"] = win.low(settled)
            r["windows_free_samples"] = [v for _, v in win.samples]   # one per second, whole run
            r["wsl_after"] = ram_mib()
        except (RuntimeError, openai.OpenAIError) as e:
            r["reasons"] = [f"did not finish: {type(e).__name__}: {str(e)[:300]}"]
            return r
        finally:
            if server is not None:
                stop(server)
    speeds = [float(x) for x in SPEED_RE.findall(log.read_text(encoding="utf-8", errors="replace"))]
    if not speeds:
        raise SystemExit(f"no 3-second speeds in {log}; cannot judge")
    r["speed_3s"] = {"n": len(speeds), "min": min(speeds), "max": max(speeds)}
    r["wsl_swap_traffic_mb"] = sum(r["wsl_after"][k] - r["wsl_before"][k] for k in ("swap_in_total", "swap_out_total"))
    r["verdict"], r["reasons"] = verdict(min(speeds), r["windows_free_min_generating"])
    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rehearse", metavar="ALIAS", help="measure a small model instead; saves nothing")
    args = ap.parse_args()
    os.chdir(ROOT)
    log = ROOT / "runs" / "s1_dev" / f"check_{args.rehearse or 'moe35b'}.log"
    if not args.rehearse:   # a check that kills the machine must still count as used
        RESULT.write_text(json.dumps({"alias": "moe35b", "verdict": "STARTED"}) + "\n", encoding="utf-8")
    try:
        r = measure(args.rehearse or "moe35b", log)
    except SystemExit:      # nothing could be measured: the one try is not used up
        if not args.rehearse:
            RESULT.unlink(missing_ok=True)
        raise
    if not args.rehearse:
        RESULT.write_text(json.dumps(r, indent=1) + "\n", encoding="utf-8")
    if "speed_3s" in r:
        print(f"slowest 3-second speed: {r['speed_3s']['min']} tokens/s ({r['speed_3s']['n']} windows)\n"
              f"Windows RAM free, lowest: {r['windows_free_min_generating']} MB generating, "
              f"{r['windows_free_min_loading']} MB loading, {r['windows_free_min_settling']} MB in the "
              f"{SETTLE_S} s after loading\n"
              f"WSL swap traffic: {r['wsl_swap_traffic_mb']} MB")
    print(("REHEARSAL, not a result: " if args.rehearse else "") + r["verdict"], *r["reasons"], sep="\n  ")
    return 0 if r["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
