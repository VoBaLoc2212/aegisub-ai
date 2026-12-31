# Romaji recognition and lyric segmentation experiment

This local experiment extends the [verified corpus](TRAIN100_CORPUS.md). The models, reports, audio and subtitle previews stay under the ignored outputs directory. Studio and the installed release remain unchanged.

## Training

The training split contains 100 pairs from 96 groups. The independent validation and test partitions each contain 12 groups. The same internal partitions have been used in previous experiments. They are not a new blind benchmark.

- Continue the 100-pair CTC checkpoint with a fresh optimizer for five epochs on CUDA. Use variable context, feature jitter and a character edit cost. Train on 2,965 timing clips from 99 pairs and 39 transcript-only clips from the remaining pair. The last pair contributes CTC loss only. Epoch 5 minimized validation character error on known phrase windows (18.04% to 17.61%).
- Train a two-channel temporal convolutional network on the first and last sung units of each trusted line. The input is the cached penultimate Whisper Small representation at 20 ms per frame. The 140 ms shifted example is excluded. Epoch 8 of 10 minimized validation loss.
- Keep the previous recovery timeline as the control. Apply CTC proposals only to flagged, non-recovered lines. Retain independent review reasons. Exclude a flagged fragment only with both low singing activity and weak acoustic support. Keep excluded records in the JSON output. Join nearby fragments with matching review status only across weak boundaries. Split long lines at supported gaps. Rebuild source mappings and ASS timing.

## Frozen evaluation

Compare 36 settings on validation. The gate requires lower character errors, CHECK count, CHECK rate and reviewed unit count, higher boundary F1 and no loss of joint text/onset hits at 100 ms. The selected thresholds are recorded in `evaluation/frozen.json` alongside file digests. Only the selected configuration enters the primary test. No configuration is promoted automatically.

CER uses concatenated normalized Latin letters across each song. Joint hits require identical normalized units within 100 ms and chronological one-to-one matching. Boundary F1 pools start and end matches within 250 ms. Report both review lines and review units because joins alone can lower CHECK counts.

| Cached replay | Errors / characters | CHECK / lines | Reviewed units | Joint hits | Boundary F1 |
|---|---:|---:|---:|---:|---:|
| Validation control | 3,177 / 11,786 | 299 / 538 | 3,822 | 4,292 / 5,920 | 57.82% |
| Validation candidate | 2,452 / 11,786 | 269 / 506 | 3,408 | 4,306 / 5,920 | 60.41% |
| Test control | 3,400 / 13,670 | 279 / 606 | 3,730 | 4,963 / 6,800 | 52.65% |
| Test candidate | 3,156 / 13,670 | 263 / 584 | 3,579 | 4,960 / 6,800 | 53.52% |

The frozen candidate failed the joint-hit gate. Test start matches fell from 297 to 296 and end matches from 230 to 228 despite higher F1. Five low-support fragments were excluded on song 157. None covered a reference onset. One of 19 validation exclusions covered a reference onset, so false exclusions remain possible. Outside song 157, aggregate test errors increased by 33. The candidate improved CER on three songs, tied on four and regressed on five.

After scoring, a diagnostic replay held all settings fixed and disabled individual stages. CTC rewriting alone raised test errors to 3,432. Filtering alone lowered them to 3,124 with 274 CHECK. Filtering plus segmentation without the additional rewrite produced 3,124 errors, 263 CHECK and 4,963 joint hits. This diagnostic uses the fine-tuned CTC for acoustic support. Its settings require new independent evaluation before deployment. On individually decoded known windows, parent and candidate unit errors were 1,808 and 1,793 out of 6,800. These use unpadded individual clips, unlike the historical batched benchmark.

## Local use

The following commands require the staged private training corpus, previous training and recovery checkpoints, feature caches, CUDA environment and pinned offline Whisper assets. The preview accepts a local media file under the project and a new directory under `outputs`. It does not require reference lyrics.

```bat
workspace.bat --cuda -- -m aegisub_ai.lyrics.segment_preview inputs\song.mp4 outputs\preview-new
```

The command creates `baseline.ass`, `no_rewrite.ass` and `full.ass` with companion JSON files. These are experimental previews. The baseline uses the research timing and recovery stack. Production phrase-end and confidence models are bound to a separate stack and are intentionally omitted. The no-rewrite preview retains the baseline's initial refinement.

To reproduce on a fresh workspace with the prerequisites staged, run the commands in order. Existing results are protected against accidental overwrites.

```bat
workspace.bat --cuda -- -m aegisub_ai.lyrics.segment_train both
workspace.bat --cuda -- -m aegisub_ai.lyrics.segment_eval validation
workspace.bat --cuda -- -m aegisub_ai.lyrics.segment_eval test
workspace.bat --cuda -- -m aegisub_ai.lyrics.segment_audit validation
workspace.bat --cuda -- -m aegisub_ai.lyrics.segment_audit test
workspace.bat --cuda -- -m aegisub_ai.lyrics.segment_live
```

All paths below are relative to `outputs/recognition-segments-v1`. The trained files are `ctc.pt` and `boundary.pt`. See `evaluation/test.json` for the locked comparison, `evaluation/audit-test/summary.json` for component effects and `live-test/summary.json` for the fresh WAV comparison.

## Fresh WAV comparison

A second pass ran Whisper Small from each of the twelve staged WAV files, without using reference windows for inference. The controls share the same fresh decode for each song. Recomputed acoustic features and ASR can differ from historical cached intermediates. This is a repeat on the same holdout, not independent confirmation.

| Mode | CER | CHECK | Reviewed units | Joint hits within 100 ms | Boundary F1 |
|---|---:|---:|---:|---:|---:|
| Research baseline | 3,388 / 13,670 (24.78%) | 279 / 606 | 3,735 | 4,968 / 6,800 | 52.75% |
| Frozen full candidate | 3,156 / 13,670 (23.09%) | 263 / 584 | 3,581 | 4,965 / 6,800 | 53.63% |
| Diagnostic without additional rewrites | 3,112 / 13,670 (22.77%) | 263 / 584 | 3,631 | 4,968 / 6,800 | 53.63% |

The full candidate reduced errors on three songs, tied on three and increased them on six. It missed the joint-hit gate. The diagnostic reduced errors only on song 157, where five weak fragments were removed. On the other eleven songs CER was unchanged in that mode. The smaller line count partly reflects regrouping. The number of CHECK lines fell by 16, but the CHECK rate fell from 46.04% to 45.03%. Test boundary recall also fell slightly despite the F1 gain. Keep both modes experimental pending a new evaluation on unseen songs.

For local inspection, compare the same numeric filename under `live-test/baseline`, `live-test/full` and `live-test/no_rewrite`. The JSON files preserve removed fragments under `excluded_fragments`. All 36 ASS previews were checked for line durations, karaoke tag sums, source links and CHECK flags.

See the [paired Japanese singing experiment](SINGING_V3.md) for the foreground, personal reading and repeated chorus extension.
