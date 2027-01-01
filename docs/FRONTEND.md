# Auto Subtitle Timing Studio

[README](../README.md) · [Architecture](ARCHITECTURE.md) · [Backend API](BACKEND.md) · [Docker Compose](DOCKER.md) · [Workspace rule](WORKSPACE.md)

Studio is a dedicated, local-first frontend for creating Aegisub subtitle
files. It is served by the existing authenticated backend, uses the same
persistent job queue and AI models, and needs no separate frontend server
or JavaScript package installation/build. The earlier lightweight
`start.bat` interface is retained.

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

## Create a project

1. Use **Dự án mới**, drop or select an audio/video file (up to 2 GiB).
   The input supports all media extensions accepted by the job API.
   Browser playback may support fewer codecs than FFmpeg; an unavailable
   preview does not prevent generation.
2. Choose **Có lyrics** to paste Japanese or Romaji text or import a
   UTF-8 TXT file. One phrase per line; explicit pipe-separated Romaji
   units and supported time anchors are preserved by the backend.
   Or choose **Tự nhận diện** for automatic Japanese-to-Romaji recognition.
3. For supplied lyrics, the default [enhanced timing](MANUAL_TIMING.md)
   combines the onset detector and duration prior. In AI configuration,
   select CPU/CUDA or uncheck enhanced timing for the baseline; the
   result shows whether Timing+ applied or fell back.
   Optionally choose the audio track, timing model, CTC model, Whisper
   Base/Small, CPU/CUDA, or quality switches in **Cấu hình AI**.
   The local staged snapshots support Base and Small. Docker is CPU-only.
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
291 stable message keys each (10,185 catalog entries in total). The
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
