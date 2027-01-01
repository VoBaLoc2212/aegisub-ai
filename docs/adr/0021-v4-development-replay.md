# ADR 0021: Immutable validation-only development replay

## Context

Both matched-budget #30 arms failed meaningful gain despite smaller
known-window CTC errors in the expanded arm. P0 requires evidence on
generation, filtering, ranking and coverage without modifying old locks,
training weights or using regression test features.

## Decision

Create a dedicated diagnostic CLI for the two historical arms, pinned to
the published checkpoint, receipt, V3 parent and lock identities.
Verify the current development context and every unchanged stable source
fingerprint. Treat only the instrumented decoder/evaluator as changed
code, verifying their historical lock values and recording current hashes.
Replay the original twelve-song baseline and fixed eight configurations,
then require historical leave-one-song-out candidate parity, including
all threshold variants, before publishing results. Use the pure oracle
and temporal coverage helpers on matched phrases, and pair only unresolved
live generation misses with offline reference-window search. Give the
search callback no reference text. Use exclusive private per-arm output
directories; publish only aggregate evidence. Reverify original artifacts
and current hashes on completion.

## Consequences

Source provenance or replay drift aborts rather than silently changing a
benchmark. The diagnostic can explain observed candidate-stage losses
and boundary sensitivity without making unsupported acoustic claims.
Historical validation files and locks remain immutable; the independent
release and frozen test gate are untouched. Actual real-data execution
and conditional experiment selection are separate subsequent actions;
this implementation is tested only with synthetic fixtures.
