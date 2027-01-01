# ASS track preview (CL05 / #122)

The Manual Editor's **Open ASS** opens a local, bounded discovery preview rather
than flattening every Dialogue into a single track. Nothing is saved or
collected by opening the preview. Select exactly one supported track and then
explicitly import it; cancel leaves the editor untouched. The existing editor
save flow remains separate. CL04 (#124) now adds complete transactional replacement and provenance/undo
refinements; see [ASS_REPLACEMENT.md](ASS_REPLACEMENT.md). Import does not
verify recordings or create training labels.

## Support matrix

| Input | Handling |
|---|---|
| UTF-8 ASS, optional BOM, CRLF/LF/CR | Parse locally; 5 MiB maximum |
| Events Format | Requires Layer, Start, End, Style, Text; optional Name/Effect; declared field order, including Text before other fields; commas retained in Text |
| Dialogue | Original order within each track, exact centisecond timestamps |
| k/K/kf/ko tags | Exact duration and boundaries; mixed karaoke modes are understood as timing but original render modes are not retained; ko/mixed loss warned |
| Empty duration tags | Preserve time as gaps; explicit whitespace tags are rest words |
| Plain text | Supported as its own track; no automatic selection |
| Comment or other event kinds | Excluded with per-event reasons |
| Drawings, effects, mixed overrides, escapes, malformed or invalid timing | Unsupported events excluded with visible reasons; no silent tag stripping |
| Invalid/missing Events Format, malformed field structure, invalid UTF-8, file/line/event/track overflow | Whole-file error, unchanged timeline |
| Zero-duration text-bearing units, overrun, empty text, too many units | Event excluded |
| Unsupported metadata, styles and export rendering | Not preserved; preview warns explicitly |

Track grouping is exact style + layer + presence of karaoke evidence. The
default selection exists only when there is a unique karaoke candidate lacking
translation/effect style-name hints. Multiple candidates, no candidate, or
plain-only input requires an explicit selection. All supported tracks can be
selected manually. Names and script hints are heuristic, not proof of language
or track identity; a user must inspect the rows and confirm. A single selected
track can contain overlapping or unsorted events; their source order is
preserved. Existing editor validation/export handles those choices. No ASS
attachment, script, style, drawing or override is executed.

The preview shows per-track counts, time range, up to three bounded sample
rows, category, script hint, lossy-mode warnings, aggregate exclusions and
paged per-event exclusion reasons (source line numbers). The import action
lists selected, omitted and unsupported counts. All file-derived strings are
inserted as text, never HTML. File parsing and selection are browser-local.
There is no network request, new persistence, feedback or training admission.

Budgets: 5 MiB UTF-8, 10,000 event rows, 65,536 characters per input line, 512
supported tracks, 4,096 karaoke tags per event; 100 exclusions rendered per
page. The editor's maximum centisecond clock remains 9:59:59.99.

## Synthetic evidence

Run from the checkout:

    node --check frontend/ass_tracks.js
    node --check frontend/ass_track_preview.js
    node --test tests/studio_ass_tracks.test.js

The test matrix covers bilingual overlapping tracks, same-style different
layers, translation/effect defaults, drawings, mixed and unsupported tags,
exact centisecond durations, whitespace and empty rests, BOM, reordered fields,
commas, CHECK/EDITED names, unsafe markup as literal text, event/track/file/line
and unit budgets, and nonmutating selection. No private file is used.

Direct Studio and Docker/Nginx expose only the exact new source assets through
their existing allowlists. Run node tests/studio_ass_tracks_smoke.cjs on the local Windows fixture. Review the issue PR for
verified integration results. Original rendering effects, exact language
verification, lossless ASS export, recording pairing and training are out of
scope.
