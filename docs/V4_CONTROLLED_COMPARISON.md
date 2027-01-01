# V4 matched-budget corpus comparison (100 vs 108)

Issue #30 | 2027-01-01 | Experimental, validation only

## Executive summary

Both fresh GPU runs completed their specified optimization budgets and the
same original 12-song validation gate. Adding eight verified training pairs
slightly improves phrase-window recognition and reduces CHECK by two
validation lines versus the control, but does not improve selected whole-song
CER. Neither candidate meets the meaningful-gain gate. No frozen test
inference was performed, no candidate is published or deployed, and Singing
V3 + Timing V2 remains the production model.

## Protocol and reproducibility

- Base code: merged V4 lineage implementation and Studio preview at
  `047d18980d946709c1b56e84b15b81ee62b51d42`.
- Both freshly initialized from the exact same V3 checkpoint
  SHA-256 `2389f6d13d2712467564ca60f63f70c8862e39eaaa4bba52206e7fd764b93400`;
  seed 931, batch size 24, stages A/B/C = 1000/750/750 actual optimizer
  updates respectively. No resume or extra epochs. Both terminal models
  select on the fixed development set, matching updates and batch count,
  not sequence frames/FLOPs.
- Original 100 versus verified 108 train pairs (104 distinct groups,
  107 timing-supervised and 1 recognition-only in the expanded corpus).
  Both retain the original 12 validation and 12 regression-test identities.
  The development receipts cover 112 versus 120 non-test entries, with
  identical original 112 entries. The explicit verifier and evaluator
  rechecked lineage and feature hashes. See [protocol](V4_EXPANDED_TRAINING.md).
- RTX 3070 8 GiB, local cached-feature CUDA path. Sequential Workboard runs;
  no source expansion, no test feature preparation/scoring, no raw media,
  lyric text or checkpoints committed.

| Item | Control 100 | Expanded 108 |
|---|---:|---:|
| Train clips | 6,008 | 6,492 |
| Validation clips | 730 | 730 |
| Transcript-only clips | 78 | 78 |
| CTC omitted train / validation clips | 0 / 0 | 0 / 0 |
| Actual A/B/C updates | 1000/750/750 | 1000/750/750 |
| End-to-end wall time (train + validation) | 306 s | 308 s |
| Configurations scored on validation | 104 | 104 |

## Phrase-window metrics (known validation windows, paired views)

| Metric | Control | Expanded |
|---|---:|---:|
| Stage A CTC CER | 17.0160% (4011/23572) | 16.9311% (3991/23572) |
| Stage B CTC CER | 17.0160% | 16.9311% |
| Stage C CTC CER | 17.0881% (4028/23572) | 16.9778% (4002/23572) |
| Stage C timing loss | 1.030700 | 1.027785 |

The expanded model makes 26 fewer paired-view character errors at stage C
(-0.1103 percentage points). Stage C timing loss is slightly lower. These
known-window measures do not establish improvement of the end-to-end
recognition, segmentation, or alignment pipeline.

## Whole-song validation (fixed reference, selected candidate)

| Metric | Stable baseline (same evaluation) | Control 100 | Expanded 108 |
|---|---:|---:|---:|
| CER | 16.7826% | 16.7826% | 16.7826% |
| CHECK | 31.1637% | 31.1637% | 30.7692% |
| Correct content + onset <=100 ms | 73.6655% | 73.7162% | 73.6824% |
| Severe unchecked lines | 18 | 17 | 17 |
| Unchecked unit miss rate | 19.7924% | 19.6368% | 19.6881% |
| Character errors / reference chars | 1978/11786 | 1978/11786 | 1978/11786 |
| CHECK lines / output lines | 158/507 | 158/507 | 156/507 |
| Joint hits / reference units | 4361/5920 | 4364/5920 | 4362/5920 |
| Unchecked misses / unchecked units | 877/4431 | 865/4405 | 871/4424 |
| Selected lyric correction | baseline | none | none |
| Non-regression gates | reference | all pass | all pass |
| Meaningful-gain gate | reference | **fail** | **fail** |
| Eligible for regression test | reference | **no** | **no** |

Expansion reduces CHECK from 158 to 156 lines (-0.3945 pp) relative to
control, but loses two joint hits and has a slightly higher unchecked
miss rate (+0.0513 pp). Both selected configurations apply zero lyric
corrections. The lowest CER among any scored configuration, independent
of eligibility, is 16.6723% for control and 16.7741% for expanded. This is
not a license to pick a configuration on the test split or ignore the
other quality gates. Neither arm demonstrates a practically meaningful
improvement and neither meets CER <15%, CHECK <25% or joint >80%.

## GPU telemetry

Device-wide NVIDIA SMI samples every 2 seconds during the train/validation
command (81 persisted samples per arm; buffering and termination may omit
some final samples). Values are MiB, not a per-process measurement.

| Sampled measurement | Control | Expanded |
|---|---:|---:|
| Initial total device use | 1,885 | 1,585 |
| Peak sampled total device use | 3,876 | 3,341 |
| Minimum sampled device free memory | 4,142 | 4,677 |

Peak includes Windows graphics and other applications. It does not establish
a minimum required VRAM or a pure training allocation; the observed total
increase was roughly 2 GiB. Keeping at least 4 GiB device free before this
cached-feature batch-24 workload remains a conservative operating rule,
not a measured hard minimum. Feature extraction or other models may differ.

## Decision and next experiment

Both immutable validation locks are ineligible. No test result file exists
for either comparison run. Retain both private candidates for development
diagnostics, not production. Historical stable regression metrics remain
CER 18.01%, CHECK 30.14%, joint 74.56%, severe unchecked 26, unchecked miss
20.32%; they were not recomputed or used to tune this experiment.

All four earlier V4 experiments and both new comparison arms chose no lyric
rewrite. More training updates or relaxed confidence thresholds are not
justified by these data. Prioritize a development-only decoder error budget:
compare incumbent, best generated candidate before filters, best surviving
candidate, and applied correction using the identical reference denominator.
Account separately for harm to correct incumbents and missing/split phrases.
Use exact hits and character edits, and a reference-window diagnostic only
for unresolved misses to distinguish search/acoustic limitations from
segmentation. Reference text must never be used in actual generation or
ranking. Keep the frozen regression set isolated; do not tune against
historical test-song errors. Further recognition, segmentation, timing and
CHECK work follows the measured bottleneck.

## Private provenance (hashes only)

- Control receipt SHA-256:
  `221edd6f202fede8faff1b779cfc17c4548b1637b61b4aac8464eed66eec45d6`
- Expanded receipt SHA-256:
  `71b21f3ed0b1f35d392e4d0ed521ecaf20c6530344147cee6f1b25aa5e89ac97`
- Control checkpoint SHA-256:
  `e87c818029ebbffeec8a5fa91ace25964a77509c8482ad39991c74442b937b23`
- Expanded checkpoint SHA-256:
  `769d4924b169399982b3ab55b84e73f2a49c6c6bf1ed0adceef73396dac17e47`
- Control validation lock SHA-256:
  `b09f6e90070d708906f623ff4c9087cd16bcd397aa895d64d3d035c677e71f04`
- Expanded validation lock SHA-256:
  `661946a3fce040722795bc80ce21fe94e1ee74dbe3c07316e020a71dfd1301ab`

The original corpus manifest, mixed and foreground feature caches, V3
parent, expanded corpus receipts and evaluation locks are live dependencies,
not disposable merely because of directory age. Preserve their local bytes;
only aggregated metrics and integrity hashes belong in this report.
