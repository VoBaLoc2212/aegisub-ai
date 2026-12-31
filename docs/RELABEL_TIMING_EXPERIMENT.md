# Corrected-label timing experiment

This is an offline research run, not a deployed checkpoint update.

- Dataset: existing 90 train / 12 validation / 12 test songs. Exact audio and held-out label hashes preserved; no test expansion.
- Conservative recovery: exact original ASS tags only, up to 100 ms header-end reconciliation, at most 20 ms overlap trim without dropping text. 42 train songs, 259 additional lines, 4,154 additional text units. Total 2,750 lines / 45,445 units.
- Clean train checkpoint transfer: six epochs, new optimizer and provenance; retrain from scratch: 18 epochs. Duration prior fit on corrected train only.
- Validation baseline: 5,676/5,920 onsets within 100 ms, 99 CHECK, 258 ms line-end P90. Fine-tuned both: 5,667, 99, 298 ms. Retrained both: 5,684, 106, 260 ms. Retrained control alone: 5,675, 94, 240 ms. All fail predeclared promotion criteria, so the independent test was not used and deployed weights are unchanged.
- Training-song diagnostic: recovered-label onset matches 535/578 baseline, 562/578 transfer, 567/578 retrain. This is not independent accuracy. On the saved actual video project, deployed 21 CHECK and 440 matched reference onsets; transfer 24 CHECK and 441 matched reference onsets. No production changes.

Private artifacts and reproducibility scripts are under `outputs/relabel-v1/`; do not publish this directory. No source media, lyrics, ASS, or model artifacts should be pushed.
