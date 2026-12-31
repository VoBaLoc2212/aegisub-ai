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

## Experiment result

The 99-pair timing retrain (18 epochs per head) and 100-pair CTC continuation (six epochs) completed on local CUDA. The timing baseline has 5,676/5,920 reference onsets within 100 ms and 99 CHECK lines. New control + old onset yields 5,684 and 97 CHECK, but fails the prespecified 0.2 percentage-point minimum onset gain; retraining both yields 5,695 and 113 CHECK, failing the review gate. No timing test selection or production update.

With known source phrase windows, the CTC candidate reduces unit errors from 1,570 to 1,536 / 5,920 validation (26.52% to 25.95%) and 1,833 to 1,801 / 6,800 test (26.96% to 26.49%). The recognition-only example participates only in the CTC loss. All test samples are from unchanged held-out groups.

Full automatic cached replay selects the validation-only configuration delta 0.12, probability 0.35, max edit 0.40, flagged lines only. On validation it reduces character errors 3,177 to 3,151 / 11,786 and improves joint text/onset matches within 100 ms 4,292 to 4,309. On the frozen test, joint matches improve 4,963 to 4,970 and CHECK is unchanged at 279, but character errors rise 3,400 to 3,407 / 13,670 (CER 24.87% to 24.92%). **Do not promote** the candidate: isolated recognition improves, but end-to-end accuracy does not satisfy the release gate.

Private metrics and checkpoints: `outputs/train100-v1/candidates/`, including `ctc-validation.json`, `validation.json`, and `full-pipeline/{validation,test}.json`. The deployed nine model assets and Studio defaults remain unchanged.

See the [recognition and segmentation experiment](RECOGNITION_SEGMENTS.md) for the subsequent fine-tuning run and fresh WAV evaluation.
