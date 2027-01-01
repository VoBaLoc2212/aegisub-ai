# Issue #43 — Controlled boundary predictor: final report

## Executive decision

**Neither experiment is eligible. Retain the serving V3 + Timing V2
baseline.** Actual train-only acoustic boundary classifier and locked
12-song validation replay succeeded in 44.9 seconds, exact historical
baseline and #42 timing parity. The endpoint-only variant improves
whole-song CER by 0.3733 percentage points (44 fewer character errors)
and end F1 at 100 ms from 34.94% to 39.54%, but increases CHECK and
reduces joint text/onset hits. Split/merge over-fragments phrases,
degrades onset F1 and severe unchecked safety. No production change,
frozen-test access/scoring, or model promotion.

## Experiment and training receipts

[Preregistered protocol](V4_BOUNDARY_PREDICTOR.md),
[ADR 0026](adr/0026-v4-boundary-predictor.md). Base Git commit
`96e06ead37c7123c597d33c1a802509138d066b3`, actual source/dependency
hashes verified unchanged after run. Frozen split verified by metadata
only. #42 canonical manifest and expanded training receipts pinned.
Training uses eligible annotation geometry and existing mixed and
foreground cache only, no held-out training rows, no lyrics
features, no waveform loading, no validation fit or threshold selection.
108 pairs (107 timed, one recognition-only), 754,186 audited events,
3,147 eligible start/end labels each, 2,717 eligible gaps. Actual counts:

| Measure | Actual |
|---|---:|
| Positive / negative examples, start | 3147 / 9441 |
| Positive / negative examples, end | 3147 / 9441 |
| Total binary example rows | 25176 |
| Trainable parameters | 55370 |
| Epochs / optimizer updates | 8 / 792 |
| CPU fit seconds | 15.21 |
| Loss epoch 1 → 8 | 0.50911 → 0.22377 |

Loss sequence: .50911, .38804, .33620, .30314, .27063, .25619,
.23913, .22377. Training loss is not validation or probability calibration.
Seed 931, batch 256, fixed AdamW and normalization per protocol.
Private weights checksum
`9a2262335a17d1c14fc73afd2744af1fcb6743150a27fe475b5da323cf4d0a1e`;
weights stay local. All models and evidence protected; peak allocated
Torch GPU 182,551,552 bytes, 4 GiB free preflight passed.

Baseline exact 12 original validation songs, 363 reference phrases,
11,786 reference characters, 5,920 reference units. Same frozen
Singing V3 prepare/combine and Timing V2 refinement/calibrator,
no #39/#40 decoder changes. Endpoint proposal operates before recognition
on first/last unit bounds only; split/merge adds fixed bounded
operations. No reference-derived inference features. Both modified
variants reran recognizer on all 12 songs, zero invalid baseline/final
songs or invalid fallbacks.

## Whole-song quality and operations

| Metric | Baseline | Endpoint only | Endpoint + split/merge |
|---|---:|---:|---:|
| Errors / 11,786 | 1978 | 1934 | 1944 |
| CER | 16.7826% | 16.4093% | 16.4941% |
| CHECK / predicted lines | 158/507 | 161/507 | 184/588 |
| CHECK rate | 31.1637% | 31.7554% | 31.2925% |
| Joint ±50ms hits | 3892 | 3883 | 3881 |
| Joint ±100ms hits / 5920 | 4361 | 4355 | 4354 |
| Joint ±100ms rate | 73.6655% | 73.5642% | 73.5473% |
| Unchecked misses / units | 877/4431 | 865/4393 | 841/4350 |
| Unchecked miss rate | 19.7924% | 19.6904% | 19.3333% |
| Severe unchecked | 18 | 17 | 19 |
| Output units | 6066 | 6049 | 6054 |
| Predicted lines | 507 | 507 | 588 |
| Stage seconds | 6.210 | 7.525 | 7.704 |
| Stage ratio | 1.000 | 1.212 | 1.241 |

Both modified variants propose 48 start and 163 end moves, with 315
unchanged lines and 15 recovered lines protected. Split/merge makes
82 splits and one merge; +81 predicted lines. Recognition actually
changes output on all 12 songs. Stage latency is synchronized
recognizer, intervention and shared CPU boundary scoring, not total
wall-clock app latency; excludes common I/O and offline audit. Single
replay measurement descriptive only, both within 2x.

## Boundary counts, matching and endpoint errors

B0 strict positive overlap, same #42 definitions. One-to-one is the
strict component classification; B5 is independent one-to-one
maximum-cardinality/IoU assignment allowing positive overlap.

| Metric | Baseline | Endpoint | Split/merge |
|---|---:|---:|---:|
| B0 one-to-one matches | 131 | 133 | 110 |
| B0 split | 92 | 97 | 136 |
| B0 merged | 21 | 21 | 10 |
| B0 ambiguous | 117 | 110 | 105 |
| B0 fragmentation total | 230 | 228 | 251 |
| B0 true uncovered refs | 2 | 2 | 2 |
| B0 zero-overlap predictions | 10 | 10 | 11 |
| B1 minimum 20ms matches | 134 | 138 | 115 |
| B2 minimum 50ms matches | 141 | 147 | 124 |
| B3 minimum 100ms matches | 150 | 153 | 128 |
| B4 IoU .25 matches | 214 | 213 | 189 |
| B4 IoU .50 matches | 260 | 258 | 233 |
| B4 IoU .75 matches | 164 | 164 | 133 |
| B5 assignments /363 | 349 | 349 | 355 |
| B5 unmatched predictions | 158 | 158 | 233 |
| B5 unmatched refs | 14 | 14 | 8 |
| B5 unmatched refs with positive overlap | 12 | 12 | 6 |
| B5 median IoU | .7112 | .7057 | .5815 |

Split/merge increases assigned refs but lowers IoU and greatly increases
fragmentation, so best B5 coverage alone is misleading. True zero-overlap
stays 2: no independent evidence that the unassigned positive-overlap
references were omitted vocals, and no recovery of omitted references
was established. Do not automatically trigger #44.

Independent unique endpoint event matches; tolerance inclusive.

| Metric | Variant | TP / FP / FN | Precision | Recall | F1 |
|---|---|---|---:|---:|---:|
| Start ±50ms | Baseline | 206/301/157 | 40.63% | 56.75% | 47.36% |
| Start ±50ms | Endpoint | 211/296/152 | 41.62% | 58.13% | 48.51% |
| Start ±50ms | Split/merge | 219/369/144 | 37.24% | 60.33% | 46.06% |
| Start ±100ms | Baseline | 271/236/92 | 53.45% | 74.66% | 62.30% |
| Start ±100ms | Endpoint | 273/234/90 | 53.85% | 75.21% | 62.76% |
| Start ±100ms | Split/merge | 283/305/80 | 48.13% | 77.96% | 59.52% |
| End ±50ms | Baseline | 87/420/276 | 17.16% | 23.97% | 20.00% |
| End ±50ms | Endpoint | 102/405/261 | 20.12% | 28.10% | 23.45% |
| End ±50ms | Split/merge | 104/484/259 | 17.69% | 28.65% | 21.87% |
| End ±100ms | Baseline | 152/355/211 | 29.98% | 41.87% | 34.94% |
| End ±100ms | Endpoint | 172/335/191 | 33.93% | 47.38% | 39.54% |
| End ±100ms | Split/merge | 176/412/187 | 29.93% | 48.48% | 37.01% |

Signed errors prediction minus reference. Conditional event-hit signed end
medians all zero at both tolerances; start median 0/10 ms at 50/100ms.
All-positive-overlap B5 assignments reveal larger errors (not all the
same matches across variants):

| Metric, ms | Baseline (349) | Endpoint (349) | Split/merge (355) |
|---|---:|---:|---:|
| Start signed median / mean | 30 / 619.2 | 30 / 628.3 | 40 / 935.0 |
| Start absolute median / p90 | 60 / 3030 | 60 / 2870 | 70 / 3300 |
| End signed median / mean | -100 / -730.5 | -90 / -721.1 | -120 / -918.1 |
| End absolute median / p90 | 220 / 3200 | 170 / 3360 | 170 / 3340 |

Endpoint lowers median end absolute error 50ms but worsens its tail;
large signed delays/early ends are influenced by overlap-based matches
and segmentation, not pure acoustic release evidence. Split/merge
worsens mean absolute start/end (880.8/1094.6 → 1140.2/1118.1ms).
No uniform directional fix inferred.

## Gate evaluation and next decision

Endpoint meets all predeclared geometry/validity/resource conditions
and meaningful boundary improvement (+4.60 points end F1 at 100ms);
CER meaningful gain and unchecked rate nonregress, severe decreases one.
It fails CHECK and joint non-regression. Split/merge fails start F1,
fragmentation, CHECK, joint and severe unchecked; despite meaningful CER
and end F1 improvements, it is ineligible. Do not relax gates or select
the endpoint variant based on the validation result. Preserve the
candidate as research evidence only; #47 may report the tradeoff but
not combine failed changes to make an unsupported winner. #44 defer
unless independent vocal evidence warrants it. No evidence of a
distinct recording shortage from this boundary experiment alone.

## Aggregate receipts

- Aggregate SHA-256
  `716cbb96d3f682c67c17d3c68742c7817b2b8c0ee5a4c433b0da81dee7b6fdea`
- Protocol SHA-256
  `922008c0f27a90d05a3a338c7640ef48fb0a0f78930af6a2634d878b64e56730`
- Training aggregate SHA-256
  `ab45339ee55f96298d3eb6d636c843febb2ebab0883e75d3cf09e1f0fb88d3d1`

Local-only run `outputs/training-v4/phase2-boundary-predictor/run1`.
Job 1ec4446cafa4440581998a3f20d3baa5 success; 13 focused synthetic
tests passed. Full combined regression and required CI recorded in
implementation PR. Private weights, geometry, raw lyrics, audio,
and per-song evidence not published.

## Regression verification

Combined source workspace (#40 and #43): 394 Python tests, 392 passed,
2 expected Windows permission skips; 29 Studio Node tests passed.
Exit code 0. Synthetic fixtures only, no frozen-test replay.
