# Consolidated V4 validation decision (#47)

## Scope and immutable inputs

This final roadmap step compares the completed development interventions
against the same original 12-song stable validation baseline. It uses only
known aggregate/protocol/summary JSON files pinned in
`aegisub_ai/lyrics/v4_validation_decision.py`. Input SHA-256, branch
parity and split, fixed cohort/reference denominators, model/parent/feature
lineage receipts and cross-stage aggregate source links must all reconcile.
Code fingerprints are verified directly against the recorded Phase 0
Git source revision or unchanged current source; pure LF/CRLF checkout
conversion is accepted only if it reconstructs the recorded byte SHA.
Model hashes are **cross-checked recorded metadata**, not independently
rehashed weights in this final step. The earlier experiments performed
actual checkpoint and feature verification. Never open model files,
raw/private traces or lyrics, audio, features, label manifests, or frozen
test data for this report.

The stable comparator has 1,978 edits/11,786 chars, 158 CHECK/507
predictions, 4,361 joint hits/5,920 reference units (100 ms), 18 severe
unchecked lines and 877 misses/4,431 unchecked output units. Reference
phrase count is 363. Stable validation cohort and counts must match each
development artifact. Fixed-window experiments must keep 507 predicted
lines; split/merge may change predicted line count and other output
denominators. Compare the true raw denominators; do not pad/truncate
predictions to equalize a metric. Missing/zero/invalid counts, unexpected
split, broken lineage or count inconsistency cause refusal, not a
fabricated comparison.

## Decision rule

For a complete actual whole-song intervention, apply the original
`v4_eval.eligibility` mathematical gate on unrounded rates from integer
counts:

- CER cannot rise.
- CHECK fraction cannot rise.
- Joint text/onset hit fraction cannot fall.
- Severe unchecked count cannot rise.
- Unchecked miss fraction cannot rise.
- One meaningful gain is required: CER improves by >=0.10 percentage
  points, CHECK improves by >=1.00 pp, joint improves by >=0.20 pp, or severe
  unchecked decreases by >=2.

Use Python exact rational arithmetic to preserve the inclusive threshold
at equality and compare the existing evaluator's float results. A possible
binary-floating boundary disagreement fails closed (no handoff);
the serving gate is **not** modified. Recompute and match any recorded
metrics, gates and eligibility. Do not rank rounded percentages. A
candidate must also pass its already predeclared experiment-specific
safety and gain gate (filter/ranker actual gain and matched-harm constraints,
or boundary quality/geometry/resource gates). Historical comparators and
mode-none diagnostics are recorded as such, not new candidates. Among
fully eligible distinct rows, the existing evaluator's ordering (lowest
CER, severe unchecked, unchecked rate, CHECK, then highest joint) can
name one for **separate review only**. No automatic regression run,
promotion or release.

## Coverage of decisions

- #38: both original whole-song locked selections and 104/104 parity.
- #39: all mandatory oracle-only N-best configurations, kept distinct
  from whole-song achieved scores; mode none applies no rewrite.
- #40: all six filters and three fixed modes per arm, actual whole-song
  results and their own branch eligibility. F0 and selected-none rows
  are diagnostic comparators.
- #41: three fixed ranking/abstention variants × two active modes per
  arm: actual counts and branch eligibility; no merging of failed changes.
- #42: source label and boundary audit receipts, not an inference candidate.
- #43: endpoint and split/merge end-to-end actual results, including
  boundary gates. Variable predicted-line counts handled correctly.
- #44: explicitly deferred because zero-overlap references do not
  establish missed vocals without independent vocal evidence.
- #45: final bounded 306-ASS inventory confirms zero new verified pairs,
  same 108/104-group corpus and all non-test feature receipts. No raw
  held-out access or media rescan.
- #46: explicitly deferred, 43 further verified pairs needed for
  minimum target 151; no matched corpus expansion training justified.

The previously published historical fixed regression figures appear in a
separate report section for context only. No controlled candidate has
been scored on frozen test as part of this roadmap. Do not combine
ineligible interventions, generate a new model, tune, deploy, or expand
the training corpus within this step.

## Reproducible output

From the existing workspace:

~~~powershell
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_validation_decision
~~~

The command is CPU aggregate-only (the existing environment wrapper
provides imports; no CUDA model/device initialization). It accepts no data
path, split or test option. Writes a new exclusive directory
`outputs/training-v4/phase3-validation-decision/run1/`: aggregate JSON
with raw integer counts, exact rates, gates, branch dispositions and
receipt verification, plus an English aggregate Markdown report. No
private JSON/CSV or candidate identities are exported. The final public
Markdown can be copied to `docs/V4_VALIDATION_DECISION_REPORT.md` after
verification; preserve prior evidence and do not rerun by score.
Synthetic tests cover exact threshold equality, subtle binary float
boundary disagreement, single failed safety gate, no winner, incomparable
denominators/lineage, private path refusal and absence of test CLI.

## Measured outcome

52 actual and 12 oracle-only rows verified. Zero eligible candidates; retain stable V3 + Timing V2. See [final report](V4_VALIDATION_DECISION_REPORT.md).
