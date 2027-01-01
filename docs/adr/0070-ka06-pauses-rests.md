# ADR 0070: Pause intervals remain reversible suggestions; retain stable

- Status: accepted
- Date: 2027-01-01
- Issue: #136 / KA06 / Roadmap #96

## Context

Low energy alone cannot establish silence. Falsely shortened quiet
vocals harm timing. KA01 rejects empty-pipe rest syntax and its
Japanese compound boundary failure remains unresolved. KA02 supports
zero-lexical-width authored rests as numeric evidence; the current
editor canonicalizes empty karaoke tags to implicit gaps. KA09 v1
requires fixed source IDs/text/rests; new explicit rest IDs are not
eligible timing changes.

## Decision

Build only an independent synthetic pause-only sidecar prototype,
disabled by default with sustain disabled. Freeze complete 2 cs
frame support, gap length 12–150 cs, 8 cs spoken remainder shared
with KA04, energy/vocal/pause/boundary thresholds and matching before
scoring. Detect only a supported quiet run ending exactly at the
next onset of a touching spoken pair. Never change source text,
unit starts/IDs/rest flags, authored rests or locks, line duration or
existing gaps. Only the flexible preceding spoken end can be trimmed
in an explicitly approved reversible copy. Weak, missing, overlapping
or impossible evidence is review-only; line-edge and micro-gap cases
are not new rests.

Use existing supported implicit-gap and authored whitespace-rest
ASS representations. Warn/refuse unsupported empty-pipe or authored
empty-text/editor encodings before lossy conversion. No parser,
model, serving, storage or feedback path is activated. No new
explicit rest ID in the fixed-ID candidate. Exercise preview/import/
Undo/Redo/Save/reopen/k/kf only with synthetic fixtures.

## Consequences

The fixed challenge improves some aggregate gap and endpoint counts,
but a confidently wrong quiet-vocal case harms one synthetic family
and additional review effort fails mandatory KA09 gates. Actual KA01
comparator audit remains blocked; toy runtime/model metadata and
challenge outcomes do not establish real improvement. Keep current
align_romaji timing and fallback. Do not retune on these outcomes,
combine duration/sustain interventions or promote a candidate.
Any future acoustic adapter, representation change, independent
evidence/score or model update requires separate owner authorization
and preregistration. See [KA06_PAUSES_RESTS](../KA06_PAUSES_RESTS.md)
for exact results, negative findings and reproduction.
