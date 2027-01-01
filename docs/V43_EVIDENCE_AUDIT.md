# V4.3 registered aggregate audit (#72)

## Scope and controls

Audit existing evidence after the dispositions of #63, #67 and #71,
not another model experiment. Do not open any raw media, labels, model,
feature array, private trace or timing projection; do not hash those
bytes either. Reconcile the exact #62 registration and split metadata
(108 train pairs / 104 groups, 12 validation and 12 frozen-test metadata
identities), then check the prior ledger's canonical bytes and every
registered row, including non-attempts. Only explicit metadata/aggregate
pins may be reopened. No inference, model fitting, corpus expansion,
source scan, test execution, release or deployment.

## Reproduce

Use the actual current source base commit, prepare the metadata-only
manifest before reading outcomes, and register one attempt:

~~~powershell
$protocol='e16c469044c11ecf54edbf5671038209185fe2aa739eabeed73eba617923eec6'
$commit=git rev-parse HEAD
.\workspace.bat -- -m aegisub_ai.lyrics.v43_evidence_audit prepare --protocol-sha256 $protocol --commit $commit
# Insert returned exact source/input receipts:
.\workspace.bat -- -m aegisub_ai.lyrics.v43_protocol attempt-start --protocol-sha256 $protocol --stage 72-audit --source-receipt-sha256 <source-sha> --input-receipt-sha256 <input-sha> --reason "Registered aggregate-only comparability audit"
.\workspace.bat -- -m aegisub_ai.lyrics.v43_evidence_audit run --protocol-sha256 $protocol
# Finalize ledger with actual returned aggregate SHA, not a guessed hash:
.\workspace.bat -- -m aegisub_ai.lyrics.v43_protocol attempt-finish --protocol-sha256 $protocol --stage 72-audit --attempt 1 --status complete --usable-outcome-accessed yes --artifact-sha256 <aggregate-sha> --reason "Aggregate audit completed"
~~~

Exclusive workspace output `outputs/training-v4/phase4-v43-evidence-audit/attempt-01`
contains `source-receipt.json`, `input-receipt.json`, `aggregate.json` and
`REPORT.md`. No overwrite, no retries. A mismatch fails before scoring
or interpretation. If blocked, record the actual disposition and preserve
any partial private files. Source/input manifests and output aggregate are
bound to the attempt; check each manifest before and after analysis.

## Evidence audit

Every prior stage is audited against its exact planned rows and permitted
attempt count; technical retry requires a prior technical failure with
explicitly no usable outcome accessed and identical input receipt.
Retrospective #61 receipt repair remains distinct from prospective runs.
#65 failed without a persisted usable aggregate; possible in-memory
access blocks retry. Conditional non-attempts stay deferred, not measured
regressions. #73 is a separate pending decision.

Source manifests bind exact Git base/HEAD and original byte digests when
available. The audit searches only explicit local source paths and
stage-specific source archives in the workspace. It distinguishes
direct exact source bytes, exact historical Git blob, source whose
recorded digest is reproduced by LF/CRLF conversion, and unresolved
source. For the #65 attempt the preserved attempted source has priority;
the source receipt does not itself contain a Git commit.
No normalization is used for input receipts or aggregate hashes.
Input manifest bytes are checked against the ledger even when individual
recorded input payloads are prohibited to reopen. Model/feature and
private digest receipts do not represent fresh payload verification.
This limited provenance is not a claim of full rerun reproducibility.

Recompute #47/#63 whole-song counts and exact gates, 52 actual rows, 12
excluded matched oracle rows, and 11 distinct exact five-metric vectors.
Add all four #68 endpoint rows including B0 (shared historical control),
do not count #64 conditional oracle rows or #69 timing summaries as
additional actual quality outcomes. Equal metric vectors do not prove
identical predictions and shared reused controls are not independent
observations. Keep branches separate. Use exact numerator/denominator
pairing, including each output's own predicted lines/unchecked units;
no pooling across arms. Missing or zero-denominator measures are N/A.

Verify existing #68 paired aggregate summaries against independently
recomputed pooled metrics and registered recording-group counts, seed
931 and 2,000 paired whole-group bootstrap replicates. Report pooled
and macro-song changes, better/same/worse counts, already computed
percentile intervals and leave-one-group-out sensitivity. No private
paired rows available for recalculation of intervals; these approved
summaries are carried with structural and pooled parity only. Historical
#47/#63 rows lack paired summaries. No bootstrap over letters, no
selection significance or independent generalization claim.

Show final review count, review units and flagged interval union beside
accuracy; adverse fixed-pair timing tails separately from rematched
assignment. Independently report #69 auxiliary stratum definitions differ
from #62 preregistration (IoU inclusivity, duration cutpoints and
neighboring-gap bins). Treat those stratum findings as exploratory;
fixed-cohort totals and guard-specific thresholds are unchanged but do
not claim preregistered evidence for substituted strata. No follow-up
positive recommendation from them. No rerun authorized.

Compare #64 matched survivor/legal/eligible edit arithmetic and
optimistic mapper ceiling with frozen target separately for each arm.
The absent #65 evidence blocks component-level extrapolation, and
no actual conditional mapper/guard outcome exists.
All available models have prior training-fold exposure; the fixed 12
validation songs have repeatedly informed selection. LOSO calibration
is not independent selection. Keep stable production while the separate
#73 decision records final disposition.

See [protocol](V43_DEVELOPMENT_PROTOCOL.md), [scorer](V43_SCORING.md) and
[ADR 0041](adr/0041-v43-aggregate-evidence-audit.md).
