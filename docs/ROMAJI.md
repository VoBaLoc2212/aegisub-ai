# Romaji karaoke alignment

[README](../README.md) · [Architecture](ARCHITECTURE.md)

V2 estimates when the supplied Romaji units are sung. It learns from manually timed karaoke tags and the corresponding audio. You provide the words, their order and the line breaks. For a Japanese recording without a lyrics file, use [automatic Romaji karaoke](AUTO_ROMAJI.md).

## Use the local model

Open `start.bat`, select the recording, choose **V2** and check the zero-based audio track number. Paste every sung line, including repeated choruses. The channel, intro length and edits must match the recording. Start alignment, replay each line and download the ordinary ASS. Enable karaoke separately for unit highlights; switching output type reuses the same timings.

Choose one of these formats per song. A pipe marks a unit boundary and disappears on export. Keep spaces where they should appear in the displayed words.

```text
ka|ra|o|ke
mi|ra|i
```

When you know the line timings, supply the start and end in ASS time on every line. The aligner preserves these windows. When karaoke is enabled, the exporter inserts empty karaoke tags for pauses; ordinary ASS keeps the same windows without tags.

```text
0:00:01.00 --> 0:00:03.00 ka|ra|o|ke
0:00:04.20 --> 0:00:05.90 mi|ra|i
```

Without pipes, a simple Latin vowel rule estimates the units. Check syllabic n, double consonants, contracted sounds, long vowels and foreign words manually. The evaluation below uses explicit units. It does not test the automatic splitter. Use `\k` for an instant change or `\kf` for a sweep. The preview shows onset highlights. Check the actual sweep in Aegisub.

A line gets the Actor label `CHECK` if any predicted onset strength is below 0.25, a unit lasts at most 80 ms, or a unit exceeds 1.5 seconds. The line JSON exposes independent `review_reasons` codes (`LOW_ONSET_STRENGTH`, `UNIT_DURATION`). This heuristic can miss timing drift. Review the first and last line, every chorus entrance and instrumental break even without a flag. The downloaded words JSON contains onset strengths in the probability field. These are uncalibrated scores. Reflowing that JSON with the original profile can change line breaks and lose fixed windows.

## Install and run from the command line

Run from the repository root with Python 3.12 in the project environment. On Windows, run `start.bat` once, close the app and activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell. Alternatively, replace `python` in each command with `.\.venv\Scripts\python.exe`. The first run needs the multilingual Whisper Base model in the faster-whisper cache or internet access to download it.

```bash
python -m pip install -r requirements-v2.txt
python -m aegisub_ai.v2 align recording.mp4 lyrics.txt --track 0 --tag k -o outputs/draft.ass
```

Use UTF-8 text. The CLI refuses to overwrite an existing ASS file. The default checkpoint is `models/romaji-v2.pt`. Supply `--model` to use another trusted local checkpoint. The UI always reads the default path. Manual Romaji alignment uses CPU and the original mix. The device, ASR language, UVR and phrasing controls belong to automatic recognition.

## Prepare new training songs

The private pilot already has a manifest. Skip this step when using that set. To train on other songs, put a UTF-8 CSV inside `dataset/`. Paths are absolute or relative to the CSV. Quote paths containing commas.

```csv
group,split,ass,media,style,track
song-a,train,A.ass,A.mp4,Lyrics,0
song-b,validation,B.ass,B.flac,Lyrics,0
song-c,test,C.ass,C.mkv,Lyrics,0
```

Use one group per song family. Keep raw, subtitled, alternate and remastered copies in the same split. Choose one synchronized recording per set of labels. Review the beginning, middle and end by ear. Hash checks catch identical WAV files but cannot establish synchronization or identify every re-encode.

```bash
python -m aegisub_ai.v2 prepare dataset/pairs.csv --output outputs/my-set
python -m aegisub_ai.v2 train --root outputs/my-set --model outputs/experiment/model.pt
python -m aegisub_ai.v2 evaluate --root outputs/my-set --model outputs/experiment/model.pt --dest outputs/experiment
```

Preparation requires a new destination and distinct train and validation groups. The single selected style must contain non-overlapping timed lines. Each line must use only `{\kN}`, `{\KN}`, `{\kfN}` or `{\koN}` and plain text. The durations must sum to the line length in centiseconds. Empty tags are pauses. Empty zero anchors contribute no frames. Correct zero-duration text, inline effects, translations, drawings and overlapping singers in a separate clean copy first. Clips must last at least 10.24 seconds. A failed import leaves the original files untouched.

The generated manifest links each WAV to a sibling `.labels.jsonl` file. Each record contains the split, group, song ID, line start and end, and ordered units with absolute `start_cs`, `end_cs`, `kind` and `label`. Audio is mono 16 kHz PCM16. Keep private files in ignored directories.

## Reproduce the local pilot

```bash
python -m aegisub_ai.v2 cache --root outputs/media-pairing-v2/pilot-local
python -m aegisub_ai.v2 train --root outputs/media-pairing-v2/pilot-local --model outputs/pilot-candidate/model.pt --epochs 16 --seed 73
python -m aegisub_ai.v2 evaluate --root outputs/media-pairing-v2/pilot-local --model outputs/pilot-candidate/model.pt --split validation
python -m aegisub_ai.v2 evaluate --root outputs/media-pairing-v2/pilot-local --model outputs/pilot-candidate/model.pt --split test
```

Training and evaluation default to `outputs/expanded-v2`. The cache command retains its pilot default. Evaluation verifies the source dataset before scoring validation or test. Historical weights must match the original manifest and ordered training and validation identities. Their original label hashes remain unverified. The Windows shortcut `train_v2.bat` installs CPU PyTorch if missing and runs training, including cache preparation. Without `--model`, training creates a unique `outputs/candidates/timing-v2-<id>/model.pt`. All trainers reject existing candidate paths and any output in the deployed `models/` directory. The best validation weights replace only that run's own candidate. The history file sits beside the checkpoint. Use `--source PATH` to continue learned weights from a compatible completed checkpoint; each new candidate records per-split audio, group, label and manifest digests. For legacy weights with matching original manifest but no historical label digests, explicitly add `--allow-legacy-source` only after verifying the source dataset. Continuation initializes a fresh optimizer and scheduler; it is not exact interrupted-job recovery. Evaluation writes `metrics.json`, `*.song.ass` and `*.fixed.ass` under `outputs/v2/<split>/`. Use a fresh `--dest` to preserve previous reports.

## Enhanced supplied-lyrics timing

Default supplied-lyrics generation uses the hash-bound [manual timing
fusion](MANUAL_TIMING.md) when the released models/cache are installed.
It combines the trained onset detector with the learned duration prior,
keeps supplied text unchanged, and preserves any provided line anchors.
Use `--device cuda` for a staged CUDA runtime or
`--no-manual-fusion` for the previous V2 decoder.

## Model and decoding

The frozen multilingual Whisper Base encoder processes 26-second tiles with two seconds of context on each side. Each 20 ms frame combines 512 hidden features and 80 log Mel values. A WAV digest keys the local float16 feature cache. Only training songs contribute normalization statistics and gradient updates.

Six temporal residual blocks predict vocal activity, unit starts and ends, the vowel and the initial consonant class. The labels already specify unit spans, so each frame receives a direct training target. Starts and ends use soft peaks with a standard deviation of 32 ms. AdamW trains the classifier on shuffled 512-frame windows. The epoch with the lowest mean validation loss supplies the model.

The decoder considers unit spans in order. Prefix maxima let it compare all feasible earlier start points and optional pauses in linear time per unit. It allows longer gaps between lines. Each unit needs at least four frames. The full-song search is limited to 40 million frame-unit combinations and 65,534 frames. Split longer recordings. An omitted verse, a repeated line or a mismatched version can shift the alignment for many subsequent units. Fixed line ranges limit this drift.

## Pilot results

The pilot used 20 structurally checked recording and subtitle pairs. Training used 14 songs with 382 lines and 7,072 sung units. Three validation songs contained 86 lines and 1,470 units. Three held-out test songs contained 93 lines and 1,946 units. The training process selected epoch 5 of 16 by mean validation loss. Four decoder settings were compared on validation before scoring the test set. The selected decoder recovered 69 of 86 validation lines and 76 of 93 test lines with both ends within 250 ms.

All full-song measurements use the verified order of sung units and the supplied phrase breaks. The decoder receives no reference timestamps or gap tags in this mode. The fixed-line experiment receives the manual line endpoints. The uniform baseline divides those same windows equally. Internal onset metrics exclude the first unit in each line, leaving 1,853 test units for the comparison.

| Test measurement | Median absolute error | 90th percentile | Within 50 ms | Within 100 ms |
|---|---:|---:|---:|---:|
| Full song, all unit starts | 30 ms | 70 ms | 81.91% | 95.48% |
| Full song, all unit ends | 30 ms | 90 ms | 77.03% | 90.90% |
| Full song, line starts | 30 ms | 118 ms | 69.89% | 87.10% |
| Full song, line ends | 50 ms | 426 ms | 55.91% | 69.89% |
| Full song, internal starts | 30 ms | 70 ms | 82.51% | 95.90% |
| Fixed lines, internal starts | 30 ms | 68 ms | 82.78% | 96.22% |
| Uniform spacing, internal starts | 250 ms | 860 ms | 13.60% | 25.15% |

Open `review.csv` for each split to find lines sorted by their largest onset error. Positive signed errors indicate late boundaries. The `*.song.ass` and `*.fixed.ass` files are timing comparisons, with text taken directly from the stored unit labels. Original spacing, typesetting, effects and translations may be absent.

The largest remaining errors are at phrase endings. Check sustained final notes against the audio. Three test songs give limited evidence about new performers, languages and arrangements. These scores describe agreement with manual annotations, not transcription accuracy or perceptual quality. None of the measurements substitutes for listening to the final track.
