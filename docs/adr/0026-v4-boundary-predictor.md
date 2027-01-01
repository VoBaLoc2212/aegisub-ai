# ADR 0026: Development-only annotation-proxy boundary predictor

## Status

Accepted for implementation in Issue #43; no production change.

## Context

Issue #42 proved the label archive can produce reproducible train-only
annotation boundaries and that phrase segmentation errors persist across
positive-overlap matching sensitivities. End event F1 was 34.94% at
100 ms, but conditional near-hit signed errors do not establish global
under-extension. Existing V3+Timing V2 serves; two V4 arms remain ineligible.

## Decision

Train a small CPU classifier from #42 eligible first/last timed-text
unit proxies and pinned paired acoustic embeddings, excluding all
held-out training and unlabeled negatives. Record fit bounds before
inference. Use a validation-only adapter with exact full historical
baseline parity; compare no change, endpoint-only and then bounded
split/merge before the same locked recognizer and Timing V2. Inference
cannot consume reference text or timing. Keep recovered lines, ordered
units and source linkage; fallback on infeasible or invalid windows.
Require both existing whole-song nonregression/meaningful gates and
specific boundary nonregression, meaningful gain, validity and resource
limits. No changes to default serving, frozen test or calibration.

## Consequences

This isolates the effect of bounded windows from changes to the acoustic
recognizer. Annotation-proxy boundaries are not independent acoustic
ground truth, so we report geometric assignment and signed/full errors,
not vocal onset accuracy. Partial timing improvements may fail safety
or model eligibility; that is a valid negative outcome. No automatic
deployment. Model/checkpoints, raw data and individual timelines remain
private.

See [preregistered protocol](../V4_BOUNDARY_PREDICTOR.md) and
[Issue #42 report](../V4_BOUNDARY_AUDIT_REPORT.md).

## Actual decision

Endpoint-only improves CER and end F1, but CHECK and joint gates fail.
Split/merge also increases fragmentation and severe unchecked errors.
Neither eligible; retain baseline. See [report](../V4_BOUNDARY_PREDICTOR_REPORT.md).
