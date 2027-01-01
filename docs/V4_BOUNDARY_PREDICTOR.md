# Issue #43 — Boundary predictor preregistration

## Question, cohort and limits

Does learning annotation-proxy starts and ends from the #42 verified
train labels improve **real pre-recognizer phrase grouping and timing**
on the unchanged 12 development validation songs? #42 found 92 split,
21 merged and 117 ambiguous reference components; independent endpoint
F1 at 100 ms was 62.30% start and 34.94% end. These are reference geometry,
not evidence that every end is too early. Signed endpoint errors within
tolerance are conditional on hits; the evaluation below also reports
signed errors over all positive-overlap B5 assignments.

This is development-only. Production Singing V3 + Timing V2, the existing
V4 arms, their validation locks, historical metrics, and the frozen test
remain unchanged. No source import, external model retrieval, waveform
decode, test-feature loading, test scoring, deployment or promotion.
The same locked Singing recognizer, lexicon, acoustic features, CTC
inference, timing refinement and CHECK calibration apply to all variants.
The input is *before* the locked Singer prepare/combine, not a post-hoc
edit of rendered ASS.

## Training supervision and predeclared budget

- Bind to the immutable #42 canonical manifest and summary receipts and
  verified expanded lineage. Read the manifest one audited pair at a time,
  retaining only eligible annotation geometry and counts. The 108 train
  pairs comprise 107 timing-supervised and one recognition-only. Reconcile
  754,186 event dispositions, 3,147 retained boundaries for each endpoint,
  2,717 eligible gaps. The recognition-only pair supplies no boundaries.
- Use verified expanded mixed and foreground Whisper hidden feature
  receipts at 50 Hz. The training reader opens only train caches, never
  held-out feature arrays. Metadata checks prove frozen holdout identity.
  No feature generation or source alteration occurs.
- Label each eligible start/end at nearest 20-ms grid frame, deduplicating
  repeated endpoint frames per pair and channel. Negatives are sampled
  only within eligible annotated phrase interiors or eligible adjoining
  gaps, strictly more than 100 ms from either positive endpoint. They
  are **nonboundary annotation proxies**, not necessarily silence.
  At most 3 deterministic negative samples per positive, roughly half
  from eligible gaps where available; never negative-label unverified
  tracks or unlabeled regions. No paired train sample contains reference
  text.
- Model: input mixed hidden vector, foreground hidden vector and signed
  foreground contrast between ±4 frames; 2,304 floats, 24 tanh hidden
  units, two independent binary logits. CPU, seed 931, four threads,
  deterministic Torch operations, fixed 8 epochs, batch 256, AdamW
  learning rate .002 and weight decay .01; balanced positive/negative
  BCE per channel. Training-only normalization, standard deviation floor
  .05, clip 5. No validation-based fitting, threshold selection, early
  stopping, reruns by score or validation labels in predictor input.
  Maximum 25,176 training examples. Report actual positives/negatives
  and updates. The balanced classifier outputs scores, not calibrated
  probabilities of actual acoustic onset/offset.

## Locked comparison

Before any modified window is recognized, reproduce the full historical
baseline counts (including 1,978/11,786 character errors, 507 lines,
158 CHECK, 4,361/5,920 joint hits, 877/4,431 unchecked misses,
18 severe unchecked) and each historical reference and predicted window.
Require exact B0, B5 and endpoint aggregate parity with #42.
Use the same development V3 segmentation/recovery adapter and loaded
Singing/timing locks; the adapter restricts legacy dataset inventory to
validation paths and compares checkpoint provenance to pinned metadata.
No raw frozen-test source, label or cache opens are needed.

| Variant | Intervention before fixed recognizer |
|---|---|
| baseline | Unchanged grouping, start/end and text |
| endpoint | Local first/last unit timing proposal only, no grouping change |
| split_merge | Same endpoint policy, then bounded split/merge of existing ordered units |

**Endpoint policy**: search ±30 cs around incumbent edge on 2 cs acoustic
grid. Require score >=.60 and >=.15 improvement over incumbent, deterministic
tie: closest to incumbent then earlier frame. No assumed movement direction.
Never cross neighboring lines or shorten an affected unit below 8 cs,
line below 20 cs, or exceed recording duration. Preserve all internal
word bounds and ordered unit tokens. Recovered lines are never modified.

**Merge policy**: at most two adjacent lines, both non-recovered with
equal existing review flag; gap 0–45 cs, total <=26 units, duration <=700 cs,
both nearby end/start scores <.25. Preserve all word texts and times.
No recursive merging of newly merged lines.

**Split policy**: one cut per original non-recovered, non-merged line at
an existing inter-unit gap >=8 cs, at least three units and 60 cs per
resulting line, both nearby end/start scores >=.60. Choose strongest
minimum boundary score, earliest tie. Neither insert nor remove text.
Union original source relationships and rebuild transcript rows/unit
segment indices. Assured strict ordered nonoverlapping positive lines
and units with in-audio bounds. Invalid proposals fall back to incumbent;
post-recognition infeasible or invalid result also falls back to incumbent
for the song. Report invalid baseline separately; don't silently repair it.
Recovered lines remain protected. A no-change intervention reuses the
identical already recognized baseline, not a fictitious rerun.

When a feasible proposal differs, run the same locked Singer prepare
(including raw and foreground CTC over altered windows), combine,
Timing V2 acoustic support/refinement and locked risk calibrator from
scratch on that song. The reference label text and times are available
only for offline parity/metrics, never to the intervention, feature
extractor or recognizer. No alternative recognition configuration from
#39 or #40 enters this comparison.

## Metrics and gates

Use the same original 12 songs and exact reference denominators; compare
whole-song CER, CHECK, joint text+onset 100 ms (also raw 50 ms counts),
unchecked miss rate, severe unchecked errors, raw reference and output
counts. Report actual post-pipeline changes and proposed start/offset
moves, merges, splits, skipped recovered lines, no-change endpoints and
fallbacks separately.

Use #42 same B0 through B5 variants, strictly positive-overlap baseline,
connected-component split/merge/ambiguity and true-uncovered counts,
unique assignment maximizing match count then IoU. Never select a
favorable overlap measure after observing results. Start and end event
matches are independently one-to-one within ±50/±100 ms, signed error =
prediction minus annotation. Report TP/FP/FN, precision, recall, F1,
matched signed and absolute errors and full B5 signed and absolute
errors including errors beyond 100 ms. B5 pair counts and unmatched
denominators remain explicit; no acoustic ground truth is implied.

Primary eligibility: the repository's existing five nonregression and
meaningful improvement gates (CER, CHECK, joint hits, unchecked misses,
severe unchecked) versus the exact serving baseline, AND all four
endpoint F1 values nondecreasing, B0 split+merged+ambiguous reference
count nonincreasing, true zero-overlap references nonincreasing, B5
assignment matched count nondecreasing, and one meaningful boundary
gain (start or end F1 at 100 ms +.02 or B0 fragmented references reduced
by at least five). Final timing validity must hold in all candidate songs.
If the endpoint-only variant qualifies, prefer it unless split/merge
is independently eligible and demonstrably brings more useful boundary
improvement; no promotion even if eligible. Otherwise retain incumbent
and document negative result. A timing gain alone cannot waive unsafe
joint/text/review regression.

Preflight 4 GiB free CUDA memory; peak allocated Torch GPU bytes <=4 GiB.
Time sum of measured synchronized per-song locked recognizer,
intervention and shared CPU boundary prediction per variant; excludes
common feature I/O, original recovery/segmentation preparation and
offline oracle/scoring. It measures actual changed-window inference
workload, reusing exact no-change baseline. Maximum candidate stage ratio
2x baseline. Single replay measurement is descriptive, not statistical.
No additional training or variation introduced after seeing outcomes.

## Commands and artifacts

From approved local workspace:

~~~powershell
.\workspace.bat -- -m unittest discover -s tests -p test_v4_boundary_predictor.py -v
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_boundary_benchmark
~~~

CLI accepts only `--split validation`; unused output child path beneath
`outputs/training-v4/phase2-boundary-predictor` (default run1). The
pre-inference protocol records commit plus actual source/dependency hashes,
hardware, seed, fixed policy and budget. A failed run leaves the protocol;
never overwrite. Report `aggregate.json` (aggregate only), `training.json`
(aggregate fit metadata), private `model.pt` and anonymous per-song counts.
All artifacts remain local ignored outputs. Publish code, synthetic
fixtures, ADR and aggregate English Markdown only. No raw IDs, lyrics,
individual timelines, hidden features, manifests or weights leave workspace.

This preregistration is not an actual result; real execution, decision,
and final aggregate report follow only the owner-authorized experiment.

## Measured outcome

Both interventions fail end-to-end safety. See [final report](V4_BOUNDARY_PREDICTOR_REPORT.md).
