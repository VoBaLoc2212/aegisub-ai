# V4.3 final aggregate decision (#73)

## Scope

This is the final registered roadmap #60 comparison after #72. It
examines only compiled-in approved public or aggregate/ledger receipts,
never private traces, individual predictions, checkpoints, audio, lyrics,
feature arrays, raw labels or frozen-test data. No inference, training,
promotion, release or production change. No missing evidence is
reconstructed and no failed interventions are combined.

The final input allowlist pins the original #47 decision aggregate and
original generated Markdown (hash only), corrected public Markdown,
historical #43 aggregate, #63 historical scorer aggregate, both #64
aggregate arms, #68 endpoint aggregate, #69 fixed-pair aggregate, #72
audit aggregate and its own source/input receipt files, and #62
registration/protocol and all prior stage ledger receipts. The original
generated report is hash-verified, never parsed; the corrected public
copy is separately hashed and its exact original-report declaration
confirmed. Historical underlying aggregate receipt links are reconciled
against the registered protocol and completed #72 audit.

The #72 receipt file digests must equal the completed audit ledger, and
its own measured source files must still match their exact source hashes.
The audit's input index and each registered stage's final disposition,
artifact and ledger-chain receipts are checked. The registered
validation and frozen-test snapshot digest metadata, 108 verified train
pairs/104 groups and original 12+12 identities are preserved. This
verifies declared approved aggregate and source evidence, **not**
independent rehashing of opaque underlying model, raw/private, media
or cache receipts. #72 already audited 121 exact source entries and
zero unresolved; #73 does not reopen those opaque inputs.

## Final decision rule

Reproduce the 52 historical actual rows and 12 excluded oracle-only
rows from #47 and #63. Confirm 11 distinct exact five-metric quality
vectors. Recompute the four #68 endpoint attribution rows (including
shared B0) against stable original validation counts using
`v43_scoring.score_counts`; independently verify #72 and #68 score
and pooled paired effects, and confirm 56 combined actual rows and
14 distinct exact five-metric vectors. Equal vectors do not imply
identical predictions or independent trials. Keep Control100 and
Expanded108 distinct; no pooled model quality number.

Use all five exact non-regression gates and at least one prespecified
meaningful gain. Confirm the unchanged production evaluator agrees.
Fixed reference totals are 11,786 characters, 5,920 units and 363
phrases; 507 actual predicted lines for fixed-window trials. Real
predicted line counts and real unchecked denominators are retained
where they change. Workload requires no increase in absolute CHECK,
review units and union flagged duration relative to all applicable
controls. Missing required workload evidence or undefined ratios
block review; no imputation. All required branch-specific gates must
also pass. The selector independently recomputes a supplied complete
score before treating a row as qualifying and requires an explicit
complete branch-gate set and receipt status.

Historical actual rows, diagnostic oracles, shared comparator B0 and
#68 attribution-only B1/B2/B3 are **not** new actual-candidate-stage
rows. #71 conditional guarded endpoint candidates were never measured.
For transparency compute prespecified #71 quality/boundary/resource
targets on #68 attribution rows descriptively, with missing guard
support and guarded same-mode control blocking eligibility. #64
reconciliation is an oracle-only feasibility diagnostic, not measured
rewrite safety.

Among fully eligible, actually measured registered interventions only,
use the frozen #62 tie order: fewest character errors; lower absolute
CHECK; higher joint hit count; lower severe unchecked count; lower
exact unchecked miss ratio; smaller fixed row identifier. Recommend
at most one for **separate owner review only**, never automatically
score regression. If no qualifying row, retain Singing V3 + Timing V2.
The actual roadmap #60 evidence and #72 decision have zero qualifying
candidates; any unexpected contradiction stops for separate review.

## Dispositions and uncertainty

Preserve explicit status for every #61–#73 task. #65 blocked after
historical writer-schema mismatch, no persisted usable aggregate; an
in-memory outcome access cannot be ruled out. No retry; corrected
source tested synthetically only. #66/#67 deferred: optimistic
one-edit mapper ceilings miss both targets and component prerequisite
is blocked. #70/#71 deferred: neither prespecified guard supported.
#44 remains deferred absent independent missed-vocal evidence; #46
remains deferred with protected 108-pair training pool and no new
verified mapping.

The #69 auxiliary strata use different IoU/duration/neighbor-gap bins
from the registered protocol as documented by #72; classify those
stratified findings as exploratory only. Combined fixed-pair/rematched
comparisons and frozen guard thresholds remain descriptive. ASS timing
agreement does not establish acoustic truth or missed vocals.

Paired macro, better/same/worse/undefined, recording-group bootstrap
and leave-one-group-out summaries are carried from approved #68
aggregate evidence; pooled counts and conservation independently
checked, no resampling of private rows. Historical paired uncertainty
is N/A. The 12 development validation songs have repeated exposure;
no fresh independent generalization or regression claim follows.

## Reproduction

After #72 completed and before parsing any outcome, prepare the fresh
final-stage receipt:

~~~powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v43_final_decision prepare --protocol-sha256 <registered-hash> --commit <actual-base-git-sha>
~~~

Preparation rehashes only the compiled-in approved paths and verifies
#72 source-manifest metadata. Register the returned source/input digest
in #62 stage `73-decision` attempt-start, and then run:

~~~powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v43_final_decision run --protocol-sha256 <registered-hash>
~~~

Run requires the open matching immutable ledger and unchanged receipts.
Fresh private output
`outputs/training-v4/phase4-v43-final-decision/attempt-01/` contains
canonical source/input receipts, aggregate JSON only and a complete
English decision Markdown report. No private individual result is
opened or exported. Missing/mismatched receipts fail closed; no
unregistered path, alternate split, retry, or inferred candidate.
Synthetic tests cover exact equality, float conflict, changing output
denominators, absolute workload, missing receipts, ledger chain,
oracle/comparator false positives, one failed gate, no-winner and the
deterministic tie rule. See [ADR 0042](adr/0042-v43-final-retain-stable.md).
