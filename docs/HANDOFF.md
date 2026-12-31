# Handoff

State on 31 December 2026. Work continues on 4 January 2027. Nothing is running.

PatchPilot tries to fix real GitHub issues with a small model on one laptop. There are two ways to do that here:

- **The pipeline** (`agent/`): our own fixed steps. Find the code, plan, write a test script, patch, run the tests, try again.
- **The shell agent** (`scripts/a1/`): the ready-made mini-SWE-agent with the same model. It types commands in a container until it thinks it
  is done.

After many tries to improve the pipeline, the shell agent did better in the last test: 8 of 20 issues against 3 of 20. The next step is to see
whether that holds on 20 other issues.

## Do this first on 4 January

1. Start Docker Desktop on Windows. Close heavy programs. Turn off sleep while on power: the limit of 40 minutes per issue is clock
   time, so a sleeping laptop uses it up.
2. Check that everything is there. This starts nothing:

   ```bash
   cd ~/patchpilot && scripts/a1/run_a3b.sh --check
   ```

3. Start the second half. It runs the agent, grades the patches and writes the report by itself:

   ```bash
   cd ~/patchpilot && tmux new-session -d -s a3b scripts/a1/run_a3b.sh
   ```

   The first half took 6.3 hours plus 5 minutes of grading, so expect about 6.5 hours. The worst case is about 14 hours. Grading may need the
   internet.
4. Read `results/a1/a3b-notes.md`. The first bold line says "confirmed" or "NOT confirmed".

The rule was fixed on 31 December: confirmed with at least 6 of 20. The pipeline solved 6 of these 20, so exactly 6 means "confirmed" but only a
tie on this half.

## Check, stop and resume

| I want to | Command (in `~/patchpilot`) |
|---|---|
| See how far it is | `tail -3 runs/a1/a3b.log` |
| Watch it | `tmux attach -t a3b`, leave with Ctrl-b, then d |
| Stop it | `tmux kill-session -t a3b`, then `pgrep -x llama-server`. If that prints a number: `pkill -x llama-server` |
| Go on after a stop, a crash or a reboot | The same start command. Finished issues are skipped, the interrupted one starts again |
| See what the agent did on one issue | `.venv/bin/python -m scripts.a1.report --run a3b --show django__django-11815` |
| Run all tests | `uv run pytest -q` |
| Try the pipeline on one issue | `scripts/run_d4.sh --first test A` (starts the model itself; result in `results/d4-test-a/`) |
| Look at pipeline runs in the browser | `uv run streamlit run ui/app.py` |

If the log says `STOP`, the reason follows on the same line or just above it. Only one thing may use the graphics card at a time.

## What each experiment showed

All with official grading where patches were made. Single runs on public issues. "Resolved" means that the official tests pass.

| Step | Question | Result | Decision |
|---|---|---|---|
| S0 | Are our own test scripts any good? | 1 of 14 was right | Hints from the issue discussion removed from all prompts |
| S1, S1b | Which model fits on the laptop? | ornith9b fits. A 35B model ran out of memory | ornith9b, thinking off |
| S2 | Does the new model help? | 20 issues: old model 0, ornith9b 4, of which 3 hold up | ornith9b is the main model |
| D1 | Does a better code search help? | Needed code in the prompt: 33 of 50 issues against 32 | Not used |
| D1b | Does a bigger prompt help? | Needed code in the prompt: 42 of 50 against 37 | Tried on patches in P0/P1 |
| P0/P1 | Does that bigger prompt give more fixes? | 40 issues: normal prompt 9, bigger prompt 6 | Back to the normal prompt |
| D2, D2b | Can the model write a script that proves the bug? | Too few good ones: 0 strong scripts on 15 issues, then 2 good ones on 15 others | Scripts are only a hint, they judge nothing |
| D3 | Does following the running code find the right place? | Right function in the top 5: 17 of 25 against 16 | Not used |
| D4 | Does patching in small steps help? | 15 issues: 3 against 5 for the normal pipeline | Not used |
| A1 | Is a shell agent better, with 60 steps? | 15 issues: 3 against 5 for the pipeline | Not better at 60 steps |
| A2 | Is the model the limit? (pipeline with Gemini) | Not run: Google rejects the API key | Waits for a new key |
| A3 | Were 60 steps too few? (250 steps) | 20 issues: 8 against 3 for the pipeline | The agent is the new direction |
| A3b | Does that hold on the other 20 issues? | Not run yet | See above |

Details: `docs/DESIGN.md` has the plan and rule of every step, `results/` the reports, `CLAUDE.md` section 7 all decisions and traps.

## Known problems

- **The agent goes in circles.** Two of the 20 runs repeated the same command 75 and 81 times. The 8 runs that reached a limit took 4.7 of
  the 6.3 hours and gave one fix.
- **The agent cannot tell when it is wrong.** 5 of the 12 patches it handed in were wrong.
- **The pipeline cannot tell either.** Its tests accepted 11 wrong patches among 16 in P0.
- **The model may know some fixes.** SWE-bench is public. On django-11999 the agent quoted the official fix from memory.
- **Small numbers.** Every result is one run on 15 to 50 issues. Single issues change from run to run.
- **Memory is tight.** The model needs almost the whole graphics card. Windows can run out of RAM while WSL still shows free memory.
- **Broken plan on django-15320.** In the pipeline this issue always stops at the plan, because the saved reply is invalid JSON.
- **The dashboard shows only the pipeline,** not the shell agent.
- **`.env` holds a real API key.** Never print or commit it. Never run `docker system prune -a`: it deletes the images of all issues.

## Next steps

1. Run A3b (above) and read the transcripts of the issues it did not solve.
2. **If it is confirmed:** make the shell agent the main system. First idea to test: stop or redirect the agent when it repeats a command. Write the rule
   first and use fresh issues. The 44 unused issues in `data/dev_extra.json` are kept for that.
3. **If it is not confirmed:** compare the two halves before deciding anything. The rule says only that A3 is not confirmed.
4. **A2, if still wanted:** make a new Gemini key in a project without billing, put it into `.env` as `GEMINI_API_KEY`, and look up the daily
   limit for Gemini Helium in AI Studio. At 20 requests per day the run takes about 6 days. Start:
   `tmux new-session -d -s a2 ".venv/bin/python -m scripts.a2.run_a2 --no-billing"`. Not at the same time as A3b.
5. **Final comparison (D6)** on `data/eval20.json`. Until then nothing may be tuned on those 20 issues.
