"""uv run python -m scripts.run_one --instance <id> [--run-id <id>] [--stop-after reproduce]"""
import argparse
import sys

from rich.console import Console
from rich.table import Table

from agent.orchestrator import run


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--instance", required=True)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--stop-after", choices=["reproduce"], default="", help="no patch and no grading")
    args = ap.parse_args()

    con = Console()
    con.print(f"[bold]PatchPilot[/] → {args.instance}")
    st = run(args.instance, args.run_id, args.stop_after)

    t = Table(title=f"run {st.run_id}", show_header=False)
    t.add_row("status", st.status)
    if st.failure_reason:
        t.add_row("failure_reason", st.failure_reason[:300])
    t.add_row("candidate files", ", ".join(st.context.candidate_files) if st.context else "-")
    t.add_row("repro", st.repro_grade or ("valid" if st.repro_script else
                                          "valid, only a hint" if st.hint_script else "none (regression-only)"))
    for a in st.attempts:
        t.add_row(f"attempt {a.n}",
                  f"edits={len(a.edits)} apply_errors={len(a.apply_errors)} "
                  f"repro={'-' if a.repro is None else a.repro.passed} "
                  f"regression={'-' if a.regression is None else a.regression.passed} {a.regression_files}"
                  + (f" left out: {'; '.join(a.dropped_tests)}" if a.dropped_tests else ""))
    passed = st.result_label or ("PASS (regression only)" if st.regression_only else "PASS")
    t.add_row("agent verification", passed if st.status in ("awaiting_review", "approved") else "FAIL")
    t.add_row("official grading", "-" if st.oracle is None else ("RESOLVED" if st.oracle.resolved else "NOT RESOLVED"))
    t.add_row("tokens", f"in={st.tokens_in} out={st.tokens_out}")
    con.print(t)
    final = next((a.diff for a in st.attempts if a.n == st.final_attempt), "") if st.final_attempt else \
        (st.attempts[-1].diff if st.attempts else "")
    if final:
        con.print("[bold]final diff:[/]")
        con.print(final, markup=False, highlight=False)
    con.print(f"events: runs/{st.run_id}/events.jsonl")
    return 0 if st.status == "awaiting_review" or st.stopped_after else 1


if __name__ == "__main__":
    sys.exit(main())
