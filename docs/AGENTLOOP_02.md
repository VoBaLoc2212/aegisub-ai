# AgentLoop 02: acoustic sequence discrimination

Issue #5. The optional sequence-ranking objective was evaluated as a
distinct alternative to hard-example oversampling.

## Method

A compatible frozen V4 parent mines actual CTC hypotheses from trusted
training clips only. Distinct feasible hypotheses are ranked against the
original supplied transcript with a normalized acoustic negative-log-
likelihood margin and a bounded auxiliary loss. The ordinary CTC and
timing objective remain in use. The deterministic selection is capped at
20% of base clips, adds no samples, and excludes uncertain-timing and
transcript-only negatives. Exact parent, data and plan hashes are recorded.

## Results

Four continuation epochs completed in the local workspace. Epoch 1 was
selected: 1,201 ranking pairs applied, no augmentation-induced skips.
Known-window validation CER was 17.34% (4,087 / 23,572), versus 17.15%
for V4 run1. Timing composite loss improved from 1.0293 to 1.0219.

| Whole-song validation metric | V4 run1 | Sequence-ranking candidate |
|---|---:|---:|
| CER | 16.78% | 16.78% |
| CHECK | 30.57% | 30.57% |
| Joint text/onset +/-100 ms | 73.67% | 73.67% |
| Unchecked miss rate | 19.55% | 19.60% |
| Severe unchecked | 15 | 15 |

The frozen relative V3 validation winner again used calibration only
(mode none, radius 0, threshold 0.32). It is not a meaningful gain over
run1. The candidate did not enter regression test; no production model
changed. The optional implementation is retained for reproducibility.

**Decision:** stop this two-miss model-objective batch. The owner has
authorized a separate data-expansion phase targeting 151–199 verified
training pairs and flexible quality/method-specific subsets. Do not
achieve the target by adding duplicate encodings or held-out songs.
