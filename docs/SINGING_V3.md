# Japanese singing recognition with foreground and repeat evidence

This candidate is an opt-in extension of the [segmentation experiment](RECOGNITION_SEGMENTS.md). The existing nine release assets and Studio defaults are unchanged. Keep source songs, dictionaries, model files, reports, recognition caches and previews private.

## Training and data boundaries

The [verified corpus](TRAIN100_CORPUS.md) contains 100 training pairs from 96 groups. Each held-out partition has 12 distinct groups. The same internal test songs have been used before, so this is a regression benchmark. The system learns Japanese singing as Romaji karaoke units. The pretrained Japanese Whisper decoder stays frozen. We update the final Small acoustic block and CTC head using the previous 100-pair sequence checkpoint.

The paired training schedule uses both the original mono recording and a foreground estimate for every pair. This gives 5,930 timed clips from 99 pairs plus 78 clips from one transcript-only recording. The latter has no boundary supervision. These are two views of the same material, not twice as many songs. A train-only dictionary counts normalized readings and adjacent units. Reference lyrics never enter inference. The checkpoint retains the data manifest, split identities, transcript digest and parent hash.

Training used five epochs on an RTX 3070. The best epoch was 4. On the pooled original and foreground validation phrase windows, CTC character error decreased from 19.24% to 19.16%. The metric below uses whole songs with automatic segmentation.

## Inference

1. Run the original Japanese ASR, timing, singing VAD, recovery and previously evaluated segmentation. Preserve this result for comparison.
2. Compute a nonlocal median estimate of recurring accompaniment from a 16 kHz mono STFT. Select similar spectra at least two seconds away, apply a soft foreground mask and reconstruct with the original phase and sample count. The residual floor preserves quiet consonants. This is an approximate offline separation, not a studio vocal stem. No external separation weights are required.
3. Run a second Japanese Whisper Small pass on the foreground. Compare it with CTC on both views. Restrict ordinary corrections to corroborated personal readings and keep the original timing slots.
4. Search within the same recording for matching acoustic contours and similar Romaji units at least 12 seconds apart. A repeat alone cannot replace a different word. Handle pathological ASR loops separately. Require weak agreement with both acoustic decodes and sufficient agreement between those decodes. Realign within the original interval and keep CHECK plus the original event in the audit.
5. Resolve low-ASR flags only with corroboration. Move weak starts at most 60 ms toward a stronger local peak. Recompute timing warnings, retain independent reading warnings and protect recovered lines. The result records evidence and changes in the companion JSON.

## Validation and comparison

The first validation pass failed to lower CER. Inspection exposed repeated-token hallucinations and legitimate double consonants. After revising the handling of these cases, compare 24 configurations on validation. Require fewer character errors, CHECK lines and reviewed units, no decrease in joint text/onset hits at 100 ms and at most a 0.5 percentage point increase in the unmatched share of unchecked units.

The locked validation winner used mode 1, a three-frame search radius and CTC agreement 0.6. It reduced character errors from 2,477 to 1,978 out of 11,786 and CHECK from 270 to 244 out of 507. Joint hits increased from 4,292 to 4,361 out of 5,920. Two songs accounted for 443 of the 499 fewer character errors. The validation CHECK rate was still 48.13%.

The primary comparison is against the previous filtered, no-rewrite experimental pipeline. The earlier research baseline is included separately. Neither control is a direct measurement of the Studio production release. CER uses normalized Latin letters concatenated in time order for each song. CHECK rate divides flagged lines by all exported lines. Joint hits require identical units and an onset difference of at most 100 ms. The unchecked miss rate counts predictions without a one-to-one joint match among unflagged units.

## Test results and release decision

The primary fresh WAV evaluation ran both Japanese ASR passes on the same 12 holdout songs (13,670 reference characters and 6,800 karaoke units). The CER target was met. The CHECK target was missed.

| Mode | Character errors | CER | CHECK | CHECK rate | Joint hits | Reviewed units |
|---|---:|---:|---:|---:|---:|---:|
| Original research baseline | 3,388 | 24.78% | 279 / 606 | 46.04% | 4,968 | 3,735 |
| Previous filtered pipeline | 3,112 | 22.77% | 263 / 584 | 45.03% | 4,968 | 3,631 |
| Paired singing candidate | 2,462 | 18.01% | 252 / 584 | 43.15% | 5,068 | 3,164 |

Seven songs improved in CER, two tied and three had one additional character error each. Songs 010, 157 and 204 contributed 546 of the 650 net errors removed. CHECK fell on six songs and was unchanged on six. Of the 252 reviewed lines, 106 had duration warnings, 103 weak starts and 88 uncertain readings. Reasons overlap. At a fixed 584 lines, fewer than 35% CHECK would require at most 204 lines. No threshold was lowered to force that result.

The new pass found 87 lines with possible repeat partners, adjusted 30 ordinary text units and retried 23 ASR loops. A repeat match counts a directed line association, not a distinct chorus or a correction. The loop retries remain flagged. The share of unmatched units outside CHECK rose from 20.23% to 20.50%. The run met the relative live comparison gate, but the fixed-timeline replay narrowly failed its safety check. In that replay, errors fell from 3,124 to 2,476, CHECK fell from 263 to 250, and joint hits increased from 4,963 to 5,062. Unchecked misses rose from 779 / 3,848 to 838 / 4,039, a 0.5034 percentage point increase against a 0.5 point limit. Keep this candidate opt-in. Avoid tuning on this test set.

The report validator checked all 36 live ASS files and 1,774 events for agreement with JSON, source pointers, CHECK metadata, word spans and karaoke duration sums.

## Private preview package

Use a fresh checkout of the source revision linked in the
[private Singing V3 release](https://github.com/VoBaLoc2212/aegisub-ai-models/releases/tag/singing-v3.0.0-rc.1).
Finish the standard [offline setup](SETUP.md) with CUDA support first.
Download the ZIP to the project root. Verify the digest before extracting.
The package installs under `outputs` and requires no training corpus for inference.
Use a separate checkout if any of the destination folders already exist.

```powershell
$zip = 'aegisub-ai-singing-v3.0.0-rc.1.zip'
$expected = '6c49102f29522d8dd00d6ca53740471c542fdbd1ab4f03938bbe3af42ce8f628'
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $expected) { throw 'Unexpected package digest' }
Expand-Archive -LiteralPath $zip -DestinationPath .
```

The bundle includes the paired checkpoint, personal reading counts, the
segmentation and baseline models, validation metrics and frozen settings.
Keep the archive private. Studio continues to use the stable release.
Full evaluation and retraining require the original private data and caches.

## Preview a new file

Use a staged local file on a machine with the private research stack, current run directory, project CUDA runtime and offline Whisper assets. Choose a fresh output directory under `outputs`. The preview writes baseline, previous and singing ASS files with JSON sidecars. The singing preview is experimental.

```bat
workspace.bat --cuda -- -m aegisub_ai.lyrics.singing_live --media inputs\song.mp4 --output outputs\preview-singing
```

## Reproduction

Use a fresh run directory in a copy of the project with the prior corpus, cached mixed ASR, Small features, research timing and recovery assets, and prior segmentation experiment staged. Work from the project root. The training commands create candidates only. The test stage requires the locked validation file. Do not overwrite existing results.

```bat
workspace.bat --cuda -- -m aegisub_ai.lyrics.foreground train
workspace.bat --cuda -- -m aegisub_ai.lyrics.foreground validation
workspace.bat --cuda -- -m aegisub_ai.lyrics.singing_train
workspace.bat --cuda -- -m aegisub_ai.lyrics.singing_eval validation
workspace.bat --cuda -- -m aegisub_ai.lyrics.foreground test
workspace.bat --cuda -- -m aegisub_ai.lyrics.singing_eval test
workspace.bat --cuda -- -m aegisub_ai.lyrics.singing_live --test --output outputs\singing-v3\live-test
workspace.bat -- -m aegisub_ai.lyrics.singing_report
```

Under `outputs/singing-v3`, the trained checkpoint is `ctc.pt`, the private dictionary is `readings.json` and the selected configuration is `locked.json`. The `paired` directory contains comparisons using the fixed original recognition timeline. The `live-test` directory contains fresh decodes of both views, per-song measurements in `comparison.csv`, aggregate counts in `summary.json` and export verification in `export-checks.json`. Compare identical song IDs across its three subdirectories.

See the [Singing V3 timing and CHECK calibration extension](SINGING_TIMING_V2.md) for the 30.14% CHECK / 18.01% CER result.
