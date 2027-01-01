# ADR 0055: Keep karaoke boundaries synchronized with dialogue line edges

- Status: accepted
- Date: 2027-01-01
- Issue: #139

## Context

Studio represented karaoke units with absolute centisecond spans but
proportionally rescaled all unit edges whenever the user edited a line
Start or End. That can unexpectedly move a correctly timed interior syllable.
Aegisub uses line bounds and adjacent syllable markers on a common clock.

## Decision

Apply the line-edge semantics described by Aegisub's
[SetLineTimes](https://github.com/TypesettingTools/Aegisub/blob/master/libaegisub/ass/karaoke.cpp)
and [ApplyLead](https://github.com/TypesettingTools/Aegisub/blob/master/src/audio_timing_karaoke.cpp)
without copying upstream implementation. Use a shared centisecond retime
operation for Start/End fields, keyboard increments, playhead mark buttons,
waveform drags and karaoke-preserving line splits. Keep internal edges
absolute; adjust touching exterior units, retain explicit gaps and clip
exterior units only as necessary. Reject a result that violates positive
unit duration or ordered bounds instead of producing Aegisub's zero-length
syllables. A coincident outer marker is a single line edge and is immutable
inside the temporary split session. Preserve other independently editable
edges and existing undo/redo, save and export contracts.

Use the same karaoke-presence classifier for the visible ♪ indicator on
the result and editor lists. Exclude legacy plain proxies. The accessible
label describes karaoke k/kf availability, not the selected export style.

## Consequences

Changing line edges no longer silently retimes interior lyrics. Severe
trims that would swallow a syllable require manual segmentation or timing
correction first. No changes to model generation, feedback scope, training,
existing data or production selection are implied. Synthetic unit and
isolated browser tests validate mechanics without accessing private music.
