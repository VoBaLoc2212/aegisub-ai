# ADR 0043: Bounded Manual Editor playback and karaoke operations

- Status: accepted
- Date: 2027-01-01

## Context

The Manual Editor already provides local ASS and timeline editing,
but Space toggles unbounded media playback, the existing line audition
uses a different shortcut, karaoke splitting redistributes whole-word
timings, and browser-origin confirmation prompts interrupt the
editing workflow. The user wants separate playback modes and
Aegisub-inspired horizontal custom splitting and audio boundary work.

## Decision

Keep the current editor and model workflow. Use Ctrl+P for unbounded
play-from-position, Space for the current subtitle's bounded range,
and preserve Ctrl+Enter as an alternate line audition. Text entry
retains Space. Use media-clock events, frame updates and a stop timer
to enforce the selected range, preserve pause/resume and loop, and
cancel stale limits when seeking, selecting another line or editing.

Show one horizontal karaoke strip beneath the waveform. Expose only
Unicode grapheme boundaries, allow toggling custom dividers without
changing the draft until Apply, and preserve compatible existing unit
times/gaps. Waveform start/end markers and karaoke unit handles have
horizontal resize affordances, pointer capture, non-overlap bounds,
integer-centisecond validation and one undo/redo operation per drag.
Shared edges move together when adjacent units touch.

Replace native JavaScript confirmation with explicit accessible
in-app modal confirmation and status feedback. Keep all existing
destructive-operation guards and exact history-delete snapshot. Do
not change browser-managed navigation-away protection. Preserve
existing local save/export, plain and karaoke modes, theme and
35-locale catalog behavior.

## Consequences

No AI model, recognition policy, backend result, media upload,
production job or account state changes. Local playback precision
depends on browser clocks and codecs, not sample-exact audio editing.
Custom splitting requires positive valid timings; invalid edits
fail closed. Browser-only drafts and confirmation continue to protect
the original data. Tests use synthetic text and silent audio only.

## Alternatives considered

- Make Space unbounded and keep a separate Ctrl+Enter line play:
  rejected because Space should audition the selected line.
- Automatically split or redistribute every unit by equal duration:
  rejected because it loses custom boundaries and verified timings.
- Use browser confirm for every destructive operation: rejected
  because it displays an origin-specific dialog instead of Studio
  language and styling.
