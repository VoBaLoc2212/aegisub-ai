# ADR 0022: Prioritize search coverage and boundary audit after Phase 0

## Context

Both #30 candidates were replayed under the #38 diagnostic protocol with
104/104 historical config/threshold parity each; whole-song selected CER
remains 16.7826% and both are ineligible. In conservatively one-to-one
matched phrases, generated oracle leaves 377/482 incumbent edit errors;
only 3/92 and 5/92 erroneous incumbents have an exact generated
alternative. Generation-filter loss is 23/20 edits and design/action gap
82/85 under selected mode=none. No exact erroneous-phrase alternatives
are lost in generation filters. Only 131/363 reference phrases match
one-to-one; positive overlap is conservative and paired reference-window
sensitivity recovers 13 edits net in each arm, not a whole-song result.
See [Phase 0 report](../V4_PHASE0_DIAGNOSTIC_REPORT.md).

## Decision

Complete #38 and the Phase 0 diagnostic scope. Recommend separately
authorized bounded N-best/early-agreement search experiment #39 and
boundary-label audit #42 before further training. Defer filter and
ranking interventions pending meaningful candidate-stage evidence; defer
boundary predictors/recovery pending label and omission evidence. Defer
additional corpus/training #45–46 until acoustic needs are isolated.
Leave #47 as a future decision after separately authorized experiments.
Retain Singing V3 + Timing V2 production and immutable historical locks.
No frozen regression inference, model promotion or deployment in P0.

## Consequences

The work prioritizes measured bottlenecks and explicitly separates search,
filtering, action policy and segmentation hypotheses. Conservative
matching covers only part of the whole-song denominator, and oracle gains
do not imply achievable production gains. All future experiments remain
validation-only with the existing quality and privacy gates until the
owner separately authorizes regression or release.
