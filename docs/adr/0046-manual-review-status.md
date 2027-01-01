# ADR 0046: Manual Editor workflow and Studio preview controls

- Status: accepted
- Date: 2027-01-01
- Issue: #92

## Context

A committed manual correction to a flagged row should be identifiable
without requiring the user to clear CHECK separately or confusing it with
an untouched unflagged row. The previous one-second zoom floor and line-fit clamp also prevent fine karaoke work. Section 01 should remain dedicated to media and lyrics input. Saved edits must update the active timeline and preview, rather than remaining separate drafts; karaoke preview mode belongs with media transport.

## Decision

Keep the existing boolean review for pending CHECK; add optional edited
for corrected rows. On valid line commit or a valid atomic karaoke
transaction compare the committed prior payload (text, line and unit
bounds, unit text) with the proposed payload. Resolve prior CHECK only
on a genuine correction or explicit CHECK clearance. A manual reflag
clears edited. No-op, preview, tentative changes and cancellation never
resolve CHECK. Snapshots include both flags for undo and redo. Structural
line splits and merges resolve affected CHECK rows on valid commit.

The Manual Editor status column shows CHECK, EDITED and OK. CHECK-only
filtering still uses the review flag. Browser drafts remain backward
compatible; the existing ASS Name convention adds EDITED on export and
import. No backend schema, generated result, training data or model
change.

Add an independent viewport for horizontal zoom, removing the line-fit
floor once the user changes zoom. A logarithmic vertical H range and +/−
control the same width (10–6000 cs); pan adjusts only the viewport.
A separate V range scales displayed amplitude (0.25–4×), while Vol
changes playback volume. Known media bounds clamp the viewport.
Reference native Aegisub behavior from the official
[AudioBox source](https://github.com/TypesettingTools/Aegisub/blob/master/src/audio_box.cpp)
(blob 08fe03540e192e388f5abec097f3e8de563debe3) and
[AudioDisplay source](https://github.com/TypesettingTools/Aegisub/blob/master/src/audio_display.cpp)
(blob 5c24060be18618d241b4c99ed70ad162c750016d). The implementation is
new web code, not a native renderer. Remove the Section 01 Manual Editor
button; retain the generated-result entry and ASS import inside the
editor, without deleting existing browser storage.

Replace the separate save/clear draft UI with Save changes, a browser-local
per-job timeline revision activated only after valid commit and storage
success. Main rows, counts, timeline, preview and all visible exports use
that revision. Preserve the original AI result; exactly matching unchanged
rows retain original metadata, corrected rows do not inherit confidence.
Restore saved revisions automatically on result load and read legacy
job-specific saved drafts without deleting them. Expose a non-destructive
original/edited toggle, with server retry only on the original because its
indices and source digest refer to the immutable job. Confirmed project
history removal also removes the new revision for exactly the deleted IDs.

Move the karaoke mode/status control into the existing media transport
panel, keeping responsive wrapping and fullscreen affordances; leave
Color 1/2 controls where they are.

## Consequences

Manual correction marks a human edit, not measured accuracy. Generated
source job metrics, retry operations and source exports remain unchanged;
the active saved timeline is a separate browser-local revision, not a backend artifact. Users may mark a line
CHECK again if review is needed. No new translations are required for
canonical status tokens; the column follows the existing manual editor
Vietnamese/English label behavior.

Zoom and amplitude do not change stored text/timing or peak resolution;
zoom is bounded by the original centisecond clock. Playback volume is
independent of display amplitude.

A saved revision is local to the browser. No server job, training feedback or model change is implied.
