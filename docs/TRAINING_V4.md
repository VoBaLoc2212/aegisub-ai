# Training Pipeline V4

V4 is an end-to-end, **candidate-only** local singing training workflow.
It extends Singing V3 with a shared character-level recognizer and acoustic
timing heads, guarded lyric decoding and empirical review risk. The public
source does not include the owner's training corpus or learned checkpoints.

## Data contract

The verified training corpus contains 100 pairs in 96 song groups:
99 timing-supervised recordings and one transcript-only recording. The
12 validation and 12 test song groups are unchanged. The 99 timed sources
contain 2,927 lines and 48,213 timed units; the extra transcript-only source
contains 39 rough clip transcripts with 736 units. No predicted or
unverified unit timing is treated as ground truth.

The audit validates exact original ASS SHA-256 from the local pair index,
WAV and label digests, transcript identity, split isolation and coverage.
It identifies unusually short/long units, repeated text, incomplete
coverage and recorded synchronization warnings. In this run, 13 timed
training pairs have estimated synchronization discrepancy of 80–120 ms,
so their timing loss is downweighted to 0.5. The other 86 have weight 1.
The transcript-only recording has no frame supervision.

Train-only augmentation includes deterministic cached-feature time warping
with the corresponding target transform, feature gain and noise. The data
module also exposes waveform-level resampling with coupled speed/pitch,
gain, noise and exact label-span transformation. Independent waveform
pitch shifts and synthetic background-music mixing are not used by this
run; they require re-extraction and their own validation. Validation/test
features and labels are immutable and never augmented.

## Model and training stages

```mermaid
flowchart TD
    AUDIO["Local audio/AMV"] --> ENC["Frozen pinned Whisper Small features · original + foreground"]
    ENC --> SHARED["V3 initialized frozen block + lightweight shared adapter"]
    SHARED --> CTC["Character CTC · a-z + blank"]
    SHARED --> VAD["Singing activity"]
    SHARED --> EDGES["Onset / offset"]
    SHARED --> DUR["Conditional log duration"]
    CTC --> DEC["Acoustically constrained lyric correction"]
    VAD --> DEC
    EDGES --> ALIGN["Bounded timing alignment/refinement"]
    DUR --> ALIGN
    DEC --> ALIGN
    ALIGN --> CAL["Validation-fitted CHECK risk · hard warnings protected"]
    CAL --> ASS["ASS + JSON preview; ordinary stable model unchanged"]
```

The model reuses the verified Singing V3 acoustic trunk rather than
training Whisper from scratch. The character head represents arbitrary
normalized Latin Romaji letters, avoiding the prior closed unit vocabulary.
The time grid is 20 ms. The lightweight adapter and shared projection
retain the same acoustic representation for all tasks.

- Stage A: character CTC on original and foreground phrase clips. Only
  train examples enter gradient updates; select by validation character
  error on known reference windows.
- Stage B: freeze recognition trunk; fit vocal activity, acoustic onset,
  offset and log-duration using trusted frame targets, annotation masks and
  source confidence weights. No timing loss for transcript-only clips.
- Stage C: jointly fine-tune appropriate heads and shared layers with a
  small learning rate; choose a checkpoint using validation objectives.
- Stage D: validation-only selection of conservative decoding, timing
  refinement and grouped risk calibration. Preserve mandatory reasons and
  evaluate false negatives, not merely the number of CHECK labels.

Each stage writes its own candidate checkpoint, epoch history and data/
feature provenance under a new run directory. A compatible resume uses
a new run, validates all dataset/feature/parent identities, and resets
the optimizer; it is not exact crash recovery.

## Running locally

Use the strict workspace CUDA launcher and a **new** output directory.
The unified coordinator checks the corpus, stages missing train/validation
foreground features, then runs training and eligible evaluation. No remote
compute or network downloads are needed; all source recordings are already
staged locally. The current project CUDA runtime is required for the
Singing V3 control replay.

```bat
workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_pipeline run --run outputs\training-v4\run-next
workspace.bat -- -m aegisub_ai.lyrics.v4_pipeline status --run outputs\training-v4\run-next
workspace.bat -- -m aegisub_ai.lyrics.v4_pipeline report --run outputs\training-v4\run-next
```

The separate stage CLI is useful for persistent Workboard jobs:

```bat
workspace.bat -- -m aegisub_ai.lyrics.v4_data audit --parent outputs\singing-v3\ctc.pt --output outputs\v4-data-audit\new-audit.json
workspace.bat --cuda -- -m aegisub_ai.lyrics.foreground train
workspace.bat --cuda -- -m aegisub_ai.lyrics.foreground validation
workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_train --output outputs\training-v4\run-next --epochs-a 4 --epochs-b 3 --epochs-c 3
workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_pipeline evaluate --run outputs\training-v4\run-next
```

The evaluation command resumes a completed candidate's missing validation
stage only if it has no previous validation/test evidence. Existing frozen
reports are never overwritten. Cached test results are accepted only if the
current evaluator source fingerprints, model, validation report, lock,
report lock digest and recorded artifact identities agree. The existing
aggregate counters must also support the stated release decision.
The legacy `test-summary.json` filename is accepted only with the same proof;
conflicting reports and summaries without provenance fail closed.

The registry clears any previous positive release eligibility before
verification. A fresh validation in the same invocation can still lead to
the first eligible test under the original contract. An existing validation
lock with missing or invalid test evidence will **not** automatically rerun
the frozen test; review the evidence separately. Raw historical report flags
displayed by status/report are not independently verified release decisions.
A failed validation does not silently open the test partition. A separately
labeled diagnostic may evaluate one frozen failed-gate setting with explicit
option `--diagnostic-failed-validation`; it cannot authorize promotion.

See [ADR 0244](adr/0244-verify-cached-v4-evidence.md). Verification uses
recorded evidence and aggregate gate arithmetic, not a fresh scoring run.

To resume a verified previous checkpoint from a new directory:

```bat
workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_pipeline run --run outputs\training-v4\run-resume --resume outputs\training-v4\run1\model.pt
```

The local run registry records stages and exact model/lock/report hashes.
For a training-only continuation, the trainer has the corresponding
`--resume` option. Models and results remain outside `models/`. The
Singing V3 preview and current stable Studio deployment remain available
unchanged; rollback requires no overwrite of a production checkpoint.

## Benchmark and release criteria

Singing V3 Timing V2 control: 18.01% CER, 176/584 CHECK (30.14%),
5,070/6,800 joint text/onset hits within 100 ms (74.56%), 26 severely
wrong unflagged lines. The aspirational V4 targets are CER <15%,
CHECK <25%, joint hits >80%, severe unchecked <=18. The release gate
also requires no meaningful regression in actual unchecked error/false
negatives. Absolute targets are not guaranteed by training.

The 12 test songs are a previously used fixed regression suite, not a
fresh blind evaluation. Freeze candidate, calibration threshold and
configuration using validation only before scoring test. Do not tune
the candidate based on the test results. A new independent holdout
would be valuable but its expansion remains paused per the owner's
instruction.

## NEXORA Workboard

The 12 persisted tasks V4-01 through V4-12 cover data audit,
augmentation, character recognition, timing heads, joint fine-tuning,
decoding, timing refinement, calibration, frozen evaluation, lifecycle
CLI, reporting and deferred Studio/release integration. Long training
and evaluation stages have executable workspace-local commands with
extended timeouts. Auto-dispatch is disabled to avoid overlapping
GPU jobs. Stages A/B/C execute sequentially in one training run, with
separate checkpoint artifacts. The final integration/release task is
blocked until quality gates pass and the owner authorizes the change.

## Run 1: verified training and regression result

The initial 10-epoch CUDA run completed in 201 seconds of training
(4m38s including local cache/preflight). The model has 7,721,311 parameters,
of which 632,671 are trainable (~8.2%). Restoration of missing train/validation
foreground arrays used 2.22 GiB of workspace storage; no videos were copied
and test features did not enter training. There were 6,008 paired-view
training clips including 78 transcript-only views, and 730 validation
clips; no CTC characters were omitted. The two views are not independent
songs.

| Selected stage | Epoch | Known-window validation CER | Validation timing loss |
|---|---:|---:|---:|
| A: CTC | 4 | 17.09% (4,028/23,572) | 1.1840 |
| B: timing | 3 | 17.09% | 1.0594 |
| C: joint | 2 | 17.15% (4,043/23,572) | 1.0293 |

Stage C lowered VAD BCE to 0.0994, onset BCE to 0.6020, offset BCE to
0.6327 and log-duration SmoothL1 to 0.2143. Known-window CER is not
whole-song CER. The frozen checkpoint is `model.pt`; exact identity and
all stage selections are in the private `selected.json`.

The validation decoder tested eight lyric/timing configurations and
grouped out-of-fold calibration thresholds. Only calibration without
lyric or timing changes passed the relative gate (mode none, radius 0,
threshold 0.32). V4 did not demonstrate safe recognition/timing changes
on whole-song validation. The locked setting entered the fixed regression
test once.

| Metric | V3 validation | V4 validation (OOF) | V3 test | V4 test |
|---|---:|---:|---:|---:|
| CER | 16.78% | 16.78% | 18.01% | 18.01% |
| CHECK | 31.16% | 30.57% | 176/584 (30.14%) | 176/584 (30.14%) |
| Correct text/onset within 100 ms | 73.67% | 73.67% | 74.56% | 74.56% |
| Severely wrong unflagged lines | 18 | 15 | 26 | 25 |
| Unmatched share of unchecked units | 19.79% | 19.55% | 20.32% | 20.72% |

**Release decision: reject the candidate**, despite learning useful
known-window features. The test unchecked-miss rate regresses by 0.395
percentage points and the meaningful-gain gate fails; none of the four
aspirational targets is satisfied. Preserve V3 Timing V2 and stable Studio.
The next experiment should improve acoustic recognition and handling of
difficult training clips instead of lowering the CHECK threshold.

Private `outputs/training-v4/run1/` includes the training manifest,
history, checkpoints, validation and test reports, locked configuration,
comparison CSV, 24 audited ASS/JSON previews (1,168 events), and
pipeline-report.json. All 219 Python tests passed after the GPU compute
lock was released. Candidate-only code is safe to retain for future
research; it is distinct from releasing learned weights.
