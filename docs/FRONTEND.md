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
