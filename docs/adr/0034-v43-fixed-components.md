# ADR 0034: Fixed temporal components extend recognition evidence without rematching

## Context

The original oracle retained only 131 of 363 reference phrases and
3,773 of 11,786 characters. Expanded R2 improved those matched edits
while worsening whole-song errors. Reinterpreting a unique-assignment
or optimum text match as the original fixed oracle would obscure the
coverage failure and evaluation denominator.

## Decision

Freeze disjoint per-song positive-overlap components from the original
half-open reference and live generation windows, using #37/#42 B0.
Every reference and prediction receives one disposition, including
uncovered and isolated prediction. No lyric, candidate score or edit
distance enters grouping; deterministic temporal order resolves ties
without deleting duplicate phrases. Preserve 1:1 identity and historic
matched counts. Score normalized concatenations only when the relevant
texts or authenticated historical matched row counts are available.
Keep missing lengths unavailable, distinguish explicit deletions and
insertions, and compare pooled component edits with independently
computed whole-song edits under the original sequence order.

Measure only #62's four registered historical rows. Bind exact source
and private input receipt hashes to the #65 active ledger attempt.
Verify the frozen validation label identities and read only the
authorized original 12 staged validation label files through the
existing reference parser, not full dataset inventory. Missing
evidence blocks unsupported comparisons; drift is an error. No
training, new inference, held-out test, media/feature processing or
model loading. Publish aggregate documentation only.

Keep per-component paired harm and exact-damage counts with fixed
window identity checks. Use #63's paired ratio uncertainty convention.
Never force a fixed temporal comparison for changed generation windows;
separately account for historical post-design boundary movements.
A matched improvement alone does not qualify a model. The original
whole-song and review gates remain mandatory.

## Consequences

The audit can distinguish recognition changes in observed split,
merge, ambiguous and omission cohorts from apparent 1:1 improvements.
Cross-component whole-song character alignment is unconstrained by
the fixed graph; pooled totals are not a substitute for whole-song CER.
The results describe repeated development validation only.
No serving or checkpoint change follows and no reference-derived
grouping reaches decoding. A conditional mapper must satisfy the
preregistered #62 conditions and the independent evidence of #64,
#65 and #63, and must be separately evaluated before any decision.

See [fixed-component audit](../V43_COMPONENT_COVERAGE.md).

## Actual attempt disposition

Blocked: the single registered #65 run encountered a historical
mode-key mismatch (serialized `sparse_diagnostic` versus reader
`sparse`) and produced neither aggregate nor private component results.
Outcome access was conservatively recorded as yes; no retry is
permitted under #62. The attempted source was preserved against its
registered SHA. A post-attempt synthetic-only schema correction does
not establish measured coverage, whole-song parity or harm evidence.
The #65 paired/cohort prerequisite for #66/#67 remains unmet.
