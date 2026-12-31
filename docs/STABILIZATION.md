# Stabilization report

**Date:** 31 December 2026
**Review baseline:** `946cefd`
**Scope:** All six P1/P2 findings from the source review; no production-model replacement or retraining on the private 108-song training set.

[Project status](PROJECT_STATUS.md) · [Architecture](ARCHITECTURE.md) · [Backend](BACKEND.md) · [Workflow](WORKFLOW.md)

## 1. Resolved findings

| Priority | Finding | Resolution |
|---|---|---|
| P1 | Legacy CLI could overwrite the deployed timing model with a pilot model | Timing training defaults to the expanded dataset and a new unique candidate path. Timing, acoustic and CTC trainers reject existing output files and the deployed `models/` directory. The initial checkpoint is exclusively published and subsequent best-validation saves only update that run's candidate. |
| P1 | Continuing weights could accept swapped train/validation splits | The new checkpoint provenance records the exact manifest SHA-256, isolated audio/group identity and exact label SHA-256 for **each** partition. Timing and CTC reject changed partitions, labels or manifest; label contents are verified when read for supervision. |
| P1 | Clean installations lacked `safetensors` | Declared in `requirements-v2.txt`; Windows and Ubuntu CI now install CPU Torch plus all V2/dev requirements, check the encoder import, and execute the V2 training regressions rather than skipping them. An offline test actually loads a local safetensors fixture. |
| P2 | A queue failure could stop the worker while API health stayed healthy | SQLite operational errors trigger backoff and recovery. Claims return their row inside the database transaction. `/health` and `/ready` expose the worker state and return 503 for degraded or dead workers. A job interrupted by storage failure is failed or cancelled rather than silently rerun. |
| P2 | CTC could erase CHECK despite unresolved timing drift | Separate review reasons are persisted. Refinement recalculates the same unit-duration, onset-strength and source-boundary drift tests and preserves independent ASR/reading warnings. |
| P2 | Supplied Japanese lyrics lost dictionary uncertainty in the backend | Normalization returns an uncertainty flag for each nonempty phrase, including anchored lyrics. Uncertainty propagates into the final timeline and ASS CHECK actor, even if timing confidence is high. |

## 2. Candidate and continuation contract

- The deployed `models/romaji-v2.pt` and `models/romaji-asr.pt` are inference inputs, never training outputs.
- A CLI training run writes `outputs/candidates/<kind>-<id>/model.pt` and a sibling history by default; backend candidates are stored per job.
- New-format sources must match the exact source dataset. Changed datasets require fresh timing or acoustic training; no test material may become training/validation material within a continuation.
- Existing pre-stabilization checkpoints lack historical label hashes. They remain valid for inference. For a verified original dataset, explicitly set `allow_legacy_source: true` when submitting a backend continuation (CLI: `--allow-legacy-source`). The original manifest digest and ordered train/validation audio/group lists must match. The current label digests are frozen in the new checkpoint, and legacy-label provenance is marked as unverified in its lineage. A missing or different original manifest is not accepted.
- Weight continuation starts a fresh optimization trajectory. Exact optimizer/scheduler/sampler/RNG recovery after interruption is not implemented; the best-validation checkpoint is not a last-training-state snapshot.

## 3. Independent review reasons

| Code | Meaning |
|---|---|
| LOW_ONSET_STRENGTH | At least one unit onset strength is below 0.25 |
| UNIT_DURATION | A unit is at most 80 ms or longer than 1.5 s |
| LOW_ASR_CONFIDENCE | Weak voicing or Whisper confidence, or missing word confidence |
| UNCERTAIN_READING | The dictionary conversion flagged a possibly uncertain reading |
| TIMING_DRIFT | Line starts more than one second before, or ends more than one second after, its source ASR segment |
| UNSPECIFIED_REVIEW | Legacy or unrecognized review flag retained conservatively |

The boolean `review` remains compatible with the UI and ASS renderer. An automatic line can contain more than one reason. The plain and karaoke outputs continue to share the same timeline and CHECK actor labels. These are heuristic review flags, not calibrated probabilities or guarantees that unflagged lines are correct.

## 4. Verification

- Regression coverage increased from 46 to 60 tests (14 new tests).
- Existing Windows project environment: 60/60 passed.
- Newly created Python 3.12 Windows virtual environment: V2 and dev dependencies, CPU Torch and safetensors installed; pip dependency check and all 60 tests passed.
- Synthetic CPU training verified real Timing V2, acoustic and CTC candidate saves and strict continuation, without downloading a pretrained encoder for the synthetic acoustic fixture.
- Simulated SQLite lock and unexpected worker exit verified degraded health/readiness; a queued job completed after the lock was released.
- The old CLI production output path was explicitly rejected before feature extraction. Actual checkpoints were not changed.
- The cached held-out evaluation below used real installed weights, prepared references, cached Whisper segments and cached features. No threshold recalibration, fresh Whisper decoding, or production retraining took place.

| Cached metric, 3 held-out songs | Whisper baseline | Whisper + CTC after stabilization |
|---|---:|---:|
| Romaji character errors / 3,932 | 358 | 351 |
| CER | 9.10% | 8.93% |
| Correct unit and onset ±100 ms / 1,946 | 1,492 | 1,494 |
| CHECK / 145 lines | 94 | 92 |
| Skipped segments | 30 | 30 |

The measured results match the pre-stabilization evaluation, while the new targeted regression confirms that a line with unresolved >1-second source-boundary drift remains CHECK. All four existing deployed and historical candidate checkpoints matched the original manifest and ordered audio/group lists; their SHA-256 hashes remained unchanged. The local aggregate report is `outputs/stabilization-20261231/cached-evaluation.json`. The actual media, lyrics, labels, feature arrays and model weights remain private.

CI has been configured for full V2 test execution on Windows and Ubuntu; a new remote CI run requires publishing this source revision.

## 5. Next development priorities

1. Add a vetted candidate promotion and rollback workflow; publishing a candidate remains an explicit separate decision.
2. Expand independent validation and test song coverage before tuning recognition thresholds further.
3. Improve recognition of skipped phrases and the high CHECK rate through verified corrections. The current CTC refinement is a modest improvement, not a complete song transcription solution.
4. Consider exact training recovery with a separate periodic last-state artifact and a deterministic interrupted-vs-uninterrupted test. Do not alter historical inference weights to invent unavailable optimizer state.

The six review defects have been addressed without changing the existing architecture or the installed models.
