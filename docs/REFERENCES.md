# References

Status: `todo` = not yet read in full by the author. Change to `read` before citing it in a report.
Take the BibTeX entry from each paper's own page.

## Ideas behind the trace walk and input changes

I arrived at these ideas independently, then found this earlier work. Credit it.

| Paper | Year | Used for | Status |
|---|---|---|---|
| Weiser, *Program Slicing* | 1981 | Origin of slicing | todo |
| Korel and Laski, *Dynamic Program Slicing* | 1988 | Slicing one actual run | todo |
| Agrawal and Horgan, *Dynamic Program Slicing* | 1990 | Slicing one actual run | todo |
| Agrawal, DeMillo and Spafford, *Debugging with Dynamic Slicing and Backtracking* | 1993 | Closest early match to walking back from a failure | todo |
| Zeller and Hildebrandt, *Simplifying and Isolating Failure-Inducing Input* | 2002 | Changing the input to see what matters | todo |
| Gupta et al., *Locating Faulty Code Using Failure-Inducing Chops* | 2005 | Combining input changes with slicing | todo |
| Zhang et al., *Boosting Spectrum-Based Fault Localization using PageRank* | 2017 | Weighted graph (parked idea 2) | todo |

## Methods used in the design

| Paper | Link | Used for | Status |
|---|---|---|---|
| AssertFlip | https://arxiv.org/abs/2507.17542 | Passing script, then flip | todo |
| Agentless | https://arxiv.org/abs/2407.01489 | Fixed steps instead of a free agent | todo |
| SWE-bench | https://arxiv.org/abs/2310.06770 | Benchmark | todo |

## Closest recent work

| Work | Link | Relation | Status |
|---|---|---|---|
| ARISE | https://arxiv.org/abs/2605.03117 | Static data-flow slices inside one function, for an agent | todo |
| DAIRA | https://arxiv.org/abs/2603.22048 | Run-time tracing for an agent | todo |
| CausalRepair | https://arxiv.org/abs/2608.10613 | Run-time slicing for LLM repair | todo |
| GraphScent | https://arxiv.org/abs/2611.17527 | Learned graph weights with small local models | todo |
| WhySlice (software) | https://github.com/xsyshuishui/whyslice | Nearly the same tool as the trace walk | todo |

## Cite only if their numbers are quoted

| Paper | Link | Status |
|---|---|---|
| Coherence Collapse | https://arxiv.org/abs/2603.24631 | todo |
| SWT-Bench | https://arxiv.org/abs/2406.12952 | todo |
| RAZOR (pruning mixture-of-experts models) | https://arxiv.org/abs/2609.30465 | todo |
| SWE-OPD (training a 9B from a stronger model) | https://arxiv.org/abs/2611.21020 | todo |