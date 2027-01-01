# Manual karaoke: local audio waveform fallback

The editor prefers decoding the selected local media using Web Audio. If
the browser cannot decode the selected audio/video, or declines a large
file, the user can explicitly request the local backend fallback. No
automatic upload occurs. The backend does not run AI, mutate the active
manual timing document, enqueue a job, or create history. It returns
actual measured audio peaks or a clear failure; a missing/invalid audio
track is never represented by fabricated waveform data.

## Endpoint

`POST /api/v1/manual/waveform?extension=mp4`

- Existing `X-Aegisub-Key` auth and localhost TrustedHost guard.
- Body is the selected File's raw bytes, with
  `Content-Type: application/octet-stream`. The extension is an allowed
  media suffix (case-insensitive, optional leading dot). Raw streaming
  bypasses multipart spooling and writes only the uniquely named local
  temporary request directory.
- 200 JSON response:

~~~json
{"duration_cs":3,"step_cs":1,"sample_rate":16000,"peaks":[0.5,1.0,0.25]}
~~~

One sample bucket covers 10 ms (one centisecond). Peak is the maximum
absolute signed-16-bit mono sample magnitude divided by 32768, rounded
to five decimal places; the partial final bucket is included.
`peaks.length == duration_cs`. This is full-scale amplitude, not
amplitude normalized to a file's loudest sample. Actual digital silence
can give zero; errors cannot. Mono conversion may attenuate
out-of-phase stereo and resampling is intended for visual timing.
The returned duration is **decoded audio duration**, not a promise that
a video has audio until its last frame. A delayed first audio stream
uses the zero-based media clock with timestamp-preserving resampling.

| Response | Meaning |
|---|---|
| 400 | Invalid declared/uploaded request length or disconnected upload |
| 401 | Missing/invalid API key |
| 409 | Another local waveform extraction is active |
| 413 | Input exceeds 2 GiB or decoded audio exceeds 30 minutes |
| 415 | Body is not binary media |
| 422 | Empty input, unsupported media suffix/format, unreadable/no audio |
| 503 | Offline local FFmpeg unavailable |
| 504 | Upload or decoding exceeded time limit |
| 507 | Workspace storage unavailable or insufficient |

All input caps are enforced in the stream, including chunked bodies
without a declared size. One request may upload/decode at a time; 180s
upload deadline, 120s FFmpeg process deadline, 128 MiB storage reserve.
Decoded PCM is capped at about 57.6 MB (with a small guard interval
to detect oversize rather than silently clip), one peak per 10ms and at
most 180,000 output buckets. No GPU or model is used.

## Storage and trust boundary

Use the already installed offline FFmpeg binary via the existing
`imageio_ffmpeg`/PATH mechanism. The decoder uses a fixed argument
vector with no shell, explicit self-contained media demuxer, file/pipe
protocol allowlist, disabled MOV external-data references, one first
audio stream, bounded output/time/threads and no stderr or embedded
media metadata in the API response. This is not an operating-system
sandbox.

Temporary upload lives under `outputs/manual-waveform/request-*/media.<ext>`;
the original name is not used for a path. Symlink/junction redirection
outside the intended output location is rejected. The temporary
directory is cleaned on success, ordinary error, disconnect during
upload, and timeout. Aborting the frontend after upload invalidates
the pending result; a bounded FFmpeg operation may finish before its
directory is cleaned. Abrupt host/process failure may leave a temporary
request directory, so the interface does not claim crash-proof physical
erasure. No persistent job artifact, waveform cache, or uploaded source
is retained by the normal API flow. The existing Docker nginx proxy
already streams requests rather than spooling the whole upload.

## Verification

`python -m unittest discover -s tests -p test_manual_waveform.py -v`
using the workspace interpreter. Synthetic exact PCM, tiny local MP4
test tone, invalid/empty media, auth/host/type guards, chunked limit,
cleanup, concurrent request protection, timeout and missing decoder.
No real user media, test dataset, inference, training, or active
history modification is required.
