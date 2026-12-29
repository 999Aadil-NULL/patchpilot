"""S1 and S1b: one reply per model setup on the same dev PATCH prompts. Format only: nothing is graded.

uv run python -m scripts.compare_patch A          # starts and stops its own llama-server; no Docker needed
uv run python -m scripts.compare_patch --report   # results/s1/dev_compare.md (S1) and dev_compare_s1b.md

Prompts: runs/s1_dev/prompts (scripts/build_patch_prompts.py). Replies: runs/s1_dev/replies/<setup>/. Resumable.
"usable" = edits parsed (text blocks or edit_file calls), the reply was not cut off, every edit applies to the repo and the files compile.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
import time
from pathlib import Path

import openai

from scripts.smoke_models import URL, gpu_mib, ram_mib, start, stop

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "runs" / "s1_dev"
ORNITH = {"temperature": 0.6, "top_p": 0.95, "top_k": 20}
SETUPS = {
    "A": dict(alias="ornith9b", context=49152, thinking="on", think_tokens=6144, sampling=ORNITH),
    "B": dict(alias="ornith9b", context=49152, thinking="on", think_tokens=12288, sampling=ORNITH),
    "C": dict(alias="ornith9b", context=49152, thinking="off", think_tokens=6144, sampling=ORNITH),
    "D": dict(alias="qwen7b", context=32768, thinking="default", think_tokens=6144, sampling={}),
    "T": dict(alias="ornith9b", context=49152, thinking="off", think_tokens=6144, sampling=ORNITH, format="tool"),
    "E": dict(alias="moe35b", context=32768, thinking="off", think_tokens=6144, sampling={}),
}
S1_SETUPS, S1B_SETUPS = ("A", "B", "C", "D"), ("C", "T", "D")
TOOL_MARGIN = 2          # S1b rule, fixed before the runs: `tool` needs at least this many more usable edits than `text`
ANSWER_TOKENS = 8192     # what the pipeline asks for on a PATCH call
CALLER_TEMPERATURE = 0.2
PAUSE_S = 5              # clock time beyond model time that counts as a machine pause
TOOL_RE = re.compile(r"<tool_call>.*?(?:</tool_call>|\Z)|<function[= ].*?(?:</function>|\Z)|```(?:bash|sh|shell)\n.*?```", re.S)


class HostRepo:
    """Read-only view of a host repo copy; writes stay in memory."""

    def __init__(self, root: Path):
        self.root, self.changed = root, {}

    def read_file(self, path: str) -> str:
        return self.changed.get(path) or (self.root / path).read_text(encoding="utf-8")

    def write_file(self, path: str, content: str) -> None:
        self.changed[path] = content


def judge(text: str, finish: str, repo: Path, calls: list[dict] | None = None) -> dict:
    """Is this a usable edit, and if not, what is it? `calls` is set only when the edit_file tool was offered."""
    from agent.edit_tool import to_edits
    from agent.patcher import apply_edits, parse_edits

    if calls is None:
        edits, bad, tools = parse_edits(text), [], TOOL_RE.findall(text)
    else:
        edits, bad, tools = to_edits(calls, finish == "length")
        tools += TOOL_RE.findall(text)
    out = {"n_edits": len(edits), "files": sorted({e.file_path for e in edits}), "tool_calls": tools, "problem": ""}
    if finish == "length":
        out["problem"] = "cut off"
    elif bad:
        out["problem"] = "bad edit_file call: " + bad[0][:200]
    elif not edits:
        out["problem"] = ("tool call" if tools else "malformed edit block" if "<<<<<<" in text
                          else "empty" if not text.strip() else "no edit, prose only")
    else:
        store = HostRepo(repo)
        errors = apply_edits(store, edits)
        if errors:
            out["problem"] = "does not apply: " + errors[0][:200]
        else:
            for path, src in store.changed.items():
                try:
                    if path.endswith(".py"):
                        ast.parse(src)
                except SyntaxError as e:
                    out["problem"] = f"does not compile: {path}:{e.lineno} {e.msg}"
    out["usable"] = not out["problem"]
    return out


def swap_traffic(before: dict) -> int:
    now = ram_mib()
    return sum(now[k] - before[k] for k in ("swap_in_total", "swap_out_total"))


def run(name: str) -> int:
    s = SETUPS[name]
    os.environ.update({"LLM_CONTEXT": str(s["context"]), "LLM_THINK_TOKENS": str(s["think_tokens"]),
                       "LLM_THINKING": s["thinking"]})
    from agent import edit_tool, llm, prompts
    from agent.config import CACHE_DIR, RoleConfig

    files = sorted((BASE / "prompts").glob("*.json"))
    out = BASE / "replies" / name
    out.mkdir(parents=True, exist_ok=True)
    todo = [p for p in files if not (out / p.name).exists()]
    print(f"{name}: {s}  {len(todo)} of {len(files)} to run", flush=True)
    if not todo:
        return 0
    before = ram_mib()
    server, load_s = start(s["alias"], s["context"], out / "server.log")
    used, free = gpu_mib()
    print(f"  loaded in {load_s:.0f}s, VRAM free {free} MiB", flush=True)
    provider = llm.OpenAICompatProvider(RoleConfig(f"{URL}/v1", "local", s["alias"]))
    sampling = dict(s["sampling"])
    temperature = sampling.pop("temperature", CALLER_TEMPERATURE)
    try:
        for i, p in enumerate(todo):
            d = json.loads(p.read_text(encoding="utf-8"))
            tools = {}
            if s.get("format") == "tool":   # the same prompt, with only the format instructions exchanged
                assert d["messages"][0]["content"] == prompts.PATCH_SYSTEM
                d["messages"][0]["content"] = prompts.patch_system("tool")
                tools = {"tools": edit_tool.TOOLS}
            n = provider.count_prompt(d["messages"], s["thinking"], **tools)
            # one reply, no retry: the first answer is what is being compared
            budget, mode = llm.plan_budget(n, ANSWER_TOKENS, s["thinking"] if s["alias"] != "qwen7b" else "off")
            r0 = ram_mib()
            t0 = time.time()
            error = ""
            try:   # __wrapped__: without the client's retries
                c = provider.complete.__wrapped__(provider, d["messages"], temperature, budget, sampling=sampling,
                                                  thinking=mode if s["alias"] != "qwen7b" else "default", **tools)
            except openai.InternalServerError as e:   # llama-server could not parse the model's tool call
                error = f"server error: {str(e)[:300]}"
                c = llm.Completion("", n, 0, "error", model_s=time.time() - t0, output_tps=0.0)
            clock = time.time() - t0
            think = provider.count_text(c.thinking) if c.thinking else 0
            row = {"setup": name, "instance_id": d["instance_id"], "tokens_in": c.tokens_in, "tokens_out": c.tokens_out,
                   "thinking_tokens": think, "finish_reason": c.finish_reason, "mode_sent": mode,
                   # the server cuts thinking at its budget, so reaching it means it did not end by itself
                   "thinking_ended": think < s["think_tokens"] - 8 if c.thinking else None,
                   "model_s": round(c.model_s, 1), "pause_s": round(max(0.0, clock - c.model_s), 1),
                   "output_tps": round(c.output_tps, 1), "swap_traffic_mib": swap_traffic(r0),
                   **judge(c.text, c.finish_reason, CACHE_DIR / "repos" / d["instance_id"],
                           c.tool_calls if tools else None)}
            if error:
                row.update(problem=error, usable=False)
            if tools:
                (out / f"{d['instance_id']}.calls").write_text(json.dumps(c.tool_calls, indent=1), encoding="utf-8")
            (out / f"{d['instance_id']}.txt").write_text(c.text, encoding="utf-8")
            (out / f"{d['instance_id']}.thinking.txt").write_text(c.thinking, encoding="utf-8")
            (out / p.name).write_text(json.dumps(row, indent=1), encoding="utf-8")
            print(f"  {d['instance_id']}: {'usable' if row['usable'] else row['problem']}; think {think} "
                  f"ended={row['thinking_ended']}; out {c.tokens_out}; model {row['model_s']}s @ {row['output_tps']} t/s"
                  f"{'; PAUSE ' + str(row['pause_s']) + 's' if row['pause_s'] > PAUSE_S else ''}", flush=True)
            if i == 0:
                print(f"  projected for the other {len(todo) - 1}: {row['model_s'] * (len(todo) - 1) / 60:.1f} min of model "
                      "time", flush=True)
        after = ram_mib()
        (out / "server.json").write_text(json.dumps({"load_s": round(load_s, 1), "gpu_used": used, "gpu_free": free,
                                                     "ram_before": before, "ram_after": after}), encoding="utf-8")
    finally:
        stop(server)
    return 0


def saved(name: str) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((BASE / "replies" / name).glob("*__*.json"))]


def short(problem: str) -> str:
    return problem.split(":")[0] if problem else "usable"


def label(name: str) -> str:
    s = SETUPS[name]
    return f"{name}: {s['alias']}" + (" tool" if s.get("format") == "tool" else "")


def per_prompt(setups, ids: set[str]) -> list[str]:
    """One row per issue, one column per setup: do the same prompts fail everywhere?"""
    got = {n: {r["instance_id"]: r for r in saved(n) if r["instance_id"] in ids} for n in setups}
    names = [n for n in setups if got[n]]
    ids = sorted({i for n in names for i in got[n]})
    out = [f"| Issue | {' | '.join(label(n) for n in names)} | Usable |",
           "|---|" + "---|" * (len(names) + 1)]
    for i in ids:
        rows = [got[n].get(i) for n in names]
        cells = ["not run" if r is None else f"**{short('')}**" if r["usable"] else short(r["problem"]) for r in rows]
        out.append(f"| {i} | {' | '.join(cells)} | {sum(bool(r and r['usable']) for r in rows)}/{sum(r is not None for r in rows)} |")
    return out


def rule() -> str:
    text, tool = ({r["instance_id"]: r["usable"] for r in saved(n)} for n in ("C", "T"))
    if set(text) != set(tool):
        return "Rule not applied: `text` and `tool` do not cover the same prompts yet."
    a, b = sum(text.values()), sum(tool.values())
    return (f"Rule (fixed before the runs): ornith9b uses `tool` only with at least {TOOL_MARGIN} more usable edits than "
            f"`text`. text {a}/{len(text)}, tool {b}/{len(tool)}: use **{'tool' if b - a >= TOOL_MARGIN else 'text'}**.")


def report(step: str, setups, ids: set[str]) -> str:
    lines = [f"# {step}: one PATCH reply per setup on {len(ids)} dev issues", "",
             "Format check only; no patch was graded. Times are model time, not clock time.", "",
             "| Setup | Usable edits | Thinking ended by itself | Output tokens (mean) | Model time (mean) | Pauses |",
             "|---|---|---|---|---|---|"]
    detail = ["", "| Setup | Issue | Usable | What it wrote instead | Thinking tokens | Ended | Output tokens | Model s | Pause s |",
              "|---|---|---|---|---|---|---|---|---|"]
    for name in setups:
        s = SETUPS[name]
        rows = [r for r in saved(name) if r["instance_id"] in ids]
        if not rows:
            continue
        title = f"{label(name)}, thinking {s['thinking']}" + (f" {s['think_tokens']}" if s["thinking"] == "on" else "")
        n = len(rows)
        ended = [r["thinking_ended"] for r in rows if r["thinking_ended"] is not None]
        pauses = [r["pause_s"] for r in rows if r["pause_s"] > PAUSE_S]
        lines.append(f"| {title} | {sum(r['usable'] for r in rows)}/{n} | {f'{sum(ended)}/{len(ended)}' if ended else '-'} | "
                     f"{sum(r['tokens_out'] for r in rows) / n:.0f} | {sum(r['model_s'] for r in rows) / n:.0f} s | "
                     f"{f'{len(pauses)} ({sum(pauses):.0f} s)' if pauses else 'none'} |")
        for r in rows:
            e = {True: "yes", False: "no", None: "-"}[r["thinking_ended"]]
            detail.append(f"| {name} | {r['instance_id']} | {'yes' if r['usable'] else 'no'} | {short(r['problem']) if r['problem'] else '-'} | "
                          f"{r['thinking_tokens']} | {e} | {r['tokens_out']} | {r['model_s']} | {r['pause_s']} |")
    return "\n".join(lines + ["", *per_prompt(setups, ids)] + detail) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("setup", nargs="?", choices=list(SETUPS))
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    os.chdir(ROOT)
    if args.report:
        from scripts.build_patch_prompts import SIZE, pick_ids
        ids = pick_ids()
        res = ROOT / "results" / "s1"
        res.mkdir(parents=True, exist_ok=True)
        (res / "dev_compare.md").write_text(report("S1", S1_SETUPS, set(ids[:SIZE])), encoding="utf-8")
        text = report("S1b", S1B_SETUPS, set(ids)) + "\n" + rule() + "\n"
        (res / "dev_compare_s1b.md").write_text(text, encoding="utf-8")
        print(text)
        return 0
    if not args.setup:
        ap.error("give a setup or --report")
    return run(args.setup)


if __name__ == "__main__":
    sys.exit(main())
