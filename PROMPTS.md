# Phase 4 prompts

Paste one prompt at a time into Claude Code. Start a new session for each. Wait for the report
before moving on.

## S0

> Read CLAUDE.md and docs/DESIGN.md section S0. I replaced CLAUDE.md, PROMPTS.md and docs/DESIGN.md with
> versions that settle the conflicts you reported. First check that each conflict is settled and list any that is
> not. If none blocks S0: create branch `phase4` from `v3-baseline`, fix .gitignore, commit the spec files
> (not docs/PROMPTS-phase3.md), then do step S0. Show me which issues had hints, and tell me where the
> script audit is so I can fill in the marks. Ask me before you push.

**You then:** fill in `results/repro_audit.md` with `right`, `wrong` or `no_failure`.

## S1

> Read CLAUDE.md and docs/DESIGN.md section S1. The two GGUF files are already in ~/models. Do step
> S1, then stop at the GATE. Give me one table for all models: load time, VRAM, RAM, tokens per
> second, truncations. Tell me whether the thinking switch works on ornith9b, and recommend a mode.

**You then:** choose thinking on or off.

## S2

> Read CLAUDE.md and docs/DESIGN.md section S2. Use thinking mode: <on or off>. Build the labelling
> script and its tests. Then run the first eval20 issue for B1 and for B2, and give me the exact
> resumable commands and projected time for the rest. I will start them myself.

When both runs finish:

> The B1 and B2 runs are done. Finish step S2: produce the label tables and stop at the GATE. Tell me
> which label is most common for each model.

## S3

Skipped: `moe35b` failed its final check. Go to D2.

> Read CLAUDE.md and docs/DESIGN.md section S3. Build scripts/replay_patch.py and test both phases on
> one issue with ornith9b. Then give me the commands to generate with all three models and to grade,
> including when to stop and start Docker.

When grading finishes:

> Grading is done. Finish step S3: report the table, apply the fixed decision rule, and stop at the
> GATE.

**You then:** bring the S2 and S3 reports back to the design chat before starting D2.

## D1 to D6

D2 comes before D1, based on the S0 script audit (1 of 14 scripts right). The rest stay in order.

Use this for each step, changing the step id:

> Read CLAUDE.md and docs/DESIGN.md section D1. Do step D1 only, behind its flag, with its tests. Run
> the test described there on dev issues, never on eval20. Report counts for old and new. Then stop.

## If something breaks

> Stop and do not change the design to get around this. Show me the exact error, what you tried, and
> two options with their trade-offs.

---

## Later: training idea (do not start yet)

Start only when S2 shows which state fails most, and D1 to D4 are done.

- Plant small bugs automatically in repos that are NOT in SWE-bench. Each one comes with a known
  location, cause and fix, so labels are free.
- Run PatchPilot's own recorder on them and build examples for ONE state, such as DIAGNOSE.
- Train a small LoRA adapter for that state only, on a rented GPU.
- Test it on dev issues against the same model without the adapter.
- Drop it if the gain is not clear on dev issues.
