# V4.3 shared exact-gate and review-workload scorer (#63)

## Scope

The shared scorer accepts already computed integer counts and optional
approved paired per-song evidence. It does not discover or open lyrics,
audio, feature arrays, checkpoints, private traces, or frozen-test
artifacts. It is a development helper, not a production evaluator
change. The frozen [roadmap #60 protocol](V43_DEVELOPMENT_PROTOCOL.md)
is the authority for comparison and branch eligibility.

## Public scoring functions

All functions below are provided by
`aegisub_ai.lyrics.v43_scoring`.

### Actual full-validation quality

`score_counts(base_counts, new_counts, *, fixed_windows=True,
base_workload=None, new_workload=None, stage_admissible=True)`

Required raw integer count fields:

| Field | Definition |
|---|---|
| errors / chars | Whole-song character edit count / fixed reference character count |
| check / lines | Final CHECK flagged predictions / actual predicted lines |
| hit100 / units | Correct text + onset within inclusive 100 ms / fixed reference timing units |
| severe_unchecked | Whole count of severe unchecked predicted lines |
| unchecked_misses / unchecked | Unmatched predicted unchecked units / actual unchecked predicted units |
| reference_lines | Fixed number of reference phrases |
| review_units / output_units | Actual review and total predicted units, optional historical evidence |

Reference denominators must be exactly 11,786 characters, 5,920 timed
units, 363 reference phrases; full fixed-window trials must retain
507 predicted lines. Variable segmentation may change predicted line
and unit counts, but actual denominators must be reported. Do not compare
a percentage based on a different reference cohort. Impossible counts
or inconsistent unit conservation fail; an undefined ratio (zero actual
output denominator) is N/A and blocks eligibility.

The stable count comparator is 1,978/11,786 edits, 158/507 CHECK,
4,361/5,920 joint hits, 18 severe unchecked, 877/4,431 unchecked misses,
1,635 review units and 6,066 actual output units.

The scorer reuses `v4_validation_decision.exact_gates` and cross-checks
the unchanged `v4_eval.eligibility`. Exact mathematical equality at
threshold is inclusive; a binary-float disagreement is explicitly
incomparable and cannot authorize advancement. All five non-regression
gates and one meaningful gain must pass. It preserves the original
meaningful thresholds (CER >=0.10 pp lower, CHECK >=1 pp lower, joint
>=0.20 pp higher, severe unchecked >=2 fewer). No test evaluation or
model selection occurs here.

### Measure/change dictionary

Each metric contains `before` and `after` records with:

- `numerator`, `denominator`, `denominator_field` and `multiplier`:
  actual raw values and conversion (100 for percent; 6,000 for
  centisecond duration to minutes; count has denominator null).
- `value`: numeric rate/count for display, or JSON null/N/A.
- `exact`: unrounded rational number as a string, or null.
- `unit`: change units (percentage points, count, centiseconds,
  lines per song or lines per minute).

A comparison adds `numerator_change`, `denominator_change`,
`value_change`, `exact_change` and `percentage_point_change` for
percentage metrics only. Changes are **after minus before**; the
separate `improvement` reverses direction for smaller-is-better
metrics (positive is improvement). No rounded table value enters a gate.
Unavailable numerator, denominator, or rate is null, not imputed.

The result's `quality` includes exact and legacy gate dictionaries,
conformance and eligibility. `workload.gates` requires no increase in
absolute CHECK, review units or union flagged duration. Any unknown
required workload gate is null and workload eligibility is false.
`candidate_eligible` requires quality, workload, and explicit
`stage_admissible`. For a mapper or ranking branch that needs both
stable and same-mode controls, call the scorer for each comparator
separately and require both plus the additional branch gates. This
helper does not replace the branch's actual gain, correct-line harm,
invalid timings, matching or resource checks.

### Review burden and flagged interval union

`review_workload(songs)` accepts already computed per-song records:

~~~text
{song_id, group_id?, counts, duration_cs?, flagged_intervals?}
~~~

Each `counts` object uses the raw count dictionary above. The song IDs
must be distinct; group ID is needed only for paired uncertainty.
`duration_cs` is the actual recording duration in integer centiseconds.
`flagged_intervals`, when present, is one [start_cs, end_cs] positive
interval per **final** CHECK line. The scorer checks bounds when duration
is available, merges overlapping or touching intervals within the same
song, and sums each song's union separately. Intervals from different
songs never overlap each other. Missing intervals are N/A, not zero;
an explicitly provided empty list with zero CHECK gives zero.

Output contains CHECK count and actual line rate, count per song,
count per recording minute, review/output units, severe unchecked,
total recording duration and unique flagged duration. Flagged duration
is exposed timeline length, **not measured manual editing time**.
All fields are aggregate-safe; row/group IDs are not exported.
`aggregate_workload(counts, song_count=12)` produces only the available
historical evidence, leaving recording duration and interval union N/A.

Provide `review_workload` receipts to `score_counts` as
`base_workload` and `new_workload`. Their CHECK/line/review/output/
severe counts must reconcile exactly with the respective quality counts.
Where known, recording duration must agree between paired controls.

### Paired per-song and recording-group uncertainty

`paired_uncertainty(base_songs, new_songs, *,
expected=REFERENCE_DENOMINATORS, fixed_windows=True)` uses the same
per-song schema, requiring explicit recording-family group IDs and
one-to-one song identity. Per-song and aggregate reference denominators
must match; fixed-window song line counts must match, and the default
full-validation scope contains 12 songs and 507 fixed predictions.
Missing group keys/paired evidence yield N/A; inconsistent complete
evidence raises. The result never publishes IDs or groups.

For each count/rate metric, report full paired comparison, macro song
improvement and better/same/worse/undefined counts. A macro uses only
defined pairs and reports the total/defined denominator. Recording-group
bootstrap uses fixed Python RNG seed 931, exactly 2,000 replicates, whole
group resampling with replacement, preserving all songs in each sampled
group and recomputing paired numerator/denominator sums. The percentile
2.5/97.5 improvement interval uses linear interpolation. If any replicate
is undefined, report interval N/A and number defined, not a selectively
conditioned interval. Missing full-cohort evidence remains N/A in
every replicate. Leave-one-group-out recomputes summed counts and
reports min/max, mean, better/same/worse and undefined; one group has no
LOO comparison. Less than five independent groups is explicitly sparse.
These are descriptive paired sensitivities on reused development songs,
not independent generalization confidence.

For non-whole-song component metrics use
`paired_ratio_uncertainty(base_rows, new_rows, *,
lower_is_better=True, fixed_denominator=True)`, rows
`{song_id, group_id, numerator, denominator}`. The same exact paired
resampling applies; a zero denominator is undefined, and insertions
may produce numerator > denominator. This is a diagnostic ratio, not a
quality/eligibility gate. The explicit `fixed_denominator=False` is only
for metrics with genuine changing prediction denominators.

`paired_song_deltas` produces individual song/group deltas for local
private inspection only; the caller must keep that return inside the
workspace. Public reports use the aggregate helper.

### Actual rewrites and CHECK calibration

`rewrite_crosstabs(rows)` accepts already joined, private per-phrase
records (include all predicted phrases, not just rewrites):

~~~text
{rewritten: bool, stable_final_check: bool,
 same_mode_legacy_final_check: bool,
 pre_calibration_check: bool, post_calibration_check: bool,
 mandatory_before: bool, mandatory_after: bool,
 pre_reasons: [reason_code, ...], post_reasons: [reason_code, ...]}
~~~

Compare **actual changed final text** separately against stable final
CHECK and same-mode legacy R0 final CHECK. Also report actual rewrite
vs pre/post-calibration CHECK, CHECK before/after, mandatory before/after.
Each 2×2 table has true/false cells plus total, known, missing; missing
booleans are not false. Reason frequencies are aggregate code counts
with measured/missing rows. Only uppercase reason codes, never raw text.
For every actual rewrite require the hard
`V4_RECOGNITION_CHANGE` reason before and after calibration and true
mandatory/final CHECK at both stages. Report lost hard reasons,
violations and incomplete evidence; retention rate is N/A with no
rewrites or incomplete data. Missing required cross-tab evidence blocks
candidate review. Do not remove hard reasons to reduce CHECK.

## Historical aggregate reproduction

Only the existing pinned #47 decision aggregate and #43 boundary
aggregate are read by:

~~~powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v43_scoring historical
~~~

The scorer must reproduce 52 actual rows, 12 excluded oracle rows,
11 distinct exact quality vectors and zero prior eligible candidates.
It additionally checks endpoint and split/merge counts against #43.
A fresh output directory
`outputs/training-v4/phase4-v43-scoring/run1/` contains aggregate JSON
and an English example Markdown report. Historical aggregate records
lack per-song/group counts, recording duration, final flagged intervals
and rewrite/calibration cross-tabs; those fields remain N/A. No prior
private artifact is opened to fill them in. The new workload gate
cannot infer safety from unavailable evidence. See
[ADR 0032](adr/0032-v43-shared-exact-scoring.md).
