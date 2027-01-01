# V4.3 development protocol and attempt register (Issue #62)

## Scope and prior exposure

Roadmap #60 follows the #47 result: no eligible intervention across 52
full-validation rows (11 distinct five-metric vectors), and 12 separate
oracle diagnostics. The serving comparator remains Singing V3 + Timing V2.
No corpus expansion, source scan, new ASR training, frozen-test feature
access/inference/scoring, release or deployment is permitted. #44 and #46
remain deferred. Preserve the 108 train pairs / 104 recording-family groups,
original 12 validation and 12 frozen test identities. Eight owner-confirmed
associations are already in the 108 pool; the three duplicate exclusions
and all other unmatched source files remain excluded.

Register the machine-readable protocol **before any new validation outcome
is collected**. Issue #61 may independently repair historical public report
receipts; it needs no inference. All actual outcomes under #60 are repeated
development comparisons on the same previously used 12 songs, hence
exploratory, not independent generalization estimates. Control100 and
Expanded108 checkpoints have trained on their original verified train
groups. The #43 endpoint classifier is already fit on the 107 timed train
pairs, and its training loss is not held-out evidence. The historical
Singing V3 CHECK model and F0 per-mode leave-one-song-out (#40/#41)
calibrations use validation labels. Leaving one song out of its own fit
is not independence from repeated model/policy selection.

The protocol verifies only pinned existing dataset identity/feature index
metadata and prior aggregate/protocol receipts. Raw ASS, waveform, lyric
labels, feature arrays, model weights, traces and test artifacts are not
opened by registration; no outside paths are traversed. A pinned model
hash in the registration is **historical metadata**, not evidence of a
new weight-file hash check. Actual measurement runners must separately
verify allowed validation inputs and candidate model weights. Verify
historical full baseline and comparison-source parity before any new
alternative is interpreted.

## Deterministic training-only folds

Five recording-family-grouped folds, seed 931. Sort groups by decreasing
pair count, then ascending SHA-256 of UTF-8 seed + NUL + group key, with
group key as final deterministic fallback. Assign each complete group to
the fold with the least current pair count, then least group count, then
lowest fold index. A group never crosses folds; duplicate identity/audio
or train/heldout group collisions fail closed. Within a group sort pair
IDs stably. The fold manifest contains train IDs and metadata only;
validation and frozen test have separate count/digest receipts outside
all folds. The recognition-only pair may belong to a fold for bookkeeping
but **never supplies timing/boundary targets**.

These folds permit prospective training-only parameter evidence where a
genuinely independent estimate is possible (e.g., a future fresh small
auxiliary fit that excludes the held-out training group). Existing
checkpoints already saw these groups: evaluating them on such a fold is
in-sample, not an unbiased out-of-fold accuracy estimate. In this protocol
all engineering parameters below are fixed without new model fitting.
No fold outcome or 12-song validation score is used to tune thresholds.
If valid independent evidence cannot be obtained, mark exploratory or
defer rather than fit another ASR model or widen a validation sweep.

## Frozen shared comparison and review contract (#63)

| Required raw count | Stable comparator |
|---|---:|
| Character edits / reference characters | 1,978 / 11,786 |
| CHECK / predicted lines | 158 / 507 |
| Joint ±100 ms hits / reference units | 4,361 / 5,920 |
| Joint ±50 ms hits | 3,892 |
| Severe unchecked lines | 18 |
| Unchecked misses / unchecked predicted units | 877 / 4,431 |
| Review units / total output units | 1,635 / 6,066 |
| Reference phrases | 363 |

Reference totals (11,786 characters, 5,920 units, 363 phrases) cannot
change; fixed-window comparisons retain 507 predicted lines, and a
candidate's own positive/unchecked denominators are used. Preserve all
five exact-ratio nonregression checks and at least one meaningful gain:
CER down ≥0.10 percentage points, CHECK down ≥1 point, joint up ≥0.20
points, or at least two fewer severe unchecked lines. Verify agreement
with the existing evaluator; float or impossible-count conflict blocks.
Branch-specific stricter gates below cannot be waived.

Report raw CHECK count, rate, per song and per recording minute, review
units, unique flagged duration (union of final flagged intervals in each
song, integer centiseconds), severe unchecked, reason frequencies and
actual output units. Flagged duration is not measured editing time.
For rewrites cross-tab the actual changed lines versus both stable final
CHECK and same-mode legacy R0 CHECK; keep the hard
`V4_RECOGNITION_CHANGE` reason, mandatory flag behavior and before/after
CHECK calibration explicit. Do not alter or omit a hard reason to make
a score look better. Absolute CHECK, review units and flagged duration
must not increase versus the applicable same-mode and stable controls
for a candidate to advance to review; missing required burden evidence
blocks advancement. Undefined ratios or unavailable historical fields are
N/A, not zero. Oracle rows, comparators and actual intervention rows remain
separate; no pooling Control100 with Expanded108.

Report paired macro song deltas, better/same/worse counts and fixed-seed
931 paired recording-group resampling (2,000 whole-group bootstrap
replicates, recompute numerator/denominator sums in each replicate;
percentile 2.5/97.5 interval) and leave-one-group-out sensitivity where
approved per-group aggregates permit. This descriptive uncertainty is not
an independent test; no bootstrapping individual letters. Missing paired
evidence means uncertainty N/A, not assumed stability. Bin counts <5
are sparse and insufficient for generalization.

## B · Romaji rewrite feasibility (#64–#67)

The only candidate set is original **E2/F0**: prefix beam width 5,
complete return N=3, token top-k 5, insertion penalty .25, existing
all-greedy agreement exit; F0 length interval .70–1.12 inclusive,
edit ceiling .45, per-view delta floor -.025; all other historical
generation, timing, confidence, recovery, normalization and source
attribution behavior unchanged. No F1b relaxed-length choice, R1/R2
reranking, lower threshold or new hypothesis generation. Immutable
candidate order; no reference-derived feature enters the mapper, ranker
or recognizer.

| Existing downstream mode | Locked setting |
|---|---|
| Selected none (parity only) | Control config 2 radius 3, Expanded config 1 radius 2 |
| Sparse active diagnostic | Config 3: radius 2, mean delta .06, min view .005, Viterbi .36, edit .30, flag-only |
| Aligned active diagnostic | Config 6: radius 2, mean delta .10, min view .02, Viterbi .42, edit .35, flag-only |

R0 means original first eligible candidate; keep historical F0
per-mode LOSO calibration fits on the other eleven validation songs and
threshold .32, unchanged across mapping variants; original V3 locked
calibrator remains unchanged. Selected-none rows only establish parity.

#64 reconciles all 507 live phrases per arm, original 131 matched
phrases, 3,773 reference characters, 92 erroneous incumbents and 482
incumbent edits per arm. Required surviving/union-legal/sparse-failure
counts 1,395/285/1,111 (Control), 1,416/309/1,107 (Expanded); sparse
legal minima 475/475, E2/F0 surviving minima 393/390, eligible minima
482/482, R0 ordering gap zero. Record first verifiable rejection and
independent flags; account for exact legal alternatives 2/3. Score
opportunity only on fixed 1:1 matches, including incumbent fallback.
For equal oracle edit minimum prefer incumbent, then immutable generation
rank, then normalized candidate string. Never sum overlapping
counterfactual gains.

#65 freezes the baseline positive-overlap connected-component graph
before text scoring. Disjoint one-to-one, one-to-many, many-to-one,
many-to-many, uncovered refs and isolated predictions; deterministic
temporal order start/end/local stable ID, no reference-derived decoding.
Keep unknown character counts unavailable. Distinguish component edit sums
from independently computed whole-song edits and maintain historical 1:1
oracle. No inference in #65; missing private evidence may block comparison.

#66 is conditional on #64 showing actual recoverable legal-mapping
failures compatible with **one** preregistered mapper definition.
Legacy success always remains unchanged; only attempt a failed mapping if
the root cause and inference evidence justify this bounded local rescue.

- Exactly one contiguous local edit neighborhood: at most **one**
  normalized character Levenshtein edit (insertion, deletion or
  substitution), one inserted/deleted character at most; added characters
  / original whole-phrase normalized character count ≤1/5, inclusive.
- At most two contiguous original units affected and at most three
  replacement units. No moved units outside the neighborhood.
- One deterministic unique valid mapping per surviving E2/F0 candidate;
  no new candidate text, valid Romaji units, exact normalized candidate
  reconstruction, positive ordered integer-centisecond units ≥8 cs
  in the affected interval, same fixed phrase bounds and duration.
- Require available valid CTC timing spans and inference-side
  independent-view evidence. Equal-cost distinct valid mapping,
  missing/conflicting evidence, short/infeasible interval, invalid
  karaoke or neighbor overlap → incumbent/legacy fallback. Recovered
  lines and unsupported cases are never rescued. No test, new fitting,
  calibration or policy sweep in #66.

If #64 finds no enough supported opportunity or #65 paired cohort inputs
cannot support safety assessment, defer #66/#67 rather than changing
these limits after looking at results.

#67 measures one fixed legacy-vs-mapper contrast per mode per arm (12
actual rows including none parity). Freeze E2/F0 list, R0 order,
confidence threshold, timing, fallback and per-mode calibration. Compare
same-mode R0 and stable separately; no added correct-incumbent harm or
invalid timings, positive actual paired applied gain and all quality,
workload and branch gates. Research target: ≥25% of each 82/85 legal-gap
edits recovered, legal minima ≤454/453 respectively. A higher legal
ceiling with no applied gain remains a negative finding; no guard
weakening or alternate mapper sweep.

## C · Endpoint refinement (#68–#71)

Reuse the exact already trained #43 boundary scorer and locked Singing V3
recognizer/Timing V2. No retraining, split/merge, gap recovery, alternative
recognition settings or reference-based inference. Original local endpoint
policy searches ±30 cs on 2 cs grid, score ≥.60, candidate-current score
gain ≥.15; minimum changed word 8 cs, phrase 20 cs; ordered in-audio
positive timing, no overlap, protected recovered lines, fallback to
incumbent. Original ties: closest to incumbent, then earlier frame.

| #68 comparator | Endpoint input changes |
|---|---|
| B0 | No boundary changes |
| B1 | Start only; leave original end input unchanged |
| B2 | End only; leave original start input unchanged |
| B3 | Original start + end policy, same operation order |

Require exact #43 B0 and B3 final counts and corresponding endpoint events
before interpreting B1/B2. B3 historical 1,934 errors, 161/507 CHECK,
4,355/5,920 joint100, 3,883 joint50, 17 severe unchecked, 865/4,393
unchecked misses; 48 starts/163 ends proposed. B0 start50/start100/
end50/end100 event TP 206/271/87/152; B3 211/273/102/172. Independently
match starts/ends one-to-one within inclusive ±50/100 ms. Present both
single side effects plus interaction B3−B1−B2+B0 for integer errors,
CHECK and joint counts. Distinguish proposal, accepted input, fallback,
and post-recognition movements.

#69 uses historical baseline B5 maximum-cardinality/maximum-IoU
assignments frozen before comparing any text, persistent prediction
identities, and independently rematched variants. Baseline B5 has
349 assignments and 14 unmatched refs (2 zero-overlap). Report untrackable
pairs without imputation. Fixed strata: baseline IoU <.25, [.25,.50),
[.50,.75), ≥.75; reference duration ≤500 ms, 501–1000, 1001–3000,
>3000 ms; baseline B0 connected-component class and adjacent gap
(overlap, touching, 1–8, 9–45, >45 cs). Signed error = predicted
minus reference, median/mean/nearest-rank p90/p95 and counts strictly
above 500/1000/2000 ms absolute error. Report assignment churn and
event TP/FP/FN, F1 separately; matching changes are not acoustic truth.
No new inference in #69. If fixed identities are incomplete, block the
paired claim and do not invent an omitted-vocal conclusion (#44).

#70/71 are conditional on #68 isolating an end benefit and #69
providing relevant fixed-pair failure evidence. Two independently frozen
one-variable guards, each against **the same B2**. These are fixed
engineering constraints, not optimized numbers.

| ID | Only extra guard vs B2 |
|---|---|
| EP-B4 | Confidence margin: chosen feasible score minus max(incumbent score, second-best distinct feasible grid score) ≥.05 inclusive. If best feasible score is tied, margin is zero: abstain. Missing evidence abstains. All original B2 floors remain. |
| EP-B5 | Absolute selected displacement ≤16 cs inclusive. Reject the original B2 proposal rather than clipping or choosing another frame. Original B2 confidence floors and deterministic feasible-grid tie order unchanged; no extra confidence relaxation. |

Each guard is individually implemented and measured at most once if
supported; no combined B4+B5 setting, alternate radius or threshold
sweep. Opposite input boundary, unaffected units, no-overlap and
duration invariant must hold; fallback when invalid after recognition.
The guards cannot modify CHECK or other stages. Defer a guard for which
the preceding analysis does not establish relevant failure evidence.

#71 research target errors ≤1,948/11,786, CHECK ≤158/507, joint100
≥4,361/5,920, severe unchecked ≤18, unchecked rate ≤877/4,431.
Proposed review candidate additionally needs end-100 F1 ≥.39, zero
invalid final songs, stage ratio ≤1.5, all existing #43 event-F1
nonregression/fragmentation/true-uncovered/B5-assignment/meaningful
boundary checks, all #60 exact quality and workload checks. Report
fixed-pair p90/p95, every worsened tail and uncertainty. These research
targets do not replace the exact general eligibility gate.

## Allowed stages, attempt budget and resources

The machine-readable register fixes stage keys, row identities,
dependency conditions and explicit maximum attempts. No other real
comparison can be introduced in this protocol.

| Stage key(s) | Evidence and maximum initial validation replay |
|---|---|
| `61-evidence` | Historical aggregate/document repair, 0 |
| `63-scorer` | Synthetic + historical aggregate, 0 |
| `64-control`, `64-expanded` | Existing private E2/F0 trace first; optional exactly one cached-feature diagnostic/parity replay each only if incomplete evidence, 2 |
| `65-coverage` | Offline approved component input; no new replay, 0 |
| `66-mapper` | One synthetic mapper if evidence supports, 0 |
| `67-control`, `67-expanded` | One frozen comparison each, 2 conditional |
| `68-endpoint` | B0/B1/B2/B3 single paired comparison, 1 |
| `69-fixed-tails` | Offline paired/rematched audit, 0 |
| `70-guards` | Synthetic frozen EP-B4/B5 if supported, 0 |
| `71-EP-B4`, `71-EP-B5` | One guard each against verified B0/B2; reuse exact controls or replay only within registered stage, 2 conditional |
| `72-audit`, `73-decision` | Aggregate-only, 0 |

At most 7 validation-replay stages, 28 registered replay rows (including
diagnostics and possible duplicate controls), one initial attempt each.
A single technical failure retry per replay stage is allowed **only**
when no usable outcome was accessed, same immutable input receipts and
policies, and a documented technical fix. Maximum 14 validation attempt
records, not 14 outcome-driven experiments. Preserve and log incomplete
first attempt; any usable outcomes, safety failure, negative score,
missing independent evidence or stopped stage disallows a score-driven
retry. Offline stages have no validation rerun budget. Every row needs
measured, rejected, failed, blocked or deferred disposition. No selection
from unregistered alternatives.

Hardware: same local RTX 3070 (8 GiB) staged CUDA, >=4 GiB free GPU
memory, max 4 GiB peak allocated Torch GPU memory, >=15 GiB free workspace
disk, one GPU experiment at a time with ComputeLock. Each validation replay
timeout max 3,600 seconds. Record actual environment, elapsed time and
memory; stop on resource or identity mismatch. Rewrite times use
same cached-acoustic V4-stage scope: one warm-up + three synchronized
timed workloads, median/p95, common acoustic extraction once, excluding
common V3 preparation, disk/serialization and offline oracle. Max 2x
same-mode comparator median V4-stage time. Endpoint stage uses #43
one measured synchronized full workload (no extra model warm-up):
intervention + shared endpoint prediction + locked recognizer,
excluding common I/O/recovery and offline scoring; reuse identical
no-change result. Max 1.5x stage ratio for proposed guarded candidate.
Single measured endpoint workload is descriptive. Record warm-up policy
with both controls; do not compare dissimilar scope/hardware.

## Registration, immutable attempt ledger and amendments

Run only inside the approved workspace:

~~~powershell
.\workspace.bat -- -m unittest discover -s tests -p test_v43_protocol.py -v
.\workspace.bat -- -m aegisub_ai.lyrics.v43_protocol register
.\workspace.bat -- -m aegisub_ai.lyrics.v43_protocol verify --protocol-sha256 <registered-sha256>
~~~

The default fresh destination is `outputs/training-v4/phase4-v43-protocol/run1`.
An alternative unused child path may be supplied via `--out`. It writes
canonical `protocol.json` with the starting commit, actual source SHA,
input receipt and fold digests, fixed policies/limits and aggregate
fold counts. `private-folds.json` contains train identities only,
never publish. `registration-receipt.json` binds both hashes. Publish
the protocol SHA before any new outcome. Verification needs the
externally recorded protocol SHA, not merely trusting a mutable local
receipt, and recomputes exact group membership, current metadata input
hashes and fixed decision rules. Only pure LF/CRLF source conversion
is accepted. A changed protocol, stale receipt or duplicate group fails
closed. Actual source/model/cache evidence is checked in measurement
runners, not opened during metadata registration.

Before starting a stage write an exclusive immutable attempt record:

~~~powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v43_protocol attempt-start --protocol-sha256 <registered-sha256> --stage 68-endpoint --source-receipt-sha256 <implementation-source-manifest-sha256> --input-receipt-sha256 <immutable-stage-input-manifest-sha256> --reason 'Planned B0-B3 comparison'
~~~

Source receipt should hash a stage-specific manifest of actual source
files and commit before execution; input receipt must hash a manifest
binding allowed exact historic and local input artifacts. Keep those
manifests private. For result finalization:

~~~powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v43_protocol attempt-finish --protocol-sha256 <registered-sha256> --stage 68-endpoint --attempt 1 --status complete --usable-outcome-accessed yes --artifact-sha256 <aggregate-sha256> --reason 'All registered rows recorded'
~~~

For technical failure indicate explicitly whether **any usable outcome
was accessed**, retain the artifact if one exists, and record a reason.
Only a technical failure with `--usable-outcome-accessed no` and unchanged
input manifest permits the one replay retry. Source SHA may change for
a documented technical correction only. Append-only start/result files
bind the preceding event hash; never overwrite. For a conditionally
unsupported stage record the explicit no-attempt disposition:

~~~powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v43_protocol defer --protocol-sha256 <registered-sha256> --stage 71-EP-B5 --status deferred --reason 'Preceding paired evidence did not support this guard'
~~~

For #61 already independently completed before registration, a historical
receipt-only ledger record may document the prior action; it never adds
inference budget. Do not mark a prior measurement as newly preregistered.

**Prospective amendment rules:** the base verifier rejects all numeric
or row mutations. If a necessary conditional mapper/guard design change
is justified solely by a synthetic feasibility constraint or valid
independent grouped-train-only evidence, a separately versioned
amendment receipt and explicit owner-reviewed PR are required **before
the affected stage's first attempt/outcome**. At most one such prospective
amendment per conditional policy, bind base protocol hash, affected
single setting, exact changed value, evidence/rationale and unchanged
row count, denominators, other policies and safety gates. Publish its new
hash and reviewed verifier before execution; no amendment is supported
by this base ledger until that approval and verification exist.
Observed 12-song development outcomes may establish conditional
deferral, not select new numeric settings or enlarge attempt budgets.
If no genuinely independent justification exists, use the fixed
engineering setting or defer. Never modify the registered base.

## Final decision and evidence

#72 accounts for each registered row, failure, missing input, negative
outcome and deferral; no metric-vector equality claim implies identical
predictions. Only fully qualifying **actual interventions**, never oracle
or comparator rows, enter #73. Deterministic final tie order: fewer
character edits, lower absolute CHECK, higher joint hits, fewer severe
unchecked, lower exact unchecked-miss ratio, then immutable row ID.
Do not pool arms or combine failed interventions. Final decision is
retain-stable or at most one separate-review-only proposal. No automatic
test, production change or release.

See [ADR 0031](adr/0031-v43-prospective-protocol.md). Raw groups,
timings, text, predictions, audio, feature arrays, candidate traces,
checkpoints and private manifests never leave the workspace. Each task
reports its protocol hash, starting code SHA, reproduction command,
required CI, PR link, aggregate results, limitations and disposition.

## Actual registration receipt — 2027-01-01

Metadata-only Workboard job succeeded in 1.1 seconds, including subsequent
verification. No new outcome has been measured. Base Git main
`f8fddb9a69211c1405aeac6e3aa1a3856cc311c3`. Protocol SHA-256:
`e16c469044c11ecf54edbf5671038209185fe2aa739eabeed73eba617923eec6`.
Private fold manifest SHA-256:
`137c53dc1743c30f9ea1168e50a3add26bdc45fe167a38d81597e27a6e3d4f41`.
Registration receipt SHA-256:
`98b1dbe835ee86f51eb973925562c5be010f86a472199890d0bc49d92fe5dc6d`.
Source digest:
`8436ebcf26900e8a3a3ffccb0f5afbb3f06154f46e74eaa75fadb6937c1d258b`.

| Fold | Groups | Pairs | Timing | Recognition-only |
|---|---:|---:|---:|---:|
| 0 | 21 | 22 | 22 | 0 |
| 1 | 21 | 22 | 22 | 0 |
| 2 | 21 | 22 | 22 | 0 |
| 3 | 20 | 21 | 21 | 0 |
| 4 | 21 | 21 | 20 | 1 |
| Total | 104 | 108 | 107 | 1 |

Original validation and frozen test each 12, metadata-only, no model or
feature bytes opened. #61 is recorded retrospectively as historical
receipt-only completion (not prospectively registered evaluation).
All future measured outcomes must use this exact protocol hash and the
append-only attempt ledger. No private fold identities published.
