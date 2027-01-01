# ADR 0010: Adopt an Aegisub-inspired browser timing workbench

## Context

The owner requested a desktop subtitle editor-like layout rather than the
previous dashboard wizard. The existing Studio serves same-origin frontend
assets and generated results backed by immutable persistent jobs. The
primary workflow should show playback, timing and subtitle rows together
without making unsupported manual edits appear persistent.

## Decision

Replace the sidebar/dashboard presentation with a compact menu/toolbar,
collapsible project input and history, a two-pane playback/timing workspace,
read-only selected-line inspector and a full-width subtitle grid. Keep
existing API routes, input/result state, retry and export logic intact.

Decode the selected browser File for the waveform using OfflineAudioContext.
Restrict waveform work to 64 MiB and six minutes, resample the display-only
buffer to 8 kHz, bound its envelope to 4096 bins and at most eight channels,
and allow one decode in flight with stale-file suppression. Reject unsupported
decoding honestly; retain the subtitle timeline and preview/Generate
functionality. Do not send media to a service for visualization or synthesize
a waveform. The audio track is the browser's default, not necessarily the
track configured for AI processing. Add zoom, click/keyboard seek, visible
line selection and previous/next controls. Keep manual timing/lyric editing
read-only until an explicit persisted editor is implemented and tested.

Add a structured technical issue template, focused frontend tests and run
the deterministic Node checks alongside existing Python jobs in CI.

## Consequences

The same local jobs, playback, karaoke highlighting, retry comparison and
ASS export remain available in an editor-inspired layout. Large or unsupported
browser media can still use the existing timeline and backend workflow,
without a waveform. The renderer is an overview, not sample-accurate waveform
editing or a replacement for Aegisub's editor. No model, source data, API,
worker runtime, output artifact or deployment change is made.
