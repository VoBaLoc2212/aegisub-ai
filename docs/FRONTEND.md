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

## Desktop timing workbench

Studio now opens in a compact Aegisub-inspired layout:

- **Tệp / Dự án** menus and toolbar: new project, open local media, lyrics/AI,
  history, Generate, ASS export, playback, previous/next subtitle.
- **Left**: actual browser video/audio preview and existing optional karaoke
  overlay (plain, k, kf or off). Reattach media for saved jobs.
- **Right**: time ruler, audio waveform overview, subtitle spans, selected
  range, playhead and zoom (whole file, 2×, 4×, 8×); click to seek. Focus the
  timeline and use Left/Right for 0.5-second seeking, Home/End for endpoints.
- **Selected line**: start/end/duration and lyrics are read-only; units,
  CHECK reasons and confidence reflect the immutable result. Use Nghe câu
  to seek/play. Manual editing remains in Aegisub after exporting ASS.
- **Below**: full-width subtitle table (including search and CHECK filter).
  Click or Enter to select/seek/play; Up/Down selects visible neighboring
  rows and seeks without forcing playback. Retry and compare CHECK work
  as before. Export options appear below the grid.
- **Input/history** are collapsible so playback and timing are the primary
  workspace. Narrow screens stack the two panes and retain horizontal table
  scrolling without document-width overflow.

Waveforms are real browser-decoded samples of the selected local file.
OfflineAudioContext resamples the display-only audio to 8 kHz; each of up to
4096 bins plots its actual min/max channel peaks (up to eight channels).
One decode is active at a time; stale decode results are discarded. Only
files up to 64 MiB and six minutes with supported codecs are decoded for
waveform rendering. Longer/larger media or unsupported video/audio containers
display an explicit fallback; they retain playback where supported and
subtitle spans and backend processing otherwise. The waveform uses the
browser's default audio; non-default model track selection may differ.
No waveform data is persisted or uploaded; offsets, words, model inference,
ASS files and existing job API remain unchanged.



## Create a project

1. Use **Tệp → Dự án mới** or **Mở media**; open Lyrics / AI to drop or select an audio/video file (up to 2 GiB).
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

### Workbench verification (issue #18)

- Local full Python suite: 253/253 passed (24.742 s); existing export/API
  compatibility tests retained.
- `node --check frontend/studio.js` and
  `node --test tests/studio_karaoke.test.js tests/studio_workbench.test.js`:
  9/9 passed (existing 5 karaoke tests plus 4 new workbench tests).
- Isolated local headless Chrome with synthetic 4-second PCM and mocked
  same-origin API: actual waveform decode produced 4096 bins, measured peak
  0.427, zero peak in the silent tail. Verified menu/utility panels, Generate
  request, selected-line inspector and keyboard seek, zoom, playback, CHECK
  retry comparison/back, export request, history, and honest size/duration
  fallback. Desktop two-pane alignment and 390px mobile stack both had zero
  document-width overflow. No JavaScript exceptions. This is a UI/transport
  smoke test, not a new AI inference or real-user-job run. Real-user Studio
  server was not restarted or modified.
- Private local screenshots/report: `outputs/data-expansion-v3/workbench-smoke-1798774227034/`.
