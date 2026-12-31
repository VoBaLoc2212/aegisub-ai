# ADR 0002: Bounded train-only hard-example curriculum

Status: Accepted as opt-in experimental tooling; candidate not selected.

## Context

The V4 character head showed better known-phrase recognition, but its
whole-song correction did not beat the existing Singing V3 preview.
Uniform sampling may underrepresent difficult acoustics and rare units.
Increasing sampling must not introduce test leakage, discard easier
examples, or magnify inaccurate alignment labels.

## Decision

Use a frozen compatible parent CTC to score training clips only. Build
a reproducible weighted sampling plan for extra clips, with at most
30% additions, per-group caps and no repeated extra within an epoch.
Keep every base clip, exclude uncertain timing and transcript-only
sources from extra sampling, preserve validation, and retain exact
plan/parent provenance and a fresh optimizer. Expose it with the
explicit `--hard-mining` continuation option.

Evaluate on validation only during AgentLoop development. The first
continuation misses the meaningful-gain criterion relative to run1;
do not evaluate it on test or deploy it. Code remains candidate-only.

## Alternatives

Unbounded hard mining risks overfitting label noise. Random oversampling
does not target a known error mechanism. More CTC epochs alone are not
a credible next experiment after the observed plateau.

## Consequences

The optional curriculum is repeatable and inspectable but increases
training compute by up to 30%. It did not improve full-song CER on the
current validation. Prefer a distinct sequence discrimination or
acoustically constrained rescoring experiment next; retain stable
checkpoints and the frozen regression budget.
