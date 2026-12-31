# A1: thinking on or off

Two `for_d4` issues, once per mode, mini-SWE-agent v3.1.0 with ornith9b. Rule in `docs/DESIGN.md`, A1, written before the runs. Nothing was
graded here.

| Issue | Thinking | End | Steps | Time | Largest context | Summaries | Patch |
|---|---|---|---|---|---|---|---|
| django-11133 | off | submitted | 46 | 213 s | 17,865 | 0 | submitted |
| sympy-13043 | off | 60 steps | 60 | 287 s | 24,813 | 0 | collected from the repo |
| django-11133 | on | submitted | 41 | 543 s | 29,625 | 0 | submitted |
| sympy-13043 | on | 40 minutes | 51 | 2,405 s | 41,918 | 2 | none, nothing was changed |

**Chosen: off.** Both modes submitted one of two patches, so the time decides: 499 s against 2,948 s.

Checked in the transcripts: commands run in the right environment, edits stay, submitted and unsubmitted changes are both collected. No
command was stopped and no reply had a format error. An earlier run of django-11133 was cut off by a time limit of the test command;
its result was not saved. Nothing in the settings was changed after the four runs.
