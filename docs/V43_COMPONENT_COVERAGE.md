# V4.3 fixed-component recognition quality (#65)

## Purpose and scope

The historical 1:1 oracle covers 131/363 validation reference phrases
and 3,773/11,786 characters. It is retained without rematching.
Whole-song recognition quality and changes outside that subset matter:
the previous Expanded sparse R2 reduced matched edits by two relative
to its own sparse R0 but increased whole-song edits by eleven. This
audit attributes the existing diagnostic outputs without changing the
recognizer, generating hypotheses, loading model weights, running
inference, using test labels or selecting an intervention.

Only four #62 preregistered rows are permitted: stable fixed-component
baseline; Control100 sparse R0; Expanded108 sparse R0; and the historical
Expanded108 sparse R2 (if available). R2 is evidence, not a new policy or
candidate. No aligned or other ranking variants are included or run.

## Matching and disposition

Freeze each song's half-open, positive temporal overlap graph from
baseline generation windows using the original #37 coverage function
and the equivalent #42 B0 overlap function. Touching endpoints do not
overlap. Keep all qualifying edges and connected components; ties and
duplicate text never determine assignment. Components are six disjoint
cohorts:

- matched: one reference and one prediction;
- split: one reference and multiple predictions;
- merged: multiple references and one prediction;
- ambiguous: multiple references and multiple predictions;
- uncovered: one reference and no prediction;
- isolated_prediction: one prediction and no reference.

Every reference and prediction appears exactly once. Reference category
counts are reference counts, not component counts. Ordering within
each side of a component is ascending start, end, then stable local
phrase ID; sort components deterministically as well. Matching is
performed independently of candidate/reference content or oracle
scores. All grouping is offline; no reference grouping enters decoding.

Both historical arms must have identical baseline generation windows
and phrase identity. Reconcile original reference coverage before
scoring: 363 references, 507 predictions, 131 matched references,
232 other references (92 split, 21 merged, 117 ambiguous, 2 uncovered),
10 zero-overlap predictions. 376 predictions outside 1:1 is not the
number of omissions. B5 temporal assignment is a distinct diagnostic
and is not used here. Historical P0 matched count/character/edit
provenance is preserved exactly (131, 3,773, 482 in each arm).

## Scoring and limitations

For each component concatenate normalized Latin reference and prediction
strings separately in the fixed temporal order. Use the same pure
character Levenshtein distance as the V4 oracle. Record reference and
predicted character lengths and edit count. Uncovered reference is an
empty predicted side (all deletions); isolated prediction is an empty
reference side (all insertions, CER undefined). If needed text is absent,
the corresponding length or edit count is unavailable (JSON null),
not zero. An exact authenticated historical 1:1 oracle row can supply
its own missing count, never a count for a new cohort. Report known
partial counts separately from complete totals. A component aggregate
is complete only when every contributing component edit/length is
known; do not divide a partial numerator by the full reference count.

Independently concatenate the entire song's original source label
sequence and trace phrase-index sequence. This reproduces the
historical evaluator's whole-song character edit definition. The
pooled component total prevents alignment across component boundaries,
and its temporal ordering may differ in overlapping ties from the
original evaluator order. Report the difference between pooled and
whole-song edits, but do not treat it as a direct count of missed
words, nor assume each alignment operation has a unique explanation.
Cross-component alignment can absorb insertions/deletions or align
characters differently than the component-constrained computation.

The historical rows refine word/timing boundaries inside fixed original
phrase generation intervals. The original phrase-index identities and
pre-refinement windows must remain unchanged across these recorded
recognition runs. Post-design outer interval movements are reported
separately; this is attribution to original generation cohorts, not
an accuracy claim for the final adjusted boundaries. Future
interventions changing generation windows or phrase identities must
not force these components to match. They need a separate temporal
analysis such as #69.

The private component rows contain IDs, counts and a per-song frozen
window digest, not lyric strings. Paired harm compares the same
digest and same component identities, reference denominator and edit
counts. Report better/same/worse/unavailable components, gross added
and saved edits and damage to previously exact components by cohort.
Missing pairs cannot pass the conservative harm check. This is a
diagnostic harm measure, not a replacement for #63's full safety and
workload gates or proof of rewrite eligibility. Descriptive paired
uncertainty uses the exact #63 generic ratio helper, fixed per-song
reference denominator, seed 931 and 2,000 paired recording-group
bootstrap replicates plus leave-one-group-out. Report no group keys.
Unknown pair evidence means unavailable uncertainty; no independent
generalization claim is made.

## Private inputs and provenance

The Phase 0 receipts include original windows, complete live baseline
text, and fixed matched count rows. The #41 private ranking receipts
contain complete baseline/final design text per live phrase and original
matched scores, but not all reference strings. To measure beyond the
matched subset, access only the original 12 validation staged
label files in the verified legacy timing corpus. The immutable
#62 lineage metadata proves their identities and confirms the
expanded and original validation snapshots are equal. Build exact
paths only after filtering manifest metadata to validation; validate
workspace containment and expected label SHA. Reuse
v4_diagnostics_replay.reference_windows to validate the staged
labels and produce the same text-unit windows. Do not call full
inventory, provenance or historical replay helpers: they could open
non-validation acoustic or model files. Neither raw ASS nor media,
features, model files, train label contents or frozen-test label
contents are opened by this audit.

Preparation hashes are local, metadata-only, and parse no outcome
records. Historical aggregate and Phase 0 private hashes are pinned to
published or prior immutable source receipts. The exact ranking private
bytes are bound by the new input receipt and checked against historical
matched and whole-song aggregates during measurement; a separate
published prior private hash does not exist. Source and input receipt
digests must match the registered active 65-coverage attempt before
outcome reads. Reverify both after computing results. Missing ranking
private evidence blocks its row; missing individual staged validation
labels allow known original matched counts, isolated prediction lengths
and available-song evidence, but block unsupported comparisons.
Changed hashes or identity conflicts block execution.

## Reproduction

The commands below document the original protocol. **Do not execute another
actual attempt:** the sole registered #65 attempt has already completed
with a blocked disposition. The corrected source is synthetic-tested
only. It does not authorize a retry or fulfill the measured evidence
requirement for #66/#67.

Use original registered protocol SHA (see V43_DEVELOPMENT_PROTOCOL.md).
Run preparation and attempt registration before parsing actual outcomes.

~~~powershell
.\workspace.bat -- -m unittest discover -s tests -p test_v43_component_coverage.py
.\workspace.bat -- -m aegisub_ai.lyrics.v43_component_coverage prepare --protocol-sha256 PROTOCOL_SHA
.\workspace.bat -- -m aegisub_ai.lyrics.v43_protocol attempt-start --stage 65-coverage --protocol-sha256 PROTOCOL_SHA --source-receipt-sha256 SOURCE_SHA --input-receipt-sha256 INPUT_SHA --reason "Preregistered fixed historical component audit"
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v43_component_coverage run --protocol-sha256 PROTOCOL_SHA
~~~

The CUDA runtime flag only enables access to installed Python imports
used by the existing reference verification function. No GPU
inference, model loading, audio processing or feature computation is
performed. Complete or block the attempt through the protocol ledger
using its printed aggregate digest and actual outcome-access status.
No technical retries are registered for #65.

Fresh private destination:
outputs/training-v4/phase4-v43-coverage/run1.

- source-receipt.json and input-receipt.json: private exact file pins,
  staged label identities and source receipts.
- private-components.json: private song-level component rows, no lyric
  text; never publish.
- aggregate.json: per-cohort totals and coverage, independent whole-song
  parity, unavailable counts, harm and uncertainty, protocol and
  evidence receipt digests. No source identities or timing rows.
  The historical whole-song edit totals are separately identified if
  independent recomputation is unavailable.

All input files remain read-only. No held-out test, training, inference,
threshold change, production action, release, or corpus expansion.
A later mapper may proceed only under #62's conditional policy and
#63/#64/#65 evidence, never solely on this diagnostic.

## Actual attempt disposition — BLOCKED (2027-01-01)

The exact source and input receipts were registered before the actual
attempt. The run failed after 10.1 seconds with a sanitized
`KeyError`; no aggregate JSON or private component result was written.
Only the original source/input receipts persisted. Therefore no actual
new component totals, whole-song reproduction, or paired harm results
are available and the expected coverage/edit counts above remain
historical targets, not measured #65 outcomes.

Read-only public source inspection identified a code-level historical
schema mismatch: #41 writes the mode names `sparse_diagnostic` and
`aligned_diagnostic`, whereas the original #65 receipt reader indexed
`sparse`. A synthetic writer-shaped fixture reproduced
`KeyError('sparse')`. Since that reader is reached after baseline
processing, usable outcome access was conservatively recorded as yes
in the finalized blocked ledger. No actual rerun or additional
private evidence read was performed.

The exact attempted module bytes were preserved separately in the
private workspace, verified against the registered source receipt:
SHA-256 `9c45e3a413deb640ab1627f55d83180dcb44f991f1a70b165e6e16ad2b281481`.
The original receipts and ledger are unchanged. A post-attempt
software-only correction now uses the historical
`sparse_diagnostic` key for aggregate and private records. All nine
synthetic component tests passed, including the historical writer
schema fixture and missing private mode handling.

The protocol allows one initial attempt and no technical retry for
#65. The correction is not a measurement, and completion of the
software tests does not change the blocked experimental disposition.
**#65 complete paired/cohort evidence is unavailable; #66/#67 may not
treat it as complete or proceed through that dependency.** No model,
training, held-out evaluation or serving action was performed.
