# ADR 0032: Shared exact quality and actual review burden scorer

## Status

Accepted for roadmap #60 Issue #63 development comparisons.

## Context

The #47 decision had zero eligible interventions; there were 52 actual
rows, but only 11 distinct five-metric outcomes, and 12 oracle-only
diagnostics. The #43 split/merge branch changed 158/507 CHECK to
184/588: a similar fraction with 26 more lines to review. Actual
unchecked prediction denominators also differ. A shared scorer must
not hide burden or reference-denominator drift.

## Decision

Reuse the exact rational gate and cross-check the unchanged production
evaluator. Fail closed on undefined ratios, impossible counts or gate
disagreement. Freeze reference totals and fixed-window prediction count,
use genuine predicted-line/unchecked denominators, and report raw
numerators, denominators, absolute changes and percentage points.
Retain branch-specific admissibility. Report absolute CHECK, review
units, CHECK per song/minute and within-song union of final flagged
intervals; no increased required burden relative to applicable controls,
unknown evidence N/A and blocking. Cross-tab actual rewrites vs stable
and same-mode legacy final flags, preserve hard recognition-change
reasons and before/after calibration mandatory flags. Use seed 931 and
2,000 paired whole-recording-group bootstrap replicates, paired macro
and leave-one-group-out diagnostics with undefined values explicit.
No individual/group identities in aggregate publication.

Reproduce #47 and #43 by immutable aggregate receipts only. Do not open
raw/private evidence, rerun inference, alter model or serving behavior,
or access frozen test. Synthetic tests cover mathematical equality,
legacy float conflict, one-gate failure, impossible/undefined counts,
overlapping intervals, missing evidence, group resampling and hard
reason retention.

## Consequences

Quality gates and actual editing burden stay auditable and distinct.
Flagged duration represents exposed timeline, not editing time.
Paired uncertainty is descriptive on reused development validation,
not a fresh generalization estimate. Missing historical evidence cannot
be fabricated or count as safe advancement. See
[shared scoring dictionary](../V43_SCORING.md) and the actual aggregate
report after verification.
