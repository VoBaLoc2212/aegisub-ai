# V4 boundary audit: frozen validation sensitivity (P2.1, Workstream B)

## Scope and provenance

Issue #42 audits annotation proxies and coverage diagnostics before
changing phrase segmentation or training a model. Workstream B is
independent of the training-only label manifest in Workstream A. It
consumes only the authorized, fixed pre-refinement prediction and
reference windows from #37/#38 on the original 12 **validation** songs.

The two Phase 0 aggregate JSON receipts must exactly match the SHA-256
values published in [the Phase 0 report](V4_PHASE0_DIAGNOSTIC_REPORT.md).
The input reader checks the schema, arm, validation partition, no
held-out test score and no serving change. It reads the local private
JSON and projects only song/phrase keys, centisecond windows and the
reference character counts available in the first oracle configuration.
It never accesses candidate text, raw/reference lyrics, trace contents,
audio or feature arrays. The projected windows, identities and known
character counts must be identical for Control100 and Expanded108.
If not, the run stops without outputs. It is impossible to reconstruct
the missing windows from aggregate totals; no synthetic reconstruction
or inference is allowed.

The original coverage must reproduce exactly:

| Base denominator/category | Expected |
| --- | ---: |
| Reference windows | 363 |
| Prediction windows | 507 |
| Matched references | 131 |
| Uncovered references | 2 |
| Split references | 92 |
| Merged references | 21 |
| Ambiguous references | 117 |
| Predictions with zero overlap | 10 |
| Predictions outside one-to-one components | 376 |
| Matched characters / whole reference characters | 3773 / 11786 |

The 376 outside one-to-one predictions are **not** 376 omissions.
Only 10 predictions have no reference overlap at all.

## Prespecified variants

| Name | Inclusive qualifying edge rule |
| --- | --- |
| B0 | Positive intersection of half-open intervals (>= 1 cs) |
| B1 | Intersection >= 2 cs (20 ms) |
| B2 | Intersection >= 5 cs (50 ms) |
| B3 | Intersection >= 10 cs (100 ms) |
| B4_025 | Positive intersection and temporal IoU >= 1/4 |
| B4_050 | Positive intersection and temporal IoU >= 1/2 |
| B4_075 | Positive intersection and temporal IoU >= 3/4 |
| B5 | Positive intersection, unique assignment |

Time is integer centiseconds (1 cs = 10 ms), with no additional
rounding. Intersection of half-open intervals is
max(0, min(end)-max(start)); IoU divides intersection by total union
duration. Fraction arithmetic ensures exact inclusive comparisons and
objective costs. Touching endpoints alone never qualify.

For B0–B4 retain every qualifying edge. Connected components use the
exact #37 reference categories: one-to-one matched, no edge uncovered,
one reference with multiple predictions split, multiple references
with one prediction merged, and multiple on both sides ambiguous.
B0 explicitly compares every reference category and unmatched prediction
with the original implementation. The component-size histogram includes
isolated references (1:0) and isolated predictions (0:1). Category counts
are reference counts, not component counts. A one-centisecond bridge can
join multiple phrases into ambiguity; removing it does not prove
acoustic segmentation improved.

B5 is a separate one-to-one assignment, never represented as the graph
categories. A unit-capacity min-cost flow per song first maximizes
cardinality (augment until no path), then maximizes the exact sum of
IoUs (minimize negative IoU cost). Bellman-Ford residual paths account
for previous choices and can reroute them, unlike greedy matching.
Stable sorted IDs and edge order with the first equal-cost predecessor
retained define deterministic ties. No lyric similarity enters matching.
Report unmatched counts on both sides, true zero overlaps and unmatched
despite positive overlap, IoU distribution, and B0 category transitions
to assigned/unassigned.

All variants are mandatory. Do not select a higher-looking match rate
or change the rules after inspecting results.

## Additional diagnostics

Each graph variant reports:

- Reference categories and reconciled totals; component-size histogram,
  qualifying-edge count, and predictions outside one-to-one components.
- True zero-overlap counts (persistent from B0) versus rows that become
  uncovered or isolated only under stricter edge rules.
- A complete B0-to-variant reference transition matrix.
- Short-reference sensitivity with fixed duration bins: <=200 ms,
  201–500 ms, 501–1000 ms, >1000 ms. Counts and denominators are reported,
  rather than a conclusion based on the smallest bin.
- Per-song aggregate transitions and matched-count changes, without
  source identities; aggregated change distribution and number of
  songs with increased, unchanged or decreased matching.
- Character coverage when every selected reference has an authorized
  count. Phase 0 stores character counts only for its 131 one-to-one
  matches; if a variant newly matches an unknown-count reference, its
  full matched-character numerator and ratio are unavailable (JSON
  null), not zero, guessed, or reconstructed from text. The separate
  known-count subset and its character count are available as partial
  evidence. Whole-reference denominator remains 11,786.

Independently match start events and end events at +/-50 and +/-100 ms
inclusive. Optimize cardinality, then minimize total absolute timestamp
error via the same exact assignment algorithm. Starts and ends do not
have to select the same phrase pair. Match only within the same song.
Every reference endpoint and predicted endpoint contributes to the
denominators, including simultaneous endpoints with distinct IDs.
Report TP, FP = prediction count - TP, FN = reference count - TP,
precision = TP/predictions, recall = TP/references, and
F1 = 2TP/(references+predictions). A zero denominator is undefined (JSON
null); a defined zero numerator is zero. Signed error = predicted -
reference (negative means early), in milliseconds. Signed and absolute
distributions use count, min, median, p90, p95, max, mean. Quantiles are
nearest rank (ceil(p*n)); median averages the two central values when
needed. Empty distributions have null statistics. B5 IoU distributions
are fractions, not percentages.

## Reproduction (actual audit only after approval)

From the authorized workspace, on the local CPU:

~~~powershell
.\workspace.bat -- -m unittest discover -s tests -p test_v4_boundary_sensitivity.py
.\workspace.bat -- -m aegisub_ai.lyrics.v4_boundary_sensitivity --split validation
~~~

The command refuses an existing destination and checks both source
receipts/projections again after analysis before writing any result.
Files under outputs/training-v4/phase2-boundary-audit/sensitivity:

- aggregate.json: combined cross-song counts, transitions, distributions,
  availability flags and aggregate SHA receipts; no song/phrase IDs or
  individual timestamps.
- per-song.json: anonymous ordinal per-song aggregate summaries, local
  only.
- per-song-transitions.csv: anonymous per-song category transitions
  (B0–B4 and B5 assignment), local only.
- private-input-receipt.json: hashes for both aggregate and private
  inputs, local only.

No historical output is rewritten. No training-manifest record includes
these validation windows; no held-out test, fitting, inference, model
loading, deployment or Studio changes occur. The work is an annotation/
measurement audit, not an acoustic onset accuracy evaluation.

## Decision criteria and limitations

If split/merge/ambiguous counts move materially at short-overlap
thresholds, measurement conventions may explain much apparent
fragmentation and annotation auditing should take precedence over a
model change. Persistent split/merge patterns plus credible independent
training label audit may motivate #43; positive matching count alone
does not prove better segmentation. True uncovered references are a
separate group; #44 requires independent evidence of missed sung
phrases, not stricter-threshold losses or assignment competition.
Neither annotation display timing nor karaoke timing alone proves
acoustic correctness. Report unresolved findings and do not train
either intervention as part of #42.
