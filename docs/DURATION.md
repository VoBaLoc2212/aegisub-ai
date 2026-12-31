# Duration model for automatic Romaji

The desktop app, job worker and CLI use the optional local model in
`models/romaji-duration.json` after successful CTC refinement with Whisper
Small on the original mix. The timing and CTC checkpoint hashes must match
the pair used during evaluation. Missing, incompatible or invalid duration
weights leave the original timeline available. Use `--no-duration` with
`python -m aegisub_ai.v2 auto` to disable it for one CLI run. To disable it
for all clients, move the JSON file out of the models directory. Supplied lyrics and anchored windows now use a separately validated [manual timing fusion](MANUAL_TIMING.md). Multilingual recognition and saved jobs are unchanged.

## Training analysis

Training reads only the train split for estimation. The candidate stores a
per-song summary and a provenance snapshot covering all three partitions
for verification. Measurements exclude gaps and empty anchors.

| Position | Units | P05 | Median | P95 | ≤80 ms | >1.5 s |
|---|---:|---:|---:|---:|---:|---:|
| Internal | 47,525 | 120 ms | 250 ms | 580 ms | 446 | 102 |
| Final | 3,070 | 190 ms | 480 ms | 2,086 ms | 9 | 308 |
| All 108 songs | 50,595 | 120 ms | 250 ms | 670 ms | 455 | 410 |

A smoothed histogram estimates short-unit probabilities conditional on
line position, vowel and onset class. Sparse classes borrow strength from
the position distribution. The decoder adds a weighted log penalty to
each possible span from 4 through 9 frames. The penalty stays flat at
10 frames (200 ms) and above to allow sustained notes. The exact dynamic
program evaluates six short spans and uses a prefix maximum for the tail.
The original four-frame minimum and CHECK rules remain in force.

An early experiment applied the prior before CTC and changed which lines
were corrected. It increased character errors on validation. The deployed
pipeline freezes the final CTC text first, then re-aligns the same units
inside the original ASR regions. It preserves source uncertainty and checks
onset strength, duration and drift again. Each export uses this same timeline.

## Paired evaluation

The experiment used cached Whisper segments and frozen features. The
validation sweep used weights 0.5, 1, 1.5, 2, 3, 4 and 5. Among settings
with unchanged errors and skips and fewer flagged lines, weight 4 gave the
most correct unit matches within 100 ms. Only that setting was tested.

| Metric | Validation baseline | Validation + duration | Test baseline | Test + duration |
|---|---:|---:|---:|---:|
| Correct text and onset within 100 ms | 1,110/1,470 | 1,124/1,470 | 1,494/1,946 | 1,509/1,946 |
| CHECK lines | 122/132 | 93/132 | 92/145 | 64/145 |
| Units ≤80 ms | 328 | 13 | 139 | 19 |
| Lines with duration warnings | 90 | 12 | 84 | 20 |
| Character errors | 792 | 792 | 351 | 351 |
| Skipped segments | 32 | 32 | 30 | 30 |

All three test songs improved on the joint metric. The held-out sample
is small. A lower CHECK count alone does not establish timing accuracy.
Low onset strength warnings increased from 4 to 27 test lines. Listen to
the revised boundaries, especially on fast phrases. No thresholds changed.

## Reproduce locally

Use a fresh directory. The commands assume the private expanded dataset,
baseline files under `outputs/lyrics108`, both feature caches and the
installed timing and CTC weights. Use the validation winner in the test
command. The value below is specific to this run.

```powershell
python -m aegisub_ai.v2.duration --dest outputs/duration-run/model.json
python -m aegisub_ai.lyrics.duration_eval outputs/duration-run/model.json --weights 0.5 1 1.5 2 3 4 5 --output outputs/duration-run/validation.json
python -m aegisub_ai.lyrics.duration_eval outputs/duration-run/model.json --split test --weights 4 --output outputs/duration-run/test.json
python -m aegisub_ai.lyrics.duration_eval outputs/duration-run/model.json --install outputs/duration-run/validation.json outputs/duration-run/test.json
```

Installation checks both reports and checkpoint identities and refuses
to overwrite an existing deployment. Archive an existing duration JSON
before explicitly installing a replacement. The timing and CTC weights
remain untouched. The original private run is in `outputs/duration-v1`.
Use `validation-post.json` for the accepted pipeline. The earlier
`validation.json` captures the discarded pre-CTC experiment. The file
`runtime-replay.json` records a cached replay using the installed model.
