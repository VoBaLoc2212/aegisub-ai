# Local lyrics fine-tuning

[Automatic Japanese karaoke](AUTO_ROMAJI.md) · [Timing model](ROMAJI.md)

This optional recognizer complements the Japanese Whisper Small transcript. It
does not replace the v2 timing model or disable review flags. It predicts
Romaji units from the recording with a fine-tuned final Whisper audio block
and a sequence-level CTC objective, then proposes conservative corrections
only for lines already marked for review.

## Use the trained checkpoint

Keep a trusted `romaji-asr.pt` in the local `models/` directory. Start
`start.bat`, select **V2 automatic Japanese → Romaji**, Whisper **small**,
**original mix**, and enable the fine-tuned Romaji model. NVIDIA CUDA is
recommended when available; the feature extractor also supports CPU.
The review panel reports the number of corrected and realigned lines. When
the checkpoint is unavailable or an optional refinement fails, the original
Japanese transcription and v2 alignment remain available. Disable refinement
in the selector or with the CLI flag:

```bash
python -m aegisub_ai.v2 auto song.wav --size small --device cuda -o outputs/song.ass
python -m aegisub_ai.v2 auto song.wav --size small --no-lyrics-refinement -o outputs/song.baseline.ass
```

The original Japanese transcript remains visible for inspection. Recognition refinement and karaoke presentation are independent; ordinary ASS is the default and karaoke can be enabled from the saved timeline. See [workflow](WORKFLOW.md). Direct Romaji
corrections may use different unit grouping and spacing. Always listen to the
export before publication, including unflagged lines.

## Training procedure

Training uses the validated, group-isolated manifest and labels under
`outputs/expanded-v2`. The acoustic cache is derived solely from local media.
The first stage freezes the first eleven Whisper Small encoder layers, trains
the last audio block and an acoustic phone/unit head, and saves the best
validation checkpoint. The second stage continues from the learned weights in that checkpoint with a CTC
blank head, lower learning rates, sequence supervision, and a small
frame-supervision regularizer. The best candidate is selected using validation
unit edit rate; test songs are never used for gradient updates or threshold
calibration.

```bash
python -m pip install -r requirements-v2.txt
python -m aegisub_ai.lyrics.encoder
python -m aegisub_ai.lyrics.train --epochs 9
# Substitute the new candidate path printed by the preceding command.
python -m aegisub_ai.lyrics.sequence_train --source outputs/candidates/lyrics-acoustic-<id>/model.pt --epochs 8
```

The historical first and second candidates remain at
`outputs/lyrics108/candidate.pt` and `outputs/lyrics108/candidate-ctc.pt`.
New CLI runs create unique candidates in `outputs/candidates/`, and the
backend writes job-specific candidates. Existing outputs and deployed model
paths are rejected. Copy a verified candidate to `models/romaji-asr.pt` only
after evaluation. The timing checkpoint `models/romaji-v2.pt` is not modified.
New checkpoints have exact split, label and manifest provenance. To continue
from a legacy candidate, supply its path and `--allow-legacy-source` only after
verifying the original manifest and reference labels; historical label hashes
are not available. A source without a matching manifest is rejected. CTC
continuation starts a fresh optimizer, not the exact interrupted training step.

The optional recognition stage uses the same pinned Whisper Small encoder
revision as training. Its original checkpoint can be downloaded on first
use. All audio, labels, cached features, personal weights, and generated
subtitles stay local.

## Initial paired evaluation

- 108 training songs, 3,109 training segments, 86 validation segments;
  238 Romaji unit classes plus the CTC blank.
- First stage: 9 epochs, best checkpoint at epoch 4 (validation loss 2.6365).
- Sequence stage: 8 additional epochs, best checkpoint at epoch 3
  (25.17% validation unit error with reference phrase windows).
- The CTC proposal rule was selected on the validation songs before testing.

The following results compare the same cached Whisper Small baseline and
refined predictions on three held-out songs. Character error rate (CER) uses
lowercase Latin characters after normalization. Timing matches require
the correct normalized unit and onset error at most 100 ms in chronological
order.

| Metric | Baseline | Refined |
|---|---:|---:|
| Romaji character errors / 3,932 reference characters | 358 | 351 |
| CER | 9.10% | 8.93% |
| Text + onset within 100 ms / 1,946 reference units | 1,492 | 1,494 |
| CHECK lines / 145 generated lines | 94 | 92 |
| Skipped recognition segments | 30 | 30 |

The gain is modest (two corrected lines), and the sample is small. These
numbers are not a general accuracy guarantee. In particular, a CHECK flag can
be caused by timing or original transcription uncertainty, not only wrong text.
The normal review rules are preserved and the original timing model is retained.
A prior experiment using isolated frame-level replacements increased test
CER, so it is not deployed.

## Reproduce the evaluation

With the local baseline `<song>.before.json` and raw recognition
`<song>.raw.json` files saved in `outputs/lyrics108`, run:

```bash
python -m aegisub_ai.lyrics.evaluate --split validation
python -m aegisub_ai.lyrics.evaluate --split test
```

The evaluator verifies both checkpoints against the dataset and rebuilds
review reasons from raw ASR and cached features. The older baseline file
supplies only the recording duration. Each invocation writes a schema 2
report with both model hashes into a unique directory under
`outputs/candidates/`. Use `--output-dir` for an explicit destination.
Existing reports are preserved. This comparison isolates CTC. See the
[duration benchmark](DURATION.md) for the post-CTC evaluation. The local experiment
also preserves `history.json`, `ctc-history.json`, `ctc-validation.json` and
`ctc-test-report.json`.
