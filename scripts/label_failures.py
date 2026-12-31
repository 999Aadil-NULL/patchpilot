"""S2: why did each issue fail? One label per issue, from saved runs. Offline: reads gold data after the runs.

uv run python -m scripts.label_failures p4-b1-qwen7b p4-b2-ornith9b --out results/s2/labels.md

Reads results/<tag>/batch_results.json and runs/<run_id>/. Writes results/<tag>/labels.json per tag and one report.
Nothing under agent/ may import this file (tests/test_labels.py checks).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean as average, median

from agent.config import ROOT, RUNS_DIR
from agent.dataset import get_raw
from agent.schemas import RunState
from scripts.gold_lines import gold_files, missing

# Patches that pass official grading but break behaviour it does not test. Found by reading them; the official count stays.
OFFICIAL_BUT_WRONG = {("p4-b2-ornith9b", "django__django-12184"):
                      "the patch drops the first positional URL argument, and official grading never runs "
                      "tests/urlpatterns_reverse, where existing tests fail"}
LABELS = ("resolved", "wrong_file", "code_not_shown", "not_applied", "wrong_fix")


def clean(a) -> bool:
    return bool(a.diff.strip()) and not a.apply_errors


def label_of(s: RunState, patch: str, prompt: str) -> str:
    if s.oracle and s.oracle.resolved:
        return "resolved"
    if not s.context or not set(gold_files(patch)) & set(s.context.candidate_files):
        return "wrong_file"
    if missing(patch, prompt):
        return "code_not_shown"
    if not any(clean(a) for a in s.attempts):
        return "not_applied"
    return "wrong_fix"


def analyse(row: dict, run: Path, patch: str) -> dict:
    s = RunState.model_validate_json((run / "state.json").read_text(encoding="utf-8")) \
        if (run / "state.json").exists() else None
    out = {"instance_id": row["instance_id"], "wall_s": row["duration_s"], "status": row["status"],
           "failure_reason": row["failure_reason"][:300]}
    if s is None:
        return {**out, "label": "wrong_file", "stopped_before_patch": True}
    # HARNESS_PATCH=steps has two prompts per round; code in either of them was shown
    prompts = [run / "prompts" / f"{name}_1.json" for name in ("patch", "diagnose", "write")]
    messages = [m for p in prompts if p.exists() for m in json.loads(p.read_text(encoding="utf-8"))]
    prompt = "\n".join(m["content"] for m in messages)
    events = [json.loads(ln) for ln in (run / "events.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    calls = [e for e in events if e["type"] == "llm_call"]
    patch_calls = [c for c in calls if c["stage"] in ("patching", "diagnosing") and not c.get("error")]
    graded_n = next((e["attempt"] for e in events if e["stage"] == "oracle" and e["type"] == "start"), None)
    graded = next((a for a in s.attempts if a.n == graded_n), None)
    log = s.oracle.log_tail if s.oracle else ""
    resolved = bool(s.oracle and s.oracle.resolved)
    verified = s.status == "awaiting_review"
    return {**out, "label": label_of(s, patch, prompt), "stopped_before_patch": not messages,
            "script_valid": bool(s.repro_script),
            "agent_verified": s.result_label == "verified" if s.result_label else verified and not s.regression_only,
            "regression_only": s.result_label == "low_confidence" if s.result_label else verified and s.regression_only,
            "rejected_correct": resolved and not verified,
            "accepted_wrong": verified and not resolved,
            "script_passed_wrong": bool(graded and graded.repro and graded.repro.passed and s.oracle and not resolved),
            "attempts": len(s.attempts), "attempts_applied": sum(clean(a) for a in s.attempts),
            "not_shown": [{"file": t.file_path, "kind": t.kind, "lines": len(t.lines)} for t in missing(patch, prompt)]
            if messages else [],
            "patch_prompt_tokens": patch_calls[0]["tokens_in"] if patch_calls else None,
            "llm_calls": len(calls), "cached_calls": sum(bool(c.get("cached")) for c in calls),
            "llm_errors": sum(bool(c.get("error")) for c in calls),
            "cut_off": sum(c.get("finish_reason") == "length" for c in calls),
            "model_s": round(sum(c.get("model_s") or 0 for c in calls)),
            "grading_problem": log.splitlines()[0][:200] if log.startswith(("ORACLE ERROR", "EVAL TIMED OUT",
                                                                            "NO PARSEABLE", "PATCH APPLY")) else ""}


def label_tag(tag: str) -> list[dict]:
    rows = json.loads((ROOT / "results" / tag / "batch_results.json").read_text(encoding="utf-8"))
    out = [analyse(r, RUNS_DIR / r["run_id"], get_raw(r["instance_id"])["patch"]) for r in rows]
    (ROOT / "results" / tag / "labels.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return out


def hold_up(tag: str, resolved: list[str]) -> str:
    """How a count of officially correct patches is written: '4/20 official, 3 hold up' needs the suffix."""
    bad = sum((tag, i) in OFFICIAL_BUT_WRONG for i in resolved)
    return f" official, {len(resolved) - bad} hold up" if bad else ""


def report(got: dict[str, list[dict]], ids: list[str], title: str = "S2: failure labels on eval20") -> str:
    tags = list(got)
    by = {t: {r["instance_id"]: r for r in got[t]} for t in tags}
    n = {t: len(got[t]) for t in tags}

    def total(name: str, key) -> str:
        return f"| {name} | " + " | ".join(f"{sum(bool(key(r)) for r in got[t])}/{n[t]}" for t in tags) + " |"

    def stat(name: str, key: str, unit: str = "", f=average) -> str:
        cells = []
        for t in tags:
            v = [r[key] for r in got[t] if r.get(key) is not None]
            cells.append(f"{f(v):,.0f}{unit}" if v else "-")
        return f"| {name} | " + " | ".join(cells) + " |"

    head = f"| | {' | '.join(tags)} |\n|---|" + "---|" * len(tags)
    count = {t: Counter(r["label"] for r in got[t]) for t in tags}
    lines = [f"# {title}", "",
             f"One label per issue, the first that applies. Counts, not percentages: one issue is {100 / max(1, len(ids)):g} points.",
             "", head,
             *(f"| {'**' + lab + '**' if lab == 'resolved' else lab} | "
               + " | ".join(f"{count[t][lab]}/{n[t]}" + (hold_up(t, [r["instance_id"] for r in got[t] if r["label"] == lab])
                                                      if lab == "resolved" else "") for t in tags) + " |"
               for lab in LABELS),
             "", "Also recorded:", "", head,
             total("Script accepted by our check", lambda r: r.get("script_valid")),
             total("Agent-verified (old rule: script and tests pass)", lambda r: r.get("agent_verified")),
             total("Passed on tests only, no script", lambda r: r.get("regression_only")),
             total("**Our checks rejected a correct patch** \\*", lambda r: r.get("rejected_correct")),
             total("**Our checks accepted a wrong patch**", lambda r: r.get("accepted_wrong")),
             total("- of these, with a script that passed", lambda r: r.get("accepted_wrong") and r["script_passed_wrong"]),
             total("Stopped before PATCH", lambda r: r["stopped_before_patch"]),
             total("Grading found no test results (see notes)", lambda r: r.get("grading_problem")),
             stat("PATCH prompt tokens, mean", "patch_prompt_tokens"),
             stat("Model time per issue, mean", "model_s", " s"),
             stat("Model time per issue, median", "model_s", " s", median),
             stat("Wall time per issue, mean", "wall_s", " s"), "",
             "\\* Only the final attempt of a run is graded, so a correct earlier attempt would not be counted.", "",
             f"| Issue | {' | '.join(tags)} | Wall time |", "|---|" + "---|" * (len(tags) + 1)]
    for i in ids:
        rows = [by[t].get(i) for t in tags]
        cells = ["not run" if r is None else f"**{r['label']}**" if r["label"] == "resolved" else r["label"] for r in rows]
        lines.append(f"| {i} | {' | '.join(cells)} | {' / '.join('-' if r is None else str(r['wall_s']) + ' s' for r in rows)} |")
    notes = [f"- {t}, {r['instance_id']}: " + "; ".join(x for x in (
                 "stopped before PATCH" if r["stopped_before_patch"] else "", r["failure_reason"] if r["status"] not in
                 ("failed", "awaiting_review") or r["stopped_before_patch"] else "", r.get("grading_problem", ""),
                 f"{r['cached_calls']} cached calls, so its time is too low" if r.get("cached_calls") else "") if x)
             for t in tags for r in got[t]]
    notes = [x for x in notes if not x.endswith(": ")]
    notes += [f"- {t}, {i}: resolved officially, but does not hold up: {why}." for (t, i), why in OFFICIAL_BUT_WRONG.items()
              if t in tags]
    return "\n".join(lines + (["", "Notes:", "", *notes] if notes else [])) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tags", nargs="+")
    ap.add_argument("--ids-file", default=str(ROOT / "data" / "eval20.json"))
    ap.add_argument("--out", default="results/s2/labels.md")
    args = ap.parse_args()
    from scripts.run_batch import load_ids

    text = report({t: label_tag(t) for t in args.tags}, load_ids(args.ids_file))
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
