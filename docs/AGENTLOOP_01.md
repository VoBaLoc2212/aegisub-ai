# AgentLoop 01: train-only hard-example curriculum

Issue #3. The first autonomous continuation tests whether rebalancing
difficult training clips improves whole-song recognition, not simply
reducing CHECK by changing the threshold.

## Method

Score unaugmented train-only clips with the frozen V4 run1 CTC model. A
deterministic bounded sampling plan favors acoustic recognition errors,
rare character patterns and less represented song groups. Keep all
6,008 base paired-view clips, add at most 30% unique extra clips each
epoch (1,802 observed, max multiplicity two), and avoid adding
transcript-only or lower-confidence timing-source clips. The optimizer
starts fresh in Stage C from the hash-verified checkpoint. No validation
or test data enters sampling or optimization.

## Results

Four epochs completed, and epoch 1 was selected by the existing
validation objective. Compared with V4 run1, known-window validation CER
changed from 17.15% (4,043/23,572) to 17.33% (4,085/23,572). Timing
composite loss changed from 1.0293 to 1.0272. The continuation is not a
recognition improvement.

The full validation sweep selected no lyric changes, timing radius 3
and risk threshold 0.32. It passes the relative V3 validation gate but
does not improve meaningfully on the existing run1 validation selection.

| Metric | V3 validation control | V4 run1 | Hard-mining candidate |
|---|---:|---:|---:|
| CER | 16.78% | 16.78% | 16.78% |
| CHECK | 31.16% | 30.57% | 31.16% |
| Joint text/onset +/-100 ms | 73.67% | 73.67% | 73.70% |
| Unchecked miss rate | 19.79% | 19.55% | 19.61% |
| Severe unflagged lines | 18 | 15 | 16 |

**Decision:** keep the hard-mining implementation opt-in for research, but
do not select its model for the regression test or release. This is one
non-improving iteration in the AgentLoop batch. No test report was
generated or consulted for this candidate. Continue with a genuinely
different recognition objective or evidence-based decoder rather than
increasing oversampling or loosening the review gate.

Private evidence: run directory `outputs/training-v4/hard1` including
manifest, history, frozen selection, hard-mining plan and epoch hashes.
