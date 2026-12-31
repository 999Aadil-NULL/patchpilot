"""A1: run mini-SWE-agent on one issue and collect its patch. Runs in mini-SWE-agent's own virtual environment:

    ~/tools/mini-swe-agent/.venv/bin/python scripts/a1/run_agent.py --tasks runs/a1/tasks.json --instance ID \
        --thinking on|off --out runs/a1/NAME

Reads only the tasks file (issue text and image name), never the dataset. Writes OUT/<id>.traj.json (everything the model saw and
wrote), OUT/<id>.patch and, last, OUT/<id>.json. An issue with an <id>.json is done. Exit code 3: the model server or Docker
failed, nothing is recorded and the issue can be run again.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import litellm
import yaml

from minisweagent import __version__
from minisweagent.agents.default import DefaultAgent
from minisweagent.environments.docker import DockerEnvironment
from minisweagent.exceptions import TimeExceeded
from minisweagent.models.litellm_model import LitellmModel

HERE = Path(__file__).resolve().parent
VERSION = "3.1.0"
REPLY_TIMEOUT_S = 600
INFRA = (litellm.exceptions.APIConnectionError, litellm.exceptions.InternalServerError,
         litellm.exceptions.ServiceUnavailableError, subprocess.SubprocessError)


class Agent(DefaultAgent):
    """The default agent. Added: the time of every reply, and the time limit also stops a reply that is being written."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.calls: list[dict] = []

    def query(self) -> dict:
        left = self.config.wall_time_limit_seconds - (time.time() - self._start_time)
        self.model.config.model_kwargs["timeout"] = max(1, min(REPLY_TIMEOUT_S, left))
        t0 = time.time()
        try:
            return super().query()
        except litellm.exceptions.Timeout:
            if left > REPLY_TIMEOUT_S:
                raise
            raise TimeExceeded({"role": "exit", "content": "TimeExceeded",
                                "extra": {"exit_status": "TimeExceeded", "submission": ""}})
        finally:
            self.calls.append({"step": self.n_calls, "s": round(time.time() - t0, 1)})


def in_container(env: DockerEnvironment, script: str, stdin: bytes = b"", timeout: int = 120) -> subprocess.CompletedProcess:
    """Runs our own script in the container and keeps the bytes as they are (line endings matter in a patch)."""
    return subprocess.run(["docker", "exec", "-i", "-w", "/testbed", env.container_id, "bash", "-c", script],
                          input=stdin, capture_output=True, timeout=timeout)


# Every change against the first commit, whatever the agent did with git: files that existed before, and new Python files in a
# package that is not a test directory. Reproduction scripts, patch.txt and the like stay out.
TREE_DIFF = r"""
export GIT_INDEX_FILE=/tmp/a1_index
rm -f $GIT_INDEX_FILE
git read-tree BASE && git add -u . >&2
git ls-files -z --others --exclude-standard | while IFS= read -r -d '' f; do
  case "/$f" in */tests/*|*/testing/*|*/test_*|*/repro*|*/debug*) continue ;; *.py) ;; *) continue ;; esac
  if git cat-file -e "BASE:$(dirname "$f")/__init__.py" 2>/dev/null; then git add -f -- "$f" >&2; fi
done
git -c core.quotepath=off diff --cached --no-color --no-ext-diff --binary BASE
"""
APPLIES = r"""
export GIT_INDEX_FILE=/tmp/a1_check
rm -f $GIT_INDEX_FILE
git read-tree BASE && cat > /tmp/a1_patch && git apply --cached --check /tmp/a1_patch
"""


def collect(env: DockerEnvironment, base: str, submission: str) -> dict:
    """The submitted patch if there is one that applies to the original code, otherwise whatever change exists."""
    p = in_container(env, TREE_DIFF.replace("BASE", base))
    tree = p.stdout.decode("utf-8", errors="replace")
    out = {"tree_diff": tree, "tree_diff_error": p.stderr.decode(errors="replace")[-500:] if p.returncode else ""}
    if submission.strip():
        check = in_container(env, APPLIES.replace("BASE", base), submission.encode())
        if check.returncode == 0:
            return out | {"patch": submission, "patch_from": "submission"}
        out["submission_error"] = check.stderr.decode(errors="replace")[-500:]
    return out | {"patch": tree, "patch_from": "tree" if tree.strip() else "none"}


def usage(messages: list[dict]) -> list[dict]:
    """Token counts of every reply, also of replies with a format error and of summaries."""
    out = []
    for m in messages:
        extra = m.get("extra") or {}
        for resp in (extra.get("response"), ((extra.get("compaction") or {}).get("response") or {}).get("extra", {}).get("response")):
            if isinstance(resp, dict) and resp.get("usage"):
                out.append({"prompt": resp["usage"]["prompt_tokens"], "completion": resp["usage"]["completion_tokens"],
                            "finish": resp["choices"][0].get("finish_reason")})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--instance", required=True)
    ap.add_argument("--thinking", choices=["on", "off"], required=True)
    ap.add_argument("--steps", type=int, default=60, help="step limit: 60 in A1, 250 in A3")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    assert __version__ == VERSION, f"mini-SWE-agent {__version__}, expected {VERSION}"
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    result_file = out / f"{args.instance}.json"
    if result_file.exists():
        print(f"{args.instance}: already done")
        return 0
    task = next(t for t in json.loads(Path(args.tasks).read_text()) if t["instance_id"] == args.instance)
    assert set(task) == {"instance_id", "image", "issue"}

    cfg = yaml.safe_load((HERE / "a1.yaml").read_text())
    agent_cfg, told = cfg["agent"], "at most 60 responses"
    assert agent_cfg["step_limit"] == 60 and agent_cfg["instance_template"].count(told) == 1
    agent_cfg["step_limit"] = args.steps
    agent_cfg["instance_template"] = agent_cfg["instance_template"].replace(told, f"at most {args.steps} responses")
    body = cfg["model"]["model_kwargs"]["extra_body"]
    body["chat_template_kwargs"] = {"enable_thinking": args.thinking == "on"}
    traj = out / f"{args.instance}.traj.json"
    env = None
    try:
        env = DockerEnvironment(**{k: v for k, v in cfg["environment"].items() if k != "environment_class"}, image=task["image"])
        p = in_container(env, "bash -s", (HERE / "hide_history.sh").read_bytes())
        last = p.stdout.decode().strip().splitlines()[-1:] or [""]
        if p.returncode or not last[0].startswith("A1_BASE "):
            print(f"history step failed: {p.stderr.decode()[-500:]}", file=sys.stderr)
            return 3
        base = last[0].split()[1]
        net = subprocess.run(["docker", "inspect", "-f", "{{.HostConfig.NetworkMode}}", env.container_id],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        if net != "none":
            print(f"the container has a network: {net}", file=sys.stderr)
            return 3

        model = LitellmModel(**cfg["model"])
        # Summaries always without thinking: near the limit there is no room left for it.
        model.query_text_kwargs = {"tool_choice": "none",
                                   "extra_body": body | {"chat_template_kwargs": {"enable_thinking": False}}}
        agent = Agent(model, env, output_path=traj, **cfg["agent"])
        t0, error = time.time(), ""
        try:
            info = agent.run(task["issue"])
        except INFRA as e:
            print(f"infrastructure: {type(e).__name__}: {str(e)[:300]}", file=sys.stderr)
            return 3
        except Exception as e:  # noqa: BLE001  the change made so far still counts
            info, error = agent.messages[-1].get("extra", {}), f"{type(e).__name__}: {str(e)[:500]}"
        seconds = time.time() - t0
        got = collect(env, base, info.get("submission") or "")
        tokens = usage(agent.messages)
        actions = [a["command"] for m in agent.messages for a in (m.get("extra") or {}).get("actions") or []]
        result = {
            "instance_id": args.instance, "thinking": args.thinking, "step_limit": args.steps, "exit": info.get("exit_status", ""), "error": error,
            "steps": agent.n_calls, "commands": len(actions), "seconds": round(seconds, 1),
            "model_s": round(sum(c["s"] for c in agent.calls), 1),
            "max_context": max((t["prompt"] + t["completion"] for t in tokens), default=0),
            "completion_tokens": sum(t["completion"] for t in tokens), "cut_replies": sum(t["finish"] == "length" for t in tokens),
            "format_errors": sum((m.get("extra") or {}).get("interrupt_type") == "FormatError" for m in agent.messages),
            "command_timeouts": sum((m.get("extra") or {}).get("returncode") in (124, 137) for m in agent.messages),
            "summaries": agent.context.n_compactions, "patch_from": got["patch_from"],
            "submission_error": got.get("submission_error", ""), "tree_diff_error": got["tree_diff_error"],
            "tree_diff": got["tree_diff"], "calls": agent.calls,
        }
        (out / f"{args.instance}.patch").write_text(got["patch"], encoding="utf-8", newline="")
        result_file.write_text(json.dumps(result, indent=1), encoding="utf-8")
        show = {k: v for k, v in result.items() if k not in ("tree_diff", "calls", "instance_id") and v not in ("", 0)}
        print(f"{args.instance}: {show}")
        return 0
    except (subprocess.SubprocessError, OSError) as e:
        print(f"infrastructure: {type(e).__name__}: {str(e)[:300]}", file=sys.stderr)
        return 3
    finally:
        if env is not None and env.container_id:
            subprocess.run(["docker", "rm", "-f", env.container_id], capture_output=True, timeout=120)
            env.container_id = None


if __name__ == "__main__":
    sys.exit(main())
