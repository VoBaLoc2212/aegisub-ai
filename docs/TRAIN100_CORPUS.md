# 100-pair training corpus

This experiment prepares a reproducible local corpus from 100 distinct source AMV/ASS file pairs (96 song groups), not 100 independent songs. Four alternate edits share an existing training-only song group. All 100 source names and SHA-256 hashes for source ASS, derived WAV and labels/transcripts are recorded in the private pair index.

- `outputs/train100-v1/pairs-verified.csv`: 100 train, 12 validation, 12 test entries.
- `outputs/train100-v1/dataset-timing/`: 99 train, 12 validation, 12 test, standard manifest and exact/reconciled user-provided labels. 2,927 train lines and 48,213 timed text units.
- `outputs/train100-v1/recognition-only/`: one extra verified source pair with a 140 ms systematic boundary discrepancy. 39 supplied lines / 736 text units, only rough padded phrase clips and transcript sequences; **not** usable as timing labels.
- Total training: 7.70 h of audio, 2,966 lines and 48,949 text units.
- `outputs/train100-v1/summary.json`: corpus counts. The source videos remain untouched; processing uses workspace-local copies and WAVs, not external build paths.
- Existing validation/test audio and label hashes are unchanged. New groups are train-only, no test overlap. Unmatched media and uncertain timing are excluded, with one explicit transcript-only exception. No generated timings used as training truth.

The research driver `outputs/train100-v1/train.py` fits timing/onset/duration on the timing subcorpus and CTC on all 100 pairs, disabling the auxiliary frame objective for recognition-only clips. It checks checkpoint lineage and freezes the validation choice before any held-out comparison. Run only from the workspace with the staged CUDA runtime: `workspace.bat --cuda -- -m outputs.train100-v1.train`. Candidate output paths are exclusive; for a new run choose a fresh candidate directory.

All corpus artifacts, source ASS, media, text, and checkpoints remain private and ignored by Git.
