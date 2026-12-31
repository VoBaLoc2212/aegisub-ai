# AgentLoop data experiment 01: clean timing cohort

Issue #9. Test whether emphasizing high-trust training data can improve
V4 while the owner-provided additional source material is pending. This
is a smaller optimization subset, not the requested expanded corpus.

## Method

The immutable clean-timing profile selects 83 of the 100 verified train
pairs (79 groups; lag below 80 ms and annotation coverage at least 25%).
The compatible V4 run1 parent previously saw the full pool; its source
and exposure metadata remain intact. Four Stage C epochs optimize 5,184
paired-view clips from the selected subset; transcript-only clips are
not included. The same 730 validation clips are unchanged. No test
examples or reference timings contribute to optimization/selection.

## Results

Epoch 4 was selected. Known-window validation CER changed from 17.15%
(4,043/23,572) to 17.38% (4,096/23,572), while timing composite loss
improved from 1.0293 to 1.0177. The complete validation sweep did not
produce a meaningful nonregressive candidate; a fixed diagnostic
selection used no lyric rewrite, radius 3 and risk threshold 0.32.

| Whole-song validation metric | V4 run1 | Clean cohort diagnostic |
|---|---:|---:|
| CER | 16.78% | 16.78% |
| CHECK | 30.57% | 31.16% |
| Joint text/onset +/-100 ms | 73.67% | 73.68% |
| Unchecked miss rate | 19.55% | 19.73% |
| Severe unchecked lines | 15 | 18 |

**Decision:** do not test or promote this candidate. The narrower subset
improves the training timing objective slightly but loses recognition and
review performance relative to run1. A larger and more diverse verified
source pool is the next meaningful improvement, not repeatedly decreasing
the subset size. Keep all six cohort tools available for task-specific
experiments when the larger corpus is ready.

The private run is `outputs/training-v4/clean1`. The target of 151–199
verified training pairs is still pending additional authorized source
ASS and matching media. No test was consumed and stable models remain
unchanged.
