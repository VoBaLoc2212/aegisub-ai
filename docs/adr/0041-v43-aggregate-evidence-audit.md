# ADR 0041: Audit registered V4.3 evidence without replay

## Status

Accepted for Issue #72 independent aggregate audit. #73 remains a
separately registered decision.

## Context

The 12 development recordings were repeatedly reused; a row count is not
independent generalization evidence. #47's 52 actual rows produced only
11 distinct exact quality vectors plus 12 diagnostic oracle rows. New
#64 feasibility and #68 endpoint attribution must be separated from
actual mapper/guard outcomes that never ran. #65 was blocked, so coverage
beyond the fixed matched subset remains unknown.

## Decision

Run a bounded metadata/aggregate auditor against #62's append-only ledger
and immutable registration. Prospective source/input receipt followed by
a single open #72 attempt is required before parsing outcomes; reject
changed digest, cohort, stage, denominator, or unregistered retry.
Verify archived source bytes where available; label exact source and
line-ending reconstruction distinctly, and disclose missing bytes.
Re-open only approved aggregate and metadata paths; never read or hash
opaque private traces, raw labels/media, model/feature bytes or held-out
artifacts. A manifest's recorded digest is not fresh payload verification.

Recompute exact whole-song pooled gates/metric vectors from approved
counts; carry paired macro, group bootstrap and leave-one-group-out
summaries only if their existing aggregate pooled results and group
metadata agree. No private paired data recomputation and no individual
letter resampling. Report duplicate vectors and shared comparator,
diagnostic oracle ceilings, unavailable measurements, adverse timing
tails, review volume, and validation/training-fold exposure. #69 auxiliary
strata depart from preregistered bins: explicitly downgrade them to
exploratory; no new replay or positive advancement based on them.

## Consequences

This is a reproducibility and comparability audit, not a model
improvement. Missing #65 evidence and conditional deferrals remain
visible; no model is promoted or combined. An actual independent
generalization claim requires separate future authorization and
evidence; no frozen test is opened. Keep stable serving pending #73.

See [audit protocol](../V43_EVIDENCE_AUDIT.md).
