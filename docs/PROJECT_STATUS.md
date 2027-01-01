# Auto Subtitle Timing project status

**Snapshot:** 31 December 2026
**Status:** Functional local system, with supplied-lyrics alignment, automatic Romaji recognition, supervised training, persistent API jobs and optional karaoke rendering.

[Architecture](ARCHITECTURE.md) · [Workflow](WORKFLOW.md) · [Backend API](BACKEND.md) · [Timing model](ROMAJI.md) · [Lyrics fine-tuning](LYRICS_FINE_TUNING.md)

## 1. Executive summary

The project has progressed from basic ASR subtitle timing to a specialized
Japanese/Romaji AI workflow using the owner's existing timed ASS archive.
The desktop UI and the persistent backend can create an ordinary ASS
from audio/video and supplied lyrics, or apply optional karaoke highlights.
The timing timeline is stored independently, so users can add/remove
karaoke or change its style without running AI again.

A separate training backend can prepare labeled datasets, train timing
and recognition checkpoints, resume compatible checkpoints, preserve
the installed model and expose completed candidates in a model registry.

## 2. Completed milestones

| Milestone | Status | Result |
|---|---|---|
| Initial local ASR and ASS exporter | Complete | Media import, multilingual recognition, phrase timing and ASS |
| ASS archive audit | Complete | 306 ASS files analyzed; karaoke source, styles, timing spans and duplicate families identified |
| Audio/media pairing | Complete | Verified candidates paired with the owner's local media archive |
| Timing V2 pilot | Complete | Supervised acoustic alignment on the initial 20-song dataset |
| Expanded timing dataset and training | Complete | 114 selected songs; 108 train, 3 validation, 3 test |
| Auto Romaji | Complete | Japanese Whisper, Sudachi readings and V2 alignment |
| Lyrics fine-tuning and CTC resume | Complete | Local acoustic/CTC checkpoint with a measured modest improvement |
| Persistent training and generation backend | Complete | FastAPI, SQLite, isolated worker, dataset and model registry |
| Independent subtitle/karaoke output | Complete | Plain ASS by default; optional k/kf and on-demand render |
| Stabilization after source review | Complete | Six P1/P2 findings patched; see [stabilization report](STABILIZATION.md) |
| [Duration model](DURATION.md) | Complete | Post-CTC alignment reduced CHECK from 92 to 64 on the same 145 test lines |
| [Onset detection](ONSET.md) | Complete | 90/12/12 benchmark and compatible post-CTC detector |
| [VAD, missing lyrics recovery, confidence](QUALITY.md) | Complete | 90-song VAD; test CER 25.35% → 24.87%, 21 more joint ±100 ms units; advisory calibration |
| [Priority quality pass](PRIORITY.md) | Partial | Phrase-end P90 602 → 280 ms deployed; recognition and multipass did not pass promotion gates; fresh holdout paused by owner |
| [Studio frontend](FRONTEND.md) | Complete | Real offline MP4/TXT and auto WAV browser workflows; persistent job history, live k/kf karaoke preview, review and ASS/karaoke export |
| [Selective CHECK retry](CHECK_RETRY.md) | Complete | Single/all CHECK, bounded audio windows, comparison and immutable applied revisions |
| [Supplied-lyrics timing fusion](MANUAL_TIMING.md) | Complete | Fixed 12-song test onset ±100 ms 91.96% → 94.69%, CHECK 275 → 127; existing weights unchanged |
| [Fresh-clone setup](SETUP.md) | Complete | Private versioned checkpoint release, local dependencies and SHA-pinned public Whisper cache installation |
| [Docker Compose](DOCKER.md) | Configured | Separate frontend and CPU-only backend; configuration validated, image runtime not yet tested |
| Documentation | Complete | English architecture, workflow, API, training and status guides |

Here “complete” means the feature has been implemented and tested locally,
not that recognition or timing is perfectly accurate for every recording.

## 3. Dataset and training status

The expanded dataset was assembled from the original 306 ASS files and
the associated local media archive. It retains distinct song groups,
verified audio identities and separate training, validation and test
partitions.

| Metric | Current prepared dataset |
|---|---:|
| Songs | 114 |
| Training songs | 108 |
| Validation songs | 3 |
| Held-out test songs | 3 |
| Training lyric lines | 3,070 |
| Training karaoke text units | 50,595 |
| Training audio duration | 8.39 hours |

The personal dataset, source recordings and model files are excluded from
version control. The backend exposes the already prepared data as the
`expanded` dataset; it does not require uploading those songs again.

### Installed production models

| Local file | Role |
|---|---|
| `models/romaji-v2.pt` | Expanded supervised Romaji timing network |
| `models/romaji-asr.pt` | Recognizer's conservative CTC refinement checkpoint |
| `models/romaji-expanded.pt` | Saved expanded timing model |
| `models/romaji-pilot20.pt` | Earlier pilot model for comparison |
| `outputs/lyrics108/candidate.pt` | Acoustic-stage checkpoint |
| `outputs/lyrics108/candidate-ctc.pt` | Resumed sequence-stage candidate |

The acoustic stage was trained for nine epochs, with the best validation
loss at epoch 4. The resumed CTC stage ran for eight additional epochs,
with the best validation unit error at epoch 3 of that stage.
Backend training jobs produce separate checkpoint artifacts, rather
than overwriting the installed models.

## 4. Verified AI quality metrics

### Supervised timing V2

The following measurements compare the pilot and expanded timing models
on the same three held-out songs (93 reference lines, 1,946 reference
karaoke units). These runs used verified supplied Romaji unit order and
phrase breaks; the full-song decoder did not receive reference timestamps.

| Metric | Pilot | Expanded |
|---|---:|---:|
| Unit onset within 100 ms | 95.48% | **95.99%** |
| Unit onset within 50 ms | 81.91% | 81.04% |
| Unit offset within 100 ms | 90.90% | 90.08% |
| Fixed-line internal onset within 100 ms | 96.22% | **96.49%** |
| P90 line end error | 426 ms | **208 ms** |
| Lines with both endpoints within 250 ms | 76/93 | **81/93** |

Expansion notably improved the tail of line-end errors, although some
stricter unit-level metrics were slightly lower. The expanded model was
selected as the default because of its improved full-phrase boundaries.

### Automatic lyrics and CTC refinement

A paired experiment on the same cached Whisper Small outputs and three
held-out songs measured the effect of the resumed CTC proposal stage.
The correction rule was selected on validation before testing.

| Metric | Baseline | Refined |
|---|---:|---:|
| Romaji character error rate | 9.10% | **8.93%** |
| Character errors / 3,932 characters | 358 | **351** |
| Correct text unit and onset within 100 ms / 1,946 | 1,492 | **1,494** |
| CHECK lines / 145 generated lines | 94 | **92** |
| Skipped recognition segments | 30 | 30 |

The improvement is modest and comes from two corrected lines. CHECK
thresholds were not simply lowered. These paired results have a
different cached ASR baseline than earlier experiments; they should
not be mixed with metrics from those runs.

The held-out dataset is small, and supplied-lyrics timing results cannot
be interpreted as unrestricted automatic lyric recognition accuracy.

## 5. Current functional capabilities

| Capability | Current implementation |
|---|---|
| Input | Supported FFmpeg audio/video formats; selectable audio track |
| Supplied lyrics | Romaji forced alignment; Japanese-to-Romaji conversion in the backend |
| No lyrics | Automatic Japanese recognition and optional CTC refinement; separate multilingual ASR |
| Timeline | Line and unit timestamps, preserved phrase order, review flags |
| Ordinary subtitle | ASS with line timing, no karaoke tags |
| Karaoke | Optional k/kf highlights from existing timing |
| Post-timing rendering | Render saved timing to either output type without loading audio/model again |
| Training | Timing V2, lyrics acoustic and CTC; compatible checkpoint resume |
| Dataset management | Existing dataset or validated ZIP with media/ASS and manifest |
| Model management | Local and job-trained registry; generation selects a checkpoint ID |
| Backend reliability | Authenticated loopback REST API, durable SQLite queue, cancel, logs, restart recovery and artifact downloads |

## 6. Verification evidence

The most recent local software suite passed **73/73 tests**. These include
the existing timing and recognition tests plus backend authentication,
upload validation, queue and recovery, cancellation, renderer selection
and reuse of the saved timeline.

The earlier backend integration smoke suite completed eight real HTTP
jobs: dataset import, timing training, supplied-lyrics video alignment,
acoustic training, CTC training, CTC resume, automatic audio recognition
and timing resume after a backend restart. The production checkpoints
were not overwritten.

The optional-output change was then tested through two actual HTTP
subtitle jobs using a local MP4 and supplied phrase text. The plain job
produced no karaoke artifacts. Both on-demand karaoke styles were
rendered from its saved result without another compute job. A second
job explicitly enabled karaoke. All four line boundaries were identical
between outputs, the CHECK count was unchanged, and the installed model
hashes were unchanged. This short functional test verifies output
separation; it is not a new general accuracy benchmark.

The desktop UI was additionally exercised in isolated headless Chrome
against a real local MP4: ordinary ASS → k → kf → ordinary ASS, with
identical line timings and no repeated V2 inference for output switching.

### Local reports

| Evidence | Local path |
|---|---|
| Expanded timing evaluation | `outputs/expanded-v2/REPORT.md` |
| Lyrics training history | `outputs/lyrics108/history.json`, `ctc-history.json` |
| Paired lyrics test | `outputs/lyrics108/ctc-runtime-test.json` |
| Eight-job backend smoke | `outputs/backend-smoke/20261231-154513/report.json` |
| Optional subtitle/karaoke backend smoke | `outputs/subtitle-export-smoke/20261231-160709/report.json` |
| Desktop UI integration smoke | `outputs/subtitle-ui-smoke/1798708140748/report.json` |
| Stabilization cached evaluation | `outputs/stabilization-20261231/cached-evaluation.json` |
| Quality model evaluation and live smoke | `outputs/recovery-v1/` |
| Four-workstream priority quality evaluation | `outputs/priority-v1/` |
| Studio frontend offline browser verification | `outputs/studio-build/browser-1798722950113/report.json` |

The smoke reports and their private artifacts remain local. They are not
part of the public source tree.

## 7. Running the current system

- Studio: `studio.bat`; persistent backend frontend at `http://127.0.0.1:8765/studio`.
- Docker Compose: see [deployment guide](DOCKER.md); configuration only verified.
- Desktop: `start.bat`; normal ASS is the default and karaoke can be
  enabled after timing.
- Backend: `backend.bat`; Swagger at `http://127.0.0.1:8765/docs`, local key
  in `outputs/backend/api-key.txt`.
- Preferred generation endpoint: `POST /api/v1/subtitles/jobs`.
- Render saved timing: `GET /api/v1/jobs/{id}/render`.
- Train/resume: `POST /api/v1/training/jobs`.
- User documentation and all project reports in `docs/` are written in English.
- The optional-karaoke milestone was published at commit `946cefd` and
  passed Windows and Ubuntu CI. Later local milestones include
  [stabilization](STABILIZATION.md), [onset](ONSET.md) and
  [quality stages](QUALITY.md); remote synchronization is separate.

## 8. Remaining risks and development priorities

The next development phase should focus on quality, not merely hiding
review markers:

1. Expand independent held-out evaluation across different singers,
   song styles, live recordings, backing tracks and mixed-language lyrics.
   Measure both timing error and recognition error, with/without supplied
   lyrics.
2. Use independent CHECK reasons and calibrated confidence to prioritize
   corrections. Verify new recovered lines; do not equate skipped ASR
   segments with missing lyrics or remove flags solely on confidence.
3. Improve automatic recognition using verified labels and compare each
   candidate with the existing model before selecting it.
4. If desired, build a dedicated job-management frontend around the
   current REST API. The Swagger interface and desktop UI already support
   local operation.
5. Add a production deployment/security layer only if remote or multi-user
   access is needed. The current backend is a private single-machine service.

The existing system is usable for its intended Japanese/Romaji workflow.
It should still be treated as an AI-assisted draft generator whose
results must be reviewed against the actual recording.

## 9. Current experimental training track (1 January 2027)

The earlier sections are historical milestones, not the latest test
summary. The [100-pair corpus](TRAIN100_CORPUS.md) contains 96 distinct
training groups, 99 timing-supervised pairs and one transcript-only
recording, with the existing 12 validation and 12 test groups.

The [Singing V3 timing/calibration preview](SINGING_TIMING_V2.md) achieved
18.01% CER and 176/584 CHECK (30.14%) on the fixed 12-test regression,
with 5,070/6,800 correct text/onset matches within 100 ms.
[Training Pipeline V4](TRAINING_V4.md) consolidates the data audit,
augmentation, multi-head training and frozen evaluation lifecycle.
Its results and promotion decision are recorded separately. Stable Studio
and the deployed nine release assets are unchanged.
