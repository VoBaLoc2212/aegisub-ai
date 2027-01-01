# ADR 0031: Preregister V4.3 grouped research protocol

## Status

Accepted for Issue #62. Prospective development research only.

## Context

The previous roadmap found zero eligible full-validation interventions.
The same original 12 development songs have influenced repeated choices.
Existing checkpoints have prior exposure to training groups, and historical
CHECK calibration depends on development labels. Neither ordinary LOSO
nor resampling establishes fresh generalization under repeated selection.

## Decision

Register a metadata-only immutable protocol and private five-fold
recording-family partition before any new validation result. Exclude
the weak pair from all boundary targets and all heldouts from folds.
Do not fit or train new recognition or boundary models in this roadmap.
Use fixed engineering settings, preserve E2/F0 and historical R0/
calibration, compare one bounded mapper only if supported, isolate
B0–B3 endpoint input effects and at most one confidence or displacement
guard each. No outcome-dependent threshold sweeps, guard weakening or
blending failed interventions. Exact shared quality and absolute burden,
full branch safeguards and explicit missing-evidence blocking.

Use a maximum seven initial validation replay stages and one strictly
technical failure-only retry per replay stage before any usable outcome
was accessed, with immutable input hashes. Append-only attempt records
and explicit deferred/blocked outcomes. Base protocol cannot change;
any exceptional independently supported prospective amendment needs
separate versioned receipt and owner-reviewed verifier/PR before the
affected first attempt. No test access, source expansion, raw data
publication, production change or deployment.

## Consequences

Registered folds are useful for prospective independent training-only
work, not unbiased estimates of already exposed checkpoints. Repeated
development measurements remain exploratory; paired uncertainty is
descriptive. Negative, blocked and deferred outcomes can complete
research. #72/#73 must account for every registered row and recommend
at most one separate-review candidate or retain stable serving.

See [V4.3 protocol](../V43_DEVELOPMENT_PROTOCOL.md).

## Actual registration

Verified protocol SHA-256 `e16c469044c11ecf54edbf5671038209185fe2aa739eabeed73eba617923eec6`.
108 train pairs / 104 recording groups, folds 22/22/22/21/21;
107 timing and one recognition-only, unchanged 12/12 heldouts metadata.
See the [registered protocol](../V43_DEVELOPMENT_PROTOCOL.md).
