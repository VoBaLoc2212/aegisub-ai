# Auto Subtitle Timing job backend

[README](../README.md) · [Architecture](ARCHITECTURE.md) · [Workflow](WORKFLOW.md) · [Current status](PROJECT_STATUS.md) · [Romaji timing](ROMAJI.md) · [Lyrics fine-tuning](LYRICS_FINE_TUNING.md)

The backend exposes a stable, authenticated REST API for training, model
selection and generating ordinary Aegisub subtitles or optional karaoke from a media recording with or
without a supplied transcript. Long operations run in an isolated subprocess
instead of occupying an HTTP request. The existing desktop UI and CLI still
work; they use the same AI implementation.

## Architecture

```mermaid
flowchart LR
    CLIENT["Frontend / API client"] --> API["FastAPI /api/v1"]
    API --> DB["SQLite job queue"]
    API --> STORAGE["Private inputs and artifacts"]
    DB --> WORKER["Single compute worker"]
    WORKER --> PREP["Validate and prepare datasets"]
    WORKER --> TRAIN["Train timing / acoustic / CTC"]
    WORKER --> GEN["Media + lyrics or ASR → timed lines"]
    GEN --> EXPORT["Plain ASS / optional karaoke"]
    PREP --> REG["Dataset registry"]
    TRAIN --> MODELS["Candidate model registry"]
    REG --> TRAIN
    MODELS --> GEN
    EXPORT --> STORAGE
    TRAIN --> STORAGE
    STORAGE --> API
```

- **API:** validates uploads and model IDs, enqueues jobs, exposes status,
  logs, model and dataset catalogs, and downloads completed artifacts.
- **SQLite:** durable job states and parameters; queued jobs survive restart.
- **Worker:** one subprocess per job, so model memory is released afterward.
  A cross-process compute lock also serializes the existing browser UI and
  backend jobs on the same project. The direct CLI is independent; avoid
  running its GPU jobs at the same time.
- **Registry:** trained checkpoints are associated with successful job IDs.
  A candidate never overwrites the currently deployed timing or lyrics model.
- **Storage:** uploaded audio/video, lyrics, private features, model weights
  and generated ASS are local and excluded from Git.

## Start locally

On Windows run **`backend.bat`** from the repository root. It uses the existing
project virtual environment and, when available, the local CUDA PyTorch runtime.
On a fresh machine install the v2 dependencies first:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-v2.txt
.\backend.bat
```

On other platforms, activate the project environment and run:

```bash
python -m aegisub_ai.backend --port 8765
```

- Swagger API console: `http://127.0.0.1:8765/docs`
- OpenAPI schema: `http://127.0.0.1:8765/openapi.json`
- Studio frontend: `http://127.0.0.1:8765/studio` (same-origin UI)
- Health endpoint: `http://127.0.0.1:8765/health`
- Readiness endpoint: `http://127.0.0.1:8765/ready`

The Windows service binds only to loopback by default. [Docker Compose](DOCKER.md)
uses explicit container-only binding and a loopback-published host port.
[Studio](FRONTEND.md) is served from the same origin with local key bootstrap. All `/api/v1` requests require
`X-Aegisub-Key`. The first launch generates a random key in
`outputs/backend/api-key.txt` unless `AEGISUB_BACKEND_KEY` is set.
Use **Authorize** in Swagger and enter this key. Do not commit or share it.
The default storage root is `outputs/backend`, and `--root` selects another private directory under `outputs/` or outside the repository. Use a single server process.

## API overview

| Method and route | Purpose |
|---|---|
| GET /health | Worker-aware health; HTTP 503 if the worker is unhealthy |
| GET /ready | HTTP 200 only while the queue worker is ready; otherwise 503 |
| GET /api/v1/datasets | List prepared local datasets |
| GET /api/v1/datasets/{id} | Dataset split counts and audio duration |
| POST /api/v1/datasets/jobs | Upload and prepare a labeled dataset ZIP |
| GET /api/v1/models | List compatible local and job-trained models |
| POST /api/v1/training/jobs | Train an isolated candidate checkpoint |
| POST /api/v1/subtitles/jobs | Generate timed ASS, with optional karaoke |
| POST /api/v1/karaoke/jobs | Legacy alias; karaoke enabled by default for compatibility |
| GET /api/v1/jobs | Paginated job list, filter by kind or status |
| GET /api/v1/jobs/{id} | Status, progress, parameters and result summary |
| DELETE /api/v1/jobs/{id} | Delete one terminal Studio project, if not referenced by another job |
| GET /api/v1/studio/history | Read-only eligible IDs for a clear-history confirmation |
| DELETE /api/v1/studio/history | Delete only the explicitly confirmed JSON ID snapshot |
| GET /api/v1/jobs/{id}/log | Tail of the worker log |
| POST /api/v1/jobs/{id}/cancel | Request cancellation |
| GET /api/v1/jobs/{id}/artifacts | List completed downloadable files |
| GET /api/v1/jobs/{id}/artifacts/{name} | Download a completed file |
| GET /api/v1/jobs/{id}/render | Render plain ASS or karaoke from saved timing without AI |
| POST /api/v1/jobs/{id}/retry-check | Queue selective CHECK-only alignment or local recognition |
| POST /api/v1/jobs/{id}/retry-check-video | Retry with a verified temporary video and JSON spec in multipart form |
| POST /api/v1/jobs/{retry_id}/apply-retry | Create a separate revision from explicitly selected candidates |

Generation job metadata retains a display-only original media basename and
size; storage still uses a fixed safe filename. Studio uses these fields
to display history and check preview reattachment.

Submission returns HTTP **202 Accepted** and a job ID. Poll the job rather
than waiting on the upload request. The lifecycle is:

```text
queued -> running -> succeeded
                  -> failed
                  -> cancelled
queued ----------> cancelled
```

Progress reports the current phase and approximate percentage, with
feature/epoch counts during training. A job interrupted by a server restart is
marked failed (or cancelled if cancellation had been requested), not silently
resumed; queued jobs are recovered. Submit a new job to retry. A failed or
cancelled job cannot expose a partial artifact through the API. Transient
SQLite operational failures trigger bounded exponential retry (0.25–5 seconds
between attempts). Health/readiness expose the degraded worker state and return
503 until recovery. An unexpected worker exit returns 503; restart the
backend. A job interrupted by a queue failure is marked failed or cancelled
when storage recovers, rather than being silently rerun.

## Generate Aegisub subtitles (karaoke optional)

Submit multipart form data to `POST /api/v1/subtitles/jobs`. Ordinary subtitles are the default. The legacy `/api/v1/karaoke/jobs` alias remains available and defaults to karaoke for backward compatibility.

| Field | Description |
|---|---|
| media | Audio/video file (required); e.g. WAV, MP3, FLAC, MP4, MKV |
| lyrics | Optional UTF-8 text, one phrase per line |
| lyrics_file | Optional UTF-8 TXT file instead of inline lyrics |
| mode | auto (default), align_romaji, auto_romaji, multilingual |
| lyrics_format | auto, romaji, japanese |
| track | Zero-based audio track, default 0 |
| timing_model | Model ID, default timing-default |
| lyrics_model | CTC model ID, default lyrics-default |
| device | cpu or cuda (recognition) |
| size | Whisper base, small, medium or large-v3; tiny only in multilingual mode |
| vocals | Use optional vocal separation for recognition |
| refine | Enable CTC refinement where supported |
| recover | Optional boolean; omitted uses the compatible validated recovery profile |
| calibrate | Optional boolean; true requests compatible advisory line confidence |
| phrase_end | Optional boolean; true (default) enables compatible sustained-note release refinement |
| language | Recognition language for multilingual mode |
| karaoke | Optional boolean; false by default on the new subtitle route |
| tag | k or kf when karaoke is enabled; off forces ordinary ASS |

When lyrics are supplied, `auto` uses the supervised Romaji alignment path;
it is not an ASR request. Explicit Romaji units separated by `|` are preserved,
as are phrase boundaries and optional time anchors. Japanese lines can be
converted locally to Romaji using the existing dictionary. Without lyrics,
`auto` uses Japanese recognition followed by timing. Choose the multilingual
mode for other languages without supplied lyrics. CTC refinement is only
active with Whisper Small on the original mix. The compatible [quality
models](QUALITY.md) detect uncovered vocal regions and retry local audio,
then attach advisory line confidence; recovered lyrics always remain CHECK.
Result/words JSON include quality metadata and confidence; the job summary
and checkpoint provenance include VAD, recovery, phrase-end and confidence identities.
The [phrase-end profile](PRIORITY.md) changes only supported final ends;
its corresponding confidence profile is selected automatically.

Example using PowerShell and the generated key:

```powershell
$key = (Get-Content outputs/backend/api-key.txt -Raw).Trim()
curl.exe -H "X-Aegisub-Key: $key" -F "media=@song.mp4" -F "lyrics_file=@romaji.txt" http://127.0.0.1:8765/api/v1/subtitles/jobs
```

Enable karaoke explicitly by adding `-F "karaoke=true"` with `tag=k` or `tag=kf`. The default plain export keeps the same unit timing internally, so karaoke can be added later without reprocessing the recording.

For audio-only automatic Japanese recognition:

```powershell
curl.exe -H "X-Aegisub-Key: $key" -F "media=@song.wav" -F "mode=auto_romaji" -F "device=cuda" -F "size=small" -F "karaoke=true" -F "tag=kf" http://127.0.0.1:8765/api/v1/subtitles/jobs
```

A successful job exports:

| Artifact | Content |
|---|---|
| subtitles.ass | Ordinary ASS (always generated; primary when karaoke is off) |
| lines.ass | Backward-compatible alias for ordinary ASS |
| karaoke.ass | Primary karaoke ASS, only when enabled |
| karaoke-k.ass / karaoke-kf.ass | Both karaoke styles, only when enabled |
| lyrics.txt | Generated/aligned Romaji or recognized text |
| words.json | Timed units and recognition metadata |
| result.json | Structured lines, timing data, export selection and checkpoint identities |

The job summary reports line count, duration, unit count, CHECK count,
refinement results, checkpoint IDs and SHA-256 hashes, and an `export` object containing `karaoke_enabled`, `karaoke_tag` and `primary_artifact`. Review the ASS while playing the source audio before publication.

### Render karaoke after timing

A successful plain subtitle job does not include karaoke files. The saved
line and unit timing remains available. Render it on demand:

```powershell
$id = "<completed-subtitle-job-id>"
curl.exe -H "X-Aegisub-Key: $key" "http://127.0.0.1:8765/api/v1/jobs/$id/render?karaoke=true&tag=kf" -o karaoke.ass
curl.exe -H "X-Aegisub-Key: $key" "http://127.0.0.1:8765/api/v1/jobs/$id/render?karaoke=false" -o subtitles.ass
```

This endpoint returns ASS bytes directly from saved timing data. It does
not create a job, run FFmpeg, load a model or alter the original artifacts.
The line start/end times and CHECK flags remain unchanged. For V2 line results,
`review_reasons` holds independent codes for low onset strength, suspicious
unit duration, low ASR confidence, uncertain reading and timing drift.
Japanese-to-Romaji uncertainty is retained for supplied lyrics, and CTC
recomputes the timing checks without erasing independent source warnings.

The additional local dataset `onset-v1` has 90 training, 12 validation and 12 test songs. Its 18 reassigned songs were in the old training pool. Use fresh training for this dataset. The auxiliary detector is trained via the [onset CLI](ONSET.md). Generation records the detector in the result metadata when it runs.

### Enhanced supplied-lyrics timing

For `mode=align_romaji`, `manual_fusion=true` (default) applies the
validated [onset/duration ensemble](MANUAL_TIMING.md) with exact released
checkpoint bindings. Send `manual_fusion=false` for the original decoder
or select `device=cpu/cuda`. The completed result reports
`manual_fusion.status`, including fallback/incompatibility. This
does not change automatic recognition or saved results.

## Selectively regenerate CHECK lines

See [CHECK retry](CHECK_RETRY.md) for request examples, candidate
artifacts, immutable apply revisions and review safeguards.

## Train a model

The existing curated dataset is available as `expanded` (108 training,
3 validation and 3 test recordings on the original development machine).
The API also lists `pilot` if that dataset is present. There is no need to
upload the existing recordings again.

```powershell
$headers = @{ "X-Aegisub-Key" = $key }
$body = @{
  dataset = "expanded"
  kind = "lyrics_ctc"
  source_model = "lyrics-default"
  epochs = 8
  device = "cuda"
} | ConvertTo-Json
$job = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8765/api/v1/training/jobs" -Headers $headers -ContentType "application/json" -Body $body
$job.id
```

Supported training kinds:

| Kind | Objective | Use |
|---|---|---|
| timing_v2 | Supervised vocal onsets, offsets and Romaji units | New or resumed timing checkpoint; optional validation/test evaluation |
| lyrics_acoustic | Fine-tune the last Whisper Small encoder block and unit head | First stage for new data |
| lyrics_ctc | Continue an acoustic or CTC checkpoint using sequence supervision | Resume a source checkpoint from the same dataset |

`epochs` accepts 1–100; `seed` supports repeatable training; choose
`device=cpu` if CUDA is unavailable. `evaluate=true` runs timing validation
and test reports when those splits exist. Lyrics training produces validation
loss/edit metrics in its epoch history; the separate lyrics evaluation
workflow compares full automatic output when baseline recognition files are
available. Validation/test data are not used for gradient updates, and
both Timing V2 and CTC continuations verify frozen per-split audio and group
identities, exact label SHA-256 digests and the manifest SHA-256. Swapped
partitions, changed labels or altered manifests are rejected.

Successful training jobs return `model.pt` and `history.json`, plus available
timing evaluation JSON files. The job ID becomes a selectable model ID.
For CTC on a new uploaded dataset, first train an acoustic checkpoint and use
its job ID as `source_model`. Continue a CTC candidate by supplying its job ID
as the source, without changing the installed model. Timing training can
likewise continue compatible timing weights using `source_model`. Both
continuations require the same exact source dataset and start a fresh AdamW
optimizer (and timing scheduler). They are not exact crash recovery.

For existing legacy models (including the installed 108-song checkpoints),
set `allow_legacy_source: true` only after verifying the original dataset.
Their original manifest digest and ordered train/validation audio/group lists
must match; historical label digests are absent, so the worker reports a
warning and freezes current label digests in the new candidate. Without
explicit opt-in, or if the original manifest cannot be verified, continuation
is rejected. New-format candidates need no legacy opt-in. A genuinely new
dataset requires a fresh timing or acoustic checkpoint.

## Import new training data

Supervised training requires correct time-aligned references; plain lyrics
are enough for generation but do not by themselves supply ground-truth timing.
Use a ZIP with clean, manually timed Romaji ASS files and matching media.
The archive must have a root `pairs.csv`:

```csv
group,split,media,ass,style,track
song-a,train,media/a.wav,labels/a.ass,Lyrics,0
song-b,validation,media/b.mp4,labels/b.ass,Lyrics,0
song-c,test,media/c.flac,labels/c.ass,Lyrics,0
```

ASS karaoke units must be clean `\\k` or `\\kf` tags with matching total
durations. Do not put different versions of one song in different splits.
The importer rejects duplicate audio, unsafe archive paths, bad media
references and invalid splits. Train and validation songs are required;
test is strongly recommended.

```powershell
curl.exe -H "X-Aegisub-Key: $key" -F "archive=@dataset.zip" http://127.0.0.1:8765/api/v1/datasets/jobs
```

After the preparation job succeeds, its job ID is a dataset ID.

## Poll and download

```powershell
$id = $job.id
Invoke-RestMethod -Headers $headers -Uri "http://127.0.0.1:8765/api/v1/jobs/$id"
Invoke-RestMethod -Headers $headers -Uri "http://127.0.0.1:8765/api/v1/jobs/$id/artifacts"
Invoke-WebRequest -Headers $headers -Uri "http://127.0.0.1:8765/api/v1/jobs/$id/artifacts/model.pt" -OutFile candidate.pt
```

For a subtitle job, substitute its ID and `subtitles.ass` (or use the `export.primary_artifact` returned by the job). A karaoke-enabled job also publishes `karaoke.ass`.

## Operational limits and privacy

Media uploads are limited to 2 GiB, dataset ZIPs to 8 GiB (including unpacked
size), dataset manifests to 500 pairs, and supplied lyrics to 30,000
characters. The V2 decoder retains its existing recording length bounds.
A single worker avoids contention on a local GPU. All job files are retained
under the private storage root until the owner performs maintenance; disk
space must be monitored for large datasets. The API is intentionally local
and does not include remote multi-user authentication, TLS, quotas, or cloud
object storage. Do not expose it on the Internet without an appropriate
service deployment and security layer.

The backend does not fetch songs or lyrics from the web. It works on the
recordings and reference material furnished by the owner.

## Temporary Studio uploads

New subtitle and karaoke jobs register video uploads for deletion in SQLite.
Supported extensions are MP4, MKV, WebM, MOV, AVI, FLV, TS, MPEG and M4V.
The backend removes only the job's own input video after success, failure
or cancellation. A running cancellation waits for the worker to stop.
Startup recovery and periodic queue checks retry deferred cleanup, including
Windows file locks. Existing jobs are not enrolled retroactively.

Metadata, text inputs, result files, audio-only uploads and training datasets
remain available. See [CHECK retry](CHECK_RETRY.md) for video reattachment.

## Studio history deletion

Deletion affects only generated Studio projects of kind `subtitles`,
`karaoke`, or `retry_check`, in terminal `succeeded`, `failed` or
`cancelled` state. Neither the original source files outside the isolated
job directory nor model/training/dataset records are removed. Active
projects are never cancelled implicitly. A retained project that references
a source, media source, or retry protects its ancestors; deleting an entire
terminal chain together is allowed.

The frontend must ask for explicit user confirmation. For one job,
authenticated `DELETE /api/v1/jobs/{id}` returns HTTP 404 for missing or
invalid IDs, or 409 for active, protected, non-Studio or unsafe jobs.

For clear-all, first request authenticated `GET /api/v1/studio/history`,
which returns `{"ids":[...],"skipped":[{"id":"...","reason":"..."}]}`.
Confirm the count, freeze those IDs, then send authenticated
`DELETE /api/v1/studio/history` with a JSON body `{"ids":[...]}`.
The server revalidates status, scope and dependency protection under a
write transaction. A job completed or created after preview is not silently
added to the request. A stale ID is reported as `missing`, duplicate or
invalid ID lists are rejected, and a snapshot is bounded to 10,000 IDs.
If that bound is exceeded, preview reports omitted jobs as
`snapshot_limit`; users may explicitly confirm a later snapshot.

Both DELETE routes return `{"deleted":[...],"skipped":[...],
"cleanup_pending":[...]}`. A returned deleted ID is removed from the
history database. Its private job directory is first moved into a confined
quarantine, with the metadata deletion and temporary-video record removal
committed together. A failed move/database transaction restores staged
directories (or defers safe recovery on an I/O failure); a committed but
locked directory remains in quarantine and is reported in
`cleanup_pending`. Startup and periodic worker recovery retry cleanup of
only committed deletion markers. Linked/reparse-point paths are rejected;
unknown quarantine names are not purged. This is not an undo feature or
secure erasure: users should export any desired artifacts before deletion.

## Local feedback (F3)

The explicit authenticated local contribution and receipt/withdrawal API is documented in [LOCAL_FEEDBACK_QUEUE.md](LOCAL_FEEDBACK_QUEUE.md). It never runs during ordinary subtitle save/export; no remote transport or training is enabled.
