# Auto Subtitle Timing end-to-end workflow

[Architecture](ARCHITECTURE.md) · [Backend API](BACKEND.md) · [Current project status](PROJECT_STATUS.md) · [User guide](USAGE.md)

## 1. Choose the task

```mermaid
flowchart TD
    START["Auto Subtitle Timing"] --> TASK{"User task"}
    TASK -->|Create subtitles| MEDIA["Choose audio or video"]
    TASK -->|Train model| DATA["Select existing dataset or import labeled pairs"]
    MEDIA --> LY{"Lyrics available?"}
    LY -->|Yes| MAN["Supply Romaji or Japanese; preserve phrase order"]
    LY -->|No| ASR["Recognize vocals automatically"]
    MAN --> TIME["Estimate line and unit timing"]
    ASR --> TIME
    TIME --> REVIEW["Inspect timing, transcript and CHECK lines"]
    REVIEW --> OUT{"Output type"}
    OUT -->|Ordinary ASS| PLAIN["Line timing only"]
    OUT -->|Karaoke| KARA["k or kf highlights"]
    OUT --> JSON["Save timing JSON"]
    JSON -->|Render later| OUT
    DATA --> TRAIN["Train or resume compatible model"]
    TRAIN --> EVAL["Validation and held-out evaluation"]
    EVAL --> MODEL["Candidate checkpoint"]
    MODEL -->|Explicitly select for generation| TIME
```

The timing result is independent of the presentation mode. Ordinary ASS
is the default for the desktop and the new backend subtitle endpoint.
Karaoke is a user choice, not a required AI step.

## 2. Create subtitles with supplied lyrics

### Studio (persistent frontend)

Run `studio.bat` and follow the [Studio workflow](FRONTEND.md): import audio/video,
paste or import UTF-8 lyrics, submit a job, review timing and export ASS.
Saved jobs can be reopened, and optional karaoke presentation is rendered
from the same completed timeline without new inference.

### Desktop

1. Run `start.bat`.
2. Select the correct audio/video file and audio track.
3. Choose **V2 · Căn lời Romaji có sẵn**.
4. Paste the sung Romaji in performance order, one line per phrase. Use
   `|` when exact unit boundaries are known. Optional line time anchors
   can constrain the alignment.
5. Run alignment, inspect the line timing and replay uncertain phrases.
6. Keep ordinary ASS, or enable **ASS karaoke** and choose `k` or `kf`.
7. Download the ASS and timing JSON. To change only the output type,
   switch the selector after alignment; reprocessing is unnecessary.

The desktop's supplied-lyrics mode expects Romaji. The backend also accepts
Japanese text and can convert readings locally before alignment.

### Backend

Start `backend.bat`, authorize at `http://127.0.0.1:8765/docs`, and submit
`POST /api/v1/subtitles/jobs` with:

| Input | Value |
|---|---|
| media | audio/video file |
| lyrics or lyrics_file | inline text or UTF-8 TXT |
| mode | auto (infers supplied-lyrics alignment) or align_romaji |
| lyrics_format | auto, romaji or japanese |
| timing_model | timing-default or a successful timing training job ID |
| karaoke | false (default) or true |
| tag | k or kf when karaoke is enabled |

Poll `GET /api/v1/jobs/{id}` until success, then download the
`export.primary_artifact`. The response records the actual checkpoint and
its hash, format, review count and available artifacts.

Plain output does not create karaoke ASS files. The saved timing remains
available. To produce karaoke from that same job, call
`GET /api/v1/jobs/{id}/render?karaoke=true&tag=kf`. Use
`karaoke=false` to render ordinary ASS again. Neither request schedules
new AI processing or changes the stored timeline.

## 3. Create subtitles without lyrics

Choose the automatic Japanese-to-Romaji mode for Japanese singing.
Whisper transcribes the recording, Sudachi converts readings, the V2
timing model aligns the units and the optional local CTC checkpoint
can refine uncertain phrases with Whisper Small on the original mix.
Compatible duration/onset models refine timing; [VAD and recovery](QUALITY.md)
retry uncovered vocal regions without altering existing lines. The calibrated
confidence score assists review but never removes CHECK. Recovered lines
must be listened to.

Choose generic multilingual recognition for other supported languages
when no lyrics are supplied. It uses generic word timestamps and a
line grouping profile, not the Japanese forced aligner.

Review the recognized text and timing before export. If words are
misrecognized, correct the lyrics and rerun **alignment** with the
corrected text. Changing only ordinary/karaoke presentation does not
require another alignment.

## 4. Train or resume AI models

### Existing data

The backend exposes the prepared local dataset as `expanded` (108 train,
3 validation and 3 test recordings on the development machine). Reuse
this dataset rather than uploading the same files again.

1. Choose the dataset from `GET /api/v1/datasets`.
2. Choose a training type:
   - `timing_v2`: train a new timing checkpoint or resume one.
   - `lyrics_acoustic`: train the first recognition stage on labeled data.
   - `lyrics_ctc`: resume the acoustic/CTC checkpoint on its source dataset.
3. Choose CPU or CUDA, epochs and seed; supply a compatible
   `source_model` when continuing learned weights. New checkpoints require
   exact manifest, split and label provenance. Legacy weights require an
   explicit `allow_legacy_source` opt-in and verifiable original manifest.
4. Submit `POST /api/v1/training/jobs` and monitor stage, epoch and log.
5. Download the candidate and review its history/metrics.
6. Select the candidate using its job ID in later generation requests.
   Do not replace a working model until the candidate has been evaluated.

For example, continue the installed lyrics checkpoint:

```json
{
  "dataset": "expanded",
  "kind": "lyrics_ctc",
  "source_model": "lyrics-default",
  "allow_legacy_source": true,
  "epochs": 8,
  "device": "cuda"
}
```

### New data

Create a ZIP containing `pairs.csv`, matching audio/video and clean
manually timed ASS with the selected Romaji style. Import it via
`POST /api/v1/datasets/jobs`; the completed job ID becomes a dataset ID.
The manifest separates train, validation and test by song group.
Plain lyrics can support generation, but they are not ground-truth
karaoke timing labels for the current supervised trainer.

## 5. Job lifecycle and error recovery

| State | Meaning | Client action |
|---|---|---|
| queued | Validated request waiting for compute | Poll or cancel |
| running | Worker preparing features, aligning, training or exporting | Read progress/log; cancel if needed |
| succeeded | Completed results are available | Download artifacts or select model ID |
| failed | Worker ended with an error or was interrupted | Inspect log; submit a corrected job |
| cancelled | User cancelled the queued/running operation | No partial artifact is published |

Queued work survives restart. A running job interrupted by the backend
stopping is explicitly marked failed/cancelled, rather than silently
promoted to success. Continue from a known good completed checkpoint in a
new job; optimizer state and exact interrupted progress are not restored.
`GET /health` and `GET /ready` expose worker failures as HTTP 503.
The worker retries transient queue storage errors with backoff.

## 6. Output and quality review

| File | Purpose |
|---|---|
| `subtitles.ass` / `lines.ass` | Ordinary ASS with line timing |
| `karaoke.ass` | Selected karaoke style when enabled |
| `karaoke-k.ass`, `karaoke-kf.ass` | Optional alternative karaoke styles |
| `lyrics.txt` | Recognized or supplied aligned text |
| `words.json` | Unit timing and recognition metadata |
| `result.json` | Complete line and unit timing, checkpoint provenance and export metadata |
| `model.pt`, `history.json` | Isolated training candidate and epoch history |

The same line endpoints and CHECK flags appear in both ordinary and
karaoke outputs. V2 `result.json` contains independent line
`review_reasons`; CTC cannot remove unresolved drift or uncertainty, and
uncertain Japanese dictionary readings are preserved for supplied lyrics. Timing accuracy is dependent on the input recording,
lyrics, models and acoustic conditions. The system does not guarantee
perfect karaoke for every song; listen to the recording and correct
uncertain lines before publishing.

Keep source recordings, reference lyrics, datasets and personal weights
local. Use the backend only on the owner's trusted machine unless a
proper remote-access and storage security layer is added.
