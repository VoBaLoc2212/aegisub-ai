# ADR 0029: Aggregate validation-only final gate decision

## Status

Accepted for Issue #47 roadmap decision only.

## Context

Phase 0 controlled V4 arms were ineligible; #39 search improvement was
oracle-only; #40 and #41 identified no eligible actual correction policy.
#42 and #43 measured boundary weakness and actual interventions. #44
is deferred absent independent omission evidence. #45 verified no new
pair and cannot justify #46 expansion training.

## Decision

Use a fixed allowlist of immutable aggregate-only receipts. Verify
historical source and lineage links without opening model weights, raw
private evidence or frozen test. Distinguish oracle diagnostics and
reference/label audits from actual full validation metrics. Recompute
unrounded five non-regression metrics and meaningful gain thresholds
from integer counts with exact rational arithmetic, cross-check the
existing serving evaluator and refuse any mismatch. Retain each
experiment's branch-specific safety constraints, do not pool different
arms or combine failed interventions. A single fully eligible validation
candidate may warrant separate review, not scoring or deployment.
If none qualifies, retain stable Singing V3 + Timing V2 and keep the
frozen regression set untouched. Historical regression metrics stay in
a separate context section and are not used in any gate.

## Consequences

An auditable negative decision completes the roadmap without spending
the frozen regression set. Future work must identify a genuinely
independent improvement rather than combining failed branch changes.
The existing stable serving pipeline, corpus receipts and user-facing
Studio remain unchanged. See [decision protocol](../V4_VALIDATION_DECISION.md)
and the final aggregate report after verification.

## Actual decision

Zero eligible candidates among all verified rows. Retain V3 + Timing V2;
#44 and #46 remain deferred. No frozen regression or release. See [report](../V4_VALIDATION_DECISION_REPORT.md).
