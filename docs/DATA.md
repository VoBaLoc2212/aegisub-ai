# Data and evaluation

[README](../README.md) · [User guide](USAGE.md) · [System architecture](ARCHITECTURE.md)

## Prepare reference subtitles

Place copies of each recording and its manually timed UTF-8 ASS v4+ file in the same split. Each filename stem must match exactly one media file and one subtitle file. Pairing ignores case and scans only the top level of the selected folder.

If the subtitles contain translations or overlapping effects, select the style used for the lead vocal. The parser ignores `Comment` events and expects the standard Aegisub field order for `Dialogue` events. The selected lines must have positive durations and must not overlap.

```bash
python -m aegisub_ai audit dataset/train --style Romaji
python -m aegisub_ai audit dataset/test --style Romaji
```

Replace `Romaji` with the relevant style, or omit the option to use all dialogue lines. The audit returns three fields.

| Field | Meaning |
|---|---|
| `ready` | Number of pairs that passed structural checks |
| `lines` | Total number of selected reference lines in those pairs |
| `issues` | Problems found during pairing or validation |

The command exits with code 0 when at least one pair passes and there are no issues. It exits with code 1 for an empty folder or any reported issue. The audit does not run recognition. Listen to the beginning and end of each recording to catch differences in intro length or playback speed. Keep each song entirely in one split.

## Output mode and reusable timeline

Plain ASS and karaoke ASS are rendered from the same line and unit timing. Ordinary ASS contains no karaoke tags. The backend keeps the complete structured timeline in `result.json` and the reusable unit timing in `words.json`; its `export` metadata describes whether karaoke was enabled. A completed timeline can be rendered again without recognition or alignment. Training references still require the manually timed labels described below. See [workflow](WORKFLOW.md).

## Word timings

Internal timestamps are integers in centiseconds. One unit is 10 ms. Each interval includes its start and excludes its end. This example represents a word that begins at 1.00 seconds and ends at 1.29 seconds in a 2.40-second recording.

```json
{
  "format": "aegisub-words-1",
  "language": "en",
  "duration": 240,
  "words": [
    {
      "text": " Rain",
      "start": 100,
      "end": 129,
      "segment": 0,
      "prob": 0.92,
      "plain": false,
      "dip": 0.25
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `duration` | Total recording length in centiseconds |
| `text` | Recognized text, including any leading space needed to join words |
| `start`, `end` | Absolute, nonnegative boundaries. Intervals must be ordered and cannot overlap. Each end must be greater than its start and no later than `duration`. |
| `segment` | Index of the source Whisper segment |
| `prob` | Recognition confidence from 0 to 1 |
| `dip` | Drop in audio energy at the end of the word relative to the surrounding audio, from 0 to 1 |
| `plain` | Set to `true` when only segment timing is available. The exporter keeps the line timing and omits individual karaoke tags. |

See [demo.words.json](../examples/demo.words.json) for a complete example. The ASS exporter preserves pauses with empty duration tags. For each karaoke line, the durations of all tags must add up to the line duration.

The exporter puts `CHECK` in the Actor field if a line contains any of the following.

- A segment without individual word timings
- A recognition confidence below 0.42
- A word lasting more than two seconds
- A single recognition unit containing multiple words

## Line break profiles

The trainer assigns each word to the reference line that contains its midpoint. It excludes units without individual timestamps. Adjacent words contribute a training example only when they belong to the same line or to consecutive lines.

The trainer skips a training song if fewer than 60% of its reference lines contain a matched word or if more than half its recognized units remain unassigned. It keeps difficult test songs in the evaluation even when alignment is weak.

The logistic regression model uses ten features in the order defined by [the timing module](../aegisub_ai/timing.py).

| Positions | Features |
|---|---|
| 1–2 | Normalized pause length and a flag for pauses of at least 200 ms |
| 3 | Change of Whisper segment |
| 4–5 | Sentence-ending punctuation and softer punctuation such as commas |
| 6 | Energy dip at the end of the current word |
| 7–8 | Normalized durations of the current and next words |
| 9 | Whether the next word begins with an uppercase letter |
| 10 | Lower recognition confidence of the two words |

The eleventh value in the weight vector is the intercept. Training requires at least three line breaks and five adjacent word pairs within lines. Meeting this minimum permits a training run. Evaluate on separate songs before adopting the profile.

| Field in the [sample profile](../examples/demo.profile.json) | Meaning |
|---|---|
| `format` | `aegisub-break-1` |
| `weights` | Ten feature weights followed by the intercept |
| `head` | Median line start offset, stored in centiseconds and limited to −350 through +200 ms |
| `tail` | Median line end offset, stored in centiseconds and limited to −200 through +350 ms |
| `stats` | Counts of file pairs, matched lines, line breaks, and candidate boundaries |

The decoder uses dynamic programming to select boundaries across the whole sequence. By default, a pause of at least 650 ms forces a break. Lines are limited to 44 characters and seven seconds, except when a single indivisible unit exceeds a limit. Available space between neighboring lines constrains the final start and end adjustments.

## Read a training report

Open `outputs/run-…/report.json` and check `files`, `skipped`, `stats`, and `evaluation`. When there are no valid test pairs, `evaluation` is `null`. When training fails, inspect `error` and the reasons recorded under `skipped`.

The evaluator matches predictions to reference lines in chronological order. Each prediction and each reference can participate in at most one match. A match requires both the start and end times to be within 250 ms of the reference.

**F1 = 2 × matched lines / (reference lines + predicted lines)**

For example, 80 matches among 100 reference lines and 90 predicted lines give an F1 score of 0.8421. Compare `default` and `trained` on the same test split. If the trained profile performs worse, keep the default settings while reviewing the reference timings and failed matches.

To evaluate a profile against previously recognized songs, place matching `.words.json` and `.ass` pairs directly in a separate folder. Adjust the paths in these commands to point to your test folder and saved profile.

```bash
python -m aegisub_ai eval training/test
python -m aegisub_ai eval training/test --profile outputs/personal.profile.json
```

F1 measures line boundaries. It does not measure spelling, vocal separation quality, or syllable timing.
