# Vocal activity, missing lyrics recovery, and confidence calibration

[Architecture](ARCHITECTURE.md) · [Automatic Romaji](AUTO_ROMAJI.md) · [Onset detector](ONSET.md) · [Backend](BACKEND.md)

## Runtime

The optional quality stages follow the existing Japanese Whisper Small,
CTC, Duration and Onset pipeline. They do not replace its checkpoints.

1. The singing-activity network estimates which 20 ms frames resemble
   annotated vocal units from the frozen Whisper Base and log-Mel features.
2. Recovery locates sustained activity not covered by either an existing
   timed line or a retained ASR source interval. It retries **local audio
   only** using Whisper Small and accepts only bounded, plausible,
   sufficiently confident Japanese phrases. It aligns the new units using
   the same fused onset evidence and duration prior. Original text, unit
   times, line endpoints and review flags are unchanged; indices are
   remapped chronologically. All new lines are CHECK and carry
   `RECOVERED_LYRICS`. No external lyrics lookup occurs.
3. A regularized line confidence model estimates the probability that at
   least 90% of the **predicted units in that line** match reference text
   and onset within 100 ms under a one-to-one chronological match.
   It uses onset strength, unit duration, vocal coverage, existing review
   reasons and source-extension features. This is not a percentage of
   words correct, nor a guarantee of completeness. It never clears CHECK.

The later [phrase-end timing stage](PRIORITY.md) refines sustained final
unit offsets after recovery and uses separately recalibrated confidence.
Disable it with `--no-phrase-end` or `phrase_end=false` if desired.

The deployed files are `models/romaji-vad.pt`,
`models/romaji-recovery.json`, `models/romaji-confidence.json`.
The recovery/calibration profiles bind the timing, CTC, duration, onset
and VAD SHA-256 identities. Missing or incompatible components fall back
to the original result. VAD is a complementary diagnostic, not an
universal speech detector or a replacement for the timing activity head.
Recovery currently handles gaps around retained lines, not complete
recognition failure or replacement of wrong text inside existing lines.

The desktop's **Automatic Japanese → Romaji** options support automatic,
experimental-on or off recovery, and confidence on/off. The validated
profile enables default recovery for the compatible Small/original-mix
pipeline. Recovered lines have their own badge. The confidence percentage
has an explanatory tooltip and CHECK remains visible.

CLI: use `--recover`, `--no-recovery` or omit both for the profile default;
`--no-confidence` disables calibration. The backend multipart
`recover` field is optional (profile default if omitted), and
`calibrate` defaults true. Result JSON records all applied model hashes,
recovery counts and per-line `confidence`; words JSON retains the
`line_confidence` summary. Re-rendering plain ASS or karaoke never reruns AI.

## Training and selection

The independent development benchmark uses the `onset-v1` 90/12/12
partition. A 592→96→48→1 MLP was fitted from scratch on the 90 training
songs; validation selected epoch 6 of 10. Annotated text spans are positive
targets; potentially incomplete unannotated spans are downweighted.
The 12 validation songs alone selected the recovery thresholds and the
confidence model's regularization (four grouped song folds). The 12 test
songs were evaluated once at that frozen setting, with freshly retried gap
audio and previously cached full-song Whisper segments/features.
The installed historical 108-song pipeline was separately replayed on its
original three test songs as a compatibility regression, not a fresh blind test.

| Selected recovery setting | Value |
|---|---:|
| Smoothed VAD threshold | 0.85 |
| Minimum gap | 500 ms |
| Protected margin | 240 ms |
| Max single retry / retries per song | 10 s / 20 |
| Minimum ASR average log probability | -1.0 |
| Minimum mean word probability | 0.55 |
| Maximum no-speech probability | 0.60 |

The selected VAD gap frame precision is 94.51% on validation and 79.58%
on test. Frame-level VAD F1 at 0.5 is 95.60% validation and 93.28% test
(the existing timing activity head has 93.68% test F1); it is complementary
rather than a universally better activity classifier.

## Results

| Metric | Validation baseline | + Recovery | Test baseline | + Recovery |
|---|---:|---:|---:|---:|
| Reference units | 5,920 | 5,920 | 6,800 | 6,800 |
| Characters wrong | 3,288 | 3,177 | 3,466 | 3,400 |
| CER | 27.90% | 26.96% | 25.35% | 24.87% |
| Joint text/onset ±50 ms | 3,761 | 3,827 | 4,376 | 4,395 |
| Joint text/onset ±100 ms | 4,221 | 4,292 | 4,942 | 4,963 |
| Lines | 523 | 538 | 603 | 606 |
| CHECK | 284 | 299 | 276 | 279 |
| New recovered lines / units | — | 15 / 111 | — | 3 / 37 |
| Recovered units matching ±100 ms | — | 71 | — | 21 |
| Recovered units matching ±300 ms | — | 74 | — | 23 |

The 3 new test lines all came from one recording. The existing 276 CHECK
lines did not increase or decrease: the three new flagged lines account
for the entire increase. No timing or review threshold was relaxed.
On the older deployed three-song cached test, no new qualifying gap was
found; all 145 lines, 58 CHECK, 351 character errors and 1,510 joint
±100 ms matches were unchanged.

The skip counter measures discarded ASR segments, not missing lyric
lines. On validation, 122 reference units with over 50% overlap with a
discarded source interval were also less than 50% covered by retained
output words. On the 12-song test, the 106 skipped source intervals had
zero reference units with over 50% overlap, but 121 reference units
elsewhere were less than 50% covered by retained output. The selected
VAD gaps intersected 35 reference units with over 50% overlap. These
coverage measures are heuristics, not definitive counts of omitted lyrics.

### Confidence

A lower Brier score is better for the defined strict line event.

| Evaluation | Raw mean onset score | Constant validation prevalence | Calibrated |
|---|---:|---:|---:|
| Expanded test, recovered timeline | 0.4411 | 0.1947 | **0.1563** |
| Original test, deployed pipeline | 0.4758 | 0.2008 | **0.1547** |

Expanded-test 10-bin expected calibration error is 0.0419, compared
with 0.5108 if raw mean onset strength were incorrectly interpreted as
event probability. The constant prevalence baseline has ECE 0.0205 but
does not discriminate among lines. The calibrated model improves Brier
over both baselines. It does not remove CHECK or claim high-confidence
perfect lyrics; the strict target is met by only 160/606 expanded-test
lines. More independent songs are needed before adjusting review policy.

## Reproduce and inspect

From the private workspace with the existing 90/12/12 dataset and cached
features, use a new output directory for a separate run:

```powershell
python -m aegisub_ai.v2.vad_train outputs/onset-v1 outputs/recovery-run/vad.pt --extra-cache outputs/expanded-v2/features
python -m aegisub_ai.v2.recovery_audit validation --root outputs/recovery-run
python -m aegisub_ai.v2.recovery_eval validation --root outputs/recovery-run
python -m aegisub_ai.v2.confidence_eval fit --root outputs/recovery-run
python -m aegisub_ai.v2.recovery_audit test --root outputs/recovery-run
python -m aegisub_ai.v2.recovery_eval test --root outputs/recovery-run
python -m aegisub_ai.v2.confidence_eval test --root outputs/recovery-run
python -m aegisub_ai.v2.recovery_audit test --legacy --root outputs/recovery-run
python -m aegisub_ai.v2.recovery_eval test --legacy --root outputs/recovery-run
python -m aegisub_ai.v2.confidence_eval legacy-test --root outputs/recovery-run
```

Explicit promotion with `python -m aegisub_ai.v2.quality_install --root outputs/recovery-run`
checks the frozen candidate and reports; it refuses to overwrite existing
quality files. The original private run is `outputs/recovery-v1/`.
Reports include `audit-validation.json`, `audit-test.json`,
`validation-recovery.json`, `test-recovery.json`, `confidence-test.json`,
`confidence-legacy-test.json`, `live-smoke.json`, and `backend-smoke.json`.
Full replay caches and local audio/lyrics stay ignored by Git.

Verification: 85/85 automated tests passed in both Windows environments
(12 new tests), Python compile and JavaScript syntax checks passed. A
live desktop endpoint and a real persistent backend job each processed a
local WAV from scratch with all quality stages applied, adding three lines
for 66 total. The desktop smoke explicitly verified every retained line
and unit was unchanged. Both verified identical plain/kf line endpoints;
the backend also verified model metadata and all 66 line confidence
records. The live recording was part of the historical training pool,
so these are functional smoke tests only, not independent accuracy evidence.
The existing timing, CTC, duration and onset weights were left intact.
