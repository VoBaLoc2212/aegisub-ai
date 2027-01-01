# Auto Subtitle Timing architecture

[README](../README.md) · [End-to-end workflow](WORKFLOW.md) · [Backend API](BACKEND.md) · [User guide](USAGE.md) · [Data and evaluation](DATA.md) · [Current project status](PROJECT_STATUS.md)

## 1. System overview

Auto Subtitle Timing is a local AI-assisted subtitle timing system. Timing generation
and karaoke presentation are separate responsibilities: the model produces
a reusable timeline, and the exporter optionally applies karaoke tags.
The user can create an ordinary ASS or a karaoke ASS without rerunning
recognition or alignment merely to change the output type.

```mermaid
flowchart TD
    UI["Desktop browser · index.html"] --> DA["app.py · local FastAPI"]
    STUDIO["Studio browser · frontend/"] --> BE["Backend FastAPI /api/v1"]
    CLIENT["Other API clients"] --> BE
    CLI["CLI and batch tools"] --> CORE["Shared AI core"]
    DA --> CORE
    BE --> DB["SQLite job queue"]
    DB --> WORKER["Isolated AI worker"]
    WORKER --> CORE
    WORKER --> TRAIN["Dataset and model training"]
    TRAIN --> REG["Model registry"]
    REG --> CORE
    CORE --> TL["Canonical timed lines and units"]
    TL --> PLAIN["Plain ASS renderer"]
    TL -->|User enables karaoke| KARA["Optional karaoke renderer"]
    TL --> JSON["Structured timing and review data"]
    PLAIN --> ART["ASS / JSON artifacts"]
    KARA --> ART
    JSON --> ART
    ART --> UI
    ART --> BE
    BE --> STUDIO
```

### Deployment

| Component | Role |
|---|---|
| `start.bat` / `app.py` | Interactive desktop UI and synchronous local endpoints on a random loopback port |
| `backend.bat` / `aegisub_ai.backend` | Authenticated, versioned REST API on a configurable loopback port (8765 by default) |
| `studio.bat` / `frontend/` | Persistent same-origin Studio served by the backend at /studio; strict workspace/offline launcher |
| `setup.bat` / `setup-assets.json` | Fresh-clone bootstrap with pinned private deployed models and public pretrained caches; see [Setup](SETUP.md) |
| `compose.yaml` | Separate Nginx frontend and CPU-only AI backend; private network and backend-only persistent workspace mounts; see [Docker deployment](DOCKER.md) |
| `outputs/backend/jobs.sqlite3` | Persistent job metadata, queue and status |
| `outputs/backend/jobs/<id>/` | Private inputs, progress, logs and completed artifacts |
| `models/` | Existing installed local checkpoints |
| `outputs/expanded-v2/` | Prepared, group-isolated local dataset |
| `aegisub_ai/` | Shared inference, training, alignment and export logic |

The older desktop UI does not require the job server to be running.
[Studio](FRONTEND.md) instead uses the persistent backend job lifecycle,
artifacts and on-demand rendering from the same origin. Both surfaces
use the same core models and a shared cross-process compute lock so one
project does not start simultaneous desktop/GPU jobs. Direct CLI processes
are independent; operators should avoid running competing CLI training or
CUDA inference jobs concurrently.

Media, lyrics, labels, model weights, cache files and personal output remain
on the owner's machine. Dependency and pretrained model downloads may
require Internet access, but the system does not fetch songs or lyrics.

## 2. Inference pipeline

```mermaid
flowchart TD
    INPUT["Audio / video"] --> PCM["FFmpeg track selection; 16 kHz PCM"]
    LYR["Optional supplied lyrics"] --> HAS{"Lyrics provided?"}
    PCM --> HAS
    HAS -->|Yes| NORMAL["Preserve Romaji units / convert Japanese readings"]
    HAS -->|No, Japanese| JP["Whisper Japanese ASR"]
    HAS -->|No, other language| ASR["Multilingual Whisper word timestamps"]
    PCM --> FEATURES["Original mix acoustic features"]
    JP --> SUDACHI["Sudachi → Romaji"]
    NORMAL --> ALIGN["V2 monotone acoustic alignment"]
    SUDACHI --> ALIGN
    FEATURES --> ALIGN
    ALIGN --> REFINE{"Optional CTC refinement for Auto Romaji?"}
    REFINE -->|On and supported| CTC["Conservative proposals and realignment"]
    REFINE -->|Off| DATA["Timed lines, units and CHECK"]
    CTC --> FINISH["Duration + onset boundary fusion"]
    FEATURES --> VAD["Singing VAD"]
    FINISH --> RECOVER["Bounded local missing-lyrics recovery"]
    VAD --> RECOVER
    RECOVER --> END["Optional acoustic phrase-end refinement"]
    END --> CONF["Advisory line confidence (recalibrated)"]
    CONF --> DATA
    ASR --> GROUP["Line grouping / optional timing profile"]
    GROUP --> DATA
    DATA --> EXPORT{"Output selection"}
    EXPORT -->|Plain, default| ASS["subtitles.ass"]
    EXPORT -->|Karaoke enabled| KASS["karaoke.ass · k or kf"]
    DATA --> SAVED["result.json / words.json"]
    SAVED -->|Render later, no new inference| EXPORT
```

### Supplied lyrics (Romaji / Japanese)

The default [enhanced supplied-lyrics alignment](MANUAL_TIMING.md) fuses
the original V2 timing scores with a pinned Small-encoder onset detector
and a learned short-duration prior. It preserves lyrics, optional fixed
windows and review thresholds, and records hash-bound model provenance.
An incompatible or unavailable ensemble falls back to the original
decoder. Automatic ASR remains a separate pipeline.


The `align_romaji` path uses the user's lyrics rather than asking Whisper to
guess them. It preserves phrase order, uses explicit `|` unit boundaries
when supplied, and supports optional line time anchors. The backend can
normalize Japanese lines using Sudachi before aligning them. The timing
model extracts frozen Whisper Base encoder and log-Mel features from the
original mix, predicts acoustic activity and unit boundaries, and performs
monotone alignment with optional pauses. For accuracy, the decoder
retains unit-level timing even when the requested output is plain subtitles.

### Automatic Japanese-to-Romaji

The `auto_romaji` path performs Japanese ASR, converts readings to Romaji,
and aligns candidate phrases in bounded windows. Optional vocal separation
is used for recognition, not as a replacement for the original mix in
timing inference. When enabled with Whisper Small and the original mix,
the locally fine-tuned CTC checkpoint proposes conservative changes to
uncertain lines and invokes the same aligner again. It does not suppress
the original uncertainty checks.

When a compatible [duration model](DURATION.md) is installed, the final
CTC text is aligned once more within the original ASR regions. Shared
review rules retain independent warnings and recompute timing flags.
The result records the duration model hash and weight.

The optional [onset detector](ONSET.md) reuses the Small hidden states and Base log-Mel features to refine boundary scores within that final duration pass. It preserves the text already chosen by CTC.
After final timing, [VAD, recovery and confidence](QUALITY.md) estimate
uncovered sung regions, retry only those local audio clips and append
review-marked phrases without altering retained lines. An optional
[phrase-end stage](PRIORITY.md) extends acoustically supported sustained
final units without moving onsets or text. A hash-bound
calibration model attaches advisory line-event probabilities. No CHECK
is automatically removed and output rendering remains separate.

### Multilingual recognition

The generic ASR path recognizes the sung language and returns word
timestamps. A grouping engine and optional learned line-timing profile
select phrase boundaries. It is a different workflow from supervised
Romaji forced alignment; arbitrary-language supplied-lyrics alignment
is not currently implemented.

## 3. Canonical timing and independent render step

All inference paths produce a list of timed lines. Each line includes
`start`, `end`, `text`, `words`, `review`, and a display label. The units
inside `words` carry their own start/end centiseconds, displayed text and
confidence/availability indicators. The timeline uses 0.01-second units.

The output layer in `aegisub_ai/subtitle_export.py` accepts those timed
lines; it has no audio decoder, model loader or training dependency.

| Output | Rendering behavior |
|---|---|
| Plain ASS | Line start/end and text with no karaoke timing tags |
| Karaoke ASS `k` | Discrete unit highlights using saved unit timing |
| Karaoke ASS `kf` | Sweeping highlights using saved unit timing |

The `CHECK` Actor field remains available in both output modes. If
individual timestamps are unavailable, the existing ASS renderer keeps
plain text for that line. Empty karaoke duration tags preserve pauses.
Selecting a different export type does not change the model, the line
boundaries, or the stored timing data.

The desktop UI starts with ordinary subtitles, exposes a separate karaoke
selector, and can switch output modes after alignment. Its V2 requests ask
for timing-only output and use `POST /render/ass` on the existing timeline
when a user enables karaoke. The backend's primary
`POST /api/v1/subtitles/jobs` likewise defaults to ordinary ASS; the
legacy `/karaoke/jobs` endpoint remains supported. A completed job retains
`result.json`, so `GET /api/v1/jobs/{id}/render` can render either output
without creating another AI job.

See [workflow](WORKFLOW.md) and [API contract](BACKEND.md) for usage.

### Selective CHECK regeneration

[CHECK retry](CHECK_RETRY.md) is an isolated queued operation on a
completed Romaji timing snapshot. The original authenticated job
provides the media and timeline; AI runs only on bounded non-overlapping
selected PCM windows. The retry artifact compares original/candidate
lines. A separate apply job validates hashes and replaces only the
explicitly selected CHECK lines to create a new canonical result.

## 4. Training architecture

```mermaid
flowchart TD
    PAIR["User media + manually timed ASS"] --> PREP["Validate synchronization, tags, group split"]
    PREP --> PCM["PCM recordings + labels.jsonl"]
    PCM --> M["manifest.json; unique hashes"]
    M --> CACHE["Cached acoustic features"]
    CACHE --> TV2["Timing V2 training / resume"]
    CACHE --> ASR["Lyrics acoustic training"]
    ASR --> CTC["CTC sequence training / resume"]
    TV2 --> VAL["Validation checkpoint selection"]
    CTC --> VAL
    VAL --> TEST["Held-out evaluation"]
    TEST --> CAND["Separate candidate model and metrics"]
    CAND --> SELECT["Explicit model selection for generation"]
```

### Timing V2

The network learns frame-level activity, onset, offset and phonetic
categories from clean karaoke spans. Frozen Whisper Base and log-Mel
features provide 592 input channels at 20 ms frame intervals. The
temporal convolutional network predicts boundary evidence. Training
can start fresh or resume a compatible timing checkpoint on its source
dataset. Full-song inference receives the supplied Romaji and phrase
breaks, but no manual reference timestamps unless explicitly provided.

### Lyrics recognition

The acoustic stage uses a pinned Whisper Small encoder revision and
supervises the last audio block plus the Romaji multi-task classifier.
The sequence stage resumes that checkpoint, adds CTC blank supervision,
and selects the best candidate using validation sequence error. A
compatible sequence checkpoint can be resumed with the same dataset.
The candidate complements Japanese Whisper recognition; it is not a
replacement for the Japanese decoder and does not change the installed
timing checkpoint.

### Dataset and model safety

Dataset preparation verifies train/validation/test separation by
song group and SHA-256 audio identity. Training uses only train examples
for gradient updates; validation selects checkpoints; test remains
separate. Weight continuation verifies the exact original manifest and
per-split audio, group and label identities, including the test partition.
Legacy checkpoints without label hashes require explicit opt-in and an
exact matching original manifest plus ordered audio/group lists. New
checkpoints freeze the current label hashes. Training jobs and CLI runs
write separate candidates, reject existing output paths and reject outputs
under the deployed `models/` directory. Source/checkpoint/dataset hashes
remain in job metadata. A continuation is a new optimizer trajectory, not
exact recovery of an interrupted optimization run.

The older line-timing profile trainer remains available independently
for generic ASR data; it learns line breaks and offsets rather than unit
boundaries. Its F1 metric is not a syllable-timing metric.

## 5. Backend service

The versioned service uses FastAPI, an authenticated loopback API, a
SQLite queue and one isolated compute subprocess at a time. Submission
returns a job ID immediately after upload validation; the client polls
for status and downloads artifacts after success. Queued jobs survive a
restart, interrupted running jobs become failed or cancelled, and
partial output is not downloadable. The queue worker retries SQLite
operational failures with bounded backoff, and worker-aware health/readiness
return HTTP 503 while storage is unavailable or the worker has stopped.

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running
    queued --> cancelled
    running --> succeeded
    running --> failed
    running --> cancelled
    succeeded --> [*]
    failed --> [*]
    cancelled --> [*]
```

Generation records checkpoint IDs and hashes. Dataset preparation,
training and subtitle creation are individual job types. Rendering a
saved completed timing job is a lightweight HTTP operation, outside
the GPU queue. The service is not a multi-user remote deployment; do
not expose it on the Internet without an appropriate security layer.

## 6. Module responsibilities

| Module | Responsibility |
|---|---|
| `app.py`, `index.html` | Desktop UI, process-token protection, preview, timing-only request and optional rendering controls |
| `aegisub_ai/backend/api.py` | Authentication, upload validation, job and catalog endpoints, on-demand renderer |
| `backend/store.py`, `backend/manager.py` | Persistent state, worker lifecycle, cancellation and shared compute lock |
| `backend/worker.py`, `backend/catalog.py`, `backend/dataset_upload.py` | Workload orchestration, checkpoint/dataset resolution and safe labeled-data preparation |
| `recognize.py`, `vocals.py` | FFmpeg decoding, multilingual ASR and optional vocal separation |
| `timing.py`, `pipeline.py`, `learn.py` | Generic line grouping, reusable timings and historical profile learning |
| `v2/dataset.py`, `v2/features.py`, `v2/network.py` | Prepared manifests, acoustic cache, timing model training and resume |
| `v2/units.py`, `v2/japanese.py`, `v2/align.py`, `v2/automatic.py` | Romaji unit parsing, Japanese readings, alignment and automatic Japanese workflow |
| `lyrics/encoder.py`, `lyrics/model.py`, `lyrics/train.py`, `lyrics/sequence_train.py` | Acoustic and CTC recognition training |
| `lyrics/refine.py` | Conservative automatic Romaji correction proposals |
| `subtitle_export.py`, `ass.py` | Independent plain/karaoke renderer, timing tags, escaping and ASS validation |
| `v2/evaluate.py`, `lyrics/evaluate.py` | Held-out timing and automatic-recognition evaluation |
| `__main__.py`, `v2/__main__.py`, `train_batch.py` | Local command-line and batch entry points |

## 7. Desktop API and workflow

```mermaid
sequenceDiagram
    participant U as Browser
    participant S as Desktop FastAPI
    participant T as AI timing core
    participant E as ASS exporter
    U->>S: POST /v2/align or /v2/auto, timing_only=true
    S->>T: Media, lyrics or ASR settings
    T-->>S: Timed lines and units
    S-->>U: Timing JSON + plain ASS
    U->>S: POST /render/ass, karaoke=true, tag=kf
    S->>E: Saved timed lines
    E-->>U: Karaoke ASS, same line timing
    Note over U,E: No audio decode, recognition or alignment in the render step
```

| Endpoint | Request / response |
|---|---|
| `GET /`, `GET /demo` | UI page / simulated words for local preview |
| `POST /read` | Media and ASR settings → generic word timings |
| `POST /export` | Generic timings and line settings → grouped lines and requested ASS |
| `POST /v2/align` | Media and supplied Romaji → V2 timings; `timing_only=true` returns only the plain ASS variant |
| `POST /v2/auto` | Media and Japanese ASR settings → V2 timings and optional refinement; `timing_only=true` returns only plain ASS |
| `POST /render/ass` | Timed lines, karaoke boolean and k/kf tag → ASS without AI inference |
| `POST /train` | Matching word JSON and ASS → legacy line-timing profile |

The desktop POST endpoints require the process token in `X-Aegisub`;
the persistent backend uses a separate `X-Aegisub-Key`. The desktop
worker holds media temporarily, while the persistent backend retains
private artifacts in the job storage directory.

## 8. Constraints and extension points

- Supported input depends on FFmpeg decoding, selected track and model
  compatibility. Very long recordings may need to be split.
- The current supervised alignment is specialized for Japanese/Romaji.
  Lyrics and recordings must match the sung version.
- Karaoke is an output option, not a separate model or a prerequisite
  for ordinary subtitle timing.
- Keep cache keys, checkpoint versions, word schemas and audio identities
  consistent when changing features or models.
- Evaluate transcription and alignment separately on new held-out songs;
  keep the `CHECK` review signal rather than masking uncertain results.
- A remote or multi-user deployment would require authentication, quotas,
  stronger storage controls and worker scheduling beyond the local API.

## 9. Experimental Singing V4 training architecture

The current candidate research line is described in [Training Pipeline V4](TRAINING_V4.md).
It uses cached frozen Whisper Small features from mixed and foreground audio,
a reusable pretrained acoustic block and a compact shared adapter with
character CTC, VAD, onset, offset and duration heads. Training stages and
validation-locked decoding/risk calibration are coordinated by the
candidate-only local run registry. The production REST API, setup-assets
manifest and Studio default continue to use the stable release. Do not
confuse preview metrics with production deployment.
