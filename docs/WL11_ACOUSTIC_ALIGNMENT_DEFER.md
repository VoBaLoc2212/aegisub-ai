# WL11 acoustic unit alignment - DEFER (#191)

**Disposition: DEFER / RETAIN STABLE.** The first ranked hypothesis is
descriptive, not an authorization to fit or evaluate a new candidate.
The #191 investigation is complete for the available aggregate evidence;
its requested measured isolated acoustic experiment cannot start. Preserve
the installed default and Timing V2 fallback. No new code, switch,
threshold, weights or production behavior change.

## Evidence and scope

Reviewed #191, the closed negative-control issue #134, and Phase B
receipt PR #216 (reviewed aggregate head
`be518bb257357eac24a8310c1039cb221d745fac`).
The exact historical baseline ran at
`26d5d514f5424f49908262b603532301ca459085`, with aggregate SHA-256
`9ba9ca0d17534253092a7459d69dba6048a4b4d7cca33df361bf6619d7864398`.
This review is anchored to repository source
`9819d0dd4147902dc61ffdbd9635a7fa55582131`. See
[WL06/WL07 measured receipt](WL06_WL07_MEASURED_RECEIPT.md),
[WL08/WL09 aggregate receipt](WL08_WL09_BASELINE_RECEIPT.md) and
[WL10 resource receipt](WL10_RESOURCE_RECEIPT.md) for measured conditions,
denominators and limitations.

Only the approved 5 historical train recordings / 5 families were studied
by WL06. The other 102 historical timed-train candidates were excluded at
WL02. Exposure is unknown for the exact deployed artifact; the cohort is
not an independently evaluated acoustic population. No original lyrics,
media, weights, private rows or frozen output was opened during this
review. No baseline or candidate inference, fitting, additional data
admission, feedback collection, weight release or network transfer.

## Why an onset hypothesis exists, but fails the start condition

| Phase B measure | Default | Fusion off / controlled unavailable (each) |
|---|---:|---:|
| Completed runner attempts | 5/5 | 5/5 |
| Valid WL07 attempts and integrity pass | 2/5 | 2/5 |
| Matched lines / all references | 74/159 | 74/159 |
| Matched units / all references | 938/2688 | 937/2688 |
| Line Joint100 / all references | 31/159 | 24/159 |
| Unit Joint100 / all references | 790/2688 | 738/2688 |
| Descriptive unit drift / matched units | 536/938 | 624/937 |
| Early-start descriptor / matched units | 337/938 | 317/937 |
| Unit start bias mean / median / p90 (ms) | -250.14 / -40 / 30 | -247.53 / -30 / 40 |
| Unit start drift residual mean / median / p90 (ms) | 22.99 / 0 / 80 | 3.15 / -10 / 90 |
| Unit end drift residual mean / median / p90 (ms) | 44.57 / 0 / 120 | 27.26 / -10 / 150 |

The two alternative arms share aggregate outcomes (not proven identical
raw outputs). Signed bias is predicted ASS time minus annotation; drift is
relative to the matched line offset, not independent vocal onset.
Overlapping descriptors cannot be added as unique recoverable errors or
confirmed operations. Unmatched reference units (1750 default, 1751 in
each control) remain misses and cannot be assigned a mechanism. Only
517/938 matched default units lie outside joint50; this is a descriptive
disagreement opportunity count, not evidence that refinement recovers
517 units or lowers human effort.

Repeated text occurs in 37 reference lines and 605 reference units.
Under default, 19 repeated lines and 219 repeated units match, compared
with 55/122 nonrepeated lines and 719/2083 nonrepeated units. No supported
acoustic attack-strength, clipping, silence or vocal-onset truth label is
available to distinguish repeats, quiet entries, long instrumental gaps
or annotation conventions. All 159 line / 2688 unit tempo labels are
unknown. Only two scoring-valid paired families supply matched outcomes,
below WL08's floor of at least 3 families and 10 reference items per
supported stratum. Five registered families do not imply five valid
paired acoustic families. All 9/15 invalid scoring attempts remain in
their reference denominators. No post-outcome substitution, threshold
change, rematching or retry.

Lower CHECK cannot override the blocker. Default flagged 27/74 valid
predicted lines (36.49%), controls 53/74 (71.62%), but severe unchecked
lines were 38 vs 20, unchecked misses 115/613 vs 49/258. Actual confirmed
operations, review effort and independent adjudication are unavailable.
WL10's direct process-cold elapsed median/p90 is 29.699/37.434 s default,
12.435/16.104 s fusion off, and 11.829/13.485 s unavailable. Those are not
matched candidate, warm or E2E measurements. None establishes the shared
workload, family-harm, resource or release gates.

## Existing negative control and reusable safeguards (#134)

The earlier [KA03 monotonic alignment](KA03_MONOTONIC_ALIGNMENT.md) was a
test-only isolated helper. Its default disabled flag returns the exact
original result; it is not used by the installed serving path. It fixes
segmentation and durations, preserves ordered words, selected track and
genuine anchors, searches +/-16 cs on 2 cs steps, and maximizes bounded
onset score minus displacement penalty with deterministic ties. At most
17 states per unit and 17 predecessor checks, capped at 2,000 units and
65,534 frames. Invalid clock/track, weak evidence, conflicting anchors or
impossible geometry cause an explicit unchanged-source fallback; CHECK
reasons are retained. No automatic transcription or reference target in
its candidate inputs. These constants describe the prior isolated
mechanics, not newly selected thresholds.

That archived synthetic comparison had 18 mock API jobs in 3 arms across
6 declared cases; each arm had 4 successfully scored cases (6 lines,
12 units), and 2 expected rejected impossible cases. All three arms
tied at line Joint50 3/6, unit Joint50 7/12, line Joint100 6/6,
unit Joint100 12/12. Candidate intervention fallback 1/4, other 3/4
feasible but zero shifts; no gain. Its synthetic cue mutation test proved
target references could not change acoustic scores. This is **negative
synthetic evidence**, not a real acoustic experiment or a calibrated
fallback rate. Do not rerun or retune the rejected mechanism to obtain a
favorable number. Prior KA09 disposition is retain_stable.

Local test-only checks of the existing source were executed (no worker
experiment or candidate benchmark). Five focused KA03 mechanical tests
passed: off/track mismatch identity; bounded movement preserving fixed
durations and order; anchor/global monotonicity; malformed/weak
evidence fallback; and independence from reference mutation. The shared
10 KA09 final disposition tests and 6 WL08 attribution tests also passed.
These safeguards verify mechanics and reporting; they do not give #191
a measured candidate success. No redundant module or candidate switch
is warranted before evidence admission.

## Prerequisites to reopen measured WL11

1. Preserve the original fixed 5-family baseline and all invalid
   attempts. A separately approved diagnostic must identify and resolve
   the integrity problem without silently changing denominator rules or
   retroactively declaring the failed rows valid.
2. Obtain separately authorized, provenance-verified recording-family,
   exact source/track/clock matches and independently adjudicated acoustic
   onset evidence in permitted development families. Declare explicit
   anchors and separate reference target times from inference. Do not
   infer weak attacks, repeated phrase timing or sustain from ASS display
   timing alone. Keep 108 verified train pairs/104 groups, 12 validation
   and 12 frozen test membership unchanged.
3. Establish the predeclared support floors on valid paired outcomes,
   including adequate non-sparse repeat/quiet/clip/gap support. Missing
   strata remain unavailable. Any authorized new baseline or comparator
   registration is a separate decision, not a retry of WL06.
4. Before examining outcomes, freeze a new single bounded, switchable
   onset cost intervention, exact search budget, non-movement fallback,
   fixed duration/segmentation controls, anchor constraints, input cohort,
   code/model receipts, latency budget and stopping rule. Fit thresholds
   in approved development scope only, with independent evaluated
   evidence and explicit authorization. No combined duration or
   segmentation intervention.
5. Compare through the unchanged WL07/WL08/WL09/WL10 protocols on the
   same registered input families: full-reference start/end/joint50/100,
   extra/unmatched/invalid outputs, signed onset/end bias, endpoint p90,
   affected-line count, fallback rate, worst-family harm, severe unchecked
   misses, actual owner-confirmed correction effort where authorized, and
   full paired resource metrics. Require all baseline parity, locks,
   coverage, integrity, workload, harm and resource gates before any
   promotion; absence of evidence or no meaningful gain means hold.

## Acceptance and handoff

| #191 acceptance | Current disposition |
|---|---|
| Switch off reproduces stable, anchors/units intact, no leakage | Prior isolated synthetic mechanics verified; new measured candidate UNRUN |
| Compare with common Phase B, no subgroup harm, sufficient support | HOLD: 2 valid paired families, zero independent acoustic truth, failed integrity/workload, full resource/effort unavailable |
| Isolated reproducible aggregate decision to WL20/WL21 | Delivered: DEFER, no candidate or fit |

WL20 and WL21 must carry this explicit defer reason and retain stable.
No source change, candidate selection, trained artifact or release
eligibility is handed forward; use Phase B aggregate evidence and prior
synthetic guardrails only. Continued real evidence collection or
experiments require separate authorization.

### Reproduction (selected synthetic checks only)

In the workspace's guarded Python environment, without invoking the
archived mock worker experiment:

```powershell
python -B -m unittest -v `
tests.test_ka03_alignment.AlignmentTests.test_disabled_and_track_mismatch_are_identity `
tests.test_ka03_alignment.AlignmentTests.test_moves_fixed_duration_order_and_bounds `
tests.test_ka03_alignment.AlignmentTests.test_anchor_and_global_order `
tests.test_ka03_alignment.AlignmentTests.test_fallback_bad_evidence_anchor_and_geometry `
tests.test_ka03_alignment.AlignmentTests.test_reference_mutation_cannot_change_acoustic_scores `
tests.test_ka09_final_disposition `
tests.test_wl08_attribution
```

Exact result: 21/21 selected checks passed (5 KA03 + 10 KA09 + 6 WL08),
as part of the combined 38-check WL11/WL12 run. Required CI and PR
revision links belong to the integration report, not a claim of a
currently passing remote check.
