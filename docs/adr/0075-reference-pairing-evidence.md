# ADR 0075: Require exact selected-stream and independently associated ASS evidence

- Status: accepted for synthetic protocol; production pairing deferred
- Date: 2027-01-01
- Issue: #125 (CL06)

## Context

A filename/title, matching container or similar duration is not recording
identity. Generate decodes the selected FFmpeg audio ordinal, while Manual
waveform maps audio ordinal 0; the browser may use its default. Source-
bound snapshots and imported editable revisions do not yet provide
independent recording association, selected-stream or clock authority.

## Decision

Introduce a synthetic-only versioned pairing verifier with exact source,
selected stream, reference provenance, zero-offset clock and independent
timing evidence. Freeze bounded landmark/residual/offset tolerances before
testing. Classify verified, unpaired, ambiguous and rejected with field-only
reasons. Only verified cases return exact revision/track-scoped receipts.
Reevaluate current authority on every receipt use. A shift preview requires
explicit confirmation and a newly reviewed normalized revision; confirmation
never silently edits or verifies the current reference.

Visible Studio/import warnings explicitly distinguish selected Generate
ordinal from ordinal-0 waveform and default browser playback. Current real
imports remain unpaired but editable and exportable; no actual data capture,
new waveform API, producer activation, training authority or storage added.

## Consequences

The actual synthetic two-stream fixture shows identical container identity
does not validate the wrong stream. #126 requires fresh verified scope;
#105 retains independent producer, provenance, consent, timing, mapping
and family admission gates. Synthetic authority is not a real attestation.
The stable serving path and existing holdouts remain unchanged.
