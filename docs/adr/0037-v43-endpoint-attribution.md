# ADR 0037: Isolate endpoint-side effects before guard selection

## Status

Accepted for development in Issue #68; no serving change.

## Context

The historical #43 endpoint-only comparison pooled start and end
movement, with a meaningful CER gain but CHECK/joint regression. It
cannot attribute the effect to either endpoint. The same development
cohort has prior selection exposure.

## Decision

Use the preregistered #62 four-row comparison, existing #43 model and
same locked recognizer/Timing V2. Separate B0 unchanged, B1 start-only,
B2 end-only and B3 historical combined policy, with exact B0/B3 parity
before interpreting B1/B2. Preserve opposite input endpoint, unit
ordering, recovered-line guards, duration and nonoverlap. Record
proposal/rejection/accepted/final movements and persistent slot/source
identity; untrackable fixed pairs stay unavailable. Use the #43
validation-only cached adapter with metadata first, not any broad
inventory capable of opening frozen sources. Bind exact source and
approved input receipts and require an opened #62 stage ledger.

Apply #63 exact metrics and absolute review workload, #42 time-only
matching, paired group uncertainty and integer interaction contrast.
No new model fit, calibration, threshold or segmentation change.

## Consequences

This is a repeated development attribution diagnostic, not an eligible
candidate or blind accuracy estimate. Only actual B2 and subsequent
fixed-pair tail evidence can justify a preregistered end guard. Negative
or incomplete evidence can stop #70/#71. No raw lyric/audio/feature
or private geometry output is published and no frozen test is opened.

See [endpoint attribution protocol](../V43_ENDPOINT_ATTRIBUTION.md).
