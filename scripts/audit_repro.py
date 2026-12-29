"""S0: collect reproduction scripts for a human to judge → results/repro_audit.md

uv run python -m scripts.audit_repro

One entry per issue, taken from its newest saved run (batch, single run or pool). It shows the final
script: the accepted one, or the last rejected try if none was accepted. Fill in `mark:` with
right | wrong | no_failure. Rerunning keeps marks whose script has not changed.

Offline; reads only what the agent itself saw. Oracle results are left out so they cannot sway the marks.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from agent.config import ROOT, RUNS_DIR

OUT = ROOT / "results" / "repro_audit.md"
ISSUE_CHARS = 300
OUTPUT_LINES = 15
_ENTRY_RE = re.compile(r"^## (\S+)$.*?^script id: (\w+)$.*?^mark:[ \t]*(.*?)[ \t]*$", re.M | re.S)

HEADER = """# Reproduction script audit

Fill in each `mark:` line with one of:

- `right`: the script fails because of the bug in the issue, and a correct fix would make it pass
- `wrong`: it fails for another reason, or it expects something the issue does not ask for
- `no_failure`: it does not fail on the unpatched code

One entry per issue, from its newest saved run. "accepted" means our own check counted the script as
valid; it does not mean the script is right. Regenerate with `uv run python -m scripts.audit_repro`
(marks are kept while the script is unchanged).
"""


def last_lines(text: str, n: int = OUTPUT_LINES) -> str:
    return "\n".join(text.rstrip().splitlines()[-n:])


def script_id(script: str) -> str:
    return hashlib.sha256(script.encode()).hexdigest()[:12]


def load_run(state_path: Path) -> dict | None:
    """The run's final script and its output on the unpatched code. None if it never got that far."""
    s = json.loads(state_path.read_text(encoding="utf-8"))
    ev_path = state_path.with_name("events.jsonl")
    events = [json.loads(ln) for ln in ev_path.read_text(encoding="utf-8").splitlines()] if ev_path.exists() else []
    run = {"id": s["issue"]["instance_id"], "issue": s["issue"]["problem_statement"].replace("\r\n", "\n"),
           "run": state_path.parent.relative_to(RUNS_DIR).as_posix() if state_path.is_relative_to(RUNS_DIR)
           else state_path.parent.name,
           "started": events[0]["ts"] if events else 0.0}
    if s.get("repro_script") and s.get("repro_base"):
        ex = s["repro_base"]["exec"]
        out = "\n".join(x.rstrip() for x in (ex["stdout"], ex["stderr"]) if x.strip())
        return {**run, "script": s["repro_script"], "output": last_lines(out),
                "status": f"accepted (exit {ex['exit_code']})"}
    tries = [e for e in events if e.get("try_n")]
    if not tries:
        return None
    t = tries[-1]
    return {**run, "script": t["script"], "output": last_lines(t.get("output_tail") or ""),
            "status": f"rejected after {len(tries)} tries (exit {t['exit_code']}): {t['reason']}"}


def newest_per_issue(runs: list[dict]) -> list[dict]:
    best: dict[str, dict] = {}
    for r in sorted(runs, key=lambda r: r["started"]):
        best[r["id"]] = r
    return [best[i] for i in sorted(best)]


def existing_marks(text: str) -> dict[tuple[str, str], str]:
    return {(m.group(1), m.group(2)): m.group(3) for m in _ENTRY_RE.finditer(text) if m.group(3)}


def render(entries: list[dict], marks: dict[tuple[str, str], str]) -> str:
    parts = [HEADER]
    for e in entries:
        sid = script_id(e["script"])
        mark = marks.get((e["id"], sid), "")
        parts.append(
            f"## {e['id']}\n\nrun: {e['run']}\nscript id: {sid}\nour check: {e['status']}\n\n"
            f"Issue (first {ISSUE_CHARS} characters):\n\n~~~~text\n{e['issue'][:ISSUE_CHARS].rstrip()}\n~~~~\n\n"
            f"Script:\n\n~~~~python\n{e['script'].rstrip()}\n~~~~\n\n"
            f"Output on the unpatched code (last {OUTPUT_LINES} lines):\n\n~~~~text\n"
            f"{e['output'] or '(no output saved)'}\n~~~~\n\nmark:{' ' + mark if mark else ''}\n")
    return "\n".join(parts)


def main() -> int:
    runs = [r for r in map(load_run, sorted(RUNS_DIR.rglob("state.json"))) if r]
    entries = newest_per_issue(runs)
    marks = existing_marks(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    text = render(entries, marks)
    OUT.write_text(text, encoding="utf-8")
    kept = len(existing_marks(text))
    accepted = sum(e["status"].startswith("accepted") for e in entries)
    print(f"{len(entries)} scripts ({accepted} accepted, {len(entries) - accepted} rejected) from {len(runs)} runs "
          f"-> {OUT.relative_to(ROOT)}; {kept} marked, {len(entries) - kept} to mark")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
