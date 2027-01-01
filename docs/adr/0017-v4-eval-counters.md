# ADR 0017: Report V4 decoder operation counts independently of legacy metrics

## Context

The validation score includes a historical corrected field inherited from
recognition_v2, even though Singing V4 emits separate corrected and moved
line metadata. A CER change with legacy corrected equal to zero cannot
identify V4 rewrite count. Threshold variants share the same decoded
predictions and should not be counted repeatedly.

## Decision

Capture decoder-emitted operation counters per song immediately after
design. Aggregate each field only when all songs provide it; otherwise
report null with explicit coverage in an exclusive, aggregate diagnostic
sidecar. Add the complete totals as the separate v4_corrected_lines and
v4_moved_lines keys to each validation candidate count object. Carry the
same counters across CHECK threshold variants. Preserve the legacy
corrected field, existing metric/ranking/gate functions, and write-once
validation/lock behavior. A line may independently contribute to both
counters; timing movements mean successful refinement, not all timing
changes introduced by a rewrite.

## Consequences

New reports can distinguish actual zero operations from unavailable
metadata and explain metric changes without guessing rewrite counts.
Existing artifacts are not modified; old source-fingerprinted locks
remain bound to their original evaluator revision. No test scoring,
training, decoder policy or serving change follows from the counters.
The sidecar is aggregate-only and does not participate in candidate
selection or model release.
