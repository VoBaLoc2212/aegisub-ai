# ADR 0040: Defer both guarded endpoint comparisons (#71)

Status: Accepted — research deferral, 2027-01-01.

## Context

The isolated end-only intervention B2 improves annotation agreement
at end events, but has no net recognition improvement. On 12 original
development recordings, B2 has 1,978 errors, 159 CHECK, 4,362 joint
hits, 18 severe unchecked lines and 874/4,414 unchecked misses. The
research target for #71 is at most 1,948 errors, at most 158 CHECK,
at least 4,361 joint, at most 18 severe and no increase from
877/4,431 unchecked rate, with end F1 at least 39% and mandatory
quality, absolute review workload and boundary protections.

No evidence establishes that a guard can recover the missing 30
character edits or reduce review burden. #69 fixed-pair evidence
shows net benefits in both proposed rejection strata, and #70
explicitly defers both prespecified guards. Changing settings after
examining validation outcomes would violate the registered protocol.
A favorable geometric median alone does not establish recognition
or workload safety.

## Decision

Defer EP-B4 and EP-B5 separately without measurement. No guard is
implemented; no synthetic guard acceptance, actual quality target,
latency, precision or candidate eligibility is claimed for a
non-executed arm. Keep Singing V3 + Timing V2 serving. Do not combine
the failed endpoint or mapper branches, and do not access frozen test.
The final audit must include both dispositions, not count them as
measured rows.

## Consequences

NEXORA Workboard job `cc2ff2ec9038413a9ae7b0f9c9bec08e` succeeded.
Ledger dispositions:

- `71-EP-B4`: deferred, `ff7c01968b29ae899135faac7566dec2574f088a59ea6492648cc7398256ddd2`.
- `71-EP-B5`: deferred, `1f49d1db69b745a39a9d0df7480eed26d4b9ba9ed2599e806a177bf1756c7d8c`.

Both are no-attempt dispositions. Conditional benchmark acceptance
tests are not applicable, not passed. Preserve registered protocol,
historical #43, #68 and #69 aggregate and private receipts.
See [ADR 0039](0039-v43-end-guard-deferral.md),
[endpoint evidence](../V43_ENDPOINT_ATTRIBUTION.md) and
[fixed-pair timing evidence](../V43_FIXED_TAILS_REPORT.md).
