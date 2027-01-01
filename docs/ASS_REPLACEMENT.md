# Complete ASS track replacement (CL04 / issue #124)

## Workflow and privacy

Open a generated result's Manual Editor, choose Open ASS, and inspect the
bounded track preview from #122. The preview includes current and selected
line counts, extents and duration, signed differences of their earliest
start/latest end, all other track rows omitted, unsupported/excluded events,
and lossy rendering warnings. The differences are hints only: no automatic
time shift, recording verification, or implied permission to learn. If the
selected track ends after a known attached media duration, the preview warns
that the timeline must be corrected before Save/Export. Track choice is
explicit when ambiguous; a plain supported track may be selected deliberately.

After preview, confirm replacement of the entire editable timeline if there
are previous rows or unsaved changes. Exactly the selected rows become the
working draft; none of the old rows are appended. This is one reversible edit,
including a pending draft, selected row and imported/editor/legacy origin in
the undo/redo snapshot. Cancel, malformed/empty/oversized ASS or a stale
editor context cannot replace it. The source File is read only in memory;
the immutable generated result, job track, selected preview media and last
persisted browser timeline are untouched by import.

Save changes (Ctrl+S) explicitly replaces the single existing per-job
timeline record in browser Storage. The new record uses origin imported;
it retains that origin through edits and reopen, even for a payload equal
to the AI original (which is not a correction). Undo restores earlier
origin; the normal editor return-to-AI rule still applies to editor-origin
rows. Saving a failed or stale revision never mutates the last persisted
bytes or main result. Before writing, the editor checks the original
current/legacy Storage bytes against the latest observed revision. A single
atomic setItem writes the new record; if it throws, the open draft remains
editable/exportable and the prior revision remains intact. No additional full
copy of the saved timeline is persisted. The revision check detects observed
changes, but browser Storage does not provide a cross-tab transactional
compare-and-swap; simultaneous writes at the same instant are not a server
versioning guarantee. Reopen before editing a project from another tab.

After Save, reopening and switching AI-original/edited views preserve the
original canonical timeline and expose the saved selected track. Main
preview and k/kf ASS export use the same centisecond units, rests and text.
ASS styling, arbitrary effects, original layer/render order and exact
rendering-mode preservation are not promised. A known media-duration mismatch
continues to block invalid Save/Export; this does not prove a recording pair
even if the time ranges match.

A separate Open ASS editor (no generation) action in the empty Review &
Export result area opens a standalone editor without creating an AI job.
Choose and edit a supported track; export ASS (Ctrl+S is an export shortcut
in standalone mode). No job-scoped Save, AI/edited toggle or feedback record
is created, and no unrelated previously attached media is reused. The
standalone draft is session-local; closing without exporting may discard it
after confirmation. The user may attach media explicitly in that editor.

The existing review and consent flow remains separate. Neither import,
preview, Save nor export grant any training permission, or verify recording
identity, selected audio track or timebase. #125 defines independent pairing in [REFERENCE_PAIRING.md](REFERENCE_PAIRING.md) (synthetic-only; real imports remain unpaired);
#126 owns verified reference comparison. The merged #120 optional capture
hook runs only after a successful checked Save, using previous committed
rows and the newly written bytes. Before Save, import, undo, redo and
cancel do not capture drafts. When explicitly opted in, a successful
imported Save creates only a selected-scope, locally unpaired draft;
undo followed by Save updates the draft origin. Failed or stale Save and
standalone export do not capture. The #106 marked personal-display ASS
guard rejects those copies before parsing, including standalone mode.
No training or remote transfer is implemented here.

## Synthetic evidence

The deterministic fixture in tests/ass_replacement_fixture.cjs contains 85
AI rows and 80 target rows (six merged source pairs, one split source row,
72 remaining rows). The target preserves positive whitespace rests and
applies an explicit synthetic +10 centisecond shift in the file itself.
There are 80 simultaneous Japanese-script karaoke rows, 80 translation rows,
one comment and one drawing, totaling 242 Events. The parser exposes 240
supported rows, excludes 2, and selecting Romaji yields exactly 80, with
160 unselected-track rows. No real recording or lyrics are used.

Focused Node tests: tests/studio_ass_tracks.test.js and
tests/studio_manual.test.js. The isolated Windows interactive test
tests/studio_ass_replacement_smoke.cjs uses a separate loopback service with
tests/ass_replacement_browser_fixture.py and a synthetic silent WAV.
It covers cancellation, invalid and empty files, VI/EN summaries, pending
draft undo/redo, 85-to-80 exact replacement, simulated quota failure and
stale Storage, explicit Save/reopen, AI canonical immutability, exact
preview/k/kf export, selected track/media preservation, standalone import,
edit/export, and no feedback/network submission. In the merged #120
opt-in integration, the test also verifies local draft origin, selected
timing-only scope, no draft on cancel/undo/redo before Save, no draft on
failed/stale Save, and no draft from standalone export. The old #122
discovery smoke is retained and adapted to both explicit confirmations;
#120 draft, #106 personal-profile and #101 review browser regressions
remain intact.
