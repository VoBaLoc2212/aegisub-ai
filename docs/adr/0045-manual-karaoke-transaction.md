# ADR 0045: Atomic karaoke split and timing session

- Status: accepted
- Date: 2027-01-01
- Issue: #89 (including local waveform fallback)
- Supersedes the split-mode timing restriction in ADR 0044.

## Context

A developer preview placed text at the top of the waveform and used
native-inspired split hover/cut interaction. The user wants split,
merge and unit timing to be one editable session, with provisional
labels visible immediately, Space auditioning the selected unit
and one tick saving both kinds of edits. Musical rests should have
their own timing, and a real waveform should be available when
browser decode cannot handle the selected container.

## Decision

Maintain an independent working line in the split session. Build
the live waveform, caption, unit selection and durations from it.
Allow internal boundary drags and numeric durations in session, but
never implicitly commit from another editor action. Every split/merge
repartitions the current provisional intervals. Reject invalid units
without replacing valid working state. The tick commits one line
snapshot to the existing undo/redo history; cancel discards the
whole session. Keep current line bounds fixed during the session.

Preserve the contiguous strip, with four-pixel spacing only at
actual cut edges, hover overlays and normal arrow cursor. A selected
whitespace rest is a positive timed unit without added spoken text,
including explicit Hi | | ru syntax; existing implicit gaps remain
supported. ASS stores literal timed whitespace. Focused waveform or
strip Space auditions the chosen unit, and the focused split strip
uses Enter to toggle cuts. Ctrl+P and line Space elsewhere remain.

Show committed karaoke status/count separately in the subtitle grid.
The Kara column marks ♪ and spoken-unit count (rest excluded), or —
for plain; the selected row alone shows a distinct provisional draft
marker until ✓ or ✕. Accessible descriptions report rests and draft
counts. Never expose a draft as a committed result.

Retain browser decode as the fast path. Expose explicit authenticated
local waveform extraction upon failure or resource limit, sending
no file automatically. Validate real 10-ms normalized peaks, use
their own timing clock, show progress and cancel, abort/stale-guard
on replacement/close. No fake waveform, project record, model or
external upload.

## Consequences

Official Aegisub audio_karaoke.cpp AcceptSplit (lines 411–420) and
audio_timing_karaoke.cpp GetPrimaryPlaybackRange (lines 210–220)
inform current selection/range and split presentation. The native
application has separate split and timing operations; combining them
in a single web transaction is the explicit user request.
See ADR 0044 for source paths and inspected blob identities. No native
source code is copied, and the native application is untouched.

A rest without any existing whitespace is not an independently
insertable zero-text unit in this version. Users can insert a space
and split around it. Preview playback stop remains browser-clock
bounded, not sample-exact. Codec failures may still prevent playback
even when the real waveform is extracted locally. Canceling a client
request cannot promise immediate interruption of server-side decode;
the backend bounds processing and removes its temporary input.
Tests cover atomicity, timing preservation, rest ASS roundtrip,
focused audition, actual pointer gestures and the mock frontend
waveform contract; backend tests verify actual local extraction from synthetic WAV, MP4 and a late-starting PCM MOV.
The local front-end suite passes 50 tests, and the isolated Chrome
scenario passes 14 interaction checks including grid status. No private
media or native application access is required.
