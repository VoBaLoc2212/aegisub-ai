# ADR 0044: Native-inspired karaoke strip and timed audio labels

- Status: accepted
- Date: 2027-01-01
- Supersedes the split-strip presentation in ADR 0043, not playback safety.

## Context

The earlier Manual Editor used individual grapheme divider buttons
and duration inputs inside the unit display, which occupied extra
space. The user requested native Aegisub-like behavior: text centered
at the top of timed audio regions, a compact contiguous text strip,
ordinary cursor, transient divider under the mouse, click to split
or merge, and exact single-unit audition.

## Decision

Use a dark purple audio waveform with bold white text at the top of
each timed region (center if it fits; left-align and clip otherwise).
Render normal karaoke units as adjacent text cells separated only by
thin cyan edges. Expose the selected duration in one neighboring
editor rather than in every cell. Click the body of a unit on the
strip or waveform to select and audition its exact start/end; seek
outside the body. Pointer-captured handle drags adjust timing without
a post-drag audition. Ctrl+P, Space and loop semantics remain as in
ADR 0043.

Split mode renders contiguous grapheme spans, not divider buttons.
Existing cut and hover markers are positioned overlays, with no
layout gap. Nearest legal interior grapheme cut wins; a nearby
existing cut within three pixels takes precedence and red signals
removal. A pointer click toggles that draft cut immediately; clear
hover on leave. Keep explicit red X and green tick at the left.
Provide arrow-key and Enter/Space fallback for the focused split
control and Escape cancellation. Preserve exact lyric text, original
compatible unit times, positive ordered centiseconds, CHECK and one
undo operation for a confirmed split or drag.

## Behavior references

Official Aegisub sources inspected for interaction behavior only:
[audio_karaoke.cpp](https://github.com/TypesettingTools/Aegisub/blob/master/src/audio_karaoke.cpp)
(master blob 4869e3a1da28af1575103adff5fd82d79ee6dac7), its rendering
and mouse separator handling;
[audio_display.cpp](https://github.com/TypesettingTools/Aegisub/blob/master/src/audio_display.cpp)
(blob 5c24060be18618d241b4c99ed70ad162c750016d), timed label placement;
and [audio_timing_karaoke.cpp](https://github.com/TypesettingTools/Aegisub/blob/master/src/audio_timing_karaoke.cpp)
(blob 57b41813d7db19882cc0d3e39a1b4041bf9ca38e), current-syllable
timing selection. Studio uses independently authored JavaScript,
DOM and canvas code, not copied native C++. The user's single-click
audition is an intentional web adaptation.

## Consequences

No model, backend, project data, export format, locale catalogs or
native application changes. A browser preview remains codec- and
media-clock-dependent; it does not implement the full Aegisub audio
engine. All interaction tests use synthetic silent media and ASS.
Real mouse tests verify normal/split distinction, zero spacer gaps,
arrow/resize cursors, nearest cut toggle and red hover, top label
coordinates and size, exact cell/waveform unit stop, ordinary seek,
drag/undo/redo and no browser-origin prompts.

## Alternatives considered

- Separate physical divider buttons: rejected because they displace
  text and do not match contiguous native interaction.
- Permanent numeric editor per unit: rejected for visual crowding.
- Copy native C++: rejected; independent browser implementation
  matches the requested interaction while retaining the existing
  Studio architecture.
