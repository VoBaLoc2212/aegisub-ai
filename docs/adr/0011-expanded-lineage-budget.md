# ADR 0011: Fresh expanded V4 lineage and fixed optimizer budgets

## Context

The verified expanded pool retains exact historical train identities and
holdouts, but a legacy evaluator assumed one fixed manifest. A larger pool
must not silently resume an old checkpoint, validate a different dataset,
or receive a greater update budget merely because it has more samples.

## Decision

Use explicit expanded root and development-feature receipt with the verified
V3 parent, record exact source and feature context in the candidate, and
reverify the same context during evaluation row selection and frozen lock
checks. Keep legacy defaults and strict resume. Expanded mode requires fresh
full-pool training; fixed-budget comparisons use full-size batches and
per-update cosine schedules with exactly specified A/B/C optimizer updates.
Select the terminal checkpoint at each stage, then select whole-song
evaluation configuration only on validation. Reject explicit-context
failed-validation test diagnostics and automatic pipeline test selection.
Require eligible frozen validation and explicit context before any test
feature processing.

## Consequences

A controlled 100-versus-108 comparison is now possible without overwriting
historical data or training a new model implicitly. The matched update and
clip count does not guarantee identical FLOPs. Feature receipt and context
changes invalidate the frozen candidate. Existing default serving and private
assets are untouched. Real optimization and the single eligible regression
are subsequent tasks, not results of this change.
