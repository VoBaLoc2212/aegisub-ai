# ADR 0025: Isolated fixed-E2 generation filter diagnostic

## Status

Accepted for Issue #40 development evaluation only.

## Context

Issue #39 finds moderate N-best oracle gains after filtering but a
potentially exact correction lost in each arm. Existing filters are
ordered, short-circuiting rules, so the first rejection frequency cannot
identify the effect of removing one constraint. Actual selected historical
mode is none; an action gap does not establish faulty ranking or safe
rewrite. Timing feasibility cannot be assumed from candidate text.

## Decision

Pin both private E2 and historical validation receipts; reproduce full E2
trace and candidate universe, materialize all inference-side evidence once
and replay only one gate at a time. Predeclare six F0–F4 variants (split
lower/upper limit) and retain every hard guard. Timing variant only
tightens feasibility using existing rewrite methods; keep the incumbent
fallback and unchanged original ranking. Three fixed downstream diagnostic
policies (original selected none and historical sparse/aligned) are
evaluated independently, with no calibration threshold tuning or production
selection. For CHECK metrics only, fit baseline F0 other-song validation
models per leave-one-song-out fold, freeze fits across policy variants.
These validation-label-dependent diagnostic models do not enter ranking or
production. Measure both oracle and actual paired harm with non-regression
gates.

## Consequences

The historical E2 oracle can expose isolated filter bottlenecks without
new candidate generation or altered recognition weights. Looser gates may
increase available text without enabling safe downstream rewrite, and
tightened timing may decrease theoretical oracle coverage. A well-supported
negative result or oracle-only gain is acceptable. No automatic promotion,
training, frozen-test scoring, release or deployment follows. Any #41
ranking work must be independently scoped to the surviving candidate
evidence, with its own abstention safeguards.

See [preregistered protocol](../V4_FILTER_BENCHMARK.md)
and [N-best report](../V4_NBEST_BENCHMARK_REPORT.md).

## Actual decision

Keep F0. F1b rescues one exact alternative per arm, but no filter variant
achieves positive paired applied savings under either active mode. F4
reveals a timing-feasibility bottleneck. See [report](../V4_FILTER_BENCHMARK_REPORT.md).
