# Singing V3: Duration V2, Onset Refinement V2 and CHECK Calibration

This opt-in timing and review extension of [Singing V3](SINGING_V3.md)
keeps the recognized words unchanged. It meets both requested regression
targets on the existing 12-song test partition; it is not yet the stable
Studio default or independent unseen-song confirmation.

## Training and inference

- Train a 20 ms frame acoustic TimingNet on 99 timing-supervised pairs
  (48,213 timed units). The 100th recording contributes 39 transcript-clip
  unit counts only, without using its uncertain boundary timestamps.
- Predict onset and offset probabilities and conditional log duration
  from frozen Small encoder features. Train 12 epochs using CUDA; retain
  the validation-selected checkpoint (epoch 12).
- Refine only within existing line spans using nearby acoustic peaks and
  a log-duration penalty; limit the search to three 20 ms frames in the
  locked model. Keep ordered, non-overlapping word spans, preserve
  recovered lines and all words, and retain original review reasons.
- Fit a binomial unit-error-risk model on validation predictions, using
  leave-one-song-out calibration across 12 songs to choose the radius
  and threshold. The final fit uses all 12 validation songs, with radius
  3 and risk threshold 0.34. Keep hard, unknown and recovered-line review
  warnings, plus extreme-duration units. Add CHECK to high-risk lines
  even if they were previously unflagged.
- Freeze model and settings before evaluating the same 12 test WAVs. The
  model is bound to the Singing V3 acoustic checkpoint and partition
  identities. No test reference lyrics are supplied to live inference.

## Measured results

| Metric | Singing V3 | Timing V2 + calibration |
|---|---:|---:|
| Validation CHECK | 244 / 507 (48.13%) | 157 / 507 (30.97%) |
| Validation CER | 1,978 / 11,786 (16.78%) | unchanged |
| Test CER | 2,462 / 13,670 (18.01%) | 2,462 / 13,670 (18.01%) |
| Test CHECK | 252 / 584 (43.15%) | 176 / 584 (30.14%) |
| Joint exact unit + onset within 100 ms | 5,068 / 6,800 | 5,070 / 6,800 |
| Joint exact unit + onset within 50 ms | 4,485 | 4,498 |
| Reviewed units | 3,164 | 1,894 |
| Unmatched share of unchecked units | 821 / 4,005 (20.50%) | 1,072 / 5,275 (20.32%) |
| Severely wrong unchecked lines | 26 | 26 |

Both target metrics pass, without changing lyrics or reducing line count.
CHECK decreases by 76 net flags (108 cleared and 32 newly flagged).
Calibration does not eliminate errors: the absolute number of unmatched
unchecked units rises as more units are released, so review remains
necessary. The audit of 5,070 symmetric matched word pairs found mean
onset error 27.379 to 27.189 ms, offset 53.142 to 52.937 ms, and duration
50.225 to 49.779 ms. The primary improvement is prioritizing review,
not a large change in timing accuracy.

The export audit validated 24 ASS files and 1,168 events against JSON
metadata, word spans and karaoke sums. The full Python suite passed
189 tests.

## Local usage

Run the following from the local workspace with the existing private
Singing V3 research assets and staged CUDA runtime. Training, validation
and test outputs use exclusive paths; retain existing reports and choose
a fresh experiment directory for a rerun.

```bat
workspace.bat --cuda -- -m aegisub_ai.lyrics.timing_train
workspace.bat --cuda -- -m aegisub_ai.lyrics.timing_eval validation
workspace.bat --cuda -- -m aegisub_ai.lyrics.timing_eval test
workspace.bat -- -m aegisub_ai.lyrics.timing_report
```

For an authorized staged workspace media file, use a new output folder:

```bat
workspace.bat --cuda -- -m aegisub_ai.lyrics.timing_eval preview --media inputs\song.mp4 --output outputs\timing-preview
```

The preview emits original and refined ASS + JSON sidecars. Inspect
`outputs/singing-timing-v2/test/comparison.csv` and
`review.csv` for song metrics and review priorities. The model, locked
risk profile and source reports live under `outputs/singing-timing-v2`;
do not publish private corpus, media, lyric or model files. Existing
Studio defaults remain unchanged. A fresh independent holdout would be
needed to confirm generalization.
