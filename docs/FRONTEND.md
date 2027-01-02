# Auto Subtitle Timing Studio

[README](../README.md) · [Architecture](ARCHITECTURE.md) · [Backend API](BACKEND.md) · [Docker Compose](DOCKER.md) · [Workspace rule](WORKSPACE.md)

Studio is a dedicated, local-first frontend for creating Aegisub subtitle
files. It is served by the existing authenticated backend, uses the same
persistent job queue and AI models, and needs no separate frontend server
or JavaScript package installation/build. The earlier lightweight
`start.bat` interface is retained.

## Generate karaoke with supplied lyrics

For new Studio jobs, select media, paste lyrics or import a UTF-8 TXT file,
then choose the lyrics format and start timing. Auto in the format selector
detects the supplied text format. Studio submits only the `align_romaji`
mode. Review the timeline in Manual Editor and choose a karaoke tag at export.
Previous automatic jobs remain available in history. API and CLI recognition
support is unchanged.

## Launch on Windows

From a fresh clone, first run [setup.bat](SETUP.md) with authorized private model access. From the repository root:

```powershell
.\studio.bat
```

The launcher uses `workspace.bat` (offline, local temp/cache) and starts
the backend at [http://127.0.0.1:8765/studio](http://127.0.0.1:8765/studio).
It opens the browser once the worker is ready. Keep the terminal open
during processing. Stop with Ctrl+C. If an existing backend is already
running, either open its Studio URL after restarting it with this source
revision or stop it before starting another instance. A different port
can be selected with `studio.bat --port 8766`.

The owner authorized staging the existing pretrained cache into
`outputs/workspace-cache/huggingface/hub/`. All three required snapshots
(Whisper Base, Whisper Small, pinned OpenAI Whisper Small encoder)
were copied, checked byte-for-byte and verified to resolve inside the
workspace in offline mode. The previous cache and trained checkpoints
remain unchanged. About 1.60 GB was copied. A fresh clone does not include
these private/local cache files or trained checkpoints.

## Manual subtitle editor

Open **Manual editor** from a completed result to edit a copy. Section 01 (Media & lyrics) no longer contains the standalone editor button. Select the original media again when reopening a job from history. The editor never submits a job, replaces the stored AI output or sends corrections for training. After saving, both the main result exports and editor export use the corrected timeline.

1. Enter the first line, open a UTF-8 ASS file, or choose a row in the grid. Double-click a row to focus the text. Use search or the CHECK filter to find a line.
2. Drag the green start and orange end markers. You can also enter H:MM:SS.cc or mark the playback position with the adjacent buttons. The ruler uses centiseconds. A local waveform is available for browser-decodable media up to 64 MiB and ten minutes. Larger or unsupported waveform inputs retain the time ruler. Browser playback uses the default audio track.
3. Play or loop the selected line. Retiming keeps interior karaoke boundaries at their absolute centiseconds; touching outer units resize, and a change that collapses a unit is rejected. Use Split / Merge in the horizontal karaoke strip to choose custom grapheme boundaries; apply or cancel the draft. Drag unit edges on the waveform or edit durations in centiseconds. Select a unit to hear it. Check the result by ear. Preview highlights at onset for k and sweeps through each unit for kf. Export supports k, kf and plain text.
4. To split a line, place the text caret between words. An interior playhead sets the cut time, otherwise the editor uses an existing unit boundary or a proportional estimate. Merge combines the current and next lines. Check warnings for overlapping or out-of-order lines.
5. **Save changes** (Ctrl+S) commits valid edits to the visible result timeline, preview, CHECK count and export. The saved revision is browser-local, keyed by job and automatically restored when reopening that result. There is no separate Save draft/Clear draft workflow. Closing with unsaved changes still asks before discarding. A confirmed project-history deletion removes the new saved timeline for the deleted job; previously saved legacy data is not erased.

| Key | Action |
|---|---|
| Enter in the text box | Apply and advance |
| Ctrl+P | Play or pause from the current position |
| Ctrl+Enter | Play the current line (alternate) |
| Space outside text fields | Play or pause the selected line, bounded by start/end |
| [ and ] outside fields | Set start and end at playback position |
| Alt+Up / Alt+Down | Previous / next row |
| Up / Down in a timestamp | Nudge 10 ms, or 100 ms with Shift |
| Insert | Add at the playhead or end of the current interval |
| Ctrl+S | Save changes to result timeline |
| Ctrl+Z / Ctrl+Y | Undo / redo, with native text undo while typing |

Import previews declared ASS v4+ Dialogue tracks up to 5 MiB, with plain text or k/K/kf/ko durations. Unsupported events are excluded with visible reasons. Export uses the Studio Lyrics template and escapes ASS control characters. Styles, effects, comments, layers and original metadata are not preserved. Keep the original file. The editor is available in Vietnamese and English, with English fallback for other interface locales.

## Create a project

1. Use **Dự án mới**, drop or select an audio/video file (up to 2 GiB).
   The input supports all media extensions accepted by the job API.
   Browser playback may support fewer codecs than FFmpeg; an unavailable
   preview does not prevent generation.
2. Paste Japanese or Romaji lyrics or import a UTF-8 TXT file. Use one
   phrase per line. The backend preserves explicit pipe-separated Romaji
   units and supported time anchors.
3. The default [enhanced timing](MANUAL_TIMING.md) combines the onset
   detector and duration prior. In AI configuration, choose the audio
   track, timing model and device. Disable enhanced timing to compare
   against the baseline. The result indicates whether Timing+ applied
   or fell back. Docker is CPU-only.
4. Start timing. The UI displays upload progress, persistent queued/running
   job status, processing phase, worker log and a cancellation control.
   Reload or close the UI without losing server-side completed jobs.
5. Review line and unit timing, CHECK reasons, recovery indicators and
   calibrated confidence where available. Select a row or click the
   timeline to seek the media player. Filter by text or CHECK.
   In the preview panel, choose **Karaoke · kf** (continuous yellow
   sweep, default), **Karaoke · k** (whole unit changes at onset),
   **Phụ đề thường** (line only), or turn the lyrics overlay off.
   Audio and video share the media clock. Seeking and pausing update
   the overlay; non-vocal gaps do not advance the highlight. Units
   marked plain fall back to line-only rendering just as in ASS.
   The preview selection is independent of the export format. It
   approximates the default ASS colors rather than rendering libass styles.
   Jobs using a non-default audio track show a warning: the browser may
   play a different track from the FFmpeg-selected input.
6. For CHECK lines, optionally use [selective regenerate](CHECK_RETRY.md).
   Retry a single selected CHECK or all CHECK lines, then compare and
   audition the old/new candidates and apply only the desired ones.
   A separate revision is saved; the source remains unchanged.
7. Select **ASS thường**, **Karaoke · k** or **Karaoke · kf**, then click
   **Xuất file .ass**. The export is rendered from the completed saved
   timeline: changing presentation does not create another AI job.
   Optional lyrics, words JSON and full result JSON downloads are also
   available.

The history sidebar reopens saved projects and permits export without
reprocessing. Browser file handles do not persist on reload. Reattach
the correct original media in the preview panel to review a saved
timeline; it is not uploaded or processed again. Name and size are
checked for newer jobs, but the user must select the correct recording
version. Use **Dùng lời này để căn lại** to populate a new supplied-lyrics
draft for correction.

## Frontend architecture

```mermaid
flowchart LR
    UI["frontend/index.html + studio.css + studio.js"] --> API["Same-origin /api/v1"]
    API --> QUEUE["SQLite queue"]
    QUEUE --> WORKER["Isolated AI worker"]
    WORKER --> TIMING["Immutable result.json timeline"]
    TIMING --> UI
    TIMING --> EXPORT["Render plain / k / kf without inference"]
    EXPORT --> UI
    FILE["User-selected local media"] --> PREVIEW["Browser object URL preview"]
    PREVIEW --> UI
```

No CDN, external fonts or JavaScript libraries are used. CSS is responsive;
the timeline canvas and native player support local inspection. The karaoke
preview uses the saved centisecond line/unit timing and the native media
clock, with animation-frame updates during playback. No new model job is
needed and no timing values are changed.
User text is inserted as text rather than markup. The frontend does not
generate or retrieve lyrics from external sources: automatic recovery and
recognition operate on the user's local recording.

The backend serves `/studio` and whitelisted static assets, redirects
`/` to Studio, and preserves Swagger at `/docs`. Local loopback key
bootstrap is limited to the direct trusted host or explicit isolated
Compose mode; otherwise the user can provide the backend API key.
The key is kept in page memory, not localStorage or URL parameters.
The Studio page disables caching, framing and external script/connect
sources. It must never be exposed as a public Internet service.

### Docker

The alternative [Compose deployment](DOCKER.md) separates an Nginx
frontend and CPU-only backend on a private internal network. Only the
frontend publishes a loopback port; only the backend mounts local
models, dataset and persistent outputs/cache. The browser's CUDA
option is disabled in container mode.

`docker compose config --quiet` validates the supplied configuration.
An actual Docker image build and startup requires approval for Docker's
host-managed layers/storage and initial dependency downloads; no image
build, pull or container execution is claimed in this revision.

## Verification

- Real headless Chrome, strict offline backend, local MP4 + UTF-8 lyrics
  TXT → 4 timed lines → downloaded ordinary ASS and kf karaoke with
  identical line endpoints. Search, review detail and saved job reopen
  passed; original preview media reattached without a new job.
- Real local WAV → automatic Japanese/Romaji → 66 lines, VAD, recovery,
  phrase-end and calibrated confidence applied. ASS downloaded.
- Desktop layout visually inspected; 390 px mobile viewport had no
  document-width overflow. No JavaScript exceptions in the final smoke.
- The full automated suite passed 136/136 on the existing and isolated
  Windows Python environments. JavaScript syntax and Python compilation
  passed; Docker Compose static validation passed.

### Live karaoke preview verification

- Actual MP4 and WAV playback: kf 50% at the midpoint of a unit, k
  100% at the same instant; backward seek restored partial fill and
  resumed playback advanced it. Pause, plain mode, off mode and
  non-default-track warning passed. Plain ASS remained selected.
- Both end-to-end jobs, ASS download parity, history re-open, media
  reattachment and mobile layout passed again; no JavaScript exceptions.
- `node --test tests/studio_karaoke.test.js`: 5 deterministic timing,
  gap, zero-duration, fallback and sanitization tests passed.
  The Python suite passed 136/136 again.
- Private evidence: `outputs/studio-build/browser-1798724354081/report.json`
  and karaoke video/audio screenshots in that ignored run directory.

Private evidence: `outputs/studio-build/browser-1798722950113/report.json`
(screenshots and generated artifacts in the same ignored run directory),
and `outputs/studio-build/whisper-assets.json` (copy verification).
No personal recording, lyrics, model, API key or generated subtitle is
included in version control.

## Classic Aegisub-inspired palette

The owner preferred the original Studio layout over the experimental desktop
workbench. The existing sidebar, input/preview cards, results grid, export
controls and responsive breakpoints remain unchanged. The visual theme now
uses neutral light-gray panels, white form fields, blue selection and a dark
media/timeline area inspired by a traditional desktop subtitle editor.
Only palette CSS and canvas drawing colors change; all Generate, CHECK,
preview, history and export behavior remain as before.

## Light and dark theme setting

The existing header now includes a labeled **Giao diện** selector: Sáng
(light, the classic desktop palette) or Tối (dark, the original Studio
palette). The selection is local to the current browser origin, stored as
`aegisub-studio-theme`. It is restored when the page initializes; invalid or
unavailable browser storage defaults to light, and a blocked write does not
prevent switching for the current page. A slow reload of a saved dark
preference may briefly display light before the existing deferred script
initializes, because inline scripts are disallowed by Studio's CSP.

Only CSS colors and the timeline canvas drawing palette change.
The layout, responsive breakpoints, selected job, timing, CHECK, export
and preview behavior remain unchanged. Both modes retain dark media/timeline
surfaces; timeline and review/recovered legend colors match their mode.

## Project history removal

Select a completed Studio job, then use **Xóa dự án** to remove that job's
saved local metadata and private application-generated files. **Xóa lịch sử**
first retrieves a read-only snapshot of eligible jobs and asks for explicit
confirmation of the count. Only the confirmed IDs are sent to the backend.
A newly created or newly terminal job after confirmation is not silently
included. Running/queued jobs, retained retry dependencies, other job kinds,
original source media, training data and model files are protected. The
UI refreshes history after success and clears the current editor only when
its selected project was actually deleted. Skipped jobs and outstanding
filesystem cleanup are reported rather than implying everything was erased.

## Interface language

Studio's **Ngôn ngữ** (Language) setting switches the application interface
without creating, restarting or changing an AI job. The choice is stored
under `studio.locale` in the current browser's localStorage, independently
of the light/dark theme. Vietnamese remains the default for existing
usage. Invalid or unavailable preferences do not make the application
unusable: the last valid language or built-in Vietnamese/English catalog
remains available. No cloud translation or external script is used.

This is interface localization, not a new speech-recognition model or a
change to the input lyrics language. The locale set matches the [Aegisub
development translation list](https://github.com/TypesettingTools/Aegisub/blob/master/po/LINGUAS)
as inspected 2027-01-01: 34 translated catalogs plus English, for **35
locale choices**. The stable v3.5.1 list has 33 translations plus English
(34); Swedish is included to match the current development list.

| Locales | IDs |
|---|---|
| Arabic, Belarusian, Bulgarian, Catalan, Czech, Danish | ar, be, bg, ca, cs, da |
| German, Greek, English, Spanish, Basque, Persian | de, el, en, es, eu, fa |
| Finnish, French, Galician, Hungarian, Indonesian, Italian | fi, fr-FR, gl, hu, id, it |
| Japanese, Korean, Lithuanian, Dutch, Polish | ja, ko, lt, nl, pl |
| Brazilian/European Portuguese, Russian, Serbian Cyrillic/Latin | pt-BR, pt-PT, ru, sr-Cyrl-RS, sr-Latn-RS |
| Swedish, Thai, Turkish, Ukrainian, Vietnamese, Chinese Simplified/Traditional | sv, th, tr, uk-UA, vi, zh-CN, zh-TW |

The independently authored offline catalogs in `frontend/locales/` have
292 stable message keys each (10,220 catalog entries in total). The
interpolation validator rejects missing/extra keys, empty strings and
different placeholder sets. English and Vietnamese have synchronized
built-in fallback copies in `frontend/i18n.js`; the remaining catalogs
are loaded only from same-origin whitelisted static URLs.

Static leaf labels, accessible labels, titles, placeholders and dynamically
bound labels can be translated without replacing the user's lyrics,
filenames, backend logs, model IDs or exact output timings. Arabic and
Persian use RTL interface direction; the timeline/canvas seek axis,
numeric timecodes, media controls and ASS export remain LTR. Mixed-script
display names may be bidi-isolated for readability, but the original
filename or lyrics are never changed before API submission or export.
Backend-specific error detail and log text may remain in its original
language. Languages are authored translations, not certified professional
localizations; native-speaker review remains welcome.

Local FastAPI serves `/studio/assets/i18n.js` and only the 35 known
`/studio/assets/locales/<locale>.json` assets with same-origin,
no-store and nosniff headers. Unknown names, path escapes and symlinked
aliases are rejected. Static source catalogs contain no API key and do
not authorize API calls. Docker's frontend build copies only these assets
and uses the same exact allowlist in Nginx; the private API and job data
remain behind the existing backend. No Docker image build/pull or live
container restart is part of localization verification.

## Preview appearance and media transport

The original Studio dashboard retains its preview panel, subtitle timeline,
review grid, light/dark themes and 35 interface locales. The preview now offers
Aegisub-style opaque color controls: **Color 1 / Primary** applies to sung
karaoke and plain text (default RGB \`#FFE849\` / ASS \`&H0049E8FF\`), while
**Color 2 / Secondary** applies to unsung karaoke (default RGB \`#FFFFFF\` /
ASS \`&H00FFFFFF\`). Native color pickers change the preview immediately;
the swatches display the corresponding ASS byte order \`&H00BBGGRR\`.
Reset restores both defaults. Valid RGB preferences are stored only in the
current browser under \`aegisub-studio-preview-colors\`. Corrupt or inaccessible
storage falls back safely. The text outline and shadow remain dark to aid
readability. No preview style change affects ASS export styles, bytes,
timing, CHECK, uploaded files, jobs, model configuration or retry results.

A separate transport below the player contains play/pause, seek, elapsed and
total time, five-second backward/forward jumps, mute, volume and video
fullscreen. Fullscreen includes the preview and transport so the exit control
remains accessible. The seek axis is LTR even in RTL locales. Native buttons
and range controls are keyboard accessible and synchronized with the actual
audio/video element, not a simulated timer. Controls are disabled when there
is no playable media; seek controls also require a finite duration, and
fullscreen requires a video and browser fullscreen support. If the browser
cannot decode media, backend processing/export remains available. Original
timeline and row seeking, comparison audition, and \`k\`, \`kf\`, plain and
off preview modes remain unchanged.


## Manual Editor: scoped playback and karaoke boundary editing

Open **Manual editor** from an existing result.
The editor works on a browser-local revision of the original AI result.
Save changes activates it in the main timeline, karaoke preview and
exports; edits never rewrite the backend result or train the model.

### Playback shortcuts

- **Play video from position — Ctrl+P** (Cmd+P on macOS) starts or
  pauses playback from the current playhead without a selected-line
  cutoff. The printable-page shortcut is intercepted only inside the
  open Manual Editor.
- **Play current line — Space outside karaoke focus** starts at the selected subtitle's start
  and stops at its end; press again to pause or resume within that same
  interval. Ctrl+Enter remains an alternative. Space inside a text/number
  input, textarea or select is not stolen from ordinary editing.
  When a karaoke unit is selected and the waveform or karaoke strip has
  focus, Space instead auditions that exact unit, toggling pause/resume
  inside its range.
- **Loop** loops only the selected line or the individually auditioned
  karaoke unit; its start/end remain bounded. Clicking a different row,
  editing timing, replacing media or manually seeking cancels the old
  scope. Scoped playback pauses on a manual seek.
- Playback is driven by the actual local HTML media clock. Animation
  frames, media events and a bounded stop timer cooperate to pause and
  snap at the requested centisecond endpoint; codec buffering and
  background-tab scheduling remain browser-dependent, not sample-exact
  audio editing. Unplayable media and invalid ranges are rejected with
  in-app status messages.

### Native-inspired karaoke strip and waveform

Karaoke text is drawn in larger, bold white type at the **top** of each
timed audio region, centered when it fits, and left-aligned/clipped
inside narrow regions to avoid drawing into adjacent units. The audio
area uses a dark purple waveform palette, cyan unit separations and
a small bottom time ruler. This is the actual decoded waveform (or the
time ruler when no waveform is available), not a simulated spectrogram.

The single compact neutral karaoke strip sits below the waveform.
In normal mode it displays contiguous unit text cells separated by
thin cyan lines, without a numeric input in each cell. Click a strip cell to audition that unit. Click a waveform body to
select it without playback, then press Space to audition exactly that unit.
The selected unit's editable centisecond duration appears in one
adjacent compact control. Unless Loop is explicitly checked, the
audition stops at the unit end. A waveform click outside a karaoke
body seeks normally; a timing-handle drag does not also trigger an
audition.

Select **Split / Merge** for split mode. The text stays contiguous
and letter-spaced: there are no permanent button gaps between
characters. Each actual separated unit has modest 4-pixel inner spacing
at its edges, and isolated rests have a usable minimum hit width. Existing cuts are thin cyan separators. Moving the mouse
within the strip shows a transient vertical marker at the nearest
legal interior grapheme boundary using the ordinary arrow cursor.
A near existing separator (within three pixels) takes precedence and
shows **red** to indicate removal; a new cut shows a blue/dark
marker. Left-click adds/removes that separator immediately in the
split draft. The marker disappears when the pointer leaves. Confirm
with the green ✓ or cancel with the red ✕ at the left of the strip.
A focused split strip also supports left/right arrows, Home/End,
Enter to toggle a cut, Space to audition the selected unit, and Escape to cancel; this deliberate
split-control keyboard scope does not intercept ordinary lyric typing
or the selected-line playback shortcut elsewhere.

Unicode grapheme segmentation prevents cuts through combining marks,
surrogate pairs or emoji sequences. Browsers without Intl.Segmenter
offer only the safe whole-text unit. Existing explicit pipe-delimited
lyrics continue to be supported; pipes are split instructions, not
emitted lyric characters. Applying a split is one undoable edit;
cancel leaves text, CHECK and timings unchanged. Splitting an existing
unit interpolates the new internal centisecond boundary by grapheme
count while preserving its original endpoints; merging units spans
their outer endpoints. Unchanged units keep their existing positions
and gaps. For new text with no compatible old unit mapping, distribute
over the existing line bounds. Empty or collapsed units fail closed; isolated whitespace can be a timed rest.

The outer green/orange markers retime the subtitle line and cyan unit
markers adjust karaoke intervals. When handles coincide, the lower
waveform region prioritizes karaoke handles. The pointer becomes a
horizontal resize arrow only near an editable timing boundary.
A shared adjacent boundary moves both touching units; gaps are
preserved where possible and endpoints clamp rather than overlap or
collapse neighboring units. Line-edge drags may not create a new/worse
adjacent line overlap. Pointer capture keeps a drag coherent,
cancellation rolls it back, and one completed drag is one undo/redo
operation outside a split session. During the session the internal karaoke
boundaries are draggable immediately, while outer phrase handles are
locked. All provisional changes stay in the one transaction until ✓.

Behavior reference, independently implemented in Studio JavaScript
rather than copying C++: official Aegisub
[audio_karaoke.cpp](https://github.com/TypesettingTools/Aegisub/blob/master/src/audio_karaoke.cpp)
(blob 4869e3a1da28af1575103adff5fd82d79ee6dac7),
[audio_display.cpp](https://github.com/TypesettingTools/Aegisub/blob/master/src/audio_display.cpp)
(blob 5c24060be18618d241b4c99ed70ad162c750016d), and
[audio_timing_karaoke.cpp](https://github.com/TypesettingTools/Aegisub/blob/master/src/audio_timing_karaoke.cpp)
(blob 57b41813d7db19882cc0d3e39a1b4041bf9ca38e). Native source behavior
informed overlay placement, separators, transient hover, removal
color and timed selection. Studio's left-click audition is the
user-requested web adaptation, not a claim of full native parity.

### Notifications and confirmation

Manual editor feedback appears in an accessible status band, with
separate info, error and success styling. Potentially destructive
operations (discard unsaved edits, remove timing/line,
lossy import/merge/split, overlapping export confirmation) use a
Studio-owned accessible modal with an explicit Cancel and affirmative
action, default focus on Cancel, and Escape cancellation. Main project
history deletion uses the same modal and preserves its exact confirmed
ID snapshot. No browser-origin alert/confirm prompt is used for these
actions. Browser navigation away from unsaved work still uses the
standard beforeunload protection required by the browser; it cannot
be customized. The original 35-locale Studio catalogs remain intact;
the Manual Editor maintains its existing Vietnamese/English fallback,
and history confirmation uses the existing localized catalog labels.

The new behavior is covered by deterministic Node tests and a synthetic
isolated Chrome smoke with a five-second silent WAV and synthetic ASS
lines. This confirms the actual Manual Editor entry point, scoped
playback/end stop, loop/pause/scrub, Ctrl+P and text typing, actual unit-cell and waveform bounded audition, regular seek outside
held units, large centered top labels, contiguous Unicode split mode,
transient hover/red removal marker, pointer split/cancel/merge,
keyboard fallback, pointer waveform drag with one undo/redo and no
post-drag audition, draft confirmation/cancel and no browser exceptions
or native JavaScript dialogs. No private media, lyrics, model inference, job,
backend restart or deployment is necessary for these checks.

### One split-and-timing transaction

Entering Split / Merge starts a separate working karaoke line while
the existing subtitle remains unchanged. Clicking a split or merge
boundary immediately redraws the timed labels on the waveform. Drag
a provisional internal boundary or edit the focused duration without
leaving split mode. Click a timed waveform body to select it without starting playback;
Space in the waveform/strip auditions the
focused unit. If you split or merge again, the operation uses the
**current provisional intervals** (including earlier timing edits),
preserving unaffected units, gaps and the merged units' outer
boundaries wherever possible. Invalid or collapsed splits preserve
the last valid draft.

✓ commits the complete unit segmentation and all unit timing changes
as one undo/redo operation. ✕ restores the exact pre-session line and
waveform. Save, export, line switching and other unrelated edits
cannot implicitly commit this transaction; apply or cancel first.
Closing or navigating away with an active transaction is protected
as unsaved work. Existing whole-line playback outside karaoke focus,
Ctrl+P, plain/k/kf export and optional Loop remain unchanged.

The subtitle grid's **Kara** column displays ♪ plus the committed
spoken-unit count, or — for a plain subtitle. A tooltip and accessible
label separately report timed rests (not counted as spoken units).
A small ◇ marker on the selected row indicates a provisional split
or timing draft; its tooltip shows the draft count without changing
the committed marker. ✓ updates the committed count, and ✕ removes
only the draft marker. CHECK, line selection, search/filter and the
original subtitle ordering remain independent.

To mark a musical rest, isolate existing whitespace using cuts on
both sides or type an explicit pipe split such as Hi | | ru. The
middle space becomes its own positive-duration rest unit; no spoken
character is inserted. Timed rests appear as a blank, faintly
highlighted cell with a small pause indicator on the waveform.
They can be selected, dragged, auditioned, split/merged, canceled or
committed like other units. Export writes the actual whitespace with
its karaoke duration; k/kf import preserves it and the literal text
after removing the pipe instructions (no additional spaces added).
An existing bare empty ASS timing tag (for example a 20-cs tag with
no following text) is canonicalized to an implicit timing gap on
import/export. Its ticks are preserved, the following sung unit keeps
its exact start, and no filler lyric or independently editable unit is
invented. Literal whitespace with a timed tag is different: it
remains an independently editable rest. This operation
does not insert a new zero-text rest when no whitespace exists;
use an explicit space in the lyric first.

### Real local waveform fallback

Small supported media uses the browser's AudioContext fast path.
When that fails, the media container is incompatible with browser
decode, or the browser fast-path size/duration budget is exceeded,
Studio shows **Generate local waveform** instead of pretending the
ruler is audio. The button requires an explicit click and a connected
local backend; the selected file is sent only to this local endpoint
as an authenticated raw binary request, not automatically as a job.
Progress/status and Cancel are visible. The backend accepts up to
2 GiB input and 30 minutes of decoded audio, one extraction at a
time, and returns real normalized 10-ms amplitude peaks on their own
centisecond clock; no stretching to an unrelated media duration.
Unsupported/oversized data, malformed responses, unavailable backend
or a canceled client request produce a status message rather than
invented peaks. Replacing or closing the media aborts the client
request, and a stale response cannot redraw a newer media file.
If decode was already underway, the bounded server operation may
finish and clean its temporary input even after the client cancels.
Waveform data and temporary source are not a Studio project/history
entry. A local waveform may be available even when the browser
cannot play the selected media; the app does not claim audio
audition is possible in that case.

The native behavior reference remains the official Aegisub
audio_karaoke.cpp and audio_timing_karaoke.cpp paths documented above:
native AcceptSplit and timing commit are separate internal operations.
The single ✓ saving both here is an intentional user-requested web
transaction, not an assertion that the native application's internal
implementation is identical. No C++ code is copied.

Synthetic real-browser regression includes pointer split → immediate
waveform labels → provisional timing drag → exact unit Space stop →
merge retaining edited outer boundary → another split → one ✓ →
atomic undo/redo, cancel and save/export/switch refusal, explicit
whitespace rest timing and ASS roundtrip, real word padding/cursor
geometry, explicit local waveform request/cancel and stale guards.
The browser fallback is verified with a synthetic authenticated
mock response; actual extraction is verified separately by the
backend tests (synthetic WAV and MP4). See [Manual waveform API](MANUAL_WAVEFORM_API.md). No native application or user media is involved.

### Manual Editor review status

The status column distinguishes CHECK (needs review), EDITED (a previously
flagged line corrected or explicitly cleared by the editor) and OK (ordinary
unflagged line). A valid committed text, line boundary, karaoke unit timing,
or split/merge edit clears CHECK and records EDITED. Selection, audition,
uncommitted split, cancellation and unchanged values leave CHECK unchanged.
The CHECK checkbox can explicitly reflag a corrected line; undo/redo restores
the prior status together with its timing and text. The CHECK-only filter
excludes EDITED lines immediately once committed.

The saved result timeline stores the optional edited flag and Manual Editor ASS
export uses the Name field EDITED, just as CHECK uses Name. Reimport preserves
both states for plain, k and kf exports. Older drafts without the edited flag
remain compatible. The original AI result, CHECK metrics and server retries
are immutable; the manual copy is separate and does not assert model confidence.

### Precise waveform zoom

The + and − buttons halve or double the current viewport. The vertical H
slider changes horizontal zoom continuously on a logarithmic scale: drag
up to zoom in, down to zoom out. The minimum requested interval is 10 cs
(100 ms), with a 60-second maximum zoom-out request; known media bounds
clamp the actual interval. The current visible span is shown in seconds.
The initial view still fits the selected line, but an explicit zoom can
zoom inside it. Zoom is centered on a visible selected karaoke unit or
the current view midpoint. The horizontal scrollbar and mouse wheel pan
without seeking playback or changing line timings. Hover the waveform
and roll down to move later/right or up to move earlier/left. Wheel
movement scales with zoom and clamps to the available media. Normal
page scrolling elsewhere and Ctrl/Meta-wheel remain unchanged. The V slider scales waveform amplitude
from 0.25× to 4× solely for display; Vol sets media volume independently.
The waveform still has 10 ms peak resolution; zoom does not synthesize
new audio information. Controls are session-local and keyboard usable.

### Save changes and main preview

The manual editor header has one **Save changes** action (Ctrl+S). After a
valid commit, the current result's rows, statuses, unit count, CHECK count,
timeline ruler, selected line and karaoke preview use the newly saved
revision. Closing and reopening the editor resumes that revision without a
draft picker. Reopening a job in the same browser automatically restores
the saved timeline. The original AI output and its confidence/retry receipts
remain immutable. Unchanged rows keep their original metadata; changed rows
do not inherit stale confidence or review reasons. Legacy job-specific
saved drafts can be read on upgrade without deleting their storage.

The main ASS (plain/k/kf), lyrics, words and result exports are sourced from
the active saved timeline, not from the old backend artifact. The
**View AI original** switch allows the user to see the original and
regenerate source CHECK lines; **View edited timeline** returns to the
saved revision without discarding it. Source-index-based retry is
intentionally not run against a potentially split or merged edited list.
A storage failure leaves the unsaved edit in the editor and displays an
error; an ASS can still be exported. This is browser-local, not a server
revision shared across different browsers.

The karaoke preview mode selector and status are inside the same video
transport surface as Play/Pause, seek, volume and fullscreen. The mode
remains reachable in fullscreen, and the control wraps on narrow screens.
Color 1 and Color 2 stay in their existing preview-style area.

### Synchronized line and karaoke bounds (issue #139)

Editing Start/End through the time fields, arrow shortcuts, playhead-mark
buttons or waveform line handles now preserves the absolute centisecond
positions of interior karaoke boundaries. If the first/last unit touches the
corresponding line edge, moving that line edge changes its duration; it does
not proportionally stretch or shift every syllable. Existing leading,
trailing and internal unvoiced gaps remain gaps, and explicit whitespace
rests retain their text and positive duration. Shrinking a line may clip its
first/last non-touching unit, but an edit that would collapse any unit to
zero is rejected without dropping text. Plain subtitles still edit Start/End
normally.

The behavior follows the edge semantics of upstream Aegisub
[Karaoke::SetLineTimes, Normalize, SetStartTime](https://github.com/TypesettingTools/Aegisub/blob/master/libaegisub/ass/karaoke.cpp)
and [AudioTimingControllerKaraoke::ApplyLead / MoveMarker](https://github.com/TypesettingTools/Aegisub/blob/master/src/audio_timing_karaoke.cpp).
The Studio implementation is independent and intentionally preserves the
existing positive-duration contract (Aegisub can clamp a syllable to zero).
A unit edge coincident with Start/End is a single line handle even in the
waveform's unit zone; in the split transaction both line edges remain locked.
To alter the duration of the final touching unit, change End outside split
mode. Independent edges next to a real gap remain editable.

Karaoke lyric cells in both lists additionally show an Aegisub-style music
note before each timed unit, including explicit whitespace rests. The
notes are visual separators only: searching, editing, preview, stored
lyrics and ASS export still use the underlying text, never the notes.

The Manual Editor text box shows centisecond tags for supported timed
lines (e.g. `{\k38}A{\k22}na`). Its selected K/KF export mode controls the
displayed sung tags; empty k tags express gaps, while whitespace-bearing
tags retain authored rests. Plain lines stay plain. Literal override
characters that cannot be round-tripped safely remain plain text in the
editor. Editing a tagged value accepts only positive k/kf durations,
exactly covers the current line duration, and rejects arbitrary overrides.
Changing line bounds, waveform or unit duration updates the displayed
tags; malformed drafts block commit/export until corrected or undone.
The line's original timing is not stretched or silently dropped.
A raw-text caret maps back to a lyric offset when splitting a line; caret
positions inside tags are not legal split positions.

Both the result list (row number) and the Manual Editor's Kara column show
♪ for lines with actual karaoke units, with accessible labels explaining k/kf.
Plain lines, including legacy backend plain-unit proxies, have no ♪. This is
an indicator only; it does not modify lyrics, force an export style, or
imply feedback consent. Saved edits continue to update preview and both ASS
karaoke exports together, with the complete line span represented by the
sum of positive unit and gap tags. Saving does not modify AI-original data.

Reproducible synthetic checks:
node --test tests/studio_manual.test.js tests/studio_manual_interactions.test.js
and, on Windows from the isolated workspace worktree,
node tests/studio_karaoke_line_sync_smoke.cjs.
The browser checks use a separate loopback service and temporary profile;
they test scoped manual editing, not audio-model quality.
### Current playback row (issue #143)

With attached, playable media, the result table indicates the current
subtitle position independently of the selected review row. A subtle green
row tint, small triangle beside the row number and a thin progress bar
show the current position within each active line. The manual selection
outline and CHECK/EDITED/confidence badges stay independent. Playback
never scrolls the table, moves selection or changes keyboard focus.

The audio and video elements' actual media clock selects intervals
using inclusive Start and exclusive End; a gap or the end of playback
clears the highlight. If overlapping lines are active, all visible matching
rows are highlighted in original table order. The first visible active
row has aria-current="time", and every matching row exposes an accessible
position marker. Paused/seeked media retains the matching position; clearing
or detaching media removes it. Filters hide, not move, the playback marker
and restoring a filter immediately reconstructs the correct highlight.
AI-original/edited switches are evaluated against the visible revision.

This applies even when preview captions are switched off. The canvas
playhead and displayed clock use the same media position. Its interval
index is rebuilt on explicit row rendering, not animation ticks; only
active rows have their progress/class/ARIA updated. Timeline canvas
repaint is immediate on media events and throttled to 5 centisecond
buckets during animation. The effect supports light/dark themes, RTL
layout, LTR timing axes, and reduced-motion settings; it does not animate
when media is paused. This is presentation-only and does not create
feedback or modify subtitles, history, export, generation or model data.

Reproducible synthetic tests are in tests/studio_preview.test.js and
tests/studio_playback_highlight_smoke.cjs. Run the latter with Node from
the isolated Windows workspace worktree; it uses a silent generated WAV
and synthetic canvas WebM, no private media.
### Atomic full ASS replacement (issue #124)

Open ASS previews counts, ranges, unsupported rows and possible timing
offsets, then confirms replacement of the entire editable timeline (not
append). Undo/redo restores the previous working draft and origin as
one transaction; Save alone persists the selected track. The original AI
result, media and prior saved timeline remain unchanged until a successful
Save. Open ASS in the empty result area also supports a standalone,
export-only editor without generation. Full behavior and synthetic evidence:
[ASS_REPLACEMENT.md](ASS_REPLACEMENT.md).
### Local feedback review snapshot (roadmap #96)

The explicit source-bound snapshot adapter is described in
[FEEDBACK_SNAPSHOT.md](FEEDBACK_SNAPSHOT.md). It is inert during ordinary
editing, saving, playback, export, reopening and AI/edited switching;
no feedback record or request is created. #101 adds the review UI.
The existing per-job saved timeline key remains the only persistent
copy; legacy/imported saves remain readable but unpaired, and current
source receipts are not evidence of training eligibility.

The offline comparison and scope projection adapter is described in
[FEEDBACK_DIFF.md](FEEDBACK_DIFF.md). Relations are visible to the future
review UI, not automatically selected, submitted or training-eligible.

## ASS track preview

Open ASS discovers local karaoke/plain tracks with explicit selection and exclusion reasons. See [ASS track preview](ASS_TRACK_PREVIEW.md).

## Personal display timing

Optional, explicit browser-only display preferences and A/B copy export; no acoustic labels or model updates. See [personal timing profile](PERSONAL_TIMING_PROFILE.md).

Studio's aggregate-only local learning status and explicit existing controls
are documented in [LEARNING_STATUS.md](LEARNING_STATUS.md) (#129).

### Compact preview toolbar and ASS tag colors

The Manual Editor retains its native textarea (including caret, selection, input method and validation). An aria-hidden text-only mirror colors complete karaoke tags without changing the subtitle payload; forced-colors and composition use the native text. The shared preview toolbar contains playback, karaoke mode, Color 1/2 pickers and reset, and the local media reattachment action before Back. Controls wrap on narrow screens. Reattachment is available for a completed result with missing or unsupported preview media; it does not upload or rerun timing. Preview color preferences remain local and do not affect exported ASS.