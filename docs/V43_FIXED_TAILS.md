# V4.3 fixed-pair B5 timing tails (#69)

## Scope and input receipts

This is an offline timing-only analysis of the completed, registered
[#68 endpoint ablation](V43_DEVELOPMENT_PROTOCOL.md), plus pinned
historical #42/#43 aggregate receipts. No new inference, training,
model, acoustic feature, lyric, raw audio, frozen test, production
change or deployment. The ASS reference intervals are annotation
proxies, not independent acoustic truth.

The input #68 private timing-only projection remains local. It contains
schema/validation/protocol/source/input receipts, song/group identity
and recording duration, reference intervals, B0–B3 final prediction
intervals, persistent baseline prediction IDs and trackability, and
input-stage endpoint movement records. No text matching. #69 binds the
exact unique completed #68 ledger attempt, aggregate and private hash
and the #42 sensitivity and #43 boundary aggregate hashes; its
preparation hashes bytes only, never parses private timing fields or
new outcomes. The stage source receipt contains the actual working
source fingerprints and frozen bin definitions.

## Fixed and rematched comparisons

Before scoring B1/B2/B3, independently compute each song's B0 B5
assignment from strictly positive interval overlaps. Use the historical
exact max-cardinality then max-total-IoU assignment with sorted stable
IDs/tie order. Write a private baseline pair receipt in the fresh
workspace output first; it contains only local song and match IDs and
must not be published. Freeze 349 assigned reference/prediction pairs
out of 363 references, 14 unmatched (two zero-overlap). Independently
reconcile the full historical B0 assignment count and #42 sensitivity
receipt, including unmatched predictions and positive-overlap unmatched
counts.

For each variant find the same baseline prediction through explicit
persistent identity, never row order or reference text. Trackable pairs
remain measured even if they no longer overlap; the reference partner
does not change. An untrackable pair has no imputed error. Report the
full fixed baseline, paired baseline on each measured subset, variant
distribution and exact measured/expected count in every result.
Independently rematch each mode through ordinary B5; report same
partner, switched partner, lost/gained assignment, rematched untrackable
prediction and unmatched-both counts, and fixed outcome summaries by
rematch category. A rematched gain alone does not demonstrate a fixed
pair gain.

Recompute all #68 rematched B5 signed/absolute distributions and
endpoint event summaries exactly. Separately require historical #43
B0 and B3 (both-endpoint) rematched full-assignment quantile and
tolerance parity. The historical end absolute median 220→170 ms and
p90 3,200→3,360 ms are rematched statistics, not fixed-pair effects.

## Frozen timing-tail and stratum definitions

- Signed error = predicted endpoint minus annotated endpoint; times
  in integer centiseconds converted to milliseconds.
- Absolute and signed mean, conventional median, historical nearest-rank
  p90/p95, min/max. Count strict absolute error >500, >1,000 and
  >2,000 ms (equality not in tail).
- Paired absolute delta = after absolute error minus before absolute
  error; positive means worse. Report improved/same/worsened, gross
  harm/gain, net absolute delta, newly crossing each tail threshold,
  returning to at most threshold and worsening/improving while above.
- Fixed pair geometry: IoU improvement/unchanged/worsening and loss of
  positive overlap; matched-annotation strict sign crossing, arrival
  at/departure from exact equality; crossing another reference endpoint
  strictly between old and new coordinates (touch on arrival separate).
- Baseline IoU bins [0,.25], (.25,.50], (.50,.75], (.75,1].
  Reference and prediction duration bins <=200, 201–500, 501–1,000,
  >1,000 ms, as historical sensitivity definitions.
- Baseline overlap-component category (matched, split, merged,
  ambiguous) and reference/prediction nearest signed gap independently:
  strict overlap, touching zero, positive <=200 ms, 201–500 ms,
  >500 ms, no neighbor. Compute the minimum signed separation against
  all other same-song intervals; no cross-song neighbors. Bins assigned
  solely from B0, not the intervention outcome.
- Every stratum reports fixed expected/measured/untrackable denominator;
  less than five measured pairs is sparse, including empty bins.
  Empty distributions are N/A. No pooled inference across distinct bins.

## Independent tolerance event metrics

For start/end evaluate inclusive ±50 and ±100 ms. Within each song
perform an independent maximum-cardinality, minimum absolute endpoint
distance assignment; no double-claimed predictions or references, and
no text selection. Report TP/FP/FN, precision, recall and F1 with exact
rational and display values; zero denominator N/A. Compare all #68
and historical B0/B3 totals and signed/absolute event distributions.
Tolerance-event matches and full positive-overlap B5 pairs are distinct.

## End-only risk evidence for the already preregistered guards

B2 accepted **input-stage** end moves and resulting final fixed endpoint
errors are tabulated separately. The proof of a guard effect is not
contained in this offline analysis. Accepted input displacement and
final recognition-window displacement are different quantities; quantify
both, including moves that leave final endpoints unchanged.

For the existing prospective EP-B4 margin rule, classify accepted B2
end moves by proposal score minus max(incumbent score, second-best
feasible distinct grid score) below .05 versus >=.05 (exact stored-score
decimal arithmetic; if no second feasible score, incumbent is the
comparator; missing required scores are N/A). For EP-B5 classify
absolute accepted input displacement >16 cs versus <=16 cs. Include
no-accepted-move strata; report fixed measured/expected counts,
worsened tail counts and net absolute delta. Do not invent any new
threshold or rescore proposals. A descriptive risk-support flag requires
a complete non-sparse risk bin (at least five measured pairs), at least
one worsened fixed error >500 ms and positive net absolute harm; if B2
fixed cohort is incomplete defer both. This is observed association,
not a counterfactual prediction of what guard rejection would do to
recognition. #70 remains conditional on independent end-effect evidence
from #68 and the appropriate risk pattern; defer unsupported guards.
#44 remains deferred: zero-overlap annotations are not proof of omitted
vocals.

## Prospective commands

After #68 has a completed ledger result and before any #69 timing-field
analysis, create fresh receipt files:

~~~powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v43_fixed_tails prepare --attempt 1 --protocol-sha256 <registered-protocol-hash> --commit <actual-base-git-sha>
~~~

Register the returned source/input receipt hashes in #62
`69-fixed-tails` attempt-start with the registered protocol. Only then:

~~~powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v43_fixed_tails run --attempt 1 --protocol-sha256 <registered-protocol-hash>
~~~

Fresh local output
`outputs/training-v4/phase4-v43-fixed-tails/attempt-01/` includes the
canonical prospective receipts, private fixed pair table and its hash,
aggregate-only JSON and English Markdown report. No arbitrary data path
or split option; this offline stage has no registered retry. If private
timing geometry or the fixed assignment is unavailable/mismatched,
stop and record that paired effects are unidentifiable from aggregate
quantiles alone. Do not reconstruct using private traces from other
runs or execute a new replay.

Synthetic tests cover exact tolerance equality, touching intervals,
many-to-many chains/tie stability, prediction reordering, frozen partner
switches, explicit untrackable pairs, bin equality, outlier crossing
and guard-risk decision boundaries. See [ADR 0038](adr/0038-v43-fixed-pair-tails.md).
