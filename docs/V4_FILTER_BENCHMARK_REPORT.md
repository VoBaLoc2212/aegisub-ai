# Issue #40 — Fixed-candidate filter diagnostic: final report

## Decision

**Retain all existing generation filters.** Both Control100 and Expanded108
completed exact E2 candidate and F0 parity, then all six preregistered
variants and three fixed downstream modes. The sequential CUDA job
completed in 3m 49s. Relaxing the upper length ratio from 1.12 to 1.20
recovers the one previously lost exact corrective alternative per arm,
but no isolated filter change yields an applied gain under either fixed
active design. No variant satisfies the preregistered development
follow-up gate. A useful oracle candidate is not a verified correction.
The selected no-rewrite system, production V3 + Timing V2 and frozen
test remain unchanged.

## Method and reproducibility

[Preregistered protocol](V4_FILTER_BENCHMARK.md) and
[ADR 0025](adr/0025-v4-fixed-candidate-filter-diagnostic.md). Base commit
`96e06ead37c7123c597d33c1a802509138d066b3`, seed 931, RTX 3070,
verified 4 GiB free CUDA preflight. Protocol source SHA-256 receipts
match actual files after both arms. Pure newline-normalized legacy source
differences were verified against original #39 hashes; exact full E2 trace
and F0 proposal/order/selected design parity passed. Both arms used
one acoustic extraction and immutable E2 candidates, not separate
recognition runs for each filter. Each arm has 507 live windows,
131/363 matched phrases, 3,773/11,786 reference characters (32.01%),
92 erroneous matched incumbents and 482 incumbent edits. These are
conditional matched-subset oracle measures; whole-song CER has a
different denominator.

Run the CLI sequentially as described in the protocol. Private
per-phrase/candidate files remain local. The validation LOSO calibrator
uses the other eleven F0 validation songs for each held-out validation
song and mode; it is frozen for all variants, diagnostic only, does not
enter candidate ranking, and cannot certify independent test performance.
No learned production calibration, training or threshold selection occurred.

## Filter attribution and observed effects

One rule is changed per row: F1a lower length .70→.60; F1b upper
1.12→1.20; F2 edit ceiling .45→.55; F3 minimum view delta -.025→-.050;
F4 is a stricter eligible-timing guard. All other rules unchanged.
Counts below include all live phrases for candidate survival; oracle
only the fixed 131 matched phrases. Generated edit minima stay
370/369 for every row, and generated exact corrective hits stay 5/6
of 92 in Control/Expanded. No candidate is invented by the filter replay.

| Arm | Setting | Survivors | Rescued | Newly rejected | Pass varied gate / later rejected | Oracle surviving edits | Exact surviving /92 |
|---|---|---:|---:|---:|---:|---:|---:|
| Control | F0 | 1395 | 0 | 0 | — | 393 | 4 |
| Control | F1a | 1405 | 10 | 0 | 25 / 15 | 387 | 4 |
| Control | F1b | 1446 | 51 | 0 | 62 / 11 | 390 | 5 |
| Control | F2 | 1444 | 49 | 0 | 49 / 0 | 388 | 4 |
| Control | F3 | 1449 | 54 | 0 | 54 / 0 | 393 | 4 |
| Control | F4 | 285 | 0 | 1110 | — | 475 | 2 |
| Expanded | F0 | 1416 | 0 | 0 | — | 390 | 5 |
| Expanded | F1a | 1425 | 9 | 0 | 32 / 23 | 384 | 5 |
| Expanded | F1b | 1458 | 42 | 0 | 54 / 12 | 385 | 6 |
| Expanded | F2 | 1463 | 47 | 0 | 48 / 1 | 386 | 5 |
| Expanded | F3 | 1467 | 51 | 0 | 51 / 0 | 389 | 5 |
| Expanded | F4 | 309 | 0 | 1107 | — | 475 | 3 |

Live distinct proposal universes 1,859 and 1,876. Exact first rejected
reason is length ratio (one per arm), verified by F1b rescuing both,
not inferred from counts. Later rejection for F1a: edit distance 15
Control, edit distance 22 and paired-view delta 1 Expanded. F1b
later rejects 5 edit-distance and 6 paired-view Control; 7 and 5 Expanded.
F2 later rejects one paired-view Expanded, zero Control. F3 none.
F4 excludes 1,110/1,107 ordinarily surviving candidates with no legal
existing sparse/aligned rewrite; baseline legal sparse 284/309, aligned
1/0, either 285/309. F4 loses two exact hits each and is not a candidate
for a safer production filter; it diagnoses timing feasibility.

| Arm | Variant | Oracle CER | Net saved vs F0 | Improved / unchanged / worsened | Positive / negative songs | New / lost exact |
|---|---|---:|---:|---|---|---|
| Control | F0 | 10.42% | — | — | — | — |
| Control | F1a | 10.26% | 6 | 1/130/0 | 1/0 | 0/0 |
| Control | F1b | 10.34% | 3 | 3/128/0 | 3/0 | 1/0 |
| Control | F2 | 10.28% | 5 | 2/129/0 | 2/0 | 0/0 |
| Control | F3 | 10.42% | 0 | 0/131/0 | 0/0 | 0/0 |
| Control | F4 | 12.59% | -82 | 0/102/29 | 0/10 | 0/2 |
| Expanded | F0 | 10.34% | — | — | — | — |
| Expanded | F1a | 10.18% | 6 | 1/130/0 | 1/0 | 0/0 |
| Expanded | F1b | 10.20% | 5 | 3/128/0 | 3/0 | 1/0 |
| Expanded | F2 | 10.23% | 4 | 2/129/0 | 2/0 | 0/0 |
| Expanded | F3 | 10.31% | 1 | 1/130/0 | 1/0 | 0/0 |
| Expanded | F4 | 12.59% | -85 | 0/102/29 | 0/10 | 0/2 |

Oracle CER = surviving minimum / 3,773; gross saved equals positive
net for F1a–F3 (no harm), F4 gross lost 82/85. Per-song F1a improvement
is concentrated in one song (maximum 6, median 0, p95 2.7 both);
F1b maximum 1/2, p95 1/2; F2 maximum 4/3, p95 2.35/1.9; F3 max
0/1, p95 0/.45. F4 minimum -19/-18, median -4.5/-5, p95 0.
Short incumbent length <=10 stratum: four matched phrases,
three erroneous, 43 reference characters and 12 incumbent/applied edits
per arm; generated minimum 6. F0 surviving 8/9, F1a 8/9,
F1b 7/7, F2 8/9, F3 8/8, F4 10/10. One generated and surviving exact
hit per arm in this stratum throughout. It is too small to generalize.

## Applied metrics and safety

All six settings yield the same actual metrics within each arm and mode.
Full-cohort counts include *all* 507 live windows, not just the 131
oracle windows. CER denominator 11,786; joint denominator 5,920;
CHECK denominator 507. Report raw counts to preserve exact gates.

| Arm | Mode (all F0–F4) | Errors | CHECK | Joint ±100ms hits | Unchecked misses / units | Severe unchecked | V4 corrected lines | Stable eligible |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Control | selected none | 1978 | 158 | 4364 | 865/4405 | 17 | 0 | no |
| Control | sparse diagnostic | 1971 | 172 | 4350 | 829/4258 | 15 | 20 | no |
| Control | aligned diagnostic | 1978 | 159 | 4364 | 857/4390 | 16 | 0 | no |
| Expanded | selected none | 1978 | 156 | 4362 | 871/4424 | 17 | 0 | no |
| Expanded | sparse diagnostic | 1975 | 170 | 4348 | 848/4271 | 17 | 16 | no |
| Expanded | aligned diagnostic | 1978 | 156 | 4362 | 871/4424 | 17 | 0 | no |

The active sparse diagnostic achieves small whole-song error reduction
versus selected none, but increases CHECK and reduces joint hits;
all three fixed modes remain ineligible vs the stable baseline.
Within the matched subset every mode and setting has 482 applied edits,
zero matched changes, zero matched harm and undefined correction precision.
The 20/16 whole-song corrected line counts are outside that fixed
one-to-one subset: do not extrapolate matched zero harm to all phrases.
All variants pass relative active non-regression but none achieves
positive paired applied savings. F1a/F1b/F2 are oracle-only in both,
F3 oracle-only in Expanded (no benefit Control), F4 fails oracle
usefulness both. No filter qualifies for follow-up change.

## Recommendation and remaining uncertainty

Keep F0. F1b identifies a narrow length-gate bottleneck, but a surviving
exact candidate may still be untimable or fail design gates. At least
two/three exact corrective hits remain feasible under one unchanged
timing map, motivating #41 to isolate existing ordering and conservative
abstention on the fixed E2/F0 candidate set rather than relaxing filters or
choosing a winner by validation scores. #41 is not a claim that a mode-none
selection was defective. Current evidence cannot warrant production
rewrite, extra data, or frozen-test evaluation.

## Evidence

Job 627874e0e9bc43a6895fa957d0dc8f4a success; control/expanded
104.328s/111.375s inner elapsed. Aggregate SHA-256:
- Control: `2d0f7c90ce0ec63af478e9141eaf001474ad0564e5a0b733d8488843871e5288`
- Expanded: `76506c3fa53a767d9088c9cd60fb2b9923de5c9326521ab8ab11040865c4c33a`

Outputs `outputs/training-v4/phase1-filters/{control,expanded}`.
Source checks matched both protocols. 12 focused synthetic tests pass.
Full combined regression and required CI are recorded in the
implementation PR. No private artifacts published, no test scored,
no serving change.

## Regression verification

Combined source workspace (#40 and #43): 394 Python tests, 392 passed,
2 expected Windows permission skips; 29 Studio Node tests passed.
Exit code 0. Synthetic fixtures only, no frozen-test replay.
