# WL08 and WL09 — Historical With Lyrics baseline diagnostic receipt (#185, #184)

## Decision and scope

**Completed descriptive attribution and annotation-only workload proxy audit;
DEFER Phase C experiments and retain stable. Actual editing workload remains
unavailable.** This receipt uses the completed 15-attempt fixed WL06 run at
`26d5d514f5424f49908262b603532301ca459085`, the exact pre-outcome WL02,
WL03, WL07, WL08 and WL09 locks. The prospective WL09 inbox extension is
separate from the objective baseline. No model run was repeated. No new
media, inference, frame inspection, optimizer, live owner review, contribution,
private payload publication or frozen-set access occurred.

Reproduced original WL07 scores exactly from all registered attempts, reference
cohort and saved outcomes. All predeclared scorer protocol byte hashes matched.
Important: process completion is not scoring validity. Five attempts per arm
ran through the stable seam, but only two per arm validated under WL07; three
per arm are invalid. Keep the invalid rows and their reference misses. No
substitution, denominator relaxation, rematching or retry. Exposure is unknown:
this is historical training-set ASS display-time disagreement, with exact deployed-model exposure unknown, not independent
vocal onset or generalization. See WL06/WL07 receipts for failure investigation.
The full sanitized numeric ledger is [WL08_WL09_BASELINE_AGGREGATE.json](WL08_WL09_BASELINE_AGGREGATE.json).
Each source digest in it is a **code** hash, not a private reference digest.

## WL08 attribution

| Registered measure | Default stable | Fusion off | Enhancement unavailable |
|---|---:|---:|---:|
| Valid / registered attempts | 2/5 | 2/5 | 2/5 |
| Matched / reference lines | 74/159 | 74/159 | 74/159 |
| Extra valid predicted lines | 0 | 0 | 0 |
| Matched / reference units | 938/2688 | 937/2688 | 937/2688 |
| Extra valid predicted units | 81 | 79 | 79 |
| Lines within joint50 | 6/159 | 4/159 | 4/159 |
| Units within joint50 | 421/2688 | 406/2688 | 406/2688 |
| Lines outside joint50 or unmatched | 153/159 | 155/159 | 155/159 |
| Units outside joint50 or unmatched | 2267/2688 | 2282/2688 | 2282/2688 |

The missing-enhancement and fusion-off arms yield the same **aggregate**
annotation outcomes; this does not claim byte-identical raw output.

Primary category counts (each reference item exactly once; invalid rows count
as unmatched references). The complete primary tally reconciles both levels and
all strata of all arms; secondary descriptors overlap and must not be summed.

| Primary cause | Lines default | Lines off/unavailable | Units default | Units off/unavailable |
|---|---:|---:|---:|---:|
| Within 50 ms | 6 | 4 | 421 | 406 |
| Early start | 19 | 18 | 107 | 118 |
| Late start | 4 | 7 | 32 | 45 |
| Early end | 3 | 1 | 87 | 103 |
| Late end | 9 | 11 | 48 | 48 |
| Early shift | 6 | 3 | 173 | 121 |
| Late shift | 4 | 4 | 5 | 6 |
| Duration distortion | 23 | 26 | 65 | 90 |
| Unmatched reference | 85 | 85 | 1750 | 1751 |
| Total | 159 | 159 | 2688 | 2688 |

Matched-only timing statistics, milliseconds; signed means and quantiles are
prediction minus reference, not acoustic lag. Absolute endpoint statistics pool
two endpoints per matched row; large means versus medians indicate tails.

| Level/metric | Default (mean / median / p90) | Off/unavailable (mean / median / p90) |
|---|---:|---:|
| Line start, signed (74 each) | -383.65 / -60 / 90 | -362.03 / -60 / 130 |
| Line end, signed (74 each) | -194.86 / 30 / 187 | -158.38 / 45 / 316 |
| Line duration, signed (74 each) | 188.78 / 80 / 257 | 203.65 / 80 / 341 |
| Line endpoint absolute (148 each) | 420.34 / 80 / 173 | 444.93 / 80 / 296 |
| Unit start, signed (938 / 937) | -250.14 / -40 / 30 | -247.53 / -30 / 40 |
| Unit end, signed (938 / 937) | -228.55 / -30 / 50 | -223.43 / -20 / 60 |
| Unit duration, signed (938 / 937) | 21.59 / 10 / 80 | 24.11 / 0 / 120 |
| Unit endpoint absolute (1876 / 1874) | 271.62 / 50 / 100 | 278.83 / 40 / 120 |
| Unit start drift residual (938 / 937) | 22.99 / 0 / 80 | 3.15 / -10 / 90 |
| Unit end drift residual (938 / 937) | 44.57 / 0 / 120 | 27.26 / -10 / 150 |

Default matched unit descriptors: 536 drift, 228 duration error, 337 early
start and 292 early end. Off/unavailable: 624 drift, 293 duration error, 317
early start and 268 early end. These overlap, so they are not a sum of
recoverable operations. The upper bound on observed matched-unit disagreements
is 517/938 default (531/937 off); the additional 1750/1751 unmatched units
are not measurable endpoint errors and cannot be assigned a mechanism.

### Strata and paired effect

All tempo labels unknown (159 line / 2688 unit records), all sustain labels
unknown (2688 units); no verified held or non-held acoustic support. Repeated
text: 37 lines / 605 units, 19 / 219 matched under default; nonrepeated
122 lines / 2083 units, 55 / 719 matched. Reference-rest count: 137 units,
only 11 default matched (10 alternative), all outside joint50 or unmatched.
Long annotation durations >=100 cs: 82 units, only 33 matched in either
arm; this is not evidence of held vowels. Line-length and duration strata,
rest presence, ordinary duration, signed endpoint stats and empty unknown
bins are retained in the JSON. Nonempty strata do not establish paired
support: at most two scoring-valid families supply matched observations,
below the registered minimum of three. Labels reflect annotations, not
independent acoustic timing. Unknown, zero-support and sparse results remain
visible without an efficacy claim.

Fixed and rematched paired views for off **minus** default (positive is harm;
both alternative arms identical aggregate), family-balanced MAE:

| View | Common / arm matched support | Valid paired family count | Mean / median / p90 / worst delta (ms) |
|---|---|---:|---:|
| Line fixed | 74 common / 74 each | 2 | 22.02 / 22.02 / 30.49 / 32.61 |
| Line rematched | 74 stable / 74 alternative | 2 | 22.02 / 22.02 / 30.49 / 32.61 |
| Unit fixed | 936 common / 938 stable / 937 alternative | 2 | 6.62 / 6.62 / 9.32 / 10.00 |
| Unit rematched | 938 stable / 937 alternative | 2 | 7.04 / 7.04 / 10.08 / 10.84 |

The JSON's frozen scorer `sparse` field evaluates registered reference
family/item support, not available matched pairs; its `n=2` in paired
distribution is the applicable experimental-support count. Both paired
families remain insufficient even if the raw reference-level sparse field is
false. No significance or causal improvement.

### WL11–WL15 descriptive diagnostic priorities, not candidate authorizations

First resolve scoring validity/coverage with separate prospective approval;
do not rerun this fixed run. The following is a hypothesis triage order,
not a ranking of verified model efficacy or actual owner effort.

1. WL11 (#191) onset/internal drift: 536/938 matched default units have
   descriptive drift, 337 early-start descriptors. Acoustic onset evidence
   and >=3 matched families unavailable. DEFER.
2. WL12 (#190) duration prior: 228/938 matched units have duration error,
   65/2688 primary duration distortion. Existing held-final harm and no
   verified held/non-held controls; full fixed boundaries study unavailable.
   DEFER.
3. WL15 (#193) segmentation comparability: 1750 unmatched reference / 81
   extra valid predictions in default, including invalid-analysis rows.
   Does not establish segmentation as the cause; independent canonical cuts
   and owner acceptance missing. DEFER model change.
4. WL14 (#189) pauses/rests: 137 explicit reference rests, 126 unmatched
   default and 11 matched but outside 50 ms; no acoustic gap/breath
   precision or recall, no independent annotation of quiet vocals. DEFER.
5. WL13 (#188) sustain/release: 82 long annotation units, 33 matched, but
   zero independently labeled held and non-held cases. DEFER.

For all hypotheses recoverable fraction and actual workload saving are
unavailable. A descriptive error opportunity is not a recoverable error,
and a valid match is not a human correction. Do not release, fit or select
an aggressive threshold based on these counts.

## WL09 annotation-only CHECK and workload proxies

| Measure (exact numerator/denominator where applicable) | Stable default | Off or unavailable (each) |
|---|---:|---:|
| CHECK | 27/74 (36.49%) | 53/74 (71.62%) |
| Judged coverage | 74/74 | 74/74 |
| Known flag coverage | 74/74 | 74/74 |
| Flag precision | 27/27 (100%) | 52/53 (98.11%) |
| Flag recall | 27/68 (39.71%) | 52/72 (72.22%) |
| Predicted units | 1019 | 1016 |
| Review units | 406 | 758 |
| Flagged duration, per-recording union | 15532 cs | 26552 cs |
| Severe unchecked predicted lines | 38 | 20 |
| Unknown severe unchecked | 0 | 0 |
| Unchecked misses | 115/613 (18.76%) | 49/258 (18.99%) |
| Unchecked judged support | 613/613 | 258/258 |
| Unknown flag lines / units | 0 / 0 | 0 / 0 |
| Unmatched reference lines / units | 85 / 1750 | 85 / 1751 |

Judgment means supported **ASS disagreement**, not an owner judgment.
Denominators refer only to scoring-valid predictions; full reference misses
remain separate. Default's lower CHECK conceals 38 severe unchecked lines,
not evidence that its edits are easier. Off/unavailable flag 26 extra lines,
352 extra review units, 11020 cs extra union duration; flag recall higher and
severe unchecked lower, but unchecked error rate slightly worse. Neither
arm passes the locked nonregression gate: failed/invalid scored attempts
in both controls and candidates, increased CHECK count and rate, review
units and union, reference-unit misses, unchecked miss rate. Fewer flags or
absolute unchecked misses alone cannot override these gates. No true candidate
or promotion.

No owner session was performed, no confirmed actual manual operations,
active review time or independent paired adjudication measured. These are
**unavailable**, not zero baseline counts. Actual correction effort and
relative workload reduction unavailable; the 15% workload improvement
target is not evaluable. No activity capture was used. WL09 inbox extension
is prospective and tested synthetically only: use #209/#211 separate
activity and comparable-change denominators, verified effort, exact
confirmed targets and family support; do not retroactively change historical
denominators. One owner pilot requires #209/#211/#212 receipts and separate
scope/retention consent. Handoff this receipt to WL17/WL21/#198.

## Reproduction and test receipt

Run within the approved primary workspace with the original saved receipts
present, no new inference. In an isolated checkout containing this receipt:

```powershell
.\workspace.bat -- -I -B outputs/roadmap177/wl08-09-receipt/worktree/scripts/verify_wl08_wl09_receipt.py --owner-approved
```

The explicit switch records the caller's existing scope and cannot grant
new authorization. Script verifies the original cohort receipt, source SHA,
exact locked protocol bytes, private score registration, attempt plan and
every WL07 result before recomputing WL08/WL09 using the unchanged frozen
helpers. It reads only the explicitly authorized saved historical reference
and result JSON (no audio or models); it compares its result against the
aggregate receipt and checks conservation across every stratum. Private
IDs, text, paths, timing rows and reference-derived locks stay local. This
script intentionally emits only aggregate-verification status; do not run
on another corpus without new explicit authorization. Test focused:
`python -B -m unittest tests.test_wl08_attribution tests.test_wl09_workload tests.test_wl09_inbox_effort`
in the isolated checkout, via workspace guard. NEXORA verification
completed exit 0 and 17/17 synthetic tests on Jan 2, 2027 UTC.
PR head and required CI receipts are to be recorded after integration.

**Final:** retain stable; insufficient valid comparable support, failed
WL09 gate, no acoustic gold, no owner effort. No additional run, fit,
threshold change, promotion or release authorized by this receipt.
