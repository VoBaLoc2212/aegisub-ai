# ADR 0054: Explicit bounded local ASS track discovery

- Status: accepted
- Date: 2027-01-01
- Issue: #122 / Roadmap #96

## Context

The current Manual Editor can flatten Dialogue events from a full ASS script
into one timeline. A complete Aegisub file may contain lyrics, translations,
effects, comments and duplicated layers. Importing every event or silently
stripping unsupported override tags risks replacing a valid timeline with an
incorrectly mixed reference.

## Decision

Parse only the declared Events Format from bounded UTF-8 input, group supported
rows by exact style, layer and karaoke evidence, and use script/name hints
only for presentation. Preserve exact centisecond timing, original row order
within the chosen track, literal text, whitespace rests and implicit empty
gaps. Reject unsupported event syntax/render constructs rather than strip
them. State per-event exclusions and rendering losses. A default is offered
only for a unique supported karaoke candidate without effect/translation
hints; the user must choose explicitly when ambiguous and confirm import in
all cases. Supported plain or hinted tracks remain manually selectable.

The local preview does not mutate, store, collect or upload the input. The
existing editor import and Save remain separate. Structural or budget failure
leaves the timeline unchanged. Data is rendered only as text, never as markup
or executable ASS. Follow CL04 and CL06 for full replacement transaction and
reference pairing; CL05 does not assert evidence/consent or eligibility.

## Consequences

Imported rows do not preserve ASS styles, effects, metadata or render-mode
semantics. Layer/style hints can be wrong and users must review. Invalid or
unsupported individual rows are excluded with reasons. No model or stable
serving changes, provider calls, or private data processing are introduced.
