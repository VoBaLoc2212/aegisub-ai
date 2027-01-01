# Issue #39 — V4 bounded N-best validation benchmark: final report

## Executive summary

**Completed; development-only.** Both Control100 and Expanded108 passed exact
E0 parity against Phase 0, then all five preregistered alternatives ran on the
original 12 validation songs per arm. The sequential job returned exit code 0
in 18m 42s (2027-01-01 UTC). No frozen test was scored, no checkpoint was
trained or promoted, and production V3 + Timing V2 remains unchanged.

**Recommendation: E2 (beam width 5, return N=3) as a development follow-up
baseline only.** It saves seven surviving-oracle edits on each arm with no
worsened matched phrase relative to E0, at 1.34x/1.25x E0 median V4-stage
latency. E1 provides no coverage benefit, E3/E4a are costlier, and E4b fails
the preregistered 2x runtime limit. E2 does not establish better applied CER,
CHECK, or rewrite safety.

## Method and controls

[Protocol](V4_NBEST_BENCHMARK.md) and [ADR 0023](adr/0023-v4-nbest-development-benchmark.md)
were fixed before experimentation. Base Git commit:
`ae8b6fd5a775f56415b64b07f9330662aca232f6`; protocol records the actual
working-source SHA-256 digests before inference, rechecked after both arms
and before report generation. This is a measured base plus working-source
receipt, not a claim that the later report commit existed before execution.
Windows 11, Python 3.12.16, Torch 2.8.0+cu128, CUDA 12.8, NumPy 2.6.0,
RTX 3070; seed 931, four Torch CPU threads, one warm-up and three timed
repetitions per setting. Token top-k=5 and insertion/length penalty=0.25
fixed; E5 omitted as optional and not independently preregistered.

E0 exact parity includes historical baseline counts, matched IDs,
trace fields excluding the new metadata only, and selected configurations.
Both arms have 507 live predicted windows, 363 reference phrases, 131
one-to-one time matches (36.09% of reference phrases), 3,773/11,786
reference characters (32.01%), 92 erroneous incumbents and 39 exactly
correct incumbents in matched windows. Incumbent/applied edits are 482
(12.775% matched CER). Whole-song baseline 1,978/11,786 errors (16.783%)
is a different denominator. The unscored unmatched windows are not assumed
correct. Original selected designs remain mode none; every setting changes
zero text phrases, harms zero correct incumbents, and has undefined
correction precision. Oracle values below are lower bounds conditional on
the candidate sets, not deployed CER or proof of safety.

## Candidate coverage (each arm separately)

Generated and surviving minima include the incumbent fallback; corrective
exact hits use the 92 erroneous matched incumbents. Filter loss is the
difference between surviving and generated minima. No pooled estimate.

| Arm | Setting | Generated edits / CER | Surviving edits / CER | Exact generated / 92 | Exact surviving / 92 | Filter loss | Net surviving saved vs E0 |
|---|---|---:|---:|---:|---:|---:|---:|
| Control | E0 | 377 / 9.99% | 400 / 10.60% | 3 | 3 | 23 | 0 |
| Control | E1 | 377 / 9.99% | 400 / 10.60% | 3 | 3 | 23 | 0 |
| Control | E2 | 370 / 9.81% | 393 / 10.42% | 5 | 4 | 23 | 7 |
| Control | E3 | 367 / 9.73% | 391 / 10.36% | 6 | 5 | 24 | 9 |
| Control | E4a | 364 / 9.65% | 388 / 10.28% | 6 | 5 | 24 | 12 |
| Control | E4b | 359 / 9.51% | 384 / 10.18% | 7 | 6 | 25 | 16 |
| Expanded | E0 | 377 / 9.99% | 397 / 10.52% | 5 | 5 | 20 | 0 |
| Expanded | E1 | 377 / 9.99% | 397 / 10.52% | 5 | 5 | 20 | 0 |
| Expanded | E2 | 369 / 9.78% | 390 / 10.34% | 6 | 5 | 21 | 7 |
| Expanded | E3 | 365 / 9.67% | 388 / 10.28% | 7 | 6 | 23 | 9 |
| Expanded | E4a | 363 / 9.62% | 385 / 10.20% | 7 | 6 | 22 | 12 |
| Expanded | E4b | 355 / 9.41% | 378 / 10.02% | 9 | 8 | 23 | 19 |

## Search diversity and resource cost

Triggered equals attempted in every setting; skipped is 507 minus attempted.
All attempted calls return the requested N; zero short lists or score ties.
Beam duplicate returns include texts already present from greedy sources;
exclusive beam additions and all unique texts are counted over all live
windows. All 507 live windows retain fallback.

| Arm | Setting | Attempted / skipped | Returned | Duplicate returns | Exclusive beam additions | All unique | Unique/window median / p95 |
|---|---|---:|---:|---:|---:|---:|---:|
| Control | E0 | 438 / 69 | 438 | 313 | 125 | 1237 | 3 / 4 |
| Control | E1 | 479 / 28 | 479 | 354 | 125 | 1237 | 3 / 4 |
| Control | E2 | 438 / 69 | 1314 | 567 | 747 | 1859 | 4 / 6 |
| Control | E3 | 438 / 69 | 2190 | 619 | 1571 | 2683 | 5 / 8 |
| Control | E4a | 438 / 69 | 2190 | 670 | 1520 | 2632 | 5 / 8 |
| Control | E4b | 438 / 69 | 4380 | 739 | 3641 | 4753 | 10 / 12.7 |
| Expanded | E0 | 440 / 67 | 440 | 317 | 123 | 1240 | 2 / 4 |
| Expanded | E1 | 476 / 31 | 476 | 353 | 123 | 1240 | 2 / 4 |
| Expanded | E2 | 440 / 67 | 1320 | 561 | 759 | 1876 | 4 / 6 |
| Expanded | E3 | 440 / 67 | 2200 | 618 | 1582 | 2699 | 5 / 8 |
| Expanded | E4a | 440 / 67 | 2200 | 659 | 1541 | 2658 | 5 / 8 |
| Expanded | E4b | 440 / 67 | 4400 | 727 | 3673 | 4790 | 10 / 13 |

Control E0 skipped reasons: all-greedy agreement 41, mixed-unflagged 12,
recovered 15, invalid window 1; Expanded: 36, 15, 15, 1.
E1 bypasses only agreement: 41/36 additional calls, all duplicates;
no new distinct texts in either arm. For E2, raw/foreground/mixed greedy
source attributions remain 491 each per arm; surviving mixed-beam
attributions rise from 362 to 1,068/1,059. These source attributions are
not distinct-candidate totals and include duplicates across sources.
E4a is not a strict superset of E3: width expansion can change surviving
prefixes, and unique totals decrease despite improved net oracle edits.

| Arm | Setting | Beam seconds med/p95 | Proposal seconds med/p95 | V4-stage seconds med/p95 | E0 ratio | Within budget / useful |
|---|---|---:|---:|---:|---:|---|
| Control | E0 | 3.13 / 3.18 | 11.03 / 11.12 | 13.80 / 13.98 | 1.00x | baseline |
| Control | E1 | 3.39 / 3.40 | 11.25 / 11.39 | 13.95 / 14.34 | 1.01x | yes / no |
| Control | E2 | 3.21 / 3.22 | 15.68 / 15.74 | 18.54 / 18.70 | 1.34x | yes / yes |
| Control | E3 | 3.16 / 3.17 | 20.68 / 20.76 | 23.45 / 23.62 | 1.70x | yes / yes |
| Control | E4a | 6.12 / 6.24 | 23.86 / 24.24 | 26.74 / 27.22 | 1.94x | yes / yes |
| Control | E4b | 6.11 / 6.14 | 37.21 / 37.55 | 40.18 / 40.20 | 2.91x | no / yes |
| Expanded | E0 | 3.20 / 3.25 | 11.28 / 11.52 | 14.62 / 14.89 | 1.00x | baseline |
| Expanded | E1 | 3.47 / 3.50 | 11.57 / 11.65 | 14.89 / 14.98 | 1.02x | yes / no |
| Expanded | E2 | 3.09 / 3.11 | 14.92 / 15.08 | 18.31 / 18.41 | 1.25x | yes / yes |
| Expanded | E3 | 3.03 / 3.12 | 19.84 / 19.84 | 23.15 / 23.19 | 1.58x | yes / yes |
| Expanded | E4a | 6.19 / 6.20 | 23.87 / 24.02 | 27.19 / 27.37 | 1.86x | yes / yes |
| Expanded | E4b | 6.21 / 6.23 | 37.83 / 38.13 | 41.17 / 41.47 | 2.82x | no / yes |

Each statistic summarizes three complete 12-song workloads. V4-stage time
is common acoustic extraction + proposal on cached logits + fixed selected
design (same-repetition component sum); excludes V3 preprocessing, I/O,
oracle scoring and serialization. It is not total app latency.
All runs: peak Torch allocated 141,727,744 bytes (~135.16 MiB), and maximum
sampled device-wide used 1,598,554,112 bytes (~1.49 GiB; CUDA mem_get_info,
not continuous driver peak). Four GiB free preflight passed; peak Torch
allocation is within 4 GiB. E4b violates median <=2x E0 despite better
oracle coverage. Three repetitions are descriptive, not statistical
confidence intervals.

## Paired evidence and marginal returns

Improved/unchanged/worsened counts are per matched phrase, 131 per arm.
Gross lost is zero vs E0 for every variant; newly/lost exact corrective
hits vs E0 are given by the table (zero lost). Net surviving savings and
seconds per saved edit are calculated within each arm.

| Arm | Variant vs E0 | Generated improved/unchanged/worsened | Surviving improved/unchanged/worsened | Surviving positive/negative songs (of 12) | Extra seconds/net surviving edit |
|---|---|---|---|---|---:|
| Control | E1 | 0/131/0 | 0/131/0 | 0/0 | N/A |
| Control | E2 | 7/124/0 | 7/124/0 | 7/0 | 0.678 |
| Control | E3 | 10/121/0 | 9/122/0 | 7/0 | 1.073 |
| Control | E4a | 13/118/0 | 12/119/0 | 6/0 | 1.079 |
| Control | E4b | 18/113/0 | 16/115/0 | 8/0 | 1.649 |
| Expanded | E1 | 0/131/0 | 0/131/0 | 0/0 | N/A |
| Expanded | E2 | 8/123/0 | 7/124/0 | 4/0 | 0.527 |
| Expanded | E3 | 12/119/0 | 9/122/0 | 6/0 | 0.948 |
| Expanded | E4a | 14/117/0 | 12/119/0 | 6/0 | 1.048 |
| Expanded | E4b | 21/110/0 | 18/113/0 | 7/0 | 1.398 |

E2 surviving per-song savings min/median/p95/max: Control 0/1/1/1,
Expanded 0/0/2.45/3. E3: 0/1/2/2 and 0/0.5/2.45/3.
E4a: 0/0.5/3.45/4 and 0/0.5/3/3. E4b: 0/1/4.45/5 and
0/1.5/4.45/5. E1 all zero. Expanded E4b generates 22 net edits saved
across 21 improved phrases and survives 19 net edits saved across 18.

| Arm | Marginal comparison | Generated net saved (gross saved/lost) | Surviving net saved (gross saved/lost) | New/lost surviving exact | Extra seconds/net surviving edit |
|---|---|---:|---:|---:|---:|
| Control | E3 vs E2 | 3 (3/0) | 2 (2/0) | 1/0 | 2.455 |
| Control | E4a vs E3 | 3 (4/1) | 3 (4/1) | 0/0 | 1.097 |
| Control | E4b vs E4a | 5 (5/0) | 4 (4/0) | 1/0 | 3.359 |
| Expanded | E3 vs E2 | 4 (4/0) | 2 (2/0) | 1/0 | 2.421 |
| Expanded | E4a vs E3 | 2 (3/1) | 3 (3/0) | 0/0 | 1.348 |
| Expanded | E4b vs E4a | 8 (8/0) | 7 (7/0) | 2/0 | 1.996 |

E4a vs E3 worsens one generated phrase in each arm and one surviving
phrase on Control; generation has one negative song per arm and survival
one negative Control song. This is an actual tradeoff even where aggregate
minima improve. E3 adds two surviving edits per arm beyond E2 at ~4.9
additional seconds. Unlike E2, E3 has an extra surviving exact hit in
both arms relative to E0; this is an optional secondary comparator,
not the minimum-cost choice.

## Interpretation and bounded next steps

E2 generated corrective exact hits 3→5 and 5→6; surviving hits 3→4
and 5→5. A newly available exact correction in Expanded is not retained
by filters; partial oracle savings survive on both. E2 rejected matched
candidate counts by reason (edit distance / length ratio / paired-view
delta / same-as-baseline) are 25/40/16/24 Control and 28/42/18/27 Expanded,
versus 17/28/16/20 and 18/29/15/22 E0. Filter counts are not causal labels
for the missing exact correction. #40 should identify exact rejection
attribution privately and test one isolated guard, if separately approved;
do not loosen all filters. #41 should only follow a fixed candidate-set
diagnostic with independently justified selection and safety rules. No
reference may enter candidate generation/ranking and no frozen test
should be spent yet. #42 is independently documented in the
[boundary audit report](V4_BOUNDARY_AUDIT_REPORT.md); #43 should compare
a controlled endpoint-only baseline and inspect signed boundary errors
before a broader model, while #44 remains deferred absent independent
vocal-omission evidence.

The modest oracle gains on only 32.01% of reference characters do not
solve the larger segmentation or recognition problem. Both V4 arms
remain ineligible; no automatic subsequent experiment, training, test,
release, or deployment follows this report.

## Reproducibility and privacy

Aggregate receipts (SHA-256):
- Control: `e0951c9cc7bdd7ee738342153ba0aead2c6a2e1d57357f0b63b09cf1b51d516a`
- Expanded: `2fe331e0e6265ac784b6b762e62c0242408247f8e189ae72bc6aebe4d1c7fb42`

Local-only `outputs/training-v4/phase1-nbest/{control,expanded}/` contains
protocol and aggregate JSON, private trace JSON and private phrase CSV.
Full aggregate JSON has the complete per-setting source attribution,
rejection reasons, exact-hit recall, paired per-song min/median/p95/max,
component timings and lineage receipts. No private IDs, lyrics,
waveforms, traces, weights or features are included in this report.

## Regression verification

Combined local workspace (Issue #39 and #42): 369 Python tests, 367
passed and 2 expected Windows permission skips; 29 Studio Node tests
passed. Exit code 0. Synthetic fixtures only; no frozen-test inference.
