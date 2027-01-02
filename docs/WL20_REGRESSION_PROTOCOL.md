# WL20 — older-skill regression and recovery lock (#195)

**Protocol only, locked before WL16/WL19 candidate fitting.** No candidate has
been fitted, no real scoring or release evaluation occurred. All outcomes here
are synthetic API fixtures; installed model, user timeline, original 12
validation identities and 12 frozen identities remain untouched.

## Pre-outcome registration
Use the WL03 family and exposure audit first. Register each opaque family once
as old-skill or new-feedback scoring, before any fit. Old scoring families,
new scoring families, replay-training families and protected families must
be disjoint; no substitute after results. Declare applicable task-specific
rights and track/timebase/identity evidence and stratify from independent
pre-outcome evidence (fast/slow, sustained/rest, Romaji/Japanese). A missing
stratum remains unsupported rather than falsely absent. Historical exposure
is in-sample or unknown unless parent lineage independently establishes
otherwise; no independent claim follows from these fixtures. Use only local
authorized train/development evidence. No validation/frozen payload access.

Freeze the registry, comparator path, source input/reference receipt and
exact eligible attempts before inference. Candidate and stable must score the
same registered family population with WL07's fixed reference denominators,
unmatched references counted as misses, extras separate. Predefine minimum
support of five families in EACH old/new cohort; two independent families
and twenty reference units in EACH required stratum; insufficient support
blocks promotion (not a statistical power guarantee). These regression floors
do not replace WL16/WL19 fit eligibility (20/40 independent family minima).
Compare endpoint MAE only over identical paired support; missing or changed
support blocks the gate. Missing output and failed integrity cannot pass.

## Gates and uncertainty
Pure aggregate module wl20_regression.py requires input integrity (exact text,
explicit unit boundaries, anchors, rests and valid spans), inclusive joint and
boundary hits at 5/10 cs per line and unit, no family-level degradation in
timing hits, endpoint MAE, severe counts, absolute CHECK/review/flagged duration,
or unchecked miss rate (each arm's own denominator). WL10 runtime paired gate
must be true, at most 1.25x. No favorable median hides a harmful family.
A conservative meaningful benefit requires at least 10% pooled paired endpoint
MAE reduction and nonzero baseline. Separate measured correction workload
may be reported by WL09/WL17; this protocol alone cannot establish it.

For each cohort/stratum report paired equal-family mean MAE delta, worst-family
delta, and leave-one-family-out min/max of the equal-family mean. These are
exact rational descriptive sensitivity intervals, NOT confidence intervals or
generalization estimates. Sparse/unknown support and zero denominators are
unavailable. Report measured count and exposure per family privately. Public
aggregate counts only. A passing synthetic fixture is review-only. Report each
unfitted candidate as blocked, with separate recovery status. No automatic
promotion or package activation.

## Synthetic regression and recovery
A ten-family synthetic population (5 old, 5 new) uses identical 10 reference
units per family. Stable endpoint MAE 5 cs everywhere; candidate old-skill
5.5 cs and new-skill 1 cs. Pooled MAE falls 35%, yet old-skill harmful
delta +0.5 cs blocks recommendation. All family IDs and counts are invented.
Tests also cover cohort collision, replay/protected exclusion, unsupported
strata, missing candidates, broken anchor, severe unchecked and own-denominator
harm. The seeded fixture is synthetic mechanics, not a measured model result.

Reuse the #113 disposable installation harness in tests/model_update.test.cjs
for synthetic active-job pinning, explicit activation, offline rollback to
prior artifact digest, missing/tampered stage, stale parent/confirmation,
disk preflight and activation loss, startup failure/interruption recovery,
and preservation of fixture protected timeline/history. Add explicit missing
staged component regression; no production install or original files touched.
No deletion outside harness-owned temporary workspace outputs.

## Verification and handoff
Run guarded Python tests.test_wl20_regression, Node model_update.test.cjs;
full local and required CI before merge. Exact rules digest: 9e29f927e68b52e9b20892ccadbb4a65c57e2927208edab18475814dee731ecf. Synthetic aggregate: examples/feedback/wl20-synthetic-aggregate.json.
WL16/WL19 must lock eligible private membership separately and require explicit
fit scope. No fit/measurement/release now. Recovery is synthetic-only,
actual older-skill and candidate evidence unavailable.

## Final disposition against Phase B measurements

**BLOCKED — retain stable.** WL06–WL10 aggregate measurement (PR #216; source
26d5d514f5424f49908262b603532301ca459085) ran 15 restricted-seam historical
attempts across five selected recording families. Nine attempts failed scoring
integrity; only two families per arm were valid. Exposure remains unknown and
the historical annotation evidence is not independent. Severe unchecked misses
in default were 38 versus 20 in controls; actual correction effort and matched
full resource evidence were unavailable. This does not establish a regression
cohort, a candidate gain, or independent old/new-skill comparability.

| Prospective candidate | Actual fits / regression evaluations | Regression verdict | Recovery verdict |
| --- | --- | --- | --- |
| WL16 (#192) supervised timing head / adapter | 0 / 0 | BLOCKED: no qualifying matched comparison or fit authorization | Unavailable: no candidate package |
| WL19 (#194) incremental feedback + replay | 0 / 0 | BLOCKED: no qualifying WL16 control, current authorized admission snapshot or fit authorization | Unavailable: no candidate package |
| Installed stable | No candidate fit or activation | Retain; not a release qualification | Synthetic disposable rollback only; no owner installation tested |

WL16/WL19 are prospective protocols, not completed fits. Zero scored
candidates is absence of evidence, not zero regression. The synthetic rollback
proof demonstrates mechanics only and does not qualify a real package or
authorize any model release. The protocol digest is unchanged. No private
reference payload, frozen-test scoring, fitting, or installed-model change
was performed for WL20.