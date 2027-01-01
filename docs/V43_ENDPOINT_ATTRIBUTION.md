# V4.3 fixed endpoint-side attribution (#68)

## Scope and registered conditions

[Issue #62 protocol](V43_DEVELOPMENT_PROTOCOL.md), stage `68-endpoint`.
Reuse the exact already-trained #43 boundary checkpoint, frozen inference
settings and locked Singing V3 + Timing V2. No retraining, alternative
threshold, split/merge, gap recovery, lyric rewrite policy, CHECK
recalibration, test-feature loading, audio decoding, source expansion,
production change or deployment.

Run one paired comparison across the original 12 development validation
songs. Baseline #43 both-endpoints improved CER by 44 edits but lost
six joint hits and raised CHECK by three lines; the individual endpoint
contributions cannot be inferred from that combined result.

| Registered variant | Enabled input endpoint movement |
|---|---|
| B0 | Neither; identical incumbent input |
| B1 | Start only; original end remains unchanged |
| B2 | End only; original start remains unchanged |
| B3 | Both sides in the exact historical #43 order |

The scorer and search use unchanged #43 feasible grid (2 cs), radius
30 cs, min score .60, min gain .15, min word 8 cs and min line 20 cs.
Ties prefer closest frame to incumbent, then earlier. The disabled side
never moves or participates in proposal selection. In B3, both sides are
chosen from the same incumbent line before a joint trial; previous lines
may already have accepted moves and the next line remains at its current
input boundary. This order exactly matches #43. The resulting interaction
is measured, not assumed additive. Recovered lines and invalid/short/
overlapping candidates fall back. There is no split, merge, removal or
insertion of a phrase in the intervention.

For each side, record the highest feasible **non-incumbent** grid
proposal if the best differs from incumbent, even when score/gain floors
reject it. Distinguish accepted, rejected, no proposal, disabled, recovered
protection, invalid incumbent, insufficient confidence/gain, infeasible
grid and invalid trial/rebuild. Track input acceptance separately from
final recognized output relative to B0; a side disabled at input may
change at output because the frozen recognizer operates on the revised
window. Report post-pipeline fallbacks and final validity. Source and
unit order, outer bounds, nonaffected interval details and input text
are preserved by the intervention. Candidate invalid after recognition
falls back to the same baseline song; do not repair an invalid timeline.

## Exact validation-only replay and parity

The new adapter selects the original validation IDs from pinned
`#62` metadata before resolving any input path. The historical broad
`inventory()`, `provenance()`, and `segment_eval.cases()` paths can
read/hash frozen test sources and are deliberately not called. This
runner reuses #43's validation-only cached-input adapter and existing
locked recognizer functions directly. Only approved validation label
files, cached mixed/foreground features, recovery and ASR fixture files,
historical private validation records, local model weights and locked
metadata are consumed. **No WAV bytes**, including validation WAVs,
are opened by this adapter. No raw frozen-test label/media/feature file
is opened. Metadata receipt identity checks retain the original 12+12
partition. All paths are workspace-contained.

Prepare a fresh attempt with exact source and input hashes, including
the previous #43 model/normalization receipt, historical #43 source
hashes (only pure newline conversion accepted), prior Phase 0
aggregate/private validation geometry receipts and every used validation
cache/reference file. Verify the registered stage attempt before runtime,
then reverify all hashes after the comparison. No new train data or
weights are produced.

Before examining single-side alternatives:

1. Reproduce B0 exact input identities, original historical per-song
   reference and prediction windows, full actual count vector, B0
   coverage, B5 assignment and endpoint events.
2. Reproduce B3 exact endpoint input behavior by comparing with the
   original #43 endpoint-only function. Recreate the historical full
   count vector, B0 components, B5 assignment, and independently matched
   endpoint events. Exact accepted 48 start and 163 end input moves.
3. Only after those parity guards pass evaluate B1 and B2. Do not
   interpret any result if identity, denominator or parity differs.

| Required checkpoint counts | B0 | Historical B3 |
|---|---:|---:|
| Errors / chars | 1978 / 11786 | 1934 / 11786 |
| CHECK / lines | 158 / 507 | 161 / 507 |
| Joint ±100 ms / units | 4361 / 5920 | 4355 / 5920 |
| Joint ±50 ms | 3892 | 3883 |
| Severe unchecked | 18 | 17 |
| Unchecked misses / predicted unchecked units | 877 / 4431 | 865 / 4393 |
| Start TP at 50 / 100 ms | 206 / 271 | 211 / 273 |
| End TP at 50 / 100 ms | 87 / 152 | 102 / 172 |
| B5 paired references | 349 | 349 |

All whole-song reference totals remain 11,786 chars, 5,920 units and
363 phrases, and each variant has exactly 507 predicted lines. Start and
end matching uses #42's independent one-to-one inclusive 50/100 ms
event tolerance. Use all #42 geometry sensitivity variants and separate
B5 positive-overlap assignments, not post-outcome selected metrics.
Retain full B5 matched signed/absolute errors, not just within-tolerance
event errors.

## Shared scorer and attribution

For each of B1/B2/B3, report all five exact quality gates vs B0 through
the #63 scorer, including unrounded rates, actual counts and meaningful
gain. Report CHECK count and rate, lines per song and per recording
minute, review units, output units, final reason frequencies, unique
final-flagged interval union in centiseconds and severe unchecked.
Flagged duration is a proxy for editing workload, not measured labor
time. Use own unchecked denominator. No pooled arms. Candidate eligibility
is not a #68 decision: these are exploratory repeated-development
attribution rows, not separate review candidates.

Compute paired integer contrasts B1−B0, B2−B0, B3−B0 and interaction
B3−B1−B2+B0 for CER error count, CHECK, joint50/100, severe unchecked and
unchecked misses. Keep per-song private integer counts and fixed-seed
recording-group paired bootstrap/macro/leave-one-group-out summaries via
#63. Describe differences and uncertainty; never assign the full B3
gain to one side without actual evidence.

Timing scope follows preregistered #43: one synchronized measured
workload (no added warm-up), B0 locked recognizer and each alternative's
intervention plus shared CPU endpoint prediction and changed-window
locked recognizer. Reuse identical unchanged outputs. Exclude common
feature I/O, baseline recovery/segmentation preparation, second parity
computation, offline scoring and serialization. Same RTX 3070 hardware,
4 GiB free preflight/4 GiB max Torch allocated, ≥15 GiB free local disk,
single exclusive ComputeLock, max 3,600 seconds replay. Actual stage
seconds and ratios are descriptive, not user-job latency.

## Reproduction and attempt artifacts

Before any actual measurement, from local workspace, prepare the stage:

~~~powershell
.\workspace.bat -- -m unittest discover -s tests -p test_v43_endpoint_ablation.py -v
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v43_endpoint_ablation prepare --attempt 1 --protocol-sha256 <registered-protocol> --commit <actual-base-commit>
~~~

Prepare validates registration and hashes inputs and code, no inference.
Use the returned source/input manifest SHA-256 values in the #62
`attempt-start` ledger for stage `68-endpoint`. Only then run:

~~~powershell
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v43_endpoint_ablation run --attempt 1 --protocol-sha256 <registered-protocol>
~~~

Exclusive local output:
`outputs/training-v4/phase4-v43-endpoint/attempt-01`; attempt-02 only
for the registered failure-only retry before any usable outcome was
accessed, never outcome-driven. The four stage rows are evaluated only
once. Preserve failed artifacts; no overwrite. Finish the registered
attempt with actual disposition/aggregate SHA. No test CLI option.

Aggregate output `aggregate.json` contains counts, workload, full
matching/event aggregate diagnostics, per-mode operation counters and
timing/paired effects, no individual IDs. `private.json` contains
geometry-only per-song identities, flags/reasons and per-slot movement
details for #69; raw lyrics are not serialized. Its top-level keys include
schema_version=1, split=validation, protocol_sha256, source/input receipts,
songs. Each song includes private song_id/group_id, duration_cs,
reference windows, original pre-recognition input_windows, and exactly
B0/B1/B2/B3 variants with integer counts/flagged intervals, predictions,
movement records, operation counts, reason counts and measured stage
seconds. Prediction identity is persistent `p{i}` only when the original
fixed input slot and source linkage agree with both baseline and variant;
untrackable predictions receive a distinct ID, baseline_phrase_id=null,
trackable=false. Report these missing fixed pairs, never impute. Movement
records include original/proposed/accepted cs, reason, current/proposal/
second-best score or null, final start/end or null. Scores are existing
inference-side values only, not reference-derived confidence. #69 must
bind the actual completed attempt's aggregate and private receipt and
freeze the B0 time-only assignments before fixed-pair comparison.

Only code, synthetic fixtures, ADR and aggregate English results may be
committed. Never publish private identity or geometry files, model
weights, cached features or raw ASR/lyric records. #69 is an offline
paired analysis and #70/#71 remain conditional on actual supported
end-effect and tail-risk evidence. The registered actual result follows below.

See [ADR 0037](adr/0037-v43-endpoint-attribution.md).

## Actual registered outcome — 2027-01-01

**Completed, exact B0/B3 historical parity; no eligible intervention.**
The registered attempt succeeded in 63.3 seconds (exit 0; internal
recorded elapsed 52.172 seconds). B0 and B3 reproduced the complete
historical count vectors, endpoint events, positive-overlap components
and B5 assignments. All four variants completed 12 original validation
songs, 363 reference phrases, 11,786 chars, 5,920 reference units and
507 predicted lines. All 507 final prediction identities remain
trackable in each variant, with zero invalid final songs or post-pipeline
fallbacks. No retraining, frozen-test access/scoring, or production change.

Receipt hashes (SHA-256):

- Registered #62 protocol:
  `e16c469044c11ecf54edbf5671038209185fe2aa739eabeed73eba617923eec6`.
- Stage source manifest:
  `b3cbe9beef25bd373d2ede16ba4460c94e59b687925dab3cdb55bc5470855b49`.
- Stage input manifest:
  `582311ce2d47e8c3209f324b43d19643f3c12037e0eb0ca283809959db5e45e0`.
- Aggregate:
  `d59bb65bae77967bdbcfe3e75ce25050994da1aefa7030687e3e3710abf8618a`.
- Private geometry-only evidence:
  `d2d95530ae6e9fcab09c6d9dd41558e862b8446ff0554ec74d7835262b43bf3c`.

The private file remains local. The following report uses only aggregate
evidence; displayed rates are rounded, while all gates use exact counts.

### Whole-song quality and review burden

| Metric | B0 no movement | B1 start only | B2 end only | B3 both |
|---|---:|---:|---:|---:|
| Character errors / 11,786 | 1978 | 1934 | 1978 | 1934 |
| CER | 16.7826% | 16.4093% | 16.7826% | 16.4093% |
| CHECK / 507 predictions | 158 | 159 | 159 | 161 |
| CHECK rate | 31.1637% | 31.3609% | 31.3609% | 31.7554% |
| Joint ±50 ms hits | 3892 | 3884 | 3893 | 3883 |
| Joint ±100 ms / 5,920 | 4361 | 4356 | 4362 | 4355 |
| Joint ±100 ms rate | 73.6655% | 73.5811% | 73.6824% | 73.5642% |
| Severe unchecked | 18 | 18 | 18 | 17 |
| Unchecked misses / own units | 877/4431 | 876/4423 | 874/4414 | 865/4393 |
| Unchecked miss rate | 19.7924% | 19.8056% | 19.8006% | 19.6904% |
| Review units | 1635 | 1626 | 1652 | 1656 |
| Total output units | 6066 | 6049 | 6066 | 6049 |
| Absolute flagged duration (cs union) | 49534 | 49626 | 50312 | 50870 |
| CHECK per song | 13.1667 | 13.2500 | 13.2500 | 13.4167 |
| CHECK per recording minute | 2.8362 | 2.8541 | 2.8541 | 2.8900 |

Common total recording duration 334,251 cs. Absolute flagged duration
changes by +92 / +778 / +1,336 cs for B1/B2/B3. All alternatives
increase absolute CHECK; B1 reduces review units by 9, whereas B2/B3
add 17/21 units. B1/B2 reduce raw unchecked misses by 1/3 yet their
unchecked *rates* worsen because their own unchecked denominators shrink.
No missing shared workload field. The reason-frequency distributions
and exact-rate/denominator deltas are preserved in the aggregate.

| Exact quality gate vs B0 | B1 | B2 | B3 |
|---|---|---|---|
| CER nonregression | Pass | Pass | Pass |
| CHECK nonregression | Fail | Fail | Fail |
| Joint100 nonregression | Fail | Pass | Fail |
| Severe unchecked nonregression | Pass | Pass | Pass |
| Unchecked miss-rate nonregression | Fail | Fail | Pass |
| Meaningful gain | Pass | Fail | Pass |
| Absolute CHECK nonregression | Fail | Fail | Fail |
| Review units nonregression | Pass | Fail | Fail |
| Unique flagged duration nonregression | Fail | Fail | Fail |

Exact integer/rational gates and the current evaluator agree throughout.
These are diagnostic attribution rows, not eligible candidates; even
without that restriction all fail mandatory quality and/or workload
gates.

### Measured separate endpoint effects and interaction

| Integer quantity (new minus B0) | B1 start | B2 end | B3 both | Interaction B3−B1−B2+B0 |
|---|---:|---:|---:|---:|
| Character errors | −44 | 0 | −44 | 0 |
| CHECK | +1 | +1 | +3 | +1 |
| Joint hits ±100 ms | −5 | +1 | −6 | −2 |
| Joint hits ±50 ms | −8 | +1 | −9 | −2 |
| Severe unchecked | 0 | 0 | −1 | −1 |
| Unchecked misses (own denominator differs) | −1 | −3 | −12 | −8 |

**The 44-edit CER gain is reproduced by start-only, not end-only.**
There is no net text benefit from B2 on this same development cohort;
B2 yields one additional joint hit at both tolerances and improves
end-event geometry. The combined joint regression includes an additional
negative interaction of two hits, demonstrating nonadditive effects.
The three-line CHECK increase includes one extra interaction line.
Do not infer an end-induced recognition gain from B3.

| Input proposal accounting | B0 | B1 | B2 | B3 |
|---|---:|---:|---:|---:|
| Start proposed / accepted / rejected | 0/0/0 | 423/40/383 | 0/0/0 | 428/48/380 |
| End proposed / accepted / rejected | 0/0/0 | 0/0/0 | 442/163/279 | 442/163/279 |
| Final start bounds changed vs B0 | 0 | 39 | 0 | 47 |
| Final end bounds changed vs B0 | 0 | 1 | 161 | 162 |
| Songs with changed final geometry | 0 | 11 | 12 | 12 |
| Trackable final predictions | 507 | 507 | 507 | 507 |
| Invalid final songs / post-pipeline fallbacks | 0/0 | 0/0 | 0/0 | 0/0 |

In both active end arms, 244 rejected proposals fail the gain floor and
35 fail the score floor; the remaining 65 lines have no distinct end
proposal (50 incumbent-best, 15 recovered protected). B1/B3 start
rejections are respectively 356/357 below gain and 27/23 below score;
15 recovered lines remain protected. Start acceptance is 40 in B1
versus 48 in B3 despite the same predictor, consistent with joint
feasible-window/order effects; the interaction is measured rather than
assigned to acoustic causality. Disabled input bounds remain unchanged;
B1's one final end movement is a downstream recognition effect, not an
enabled end proposal.

### Boundary geometry and timing

Event matching is one-to-one per song and endpoint; denominators all
507 predicted and 363 reference events. The F1 formula is
2TP / (507 + 363). Timing units are annotation proxies, not independent
acoustic truth.

| Endpoint event | B0 TP / F1 | B1 TP / F1 | B2 TP / F1 | B3 TP / F1 |
|---|---:|---:|---:|---:|
| Start ±50 ms | 206 / 47.36% | 209 / 48.05% | 206 / 47.36% | 211 / 48.51% |
| Start ±100 ms | 271 / 62.30% | 271 / 62.30% | 271 / 62.30% | 273 / 62.76% |
| End ±50 ms | 87 / 20.00% | 87 / 20.00% | 102 / 23.45% | 102 / 23.45% |
| End ±100 ms | 152 / 34.94% | 152 / 34.94% | 172 / 39.54% | 172 / 39.54% |

For each row FP=507−TP and FN=363−TP. End-only exactly reproduces the
combined event-end gain (+15/+20 TP, +3.45/+4.60 F1 points at 50/100 ms),
with unchanged event-start counts. This supports *geometric end
refinement*, not a proven lyric-recognition improvement.

| Positive-overlap B0 coverage class | B0 | B1 | B2 | B3 |
|---|---:|---:|---:|---:|
| One-to-one reference | 131 | 129 | 137 | 133 |
| Split reference | 92 | 92 | 97 | 97 |
| Merged reference | 21 | 21 | 21 | 21 |
| Ambiguous reference | 117 | 119 | 106 | 110 |
| Fragmented (split+merged+ambiguous) | 230 | 232 | 224 | 228 |
| Truly uncovered reference | 2 | 2 | 2 | 2 |
| Zero-overlap predictions | 10 | 10 | 10 | 10 |
| B5 assigned references | 349 | 349 | 349 | 349 |

All arms have 14 unassigned references, 12 of which nonetheless
overlap at least one prediction. This is not proof of omitted vocals.
The full matching-sensitivity variants are retained in aggregate.

| Full rematched B5 absolute error (ms) | B0 | B1 | B2 | B3 |
|---|---:|---:|---:|---:|
| Start median | 60 | 60 | 60 | 60 |
| Start p90 | 3030 | 3030 | 2930 | 2870 |
| Start p95 | 3590 | 3610 | 3590 | 3610 |
| End median | 220 | 220 | 170 | 170 |
| End p90 | 3200 | 3200 | 3360 | 3360 |
| End p95 | 4690 | 4690 | 4670 | 4670 |

These are *rematched* B5 distributions; they are not effects on a fixed
pair cohort. The lower end median and worse end p90 motivate #69's
prespecified fixed-pair and assignment-churn audit. Do not assume
tail harm or a causal early/late endpoint bias from aggregate quantiles.

Stage time (seconds) B0/B1/B2/B3 = 18.381/7.074/7.362/7.293,
ratios 1.000/0.385/0.401/0.397. RTX 3070, CUDA 12.8, Torch
2.8.0+cu128; peak allocated 182,551,552 bytes (under 4 GiB). The
registered one-pass no-extra-warmup timing measures B0 first, so
cold-start/caching can affect these ratios. Report actual synchronized
stage measurements, not a claim that modified recognition is inherently
faster or comparison with #43's different absolute timing. Common
predictor cost is included for each alternative and thus sums of
per-variant times are not wall-clock time.

### Paired recording-group variation

All 12 validation songs are distinct recording groups. The shared scorer
uses seed 931, 2,000 paired whole-group resamples and leave-one-group-out
recalculation. Entries below show better/same/worse song counts and
descriptive 95% percentile intervals for *improvement* (positive is
better; quality-rate intervals in percentage points).

| Metric | B1 better/same/worse; interval | B2 better/same/worse; interval | B3 better/same/worse; interval |
|---|---|---|---|
| CER | 2/9/1; [−0.0168, 1.1845] | 1/10/1; [−0.0259, 0.0249] | 3/7/2; [−0.0249, 1.1761] |
| CHECK rate | 0/11/1; [−0.6356, 0] | 0/11/1; [−0.6135, 0] | 0/9/3; [−1.1674, 0] |
| Joint100 rate | 1/6/5; [−0.1808, 0] | 1/11/0; [0, 0.0519] | 0/7/5; [−0.1808, −0.0330] |
| Severe unchecked count | 0/12/0; [0, 0] | 0/12/0; [0, 0] | 1/11/0; [0, 3] |
| Unchecked miss rate | 2/6/4; [−0.1398, 0.1515] | 1/10/1; [−0.0736, 0.0630] | 2/5/5; [−0.1579, 0.4806] |
| Review units | 1/9/2; [−25, 53] | 0/11/1; [−51, 0] | 1/8/3; [−75, 36] |
| Flagged duration cs | 6/3/3; [−904, 562] | 7/3/2; [−2568.05, 210] | 6/1/5; [−3508.3, 270.15] |

Macro CER improvement B1/B2/B3 = +0.4612/−0.0015/+0.4597 pp.
Leave-one-group-out CER improvement for B1/B3 remains positive but
ranges from only +0.0091 to +0.4209 pp; the least favorable deletion
falls below the meaningful +0.10 pp threshold. The aggregate contains
all macro/leave-one-group-out vectors. These intervals are not confidence
about new recordings, because this cohort has repeated development
exposure.

### Disposition and next dependency

- **B1 start-only:** drop as an eligible candidate. It reproduces the
  recognition gain but fails joint, CHECK, unchecked-rate and duration
  workload protection. Do not carry start movement into an end-guard
  experiment.
- **B2 end-only:** keep only as the prespecified comparator for #69.
  End-event F1 and fragmentation improve, joint hits gain one, but
  there is *zero net CER improvement*, +1 CHECK and increased review
  units/duration; no meaningful #60 gain. Rematched p90 worsens.
- **B3 combined:** retain only as exact historical comparator. It fails
  CHECK/joint/workload and has measured negative joint interaction.
  Do not combine this rejected policy with another intervention.
- **#69 now warranted:** offline fixed-pair risk and rematching audit.
  All prediction slots are trackable, so fixed-pair effects can be
  independently computed without a new replay.
- **#70/#71 remain conditional:** the observed isolated end benefit
  is geometric, not a 44-edit recognition benefit. Proceed with only
  a preregistered guard whose specific risk pattern #69 actually
  supports; otherwise defer. Guarding B2 has no demonstrated path
  yet to the ≤1,948-error research target. No alternative threshold,
  combined guard, test, or production change is authorized by this
  result. Negative/inconclusive evidence is a valid disposition.

Focused synthetic suite 12/12 passed, including historical writer-shaped
reader/parity, both individually feasible but jointly invalid one-unit
moves, adjacent accepted end constraining next start, recovered fallback,
and opposite endpoint protection. Required CI and merge are recorded
in the implementation PR.
