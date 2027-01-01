# Issue #47 — Consolidated V4 validation decision

## Executive decision

**Retain Singing V3 + Timing V2; no candidate warrants frozen regression evaluation.**

No complete comparable intervention passes all quality and branch-specific gates.

Verified 52 actual full-validation rows and 12 matched oracle-only search rows. Each arm is separate; no failed changes are combined. This decision is derived from pinned aggregate evidence only.

## Stable original 12-song validation comparator

| Metric | Integer count and denominator | Rate |
|---|---:|---:|
| CER | 1978/11786 | 16.7826% |
| CHECK | 158/507 | 31.1637% |
| Joint text/onset within 100 ms | 4361/5920 | 73.6655% |
| Severe unchecked | 18 | 18 |
| Unchecked miss | 877/4431 | 19.7924% |

Reference denominators are exactly 11,786 characters, 5,920 timed units, 363 reference phrases. The predicted-line denominator varies only where segmentation changes; unchecked units may also vary by review/calibration or text changes. The actual counts remain explicit. The original baseline has 507 predictions.

## Gate method

From raw counts, the exact rational gate recomputation checks CER/CHECK/unchecked rate no rise, joint hits no fall, severe unchecked no rise, and at least one meaningful gain (CER >=0.10 percentage points lower, CHECK >=1 pp lower, joint >=0.20 pp higher, or severe unchecked >=2 fewer). Equality is accepted. Production evaluator floats are also recomputed and must agree for an actual decision; any boundary discrepancy fails closed. All recorded full-validation metrics and supplied gates matched. Rows with additional branch safety or actual-gain prerequisites must pass those too. Historical comparators and mode-none diagnostics are not new regression candidates.

## Actual full-validation gate table

In the Gate column, the order is **CER / CHECK / joint / severe / unchecked / meaningful**; P=pass, F=fail. Metrics shown rounded for readability, never used for decisions. The final branch column means admissible for regression review after all stage and quality gates.

| Row (arm / variant / mode) | CER % (edits) | CHECK % (count/lines) | Joint % (hits) | Severe | Unchecked % (miss/count) | Gates | Admissible |
|---|---:|---:|---:|---:|---:|---|---|
| phase0:control:selected | 16.7826 (1978) | 31.1637 (158/507) | 73.7162 (4364) | 17 | 19.6368 (865/4405) | P/P/P/P/P/F | no |
| filter:control:F0:selected_none | 16.7826 (1978) | 31.1637 (158/507) | 73.7162 (4364) | 17 | 19.6368 (865/4405) | P/P/P/P/P/F | no |
| filter:control:F0:sparse_diagnostic | 16.7232 (1971) | 33.9250 (172/507) | 73.4797 (4350) | 15 | 19.4692 (829/4258) | P/F/F/P/P/P | no |
| filter:control:F0:aligned_diagnostic | 16.7826 (1978) | 31.3609 (159/507) | 73.7162 (4364) | 16 | 19.5216 (857/4390) | P/F/P/P/P/P | no |
| filter:control:F1a:selected_none | 16.7826 (1978) | 31.1637 (158/507) | 73.7162 (4364) | 17 | 19.6368 (865/4405) | P/P/P/P/P/F | no |
| filter:control:F1a:sparse_diagnostic | 16.7232 (1971) | 33.9250 (172/507) | 73.4797 (4350) | 15 | 19.4692 (829/4258) | P/F/F/P/P/P | no |
| filter:control:F1a:aligned_diagnostic | 16.7826 (1978) | 31.3609 (159/507) | 73.7162 (4364) | 16 | 19.5216 (857/4390) | P/F/P/P/P/P | no |
| filter:control:F1b:selected_none | 16.7826 (1978) | 31.1637 (158/507) | 73.7162 (4364) | 17 | 19.6368 (865/4405) | P/P/P/P/P/F | no |
| filter:control:F1b:sparse_diagnostic | 16.7232 (1971) | 33.9250 (172/507) | 73.4797 (4350) | 15 | 19.4692 (829/4258) | P/F/F/P/P/P | no |
| filter:control:F1b:aligned_diagnostic | 16.7826 (1978) | 31.3609 (159/507) | 73.7162 (4364) | 16 | 19.5216 (857/4390) | P/F/P/P/P/P | no |
| filter:control:F2:selected_none | 16.7826 (1978) | 31.1637 (158/507) | 73.7162 (4364) | 17 | 19.6368 (865/4405) | P/P/P/P/P/F | no |
| filter:control:F2:sparse_diagnostic | 16.7232 (1971) | 33.9250 (172/507) | 73.4797 (4350) | 15 | 19.4692 (829/4258) | P/F/F/P/P/P | no |
| filter:control:F2:aligned_diagnostic | 16.7826 (1978) | 31.3609 (159/507) | 73.7162 (4364) | 16 | 19.5216 (857/4390) | P/F/P/P/P/P | no |
| filter:control:F3:selected_none | 16.7826 (1978) | 31.1637 (158/507) | 73.7162 (4364) | 17 | 19.6368 (865/4405) | P/P/P/P/P/F | no |
| filter:control:F3:sparse_diagnostic | 16.7232 (1971) | 33.9250 (172/507) | 73.4797 (4350) | 15 | 19.4692 (829/4258) | P/F/F/P/P/P | no |
| filter:control:F3:aligned_diagnostic | 16.7826 (1978) | 31.3609 (159/507) | 73.7162 (4364) | 16 | 19.5216 (857/4390) | P/F/P/P/P/P | no |
| filter:control:F4:selected_none | 16.7826 (1978) | 31.1637 (158/507) | 73.7162 (4364) | 17 | 19.6368 (865/4405) | P/P/P/P/P/F | no |
| filter:control:F4:sparse_diagnostic | 16.7232 (1971) | 33.9250 (172/507) | 73.4797 (4350) | 15 | 19.4692 (829/4258) | P/F/F/P/P/P | no |
| filter:control:F4:aligned_diagnostic | 16.7826 (1978) | 31.3609 (159/507) | 73.7162 (4364) | 16 | 19.5216 (857/4390) | P/F/P/P/P/P | no |
| ranking:control:R0:sparse_diagnostic | 16.7232 (1971) | 33.9250 (172/507) | 73.4797 (4350) | 15 | 19.4692 (829/4258) | P/F/F/P/P/P | no |
| ranking:control:R0:aligned_diagnostic | 16.7826 (1978) | 31.3609 (159/507) | 73.7162 (4364) | 16 | 19.5216 (857/4390) | P/F/P/P/P/P | no |
| ranking:control:R1:sparse_diagnostic | 16.7317 (1972) | 33.5306 (170/507) | 73.4966 (4351) | 15 | 19.4444 (833/4284) | P/F/F/P/P/P | no |
| ranking:control:R1:aligned_diagnostic | 16.7826 (1978) | 31.3609 (159/507) | 73.7162 (4364) | 16 | 19.5216 (857/4390) | P/F/P/P/P/P | no |
| ranking:control:R2:sparse_diagnostic | 16.7911 (1979) | 34.5168 (175/507) | 73.3953 (4345) | 15 | 19.4701 (823/4227) | F/F/F/P/P/P | no |
| ranking:control:R2:aligned_diagnostic | 16.7826 (1978) | 31.3609 (159/507) | 73.7162 (4364) | 16 | 19.5216 (857/4390) | P/F/P/P/P/P | no |
| phase0:expanded:selected | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F0:selected_none | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F0:sparse_diagnostic | 16.7572 (1975) | 33.5306 (170/507) | 73.4459 (4348) | 17 | 19.8548 (848/4271) | P/F/F/P/F/F | no |
| filter:expanded:F0:aligned_diagnostic | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F1a:selected_none | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F1a:sparse_diagnostic | 16.7572 (1975) | 33.5306 (170/507) | 73.4459 (4348) | 17 | 19.8548 (848/4271) | P/F/F/P/F/F | no |
| filter:expanded:F1a:aligned_diagnostic | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F1b:selected_none | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F1b:sparse_diagnostic | 16.7572 (1975) | 33.5306 (170/507) | 73.4459 (4348) | 17 | 19.8548 (848/4271) | P/F/F/P/F/F | no |
| filter:expanded:F1b:aligned_diagnostic | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F2:selected_none | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F2:sparse_diagnostic | 16.7572 (1975) | 33.5306 (170/507) | 73.4459 (4348) | 17 | 19.8548 (848/4271) | P/F/F/P/F/F | no |
| filter:expanded:F2:aligned_diagnostic | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F3:selected_none | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F3:sparse_diagnostic | 16.7572 (1975) | 33.5306 (170/507) | 73.4459 (4348) | 17 | 19.8548 (848/4271) | P/F/F/P/F/F | no |
| filter:expanded:F3:aligned_diagnostic | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F4:selected_none | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| filter:expanded:F4:sparse_diagnostic | 16.7572 (1975) | 33.5306 (170/507) | 73.4459 (4348) | 17 | 19.8548 (848/4271) | P/F/F/P/F/F | no |
| filter:expanded:F4:aligned_diagnostic | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| ranking:expanded:R0:sparse_diagnostic | 16.7572 (1975) | 33.5306 (170/507) | 73.4459 (4348) | 17 | 19.8548 (848/4271) | P/F/F/P/F/F | no |
| ranking:expanded:R0:aligned_diagnostic | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| ranking:expanded:R1:sparse_diagnostic | 16.7911 (1979) | 33.1361 (168/507) | 73.4628 (4349) | 17 | 19.8278 (852/4297) | F/F/F/P/F/F | no |
| ranking:expanded:R1:aligned_diagnostic | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| ranking:expanded:R2:sparse_diagnostic | 16.8505 (1986) | 34.5168 (175/507) | 73.3108 (4340) | 17 | 19.9620 (840/4208) | F/F/F/P/F/F | no |
| ranking:expanded:R2:aligned_diagnostic | 16.7826 (1978) | 30.7692 (156/507) | 73.6824 (4362) | 17 | 19.6881 (871/4424) | P/P/P/P/P/F | no |
| boundary:endpoint | 16.4093 (1934) | 31.7554 (161/507) | 73.5642 (4355) | 17 | 19.6904 (865/4393) | P/F/F/P/P/P | no |
| boundary:split_merge | 16.4941 (1944) | 31.2925 (184/588) | 73.5473 (4354) | 19 | 19.3333 (841/4350) | P/F/F/F/P/P | no |

## Search-only oracle diagnostics (#39)

Fixed 131 matched phrases / 3,773 characters / 92 erroneous incumbents / 482 incumbent edits. These are lower bounds conditional on candidates, not full-song achieved CER or safety. All selected mode-none rows retain 482 applied matched edits; no full validation candidate is inferred.

| Arm | Variant | Generated min | Surviving min | Exact generated / surviving | V4-stage median seconds |
|---|---|---:|---:|---:|---:|
| control | E0 | 377 | 400 | 3 / 3 | 13.80 |
| control | E1 | 377 | 400 | 3 / 3 | 13.95 |
| control | E2 | 370 | 393 | 5 / 4 | 18.54 |
| control | E3 | 367 | 391 | 6 / 5 | 23.45 |
| control | E4a | 364 | 388 | 6 / 5 | 26.74 |
| control | E4b | 359 | 384 | 7 / 6 | 40.18 |
| expanded | E0 | 377 | 397 | 5 / 5 | 14.62 |
| expanded | E1 | 377 | 397 | 5 / 5 | 14.89 |
| expanded | E2 | 369 | 390 | 6 / 5 | 18.31 |
| expanded | E3 | 365 | 388 | 7 / 6 | 23.15 |
| expanded | E4a | 363 | 385 | 7 / 6 | 27.19 |
| expanded | E4b | 355 | 378 | 9 / 8 | 41.17 |

## Branch disposition

| Issue | State | Decision |
|---|---|---|
| #38 | completed | Original two locked selections ineligible. |
| #39 | completed | E2 lowest-cost useful oracle-only search; no applied gain. |
| #40 | completed | F1b recovered one exact candidate per arm without active gain; retain original filters. |
| #41 | completed | No active ranking/abstention alternative eligible; no demonstrated correction winner. |
| #42 | completed | 3,147 timed labels retained, boundary taxonomy audited; not an end-to-end candidate. |
| #43 | completed | Endpoint-only and split/merge actual validations fail quality/branch gates. |
| #44 | deferred | Two zero-overlap references do not establish acoustic omission; recovery not justified. |
| #45 | completed | 306 unchanged ASS, 108 verified train/104 groups; zero additional verified train pairs. |
| #46 | deferred | Insufficient new verified pairs (43 short of minimum 151); matched training not justified. |

The boundary endpoint variant demonstrates a meaningful CER improvement (1,978 to 1,934 edits) without meeting the stability gate: CHECK rises from 158/507 to 161/507 and joint hits fall from 4,361 to 4,355. Split/merge also fails quality and boundary gates. Do not combine with ineligible search or ranking changes. #44 remains deferred: only two validation references have zero prediction overlap and there is no independent omitted-vocal evidence. The #45 bounded inventory reconciles 306 ASS: 132 admitted across splits, 174 unadmitted, no fresh media scan, and no new verified pair. 27 prior proposals yielded no new pair; 11 owner aliases resolved to eight previously admitted and three duplicate/already represented. 108 train pairs remain (107 timing-supervised and one recognition-only, 104 groups), 43 short of 151; #46 is deferred.

## Historical regression metrics — separate cohort, no new scoring

Previously published fixed regression results in [Training V4](TRAINING_V4.md) and [controlled comparison](V4_CONTROLLED_COMPARISON.md), not part of this validation decision:

| Historical metric | Stable V3 + Timing V2 | Prior V4 run1 |
|---|---:|---:|
| CER | 18.01% | 18.01% |
| CHECK | 176/584 (30.14%) | 176/584 (30.14%) |
| Joint within 100 ms | 5,070/6,800 (74.56%) | 74.56% |
| Severe unchecked | 26 | 25 |
| Unchecked miss | 20.32% | 20.72% |

The prior V4 run1 was rejected despite headline metrics because unchecked miss regressed. Those historical regression results are not comparable to the 12 validation-song figures above; they were not recomputed, used for selection, or used for tuning. Both controlled V4 arms remain untested on the frozen regression set.

## Evidence and privacy

Prior implementation reports: [Phase 0](V4_PHASE0_DIAGNOSTIC_REPORT.md), [N-best](V4_NBEST_BENCHMARK_REPORT.md), [filter diagnostic](V4_FILTER_BENCHMARK_REPORT.md), [ranking](V4_RANKING_BENCHMARK_REPORT.md), [boundary audit](V4_BOUNDARY_AUDIT_REPORT.md), [boundary predictor](V4_BOUNDARY_PREDICTOR_REPORT.md), [expansion feasibility](V4_EXPANSION_FEASIBILITY_REPORT.md). See [ADR 0029](adr/0029-v4-validation-decision.md) for exact decision protocol.

All permitted aggregate receipts (SHA-256):

- `phase0-diagnostic/control/aggregate.json`: `d72b36d242d6a12e2ee5c5c076c0d9dda6fa11474f8dbf7c8bc86d165bc66f67`
- `phase0-diagnostic/expanded/aggregate.json`: `598c27b89b19259f307d0524b62f54465f36c96b0707b404dd81b7e320e8f1bc`
- `phase1-nbest/control/aggregate.json`: `e0951c9cc7bdd7ee738342153ba0aead2c6a2e1d57357f0b63b09cf1b51d516a`
- `phase1-nbest/expanded/aggregate.json`: `2fe331e0e6265ac784b6b762e62c0242408247f8e189ae72bc6aebe4d1c7fb42`
- `phase1-filters/control/aggregate.json`: `2d0f7c90ce0ec63af478e9141eaf001474ad0564e5a0b733d8488843871e5288`
- `phase1-filters/expanded/aggregate.json`: `76506c3fa53a767d9088c9cd60fb2b9923de5c9326521ab8ab11040865c4c33a`
- `phase1-ranking/control/aggregate.json`: `b9d9b39f9d6edd35116cf09d3670a4ff09d09d8890e2cbf1b9f6274e8fd92c19`
- `phase1-ranking/expanded/aggregate.json`: `dc11ef9a238900b5d121e8c68837756b7d021132a8a0c759fd3eee9a9d74264e`
- `phase2-boundary-audit/labels/run1/summary.json`: `56d936ce933bd56083dbaa8757262cbbe72bb39e798a5dcc8f3484bd4f7d990a`
- `phase2-boundary-audit/sensitivity/aggregate.json`: `4da6708057a6efb1c9e9fc4694b21f9f46223e6e1de7fadcaa6867dabb4d56bb`
- `phase2-boundary-predictor/run1/aggregate.json`: `716cbb96d3f682c67c17d3c68742c7817b2b8c0ee5a4c433b0da81dee7b6fdea`
- `phase2-boundary-predictor/run1/protocol.json`: `922008c0f27a90d05a3a338c7640ef48fb0a0f78930af6a2634d878b64e56730`
- `phase2-boundary-predictor/run1/training.json`: `ab45339ee55f96298d3eb6d636c843febb2ebab0883e75d3cf09e1f0fb88d3d1`
- `phase3-expansion-audit/run1/aggregate.json`: `65be08c85d05de535012d17455c693b7ed7e2fe3e08a5338cf21dcf1385dc02f`

Candidate/parent model SHA-256 values are cross-checked from independently pinned reports; this check does not read or hash model bytes. Historical measured source fingerprints match code bytes, allowing only pure LF/CRLF conversion. No raw/private trace, lyrics, audio, features, labels, model bytes, test features, or test results were opened. No new training or inference and no release or deployment.

The complete aggregate JSON includes unrounded integer inputs, exact rational rates, all per-row branch reasons, stage prerequisites and exact/evaluator gate conformance. Retain the private evidence and stable Studio; a future frozen regression run requires a separate decision.

## Execution receipt

Actual aggregate-only Workboard job completed in 2.7 seconds, exit 0. Aggregate SHA-256 2d16f9763f866445065bcc42cbbc68d27a6acc784101c0066d32aa1706e6f80f. Original generated report SHA-256 bc36628200eeb2c496f4578647fea8622d0814b4c39316b2ebcbcae80184d3e6. Measured source SHA-256 17d4497d222471ab68e41a2f6b6eccaa3fe17ef5665cd9be2532b9988210b359; public copy and report renderer clarify unchecked denominator wording only, no numerical or gate logic changes. Original local output preserved.

## Full regression verification

421 Python tests: 419 passed, 2 expected Windows permission skips;
29 Studio Node tests passed. Exit code 0, synthetic fixtures only.
