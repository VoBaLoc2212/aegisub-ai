# Supplied-lyrics karaoke timing improvement

[Romaji alignment](ROMAJI.md) · [Onset](ONSET.md) · [Duration](DURATION.md)
· [Studio](FRONTEND.md) · [Project status](PROJECT_STATUS.md)

## Scope

The former supplied-lyrics path used only the V2 Base acoustic timing
model and unconstrained short-duration decoder. The automatic pipeline had
an independent Small-based onset detector and learned duration prior, but
manual Romaji/Japanese alignment did not use them. This revision promotes
a separately validated combination for supplied lyrics, including
explicitly pipe-delimited units, ordinary unsegmented Romaji text, and
optional known line windows. It does not change the automatic recognition
pipeline or re-train/replace the nine distributed model files.

Eleven configurations were evaluated on the frozen 12-song validation
partition of the 90/12/12 clean benchmark. The models were trained on the
90 train songs only. An experimental exact-unit acoustic score from the CTC
classifier was also tested, but the selected configuration uses no lexical
score. The accepted parameters are independent onset/offset fusion **0.75**,
onset scale **1.6**, learned duration weight **4**, lexical weight **0**.
The short-duration penalty stays flat beyond 200 ms, so sustained notes
remain possible. The lyric sequence, line grouping and review thresholds
are unchanged.

The selection gate required a validation onset improvement, no material
offset regression, no new aggregate CHECK lines, a bounded line-end
regression and no song with a material onset drop. The chosen parameters
were frozen before evaluating test or the deployed 108/3/3 compatibility
stack. The same configuration was checked for implicit units and known
line windows without further tuning. These are existing internal
regression partitions, not fresh blind samples.

## Paired results: exact supplied units, no reference times

| Metric | Validation baseline | Validation fusion | Test baseline | Test fusion |
|---|---:|---:|---:|---:|
| Unit onset ±50 ms | 4,791 | 5,029 | 5,389 | 5,662 |
| Unit onset ±100 ms | 5,500 / 5,920 | 5,676 / 5,920 | 6,253 / 6,800 | **6,439 / 6,800** |
| Unit offset ±100 ms | 5,140 | 5,297 | 5,817 | **5,990** |
| Unit onset P90 | 80 ms | 60 ms | 90 ms | 70 ms |
| Unit offset P90 | 150 ms | 110 ms | 170 ms | 140 ms |
| Line-end P90 | 340 ms | 258 ms | 474 ms | **332 ms** |
| Lines both ends ±250 ms | 294 / 363 | 317 / 363 | 301 / 395 | 329 / 395 |
| CHECK | 254 / 363 | 99 / 363 | 275 / 395 | **127 / 395** |
| Units ≤80 ms | 430 | 26 | 539 | **57** |

Every test song improved in ±100 ms onset hits with the chosen decoder.
The deployed 108-song stack's original three test songs improved from
1,868 to 1,906 / 1,946 onsets within 100 ms (95.99% to 97.94%),
1,753 to 1,790 offsets within 100 ms and 61 to 23 CHECK / 93.
No original checkpoint was changed. The deployed duration table was
verified identical to the evaluated 108-song prior.

### Robustness on plain text and provided line windows

| Existing 12-song test metric | Baseline | Fusion |
|---|---:|---:|
| Plain-text joint text/onset ±100 ms | 5,584 / 6,800 reference units | 5,701 / 6,800 |
| Plain-text CHECK | 295 / 395 | 179 / 395 |
| Plain-text units ≤80 ms | 711 | 125 |
| Known line windows: internal onset ±100 ms | 6,018 / 6,405 | 6,189 / 6,405 |
| Known line windows: internal offset ±100 ms | 5,689 / 6,405 | 5,859 / 6,405 |
| Known line windows: CHECK | 265 / 395 | 112 / 395 |

Plain text is re-tokenized using the existing tokenizer; both variants
generate 6,952 units from the same lyrics (6,800 manual reference units).
The joint match is chronological, one-to-one and requires matching
normalized unit text; it is not an oracle-segmentation accuracy claim.
Known line endpoints are provided to both anchored methods; only
internal boundaries are scored. All anchored endpoints remain unchanged.

### Existing user projects (no ground-truth timing claim)

Two completed supplied-lyrics projects were reproduced locally on the
same media, track and lyrics without touching their saved jobs.
The first had 35 lines: CHECK 33 → 21 and ≤80 ms units 172 → 55.
The second had 42 lines: CHECK 17 → 10 and ≤80 ms units 31 → 7.
All line text and unit counts stayed identical. Weak-onset warnings
can increase, since the detector provides independent boundary evidence.
These flags indicate review workload, not verified karaoke accuracy.

## Runtime

Studio defaults to **Timing nâng cao (Onset + Duration)** for supplied
lyrics. Select CPU or NVIDIA CUDA in AI configuration; when compatible
CUDA is unavailable, the feature extractor uses CPU. A completed result
shows `Timing+ Onset/Duration` and records the exact model hashes, config,
encoder revision, selected device and anchored status.

The feature uses the existing Base timing weights, frozen pinned Whisper
Small encoder, independent detector and duration model from
`setup-assets.json`. It is hash-bound to the exact evaluated deployed
weights; incompatible custom checkpoints, missing or failed assets fall
back to baseline, with explicit result metadata. No extra model release
or download is required when the previous setup is complete.

For an A/B comparison, uncheck enhanced timing in Studio, send
`manual_fusion=false` to the subtitle job API, or use the CLI:

```powershell
.\workspace.bat --cuda -- -m aegisub_ai.v2 align song.mp4 lyrics.txt --device cuda --tag kf -o outputs/new.ass
.\workspace.bat --cuda -- -m aegisub_ai.v2 align song.mp4 lyrics.txt --no-manual-fusion --tag kf -o outputs/baseline.ass
```

Existing saved jobs and ASS exports are immutable. Generate a new
supplied-lyrics job to obtain the improved full-song timing. Selective
CHECK retries still use bounded local decoding: the fixed-window benchmark
used full-song model context, not short PCM slices. Revisions mixing
enhanced and local-retry lines disclose mixed timing metadata.

## Reproduction and evidence

Run inside the prepared local workspace. The original split manifests,
labels, cached features and model files are unchanged; use a new
destination if rerunning the main benchmark.

```powershell
.\workspace.bat --cuda -- -m aegisub_ai.v2.manual_fusion_eval --split validation
.\workspace.bat --cuda -- -m aegisub_ai.v2.manual_fusion_eval --split test
.\workspace.bat --cuda -- -m aegisub_ai.v2.manual_fusion_eval --legacy --split validation
.\workspace.bat --cuda -- -m aegisub_ai.v2.manual_fusion_eval --legacy --split test
.\workspace.bat --cuda -- -m aegisub_ai.v2.manual_fusion_robustness --split validation
.\workspace.bat --cuda -- -m aegisub_ai.v2.manual_fusion_robustness --split test
.\workspace.bat --cuda -- -m aegisub_ai.v2.manual_fusion_robustness --legacy --split validation
.\workspace.bat --cuda -- -m aegisub_ai.v2.manual_fusion_robustness --legacy --split test
```

Private metrics, per-song summaries and the user case replay are under
`outputs/manual-fusion-v1/`. Only existing local content was used, no
new songs, media search, external processing or test-set expansion.

Local verification: 159 Python tests and 5 JavaScript timing tests
passed. A real offline Chrome Studio smoke generated supplied-lyrics
MP4 timing with the new default CPU fusion and displayed the Timing+
chip, exported plain/kf ASS, previewed both video and audio and exercised
single/all CHECK retry, revision immutability, history, and mobile layout.
Automatic WAV regression remained 66 lines / 25 CHECK with its existing
VAD, recovery, phrase-end and confidence stages. The two user reproductions
used CUDA. Private smoke report:
`outputs/studio-build/browser-1798727976714/report.json`.

## Research candidate: learned long-duration tail (not deployed)

A difficult training recording showed that dropped lyric annotations can
make the unrestricted decoder attach a syllable to an unrelated later
phrase. A new train-only duration tail estimates an internal/final unit
95th or 99th percentile and mean beyond-percentile duration, then applies
a soft hinge penalty, not a hard duration cap. The exact interval/prefix
maximum implementation is verified against brute-force enumeration.

Six candidates plus the deployed fusion control were swept on the same
90/12/12 validation split. The frozen winner (95th percentile, strength 6)
was evaluated on test and the original deployed compatibility split.

| Test metric | Deployed fusion | Long-tail candidate |
|---|---:|---:|
| 12-song onset ±100 ms | 6,439 / 6,800 | 6,512 / 6,800 |
| 12-song offset ±100 ms | 5,990 | 6,107 |
| 12-song CHECK | 127 | 111 |
| 12-song onset error >1 s | 113 | 63 |
| Original 3-song onset ±100 ms | 1,906 / 1,946 | 1,911 / 1,946 |
| Original 3-song line-end P90 | 208 ms | 250 ms |
| Original 3-song >1 s line-end errors | 2 | 3 |

The candidate failed the predeclared compatibility gate on phrase ends
despite better aggregate onsets; **it remains research only**. The
default deployed configuration and nine checkpoint files are unchanged.
Correct incomplete or inconsistent source annotations before considering
another full training run; never use model-generated timing as ground
truth. The fixed data split remains unchanged.

Reproduction: `aegisub_ai.v2.duration_tail` learns the profile from the
train partition, then `aegisub_ai.v2.duration_tail_eval --split validation`
selects the candidate. Evaluate only the frozen winner with
`--split test` and `--legacy --split validation/test`. This run's private
reports are in `outputs/adamas-audit/`. Unit tests and the full suite
passed (162 Python + 5 JavaScript); no model promotion.
