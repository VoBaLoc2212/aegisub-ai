# ADR 0035: Defer the bounded local Romaji mapper (#66)

Status: Accepted — research deferral, 2027-01-01

## Context

Roadmap #60 issue #66 is conditional on #64 demonstrating recoverable
mapping failures compatible with the preregistered one-edit mapper.
The V4.3 development protocol was registered before outcomes, SHA-256
`e16c469044c11ecf54edbf5671038209185fe2aa739eabeed73eba617923eec6`.

#64 reproduced the historical E2/F0 traces with both exact parity
checks. The sparse legal minima are 475/475 on 3,773 reference
characters, versus surviving minima 393/390, so the legal gaps are 82/85
edits. Changed-unit limits and capacity overflow dominate the losses.
Exactly 43 failed sparse alternatives per arm meet necessary one-edit
shape, capacity, evidence and span conditions. Combining their
per-phrase optimistic opportunities could reduce the legal minimum by
only one edit per arm (475 to 474). This is a structural upper bound,
not a verified unique legal mapping or applied improvement. No eligible
exact alternatives survived the unchanged confidence and flag gates.

## Decision

Do not implement or vary the bounded mapper in this roadmap. The
evidence does not establish a recoverable unique legal mapping within
the registered envelope. A one-edit optimistic ceiling covers only
1/82 and 1/85 (1.22% and 1.18%) of the respective gaps. Widening the
neighborhood or capacity after seeing those outcomes would violate the
prospective protocol. #65 also lacks completed component safety
evidence. Retain the current mapper and stable production.

## Verification and consequences

The registered stage `66-mapper` has no attempt. The NEXORA Workboard
disposition job `494221e382c34b07a97224844d3ced87` succeeded; ledger
disposition SHA-256
`9649b08b4a7231161e8d49fe568f2f753f7b2eb29c4d9cdbc6324c05c6bdf493`.
No implementation, model fitting, validation replay, frozen test,
changed guards or deployment was performed for this stage. The
conditional implementation/property tests are not applicable and are
not claimed as passed. #64's 48 synthetic/regression tests and
registered parity support the negative decision. See the
[V4.3 rewrite report](../V43_REWRITE_FAILURE_REPORT.md) and
[prospective protocol](../V43_DEVELOPMENT_PROTOCOL.md).

A future mapper requires new prospectively authorized evidence of
recoverable, unique, safe local mappings; it must not use this
validation-based deferral as a threshold search.
