# ADR 0023: Development-only V4 N-best search benchmark

## Status

Accepted for implementation by Issue #39. This decision authorizes
a validation ablation, not real model promotion, a test run, or automatic
subsequent phases.

## Context

Both controlled V4 arms leave 377 of 482 matched incumbent edits after
generated-oracle fallback. Corrective exact candidate coverage is only
3/92 and 5/92; surviving minima are 400 and 397. The original selected
designs use mode none. A bounded search ablation can reveal missing
hypotheses without attributing the action gap to ranking prematurely.

## Decision

Use opt-in deterministic CTC N-best policies, preserving default V4
behavior. Use a separate development CLI, the #38 immutable lineage
verification, pinned Phase 0 output hashes, identical validation
windows/evidence, fixed matched IDs, and the existing #36 offline oracle.
Run E0 to exact parity before other six-row protocol settings; preserve
the incumbent fallback, filters, selected design, and all held-out
restrictions. E5 is not preregistered and will not run.

Record code and environment, six policies, seed 931, one warm-up,
three repetitions and resource limits before inference. Measure
beam-only and V4-stage component-summed latency separately, with
common acoustic extraction reused across settings, and Torch allocated
memory separate from sampled device use. Recommend only benefit that
survives generation filtering and is within <=2x E0 median V4-stage time
and <=4 GiB peak Torch allocation. No reference input to the decoder,
no test-split argument and no mutation of historical reports.

Aggregate-only output is reportable. The private raw traces and IDs never
leave the workspace; no new checkpoint is created.

## Consequences

The experiment measures search-vs-acoustic uncertainty at fixed model
weights and evaluates exact as well as partial corrections. The matched
subset is not whole-song accuracy; the fixed no-rewrite design cannot
establish applied rewrite safety. The latency scope is not user-job
latency and three repeated workloads support descriptive, not inferential,
statistics. A negative result completes the ablation; no automatic
downstream training, filter edits, ranking changes or deployment follow.

See [benchmark protocol](../V4_NBEST_BENCHMARK.md) and
[Phase 0 report](../V4_PHASE0_DIAGNOSTIC_REPORT.md).

## Measured decision

Both arms passed parity. E2 saved seven surviving-oracle edits each
within the fixed budget (1.34x / 1.25x E0 median V4-stage seconds).
Use E2 only in a separately authorized development follow-up; E1 had
no gain and E4b exceeded runtime budget. No production change or
model eligibility follows. See [final report](../V4_NBEST_BENCHMARK_REPORT.md).
