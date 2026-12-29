"""T1: candidate pool — K patches per instance in ONE attempt, no reflection, no selection, no oracle.

uv run python -m scripts.gen_pool --eval data/eval20.json --k 8 --tag pool-qwen-k8
uv run python -m scripts.gen_pool ... --limit 2                 # first 2 ids only
uv run python -m scripts.gen_pool ... --grade --prune-images    # grade each instance right after it, then
                                                                # remove its image (saves disk)
uv run python -m scripts.gen_pool --instance <id> --k 8 --tag <tag>   # one instance in-process (used by the driver)

Per instance: PLAN → LOCALIZE → REPRODUCE once (Phase 2 code, HARNESS_LINT and HARNESS_FOCUS on), then K
candidates from the same PATCH prompt: sample 0 at temperature 0.2, the rest at 0.8, sample_idx = i. Each
candidate: reset → apply → lint (one repair) → repro → regression (only if repro passes or regression-only).

Writes runs/pool/<tag>/<instance>/candidates/<i>.diff and pool.json (agent-visible results only; pool.json
is written last, so resuming skips instances that have one). Each instance runs in its own subprocess:
an OOM kill or hang costs one instance, not the batch.

This script never reads grades. With --grade it starts grade_pool.py for the instance as a subprocess.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
import traceback
from pathlib import Path

from agent import config, llm, prompts
from agent.config import ROOT, RUNS_DIR
from agent.events import emit
from agent.orchestrator import Orchestrator
from agent.schemas import Candidate, CandidatePool
from agent.select import normalize_diff

POOL_ROOT = RUNS_DIR / "pool"
TEMP_FIRST = 0.2
TEMP_REST = 0.8
INSTANCE_TIMEOUT_S = 150 * 60
SERVICE_WAIT_S = 30 * 60


def pool_dir(tag: str, iid: str) -> Path:
    return POOL_ROOT / tag / iid


def diff_lines(diff: str) -> int:
    return sum(1 for ln in diff.splitlines()
               if ln[:1] in ("+", "-") and not ln.startswith(("+++", "---")))


def diff_hash(diff: str) -> str:
    return hashlib.sha256(normalize_diff(diff).encode()).hexdigest()[:16] if diff.strip() else ""


class PoolOrchestrator(Orchestrator):
    """Phase 2 orchestrator up to the PATCH prompt, then K independent candidates instead of the attempt loop."""

    def __init__(self, instance_id: str, tag: str, k: int):
        super().__init__(instance_id, run_id=f"pool/{tag}/{instance_id}")
        self.tag, self.k = tag, k
        self.dir = pool_dir(tag, instance_id)

    def run_pool(self) -> CandidatePool:
        llm.reset_usage()
        t0 = time.time()
        pool = CandidatePool(instance_id=self.issue.instance_id, tag=self.tag, k=self.k)
        emit(self.run_id, "run", "start", instance_id=self.issue.instance_id, repo=self.issue.repo, k=self.k)
        try:
            plan = self._prepare()
            pool.setup_s = round(time.time() - t0, 1)
            self._generate(plan, pool)
        except Exception as e:  # record and move on; the driver decides about retries
            pool.error = f"{type(e).__name__}: {e}"[:1000]
            emit(self.run_id, self.state.status, "error", error=pool.error, traceback=traceback.format_exc()[-4000:])
        finally:
            if self.sb is not None:
                self.sb.stop()
            u = llm.get_usage()
            pool.repro_valid = bool(self.state.repro_script)
            pool.verification_mode = "repro+regression" if pool.repro_valid else "regression_only"
            self.state.verification_mode = pool.verification_mode
            if self.state.context is not None:
                pool.candidate_files = self.state.context.candidate_files
                pool.edit_locations = self.state.context.edit_locations
            pool.tokens_in, pool.tokens_out = u.tokens_in, u.tokens_out
            pool.llm_calls, pool.llm_cached_calls = u.calls, u.cached_calls
            pool.wall_s = round(time.time() - t0, 1)
            pool.run_config = {**self.state.run_config, "pool_k": self.k, "temperatures": [TEMP_FIRST, TEMP_REST]}
            self._save()
            (self.dir / "pool.json").write_text(pool.model_dump_json(indent=1), encoding="utf-8")
            emit(self.run_id, "run", "end", error=pool.error, n_candidates=len(pool.candidates),
                 tokens_in=pool.tokens_in, tokens_out=pool.tokens_out, wall_s=pool.wall_s)
        return pool

    def _generate(self, plan, pool: CandidatePool) -> None:
        assert self.sb is not None
        repro_summary = self.state.repro_base.failure_summary if self.state.repro_base else ""
        messages = [  # identical to the Phase 2 first-attempt PATCH prompt
            {"role": "system", "content": prompts.patch_system(config.HARNESS_EDIT_FORMAT)},
            {"role": "user", "content": prompts.patch_user(self.issue, plan, self.patch_context,
                                                           self.state.repro_script, repro_summary, self._history(),
                                                           config.HARNESS_EDIT_FORMAT)},
        ]
        cdir = self.dir / "candidates"
        cdir.mkdir(parents=True, exist_ok=True)
        for i in range(self.k):
            t = time.time()
            temperature = TEMP_FIRST if i == 0 else TEMP_REST
            att, s = self._candidate(i, i + 1, messages, temperature=temperature)
            self.state.attempts.append(att)
            applied = bool(s["clean_apply"]) and bool(att.diff.strip())
            (cdir / f"{i}.diff").write_text(att.diff, encoding="utf-8")
            pool.candidates.append(Candidate(
                index=i, sample_idx=i, temperature=temperature, applied=applied,
                lint_ok=s["lint_clean"] if applied else None,
                repro_pass=s["repro_passed"], regression_ok=s["regression_passed"],
                new_failures=s["new_failures"], regression_files=att.regression_files,
                apply_errors=s["apply_errors"], diff_path=f"candidates/{i}.diff",
                diff_lines=diff_lines(att.diff), diff_hash=diff_hash(att.diff), seconds=round(time.time() - t, 1)))
            self._save()
        self.sb.reset()


def run_child(iid: str, tag: str, k: int) -> int:
    """In-process run of one instance with the T1 flags."""
    config.HARNESS_LINT = True
    config.HARNESS_FOCUS = True
    config.HARNESS_SBFL = False
    config.HARNESS_SAMPLES = k
    pool = PoolOrchestrator(iid, tag, k).run_pool()
    print(summary_line(pool), flush=True)
    return 0 if not pool.error else 1


def summary_line(pool: CandidatePool) -> str:
    c = pool.candidates
    uniq = len({x.diff_hash for x in c if x.applied})
    return (f"applied {sum(x.applied for x in c)}/{pool.k}  repro_pass {sum(bool(x.repro_pass) for x in c)}  "
            f"regression_ok {sum(bool(x.regression_ok) for x in c)}  unique {uniq}  "
            f"repro {'valid' if pool.repro_valid else 'none'}  setup {pool.setup_s:.0f}s  wall {pool.wall_s:.0f}s  "
            f"tokens {pool.tokens_in + pool.tokens_out:,}" + (f"  ERROR {pool.error[:200]}" if pool.error else ""))


def cleanup_containers(run_id: str) -> None:
    import docker

    client = docker.from_env(timeout=60)
    for c in client.containers.list(all=True, filters={"label": f"run_id={run_id}"}):
        c.remove(force=True)


def services_up() -> str:
    """'' when Docker and the coder endpoint answer, else what is down."""
    import urllib.request

    import docker

    down = []
    try:
        docker.from_env(timeout=20).ping()
    except Exception as e:
        down.append(f"docker ({type(e).__name__})")
    try:
        cfg = config.role_config("coder")
        req = urllib.request.Request(cfg.base_url.rstrip("/") + "/models",
                                     headers={"Authorization": f"Bearer {cfg.api_key}"})
        urllib.request.urlopen(req, timeout=20).close()
    except Exception as e:
        down.append(f"coder endpoint ({type(e).__name__})")
    return ", ".join(down)


def wait_for_services(max_wait_s: float = SERVICE_WAIT_S) -> None:
    """Docker Desktop can restart itself (auto-update); wait instead of failing every remaining instance."""
    t0 = time.time()
    down = services_up()
    while down and time.time() - t0 < max_wait_s:
        print(f"    waiting for: {down}", flush=True)
        time.sleep(30)
        down = services_up()
    if down:
        print(f"    still down after {max_wait_s / 60:.0f} min: {down}; running anyway", flush=True)


def run_instance(iid: str, tag: str, k: int, timeout_s: float) -> CandidatePool:
    d = pool_dir(tag, iid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "pool.json").unlink(missing_ok=True)
    note = ""
    with open(d / "stdout.log", "w") as log:
        p = subprocess.Popen([sys.executable, "-m", "scripts.gen_pool", "--instance", iid, "--k", str(k),
                              "--tag", tag], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            rc = p.wait(timeout=timeout_s)
            if rc < 0:
                note = f"process killed by signal {-rc}"
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            note = f"timed out after {int(timeout_s)}s"
    cleanup_containers(f"pool/{tag}/{iid}")
    pj = d / "pool.json"
    if pj.exists():
        return CandidatePool.model_validate_json(pj.read_text(encoding="utf-8"))
    # the child died before writing pool.json: record that, so resuming does not loop on this instance
    pool = CandidatePool(instance_id=iid, tag=tag, k=k, error=note or "child exited without pool.json")
    pj.write_text(pool.model_dump_json(indent=1), encoding="utf-8")
    return pool


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", default="data/eval20.json")
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--instance", default="", help="run one instance in-process (driver internal)")
    ap.add_argument("--only", default="", help="comma-separated subset of the eval ids")
    ap.add_argument("--limit", type=int, default=0, help="only the first N eval ids")
    ap.add_argument("--retry-errors", action="store_true", help="rerun instances whose pool.json has an error")
    ap.add_argument("--grade", action="store_true", help="run grade_pool.py for each instance after generating it")
    ap.add_argument("--prune-images", action="store_true",
                    help="remove the instance image when done (only together with --grade: grading needs it)")
    ap.add_argument("--timeout-min", type=float, default=INSTANCE_TIMEOUT_S / 60)
    args = ap.parse_args()

    if args.instance:
        return run_child(args.instance, args.tag, args.k)

    ids = json.loads((ROOT / args.eval).read_text())["ids"]
    if args.only:
        ids = [i for i in ids if i in set(args.only.split(","))]
    if args.limit:
        ids = ids[:args.limit]
    if args.prune_images and not args.grade:
        print("note: --prune-images without --grade keeps images; run grade_pool.py --prune-images after grading")
    t_start = time.time()
    for n, iid in enumerate(ids, 1):
        pj = pool_dir(args.tag, iid) / "pool.json"
        existing = CandidatePool.model_validate_json(pj.read_text()) if pj.exists() else None
        if existing is not None and not (args.retry_errors and existing.error):
            print(f"[{n}/{len(ids)}] {iid}: done already  {summary_line(existing)}", flush=True)
        else:
            print(f"[{n}/{len(ids)}] {iid} ...  ({time.strftime('%H:%M:%S')})", flush=True)
            wait_for_services()
            pool = run_instance(iid, args.tag, args.k, args.timeout_min * 60)
            print(f"    {summary_line(pool)}", flush=True)
        if args.grade:
            cmd = [sys.executable, "-m", "scripts.grade_pool", "--tag", args.tag, "--only", iid]
            if args.prune_images:
                cmd.append("--prune-images")
            rc = subprocess.run(cmd, cwd=ROOT).returncode
            if rc:
                print(f"    grade_pool exited {rc}", flush=True)
    print(f"done: {len(ids)} instances in {(time.time() - t_start) / 60:.0f} min", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
