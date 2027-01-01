# ADR 0008: Use owner-confirmed mappings and an immutable expanded pool

## Context

Filename searches previously could not resolve all source recordings. The
owner supplied exactly eleven explicit local mappings and excluded the
remaining unmatched ASS. The prior target count was conditional on verified
data availability.

## Decision

Verify only the supplied mappings. Apply duplicate recording, exact
annotation and group/held-out checks, and two independent onset detectors
with regional anchor checks. Accept eight timing-supervised groups, exclude
the three already represented or overlapping mappings. Copy the original
corpus bytes to a separate candidate root, append only verified rows and
validate the full expanded provenance against the unchanged V3 parent.
Keep the original training corpus and exact 12/12 holdouts intact.

## Consequences

The candidate pool contains 108 pairs (104 train groups), not the aspirational
151–199. No optimizer, held-out evaluation or model promotion has run. Actual
expanded training requires explicit lineage-aware trainer/evaluator support;
the next controlled experiment must compare fresh same-parent starts on
equal optimizer-update budgets. No private source data enters Git.
