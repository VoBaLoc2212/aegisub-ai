# WL09 â€” CHECK, missed errors and manual correction workload (#184)

Status: **protocol registered before WL06; actual measurements unavailable**.
Pure local helper `aegisub_ai.v2.wl09_workload` rules digest:
`192a8c021553299a9204a4f2314588c5df71377bb21aed27255bf2b2b956d91e`.
This protocol neither authorizes real feedback collection nor claims model gain.

## Independent adjudication and coverage

Use the fixed WL02 annotation cohort and WL07 reference-blind prediction adapter
and matching (forced monotonic exact normalized text LCS, then unique equal
canonical character intervals/text/rest). Prediction identity never derives from
reference timing. All registered recording attempts count; invalid, failed,
missing, cancelled and timed-out attempts have no valid predictions, and their
reference misses remain separate.

Each valid predicted line and unit receives **correct, error or unknown**.
A matched unit is correct if both endpoints are within inclusive Â±10 cs
(100 ms); one tick outside is error. A line is erroneous if either endpoint
misses, if a matched unit misses or a reference/predicted unit is unmatched.
A line containing an ambiguity is unknown if no definite line endpoint
miss establishes error. An unmatched line with no normalized text counterpart
is an error; a potentially repeated/ambiguous counterpart is unknown.
Do not match by nearest time or treat ambiguous/missing adjudication as correct.
The severe threshold is fixed from KA09: line joint100 miss, missing reference
units, or strictly more than half predicted units missing joint100; definitely
unmatched predicted lines are severe. Unknown severe status remains explicit.
This is disagreement with the supported ASS annotation, not actual vocal onset
truth or an owner-confirmed error. Report all reference misses outside predicted
metrics, including missing entire lines, splits and merges, separately from
predicted errors. Unsupported evidence remains unknown.

## Predicted and judged denominators

- CHECK = flagged valid predicted lines / all valid predicted lines; absent
  or unknown review state is counted separately and blocks gate.
- Precision = erroneous flagged judged lines / all judged flagged lines.
  Recall = erroneous flagged judged lines / all judged erroneous lines.
  Coverage = judged valid predicted lines / all valid predicted lines.
  A known erroneous line with an unavailable flag contributes to the recall
  denominator but not to the numerator; unknown flag coverage must be disclosed.
- Unchecked misses = erroneous judged units on unflagged valid predicted
  lines / all judged units on unflagged valid predicted lines. Also report
  total unflagged units and judged coverage; unknown review flags/units are
  not adjudicated as safe. Each arm uses its own predicted denominators.
- Absolute workload = flagged predicted line count, count of all units on
  flagged lines, union of flagged line intervals in integer centiseconds
  (each recording separately, then sum recordings), severe unchecked count,
  absolute unchecked misses and reference missed lines/units. Unknown flag
  lines and units, unknown severe lines, failed attempts and extras cannot
  disappear through reporting a favorable ratio. Zero denominator is null.
- Pool counts across the same registered recordings, not averages of ratios.
  Preserve per-family results locally for paired comparisons and expose only
  aggregate counts publicly. Source details and raw labels remain private.

Require no increase in any absolute workload/miss measure or CHECK/unchecked
miss rate with full flag/judgment coverage and nonzero applicable support;
missing or failed attempts block the workload gate. Lower CHECK alone cannot
pass, especially hiding all flags. Equal counts can establish nonregression
only, not meaningful improvement. Timing, integrity, family harm, resources,
rollback and actual-effort gates remain independent under #177. No release
recommendation follows from this helper alone.

## Owner pilot â€” proposed, not enrolled

WL17 requires separate explicit approval, eligible recorded families,
session/retention budget and withdrawal rules before any collection. Arrange
matched pairs of comparable recordings and equivalent review scopes before the
session. Use a predeclared alternating/counterbalanced stable/candidate order
across pairs to reduce learning/fatigue, preserve same instructions, time
budget and manual UI, and keep untouched initial timeline. Do not expose
candidate performance or reference judgment until task completion.
Collect only explicitly confirmed, scoped correction events (line/unit
boundary move, deliberate rest insertion/removal, split/merge, textual
correction separately); deduplicate repeated saves and count only committed
operations confirmed by owner, not navigation, preview, repeated save,
CHECK deletion, canceled operations or automatic suggestions. Record time
spent on review/editing separately from idle/waiting/navigation, and
report missing session/judgment coverage. Compare paired operation counts
and review time with both arms' actual scope/support; no proxy metric
substitutes for measured effort. Owner adjudication classes: timing
correction, intentional style, valid unchanged, uncertain, skipped.
Pause, withdrawal and deletion preserve the original saved timeline and
invalidate pending contribution. Save/Generate/Export are not consent.
No external transfer, active project modification or trained feedback.
One owner cannot demonstrate community generalization. Hand off measured
effort (if collected) and confirmed label scope to WL17/WL21, not training
approval. No actual owner session, operation, time, label or consent has
been recorded here.

## Verification

Five synthetic tests cover overlapping flagged duration union, known/unknown,
all flags hidden, split/merge, denominator changes, missing/failed/zero
support, conservation and exact 100 ms thresholds with WL07 matching.
Run after WL07 integration: `python -B -m unittest tests.test_wl09_workload -v`
within guarded isolated workspace. Initial focused run used the isolated WL07
scorer path, not a modified main checkout. All results are synthetic; real
baseline CHECK/workload analysis remains pending WL06 saved output.
