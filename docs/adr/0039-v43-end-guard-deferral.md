# ADR 0039: Defer both prespecified endpoint guards (#70)

Status: Accepted — research deferral, 2027-01-01.

## Context

The registered V4.3 protocol fixes two independent end-only guards:
EP-B4 requires a unique feasible best score with margin at least 0.05
above the larger of incumbent and second-best distinct feasible score;
EP-B5 accepts the selected displacement only when its absolute value
is at most 16 centiseconds. No clipping, alternate choice, guard
combination, threshold sweep or production change is permitted.

#68 separates the combined endpoint intervention: start-only accounts
for all 44 fewer character errors, whereas end-only B2 has exactly
1,978 errors, unchanged from stable. B2 improves end F1 at 100 ms
from 34.94% to 39.54%, but adds one CHECK line, 17 review units,
778 cs flagged-duration union and fails mandatory gates.

#69 reconciles all 349 fixed assignments. The B2 end tail p90 is
unchanged at 3,200 ms on the fixed cohort; rematched p90 increases to
3,360 ms, with assignment churn. The two prospectively defined risk
strata both have net absolute timing benefit, not net harm:

| Proposed guard risk | Pairs | Improved / worsened | Worsened above 500 ms | Net absolute delta (ms) |
|---|---:|---:|---:|---:|
| Low margin below 0.05 | 93 | 55 / 36 | 18 | -4,080 |
| Displacement above 16 cs | 43 | 35 / 7 | 4 | -5,860 |

These are descriptive existing B2 observations, not guard
counterfactuals. Rejecting these movements has no demonstrated
positive safety effect and could eliminate beneficial movement.

## Decision

Neither prespecified guard meets the #69 risk-support condition.
Defer both without implementation. Do not use observed tails to
invent new bins or tune a cutoff, and do not carry the rejected
start-only or combined policy into the end branch.

## Consequences

NEXORA Workboard job `237ea770de3d481a9fa41466f711eaae` successfully
recorded `70-guards` as deferred without an attempt; ledger SHA-256
`8934e6af9e6d774b75dbe3ebfe4e2ab95f82f92ada0d4fd59d3bbbf04699776e`.
Conditional guard implementation/tests are not applicable and not
claimed passed. #68 and #69 each have 12 synthetic tests and exact
registered parity as evidence. No new validation replay, model
training, frozen test, #44 omission claim or release.
See [endpoint attribution](../V43_ENDPOINT_ATTRIBUTION.md),
[fixed-tail report](../V43_FIXED_TAILS_REPORT.md) and
[registered protocol](../V43_DEVELOPMENT_PROTOCOL.md).
