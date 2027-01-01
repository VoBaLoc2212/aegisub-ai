# ADR 0076: Retain stable after the With Lyrics KA09 synthetic research cycle

- Status: accepted
- Date: 2027-01-01
- Issue: #131 / Roadmap #96

## Context

KA09 preregistered a fail-closed comparison before candidate work. KA01 mock
pipeline evidence includes an invalid Japanese compound-pipe case, and KA02
provides only synthetic scoped correction examples. Actual independent acoustic
comparison, runtime and old-skill evidence are unavailable. KA03 through KA08
show isolated synthetic gains or parity but one or more locked blockers.
KA06 integration was conditional during drafting; exact merge, required CI and
local integration are now verified.

## Decision

Preserve the stable With Lyrics pipeline, current Singing V3 + Timing V2 and
fallback behavior. Archive all six decisions, five blocked and one deferred,
with exact reference denominators, unmatched/extra units, workload, subgroup
harm and integration receipts in a synthetic evidence record. Never infer a
release pass from synthetic metrics, missing evidence, a changed source ID
or improved aggregate with paired-family harm. No additional fitting,
candidate combination, benchmark rerun, serving changes or release.

## Consequences

The issue may close as research disposition only after all integration receipts
are verified; the experimental candidates remain off by default. The final
archive validator is a consistency check, not an authenticity attestation.
Registry and product follow-ups must distinguish research completion from
measured model improvement. A separate explicitly approved, family-isolated
actual comparison with verified acoustic lineage, input integrity and legacy
receipts is required before any reconsideration. Original verified train,
validation and frozen test partitions remain unchanged.
