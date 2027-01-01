# ADR 0027: Fixed E2/F0 candidate ranking and abstention diagnostic

## Status

Accepted for development evaluation of Issue #41 only.

## Context

Issue #39 identified modest oracle improvements in broader N-best search.
Issue #40 isolated generation-filter effects but no eligible active
correction gain. Existing historical selected mode is none, so an action
gap alone cannot diagnose ranking. The original active sparse/aligned
configurations need an explicit comparison to a deterministic keep-or-
rewrite policy before considering a ranking change.

## Decision

Pin exact E2/F0 candidate sets and receipts, reproduce actual historical
sparse/aligned F0 traces and whole-song calibrated counts, and keep every
generation filter, timing guard and incumbent fallback. Evaluate R0
(existing first eligible), R1 (fixed inference-side utility and explicit
abstention within historical gates), and R2 (same score but replaces
only original mean-delta floor, separate downstream threshold ablation).
Predeclare weights, gain/margin and tie/missing-evidence fallback;
no ranking features derived from references and no fitted weights.
Measure timing-legal and confidence-eligible oracle subsets independently
of actual application. Dispatch only the chosen candidate to the existing
design and verify full timing and text invariants; the trace retains all
survivors. Evaluate matched harm and whole-song safety gates using the
same baseline other-validation-song F0 diagnostic calibration frozen
across alternatives. Never use calibration outputs as ranking evidence.

## Consequences

A lack of better eligible candidates is a coverage or eligibility issue,
not a ranking defect; a different confidence policy is not a pure rank
improvement. Aggregate gates and matched safety must be reported regardless
of outcome. No production deployment, frozen-test scoring, training or
candidate promotion follows. The broader model decision is separately
recorded in #47. See [full protocol](../V4_RANKING_BENCHMARK.md).

## Actual decision

R0 has no better eligible matched alternatives. R1/R2 fail whole-song
nonregression; retain incumbent. See [final report](../V4_RANKING_BENCHMARK_REPORT.md).
