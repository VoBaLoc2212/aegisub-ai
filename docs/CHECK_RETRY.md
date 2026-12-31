# Selective CHECK regeneration

[Studio](FRONTEND.md) · [Backend API](BACKEND.md) · [Architecture](ARCHITECTURE.md)

Studio supports regenerating one selected CHECK line or all CHECK lines
in a completed Romaji job, without generating the whole song again.

## Review workflow

1. Open a completed project. Select a CHECK row, then choose **Generate
   lại câu đã chọn**, or choose **Generate lại tất cả CHECK**.
2. For supplied lyrics, the retry preserves the exact original lyric
   text and explicit timed units, rerunning the acoustic aligner.
   Automatic Romaji jobs additionally support **Nhận diện lại · căn
   timing** using a higher-beam local Japanese ASR pass. The user can
   select timing-only instead. Recognition retry does not support
   vocal separation; the timing retry uses the original mix.
3. The worker uses the verified temporary video or stored audio input.
   It decodes the original audio stream once to preserve the media
   clock, and runs AI only on individually bounded PCM windows.
   Windows include up to 1 second of adjacent silence/context and at
   most half each neighboring gap; no two windows overlap. Invalid,
   silent, too-short or over-60-second windows are reported rather than
   overwriting the original line.
4. Compare old and new lyrics, line endpoints, unit durations and review
   reasons side by side. The **Nghe cũ/mới** buttons play the corresponding
   karaoke preview over the original media (reattach it if necessary).
   No candidate is selected automatically.
5. Check the preferred candidates, then click **Áp dụng đã chọn**. The
   backend creates a new completed subtitle revision; the source job
   and all unselected lines are unchanged. Export plain ASS, k or kf
   from the revision without rerunning AI. The original and comparison
   remain available in history, and revisions can themselves be retried.

## API

All requests require the existing API key. Indices are zero-based
and may only refer to CHECK lines. `null` or omission means all CHECK
lines. A request supports up to 1,000 distinct lines.

```http
POST /api/v1/jobs/{source_id}/retry-check
Content-Type: application/json

{"indices":[2,7],"strategy":"realign"}
```

The alternative `recognize` strategy is valid only for automatic Romaji
jobs without vocal separation. Follow the normal queued job lifecycle:
poll `GET /api/v1/jobs/{id}`, cancel if necessary, then download
`GET /api/v1/jobs/{id}/artifacts/retry.json` for each original, candidate,
window and status. Failed lines have no candidate; they remain unchanged.
The comparison job is not an exportable subtitle job.

```http
POST /api/v1/jobs/{retry_id}/apply-retry
Content-Type: application/json

{"indices":[2]}
```

The response is a queued subtitle revision ID. Poll it and render or
download its normal ASS, lyrics, words and result artifacts. The apply
operation performs no AI inference.

## Safety and limitations

- The source result and comparison artifact are hash-bound. Stale snapshots,
  non-CHECK indices, duplicate indices, unavailable candidates and overlap
  with neighboring lines are rejected. The API accepts only server-generated
  candidates, never arbitrary client timings or paths.
- An alignment retry may clear a timing warning only when the new timing
  no longer triggers it; previous recognition, reading, drift or recovery
  warnings are retained. Local re-recognition remains CHECK because the
  full-song confidence calibration has not been validated on short clips.
  Changed text has an additional explicit review reason.
- The revision carries original pipeline metadata and explicit retry
  provenance. Untouched lines keep their original per-line confidence;
  regenerated lines have no stale confidence. Full-song confidence status
  is marked mixed when applicable. The historical original transcript is
  retained as provenance, not a newly regenerated full-song transcript.
- The existing timing model is reused, not retrained. A retry candidate
  can be worse than the original; it is not an automatic quality
  improvement or a guarantee of accurate syllable timing. No benchmark
  expansion or new model promotion is performed by this feature.
- For a job with `params.temporary_video`, send multipart POST
  `/api/v1/jobs/{id}/retry-check-video` with the original file in `media`
  and the usual JSON retry payload in the text field `spec`. Studio uses
  the browser file when available and requests reattachment otherwise.
  The server verifies SHA-256 and deletes the temporary copy at job end.
  Applying saved candidates requires only the stored artifacts.
- Audio and retained legacy media continue to use the JSON endpoint.
  Older jobs without a saved hash cannot authenticate a replacement
  if the original server copy has already been removed.

## Local verification

The unit/API tests in `tests/test_check_retry.py` cover CHECK-only
selection, adjacent windows, review reasons, recognition merge,
authenticated enqueue, immutable revision, stale snapshot rejection,
plain/karaoke rendering, and retry chains.

Actual local offline Chrome smoke passed using the existing workspace MP4
and WAV fixtures: one and all CHECK timing retries (4/4 available in
the manual fixture), local recognition retry, old/new playback,
explicit single-candidate apply, unchanged original and every untouched
line (3/3 manual, 65/65 automatic), ASS/kf export, desktop/mobile
comparison layout and existing saved-job history. The final recognition
candidate intentionally retained CHECK. No JavaScript exceptions.

144 Python tests and 5 JavaScript timing tests passed. Private evidence:
`outputs/studio-build/browser-1798725588197/report.json`, with the
comparison screenshots in the ignored run directory.
