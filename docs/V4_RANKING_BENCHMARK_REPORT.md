# Issue #41 — Fixed-candidate ranking and safe abstention: final report

## Decision

**Retain the incumbent serving policy.** Both Control100 and
Expanded108 passed exact historical E2/F0 candidate, trace, calibrated
oracle and whole-song parity. All preregistered R0, R1 and R2 settings
ran with both fixed sparse and aligned designs (3m11s total).
No configuration is eligible for development follow-up, let alone a
release. R0 has zero matched phrases with a better eligible alternative:
the observed gap is principally timing feasibility and then eligibility,
not evidence of a first-eligible ordering defect. Relaxing only the
historical mean-delta floor (R2) makes one exact correction possible in
Expanded, but worsens whole-song errors, CHECK, joint and unchecked
risk. No filter relaxation, production, frozen test or ranking fitting.

## Method

[Preregistered protocol](V4_RANKING_BENCHMARK.md) and
[ADR 0027](adr/0027-v4-fixed-candidate-ranking.md). Base Git commit
`96e06ead37c7123c597d33c1a802509138d066b3`; actual working-source
SHA-256 digests (including #40 code) reverified after both arms.
The original #39 E2 and #40 F0 private and aggregate receipts were
verified before inference. Candidate universe, F0 generation filters,
source provenance, recognition and timing routines frozen.
R0 is existing first eligible sparse/aligned selection. R1 keeps
the exact eligibility set and ranks using fixed inference-only composite
`0.60 min_view_delta + 0.40 mean_delta - 0.03 normalized_edit - 0.02 uncertainty`.
Explicit keep-original score 0, minimum gain .02, margin .005,
missing evidence or tie abstains. R2 independently replaces only the
historic mean-delta eligibility floor with the composite gain/margin
policy, preserving other min-view/prob/edit/flag/legal timing guards.
This is an abstention/eligibility ablation, not a pure ranking
comparison. No fitted ranking weights or reference-derived ranking
features. Historical selected none unchanged, with separate fixed
other-song F0 LOSO diagnostic calibrators from #40; calibration uses
validation labels only for offline cross-validation, not ranking or
promotion.

Each arm: 507 live windows, 131/363 one-to-one matched references,
3,773/11,786 chars (32.01%), 92 erroneous incumbents, 482 incumbent
edits. The generated minimum 370/369 and surviving minimum 393/390
remain identical for every setting. Whole-song metrics cover the
complete fixed 12 validation songs; matched metrics alone cannot claim
whole-song correction precision or safety.

## Nested candidate/eligibility bottleneck

The legal minima include incumbent fallback, measured before design
eligibility. Eligible minima include all eligible alternatives plus
fallback. Counts of survivors, legal and eligible candidates are from
all 507 live windows. Exact legal/eligible counts refer to the 92
erroneous matched incumbents.

| Arm | Mode | Run | Live legal | Live eligible | Eligible phrases / multi | Applied live | Legal min edits / exact | Eligible min edits / exact | Applied matched edits |
|---|---|---|---:|---:|---:|---:|---|---|---:|
| Control | sparse | R0 | 284 | 27 | 20/6 | 20 | 475/2 | 482/0 | 482 |
| Control | sparse | R1 | 284 | 27 | 20/6 | 18 | 475/2 | 482/0 | 482 |
| Control | sparse | R2 | 284 | 75 | 51/20 | 24 | 475/2 | 482/0 | 483 |
| Control | aligned | R0/R1/R2 | 1 | 0 | 0/0 | 0 | 482/0 | 482/0 | 482 |
| Expanded | sparse | R0 | 309 | 20 | 16/4 | 16 | 475/3 | 482/0 | 482 |
| Expanded | sparse | R1 | 309 | 20 | 16/4 | 13 | 475/3 | 482/0 | 482 |
| Expanded | sparse | R2 | 309 | 81 | 56/20 | 23 | 475/3 | 480/1 | 480 |
| Expanded | aligned | R0/R1/R2 | 0 | 0 | 0/0 | 0 | 482/0 | 482/0 | 482 |

All-live F0 survivors 1,395/1,416. Sparse legality eliminates 1,111/1,107
candidates and leaves 164 legal phrases in Control (see complete
aggregate for Expanded); aligned legality is substantially narrower.
Sparse matched timing loss = legal minimum minus surviving minimum =
82/85 edits; additional R0 eligibility loss 7/7. Aligned loss 89/92
to legality alone, with no further eligible gain. R0/R1 exhibit
zero selection gap conditional on the full eligible set; all 131
matched phrases lack a better eligible alternative. R0 sparse
two legally exact Control alternatives both blocked by flag-only;
Expanded three blocked by flag-only (2) and historical delta (1).
R2 preserves flag-only, removes the delta hurdle in Expanded,
and its eligible oracle gains two edits, including one exact hit.
Do not infer unflagging would be safe from this counterfactual.

For sparse R1 the only additional abstentions were margin (2/3
all live phrases); Control no-eligible209, Expanded213,
flag-only263 each, recovered15 each. R2: no-eligible178/173,
min-gain abstentions22/27, margin5/6, flag-only263 each, recovered15 each.
R2 Control selects one worse matched alternative despite no better
eligible choice, with fallback one edit better. Expanded selects one
improved exact match, two neutral changes and zero harmful matched
changes. Paired matched improvements/worsening R1 0/0 for both;
R2 Control 0/1 (net -1), Expanded 1/0 (net +2). Precision for R0,
R1 and aligned R2 undefined (no matched edits); R2 sparse 0/1=0%
Control, 1/3=33.33% Expanded. No matched previously correct incumbent
damaged, but this does not establish safety in the unmatched phrases.

## Full-cohort metrics

Denominators: 11,786 chars, 5,920 reference units, 507 predicted lines.
Unchecked misses denominator varies with CHECK calibration outcome.
All rows are actual complete 12-song paired results.

| Arm | Mode/run | Character errors | CHECK | Joint ±100ms hits | Unchecked misses/units | Severe unchecked | Corrected lines |
|---|---|---:|---:|---:|---:|---:|---:|
| Control | selected none (historical) | 1978 | 158 | 4364 | 865/4405 | 17 | 0 |
| Control | sparse R0 | 1971 | 172 | 4350 | 829/4258 | 15 | 20 |
| Control | sparse R1 | 1972 | 170 | 4351 | 833/4284 | 15 | 18 |
| Control | sparse R2 | 1979 | 175 | 4345 | 823/4227 | 15 | 24 |
| Control | aligned R0/R1/R2 | 1978 | 159 | 4364 | 857/4390 | 16 | 0 |
| Expanded | selected none (historical) | 1978 | 156 | 4362 | 871/4424 | 17 | 0 |
| Expanded | sparse R0 | 1975 | 170 | 4348 | 848/4271 | 17 | 16 |
| Expanded | sparse R1 | 1979 | 168 | 4349 | 852/4297 | 17 | 13 |
| Expanded | sparse R2 | 1986 | 175 | 4340 | 840/4208 | 17 | 23 |
| Expanded | aligned R0/R1/R2 | 1978 | 156 | 4362 | 871/4424 | 17 | 0 |

All settings fail stable eligibility; R1 sparse both arms fail CER
non-regression versus their own R0 despite fewer CHECK flags and
slightly more joint hits. R2 both fail versus their own R0 CER, CHECK,
joint and unchecked-rate non-regression. R2 Expanded correction
precision and matched gain do not compensate for 11 extra whole-song
errors against its R0 and greater review/unchecked risk. R2 Control
adds a harmful matched edit; both variants fail the predeclared
positive applied matched gain plus whole-song non-regression gate.
Aligned variants remain no-change, not evidence of correction safety.
No change to ranking, confidence threshold, flags, filters or serving
policy recommended.

## Interpretation and next step

The surviving oracle gap substantially overstates what the current
rewrite maps can legally express and what the fixed rules admit.
All-eligible oracle has no better matched text under R0; the smallest
useful next research direction is better timed mapping and recognition
candidate evidence, not ordering alone. #43 endpoint adjustment
demonstrates a boundary contribution but fails end-to-end safety.
The residual candidate generation floor and uncertain acoustic evidence
support only a bounded #45 verified-source feasibility audit; they do
not establish that more training pairs will improve recognition or
justify training if distinct eligible data are unavailable.
No application of R2 or further validation-tuned variants.
The final #47 decision must retain all safety gates.

## Reproducibility

Sequential job `bcf7f9b8508049219e42d6fdc250f55f` success;
inner elapsed 88.672/94.953s. Source receipts verified unchanged.
Aggregate SHA-256:
- Control `b9d9b39f9d6edd35116cf09d3670a4ff09d09d8890e2cbf1b9f6274e8fd92c19`
- Expanded `dc11ef9a238900b5d121e8c68837756b7d021132a8a0c759fd3eee9a9d74264e`

Private outputs `outputs/training-v4/phase1-ranking/{control,expanded}`
retain candidate/trace and offline matched records under workspace
only. No raw lyrics, IDs, audio, logits or weights published.
8 focused synthetic tests and CLI help verified; combined regression
recorded in PR. No frozen test scored or production changed.

## Regression verification

Combined source workspace (#40, #41 and #43): 402 Python tests,
400 passed, 2 expected Windows permission skips; 29 Studio Node passed.
Exit code 0. Synthetic fixtures only; no frozen-test replay.
