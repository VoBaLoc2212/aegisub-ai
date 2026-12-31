# Onset detection and the expanded holdout

## Using the model

Automatic Japanese recognition uses the extra detector when Whisper Small, the
original mix, CTC refinement and a compatible duration checkpoint are active.
The desktop review panel and the backend result indicate whether the detector
ran. The JSON metadata includes its hash, fusion weight and decoder settings.
The CLI switch `--no-onset` keeps the previous duration-only pass. Moving
`models/romaji-onset.pt` out of the models folder disables it across clients.
Missing or incompatible weights leave the previous timing path available.
Supplied-lyrics alignment now has a separate [validated manual fusion](MANUAL_TIMING.md) path. Multilingual recognition and saved jobs are unchanged.

## Data and isolation

The 306 ASS filenames matched the local audit. There were 114 usable paired groups
with accessible media. Another 106 files were alternate versions, 51 lacked
karaoke labels, 30 had unresolved media, and 5 had other exclusions. The run
verified WAV hashes, group isolation and source line timestamps. It reused the
curated paired WAVs. It did not infer new timestamps for missing audio.

The new dataset is `outputs/onset-v1` (backend ID `onset-v1`). The existing
`expanded` manifest and labels remain unchanged. Nine former training songs
were added to each held-out split. Selection used seed 73, at least 18 lines,
300 sung units, 52% coverage, absolute estimated lag up to 40 ms and an
eight-unit text overlap screen. Existing held-out songs retained their roles.
This sample favors well-covered recordings. The old dataset was screened with a
pilot model, so the expanded holdout is an internal benchmark, not an external
sample of arbitrary music.

| Partition | Songs | Manual lines | Sung units |
|---|---:|---:|---:|
| Train | 90 | 2,491 | 41,291 |
| Validation | 12 | 363 | 5,920 |
| Test | 12 | 395 | 6,800 |

The original 108-song weights had seen the 18 reassigned songs. The expanded
comparison therefore uses a freshly trained 90-song timing control (epoch
14 of 14), acoustic model (4 of 6), CTC model (5 of 5), duration distribution
and detector (4 of 14). Only frozen pretrained features were reused. Whisper
Small transcribed all 24 held-out recordings again. The old 108-song stack
is checked separately using only its original three validation and three
test songs. These older songs are included in the expanded splits.

## Decoder and validation

The auxiliary temporal convolutional network receives the frozen penultimate
Whisper Small features, log-Mel bands and their changes over 20 and 60 ms.
It learns onset and offset targets with auxiliary phone and vocal-activity
losses. Training increases the onset task weight while preserving the V2
boundary target width and positive weighting. A validation loss on onset
frames selects the detector checkpoint.

After CTC freezes the lyric sequence, the decoder combines boundary
probabilities from both networks. It uses the existing ASR regions and
recomputes timing warnings. The first validation sweep showed a tradeoff
between weak onsets and very short units. The final sweep varied fusion
(0.5, 0.75), onset score scale (1.3, 1.6, 1.9) and duration penalty weight
(5, 6, 7). Eligibility required more 100 ms hits, fewer CHECK and weak-onset
lines and no increase in units at or below 80 ms. The ranking score was
100 ms hits plus half the 50 ms hits minus half the CHECK count.
The selected settings were **0.75, 1.9 and 6**. Only this configuration
and the duration-only control were evaluated on test. The effect combines
the new detector with decoder changes. Review thresholds stayed fixed.

## Results

Hits count normalized Romaji units matched chronologically, one to one,
with the correct text and onset within the indicated tolerance. CHECK counts
use generated lines. Unit and line totals differ from manual references
because automatic recognition can split, merge or skip phrases.

| Metric | Validation control | Validation onset | Test control | Test onset |
|---|---:|---:|---:|---:|
| Hits within 50 ms | 3,692 | 3,761 | 4,291 | 4,376 |
| Hits within 100 ms | 4,196 | 4,221 | 4,923 | 4,942 |
| CHECK lines | 297/523 | 284/523 | 296/603 | 276/603 |
| Weak onset lines | 134 | 111 | 125 | 119 |
| Units ≤80 ms | 214 | 146 | 246 | 184 |
| Drift lines | 41 | 43 | 50 | 49 |
| Skipped segments | 113 | 113 | 106 | 106 |

On test, eight songs had fewer CHECK lines, two were unchanged and two
(021 and 129) had one additional CHECK and one fewer 100 ms hit each.
Validation drift warnings increased by two. Recognition text remained
identical within each pair. Skipped segments remain a separate ASR problem.

The installed configuration keeps the original timing, CTC and duration
files and adds only the detector trained on 90 songs. On the original
three test WAVs, a fresh end-to-end run using CUDA, Whisper Small and ASS
karaoke rendering reproduced the paired results. CHECK decreased from
64 to 58 of 145, weak-onset lines from 27 to 26 and very short units from
19 to 12. The 50 ms hits increased from 1,274 to 1,287 and the 100 ms hits
from 1,509 to 1,510 of 1,946. The 100 ms gain on this small set is marginal.

## Reproduction

Run from the repository root in the prepared Python environment. Use a
fresh destination and the existing paired dataset, screening CSV, frozen
Whisper Base and Small caches and local pretrained weights. The commands
below use PowerShell. The onset trainer checks the standard Base cache
first and uses the extra directory for the archived FP16 features.
The two timing trainers and the ASR command acquire the shared compute
lock. Run the remaining direct CLI commands without concurrent AI jobs.

```powershell
$d = "outputs/onset-repeat"
$c = "outputs/expanded-v2/features"
python -m aegisub_ai.v2.onset_prepare $d
python -m aegisub_ai.v2.onset_prepare $d --transcribe
python -m aegisub_ai.v2.duration --root $d --dest "$d/duration.json"
python -m aegisub_ai.v2.onset_train $d "$d/control.pt" --control --extra-cache $c
python -m aegisub_ai.v2.onset_train $d "$d/onset.pt" --extra-cache $c
python -m aegisub_ai.lyrics.train --epochs 6 --root $d --dest "$d/acoustic.pt"
python -m aegisub_ai.lyrics.sequence_train --epochs 5 --root $d --source "$d/acoustic.pt" --dest "$d/ctc.pt"
python -m aegisub_ai.v2.onset_eval $d --extra-cache $c
python -m aegisub_ai.v2.onset_eval $d --extra-cache $c --split test
python -m aegisub_ai.v2.onset_eval $d --extra-cache $c --legacy
python -m aegisub_ai.v2.onset_eval $d --extra-cache $c --legacy --split test
```

Legacy comparisons require the archived duration-v1 candidate, baseline
segments and the matching installed V2 and CTC checkpoints. After reviewing
all four reports, `python -m aegisub_ai.v2.onset_eval $d --install` checks
the report identities and quality gates and refuses an existing target.
The private run stores validation.json, test.json, legacy-validation.json,
legacy-test.json, live-smoke.json and training histories under
`outputs/onset-v1`. The earlier exploratory sweep is validation-pilot.json.
All personal weights, media, lyrics and per-song outputs remain local.
