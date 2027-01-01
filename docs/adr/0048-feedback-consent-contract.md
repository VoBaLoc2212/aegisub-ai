# ADR 0048: Versioned explicit feedback and scoped provenance

- Status: accepted
- Date: 2027-01-01
- Issue: #97

## Context

Studio's edited browser-local timeline can differ from immutable generated
results, but EDITED, saved rows, CHECK status and filenames are not consent,
training targets or verified recording-family provenance. Future feedback
requires explicit evidence and separate lifecycle from ordinary editing.

## Decision

Adopt the offline v1 schema and pure validator in FEEDBACK_CONTRACT.md.
Require opaque immutable event IDs, idempotency keys, parent/supersession
receipts, canonical integer-centisecond source and edited revisions,
model/decoder/track/recording-family provenance, and separate event kinds
for human observation, explicit confirmation, preference, AI assessment
and personal display style. Unknown provenance is unpaired, not fabricated.

Separate the destination local_only from selected scopes (statistics,
timing, text, features, audio), consent version/purpose/time/rights and
withdrawal. Default no contribution. A statistics-only allowlist has no
stable IDs, text, paths, receipts, exact timestamps or media; rare
combinations retain re-identification risk. Store only explicitly
approved projection, and protect durable withdrawal receipts outside
the immutable event. No unknown versions or raw job objects.

Use sorted compact UTF-8 canonical JSON and safe integers with a shared
browser/Python digest vector. The preliminary admission gate fails
closed without separately authorized research and independently
verified provenance and lifecycle state; local review is not training.
Even an eligible synthetic record is not a release or experiment decision.

## Consequences

No Studio save/play/export behavior, backend route, model or holdout
changes in F0. Snapshot #98, diff #99, local queue #100 and UI #101
consume this common contract. Queue must enforce transactional ownership,
idempotency, revision, supersession and tombstone semantics; future F5
adds final dataset admission. The browser digest helper is not yet wired
into the UI. Synthetic fixtures only, no user media, no network transfer.
