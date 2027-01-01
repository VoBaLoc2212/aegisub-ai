# KA05: isolated sustain-only release refinement

**Issue #138 / Roadmap #96. Decision: NO-GO; retain stable.**

## Controls and evidence

The preregistered implementation is 64ec9f25f72c9c7a6d390b7efaeddc00d8366402,
built from exact KA04 local control 2f79d1b05af41d317f51dd3ae9a5a810ca835155.
Use KA04's actual unchanged-source allocate_line(mode=current), not the
unpromoted KA04 context/uniform experiment. KA04's held-final challenge
had median duration error worsen from 150ms to 210ms in the context
arm; challenge-only joint hit counts did not improve. KA05 therefore
does not combine duration allocation, segmentation, KA03 onset moves,
KA06 pause detection, recognition, or CHECK calibration.

KA02's actual fresh sustain view has three admitted synthetic labels:
one held, one repeated, one silence, two families. Manifest digest
dbaa157f6a4a420a0f838a2461c079eb79aa3a247ebd1850c9ee7834b831d0e1.
These are independently explicit labels, not identified by duration.
No independently matched sustain frame evidence for these three
labels is available, so zero are scored or fitted. Their disposition
is recorded rather than generating a feature oracle from their
corrected timings. Twelve separate hypothetical challenge recordings
(12 distinct synthetic families) have hand-authored source geometry,
held/repeated/silence/uncertain annotations and independently
constructed frame intensity distributions. These describe synthetic
steady/decaying vocal continuity, repeated attacks, accompaniment
periodicity, breath gaps and contradictory cues, not audio recordings
or measured acoustic extraction. Some deliberately disagree with
target releases. An explicit reference-mutation test proves predictors
and synthetic scores do not depend on targets or labels.

## Intervention and conservation

Off by default. Pure function refine_line accepts the current KA04
line, finite four-channel proxy array (vocal confidence, continuity,
new attack, breath, [0,1]) on exact 0-origin 20ms selected-track
clock, duration and two matching track values. No reference argument,
trained parameters, feature extraction or production imports.
Fail closed for malformed scores, clock, track or baseline.

Scan from 8cs after each existing onset, capped at original release
+20cs plus 6cs confirmation budget, next unit start, original
line end and 400cs scan bound. Second attack >=0.70 or breath
>=0.60 makes the focus uncertain. Require uninterrupted strong vocal
AND continuity (both >=0.65) for at least 36cs; then three quiet
frames (vocal <=0.25, continuity <=0.45) without renewed continuous
evidence. A short clean decay is non-held. No clear release or
remaining scan budget means abstain: no movement. A clear held
release may move the original endpoint by at most ±20cs, only within
the line, before the next unit, and with at least 8cs duration.
Lock a unit's specified end exactly; preserve every onset, unit ID,
text, explicit rest, row bound/anchor and existing CHECK metadata.
Only anonymous remaining gap may grow/shrink; no rest is inferred or
created. Test validated invariant before returning; unsupported
geometry or invariant failures restore source allocation. Max 65,534
frames and KA04's 512-unit/line limit. No candidate code is used by
Studio, worker, export or production selection.

## Results

One candidate frozen before measurement; no tuning after outcomes.
All 12 lines / 24 units present and matched in each arm; no extras
or missing. Twelve focus units have independent labels: 7 held,
4 non-held (1 repeated, 3 silence), 1 uncertain. Uncertain remains
in hypothetical timing denominator, but is not a positive or negative
classification label. Every focus classification, including five
candidate abstentions, is visible.

| Focus scenario | Label | Current signed release ms | Candidate signed release ms | Candidate outcome |
|---|---|---:|---:|---|
| Steady | held | -160 | -20 | extend |
| Quiet decay | held | -200 | -20 | extend |
| Final | held | -160 | -20 | extend |
| Overlong | held | +180 | +20 | shorten |
| Locked end | held | 0 | 0 | lock retained |
| Explicit rest guard | held | -120 | 0 | extend without consuming rest |
| Clipped budget | held | -40 | -40 | unresolved, unchanged |
| Repeated vowel | repeated | 0 | 0 | secondary attack, unchanged |
| Accompaniment tail | silence | +140 | +140 | unresolved, unchanged |
| Breath gap | silence | +60 | +60 | breath conflict, unchanged |
| Mimicking tail | silence | +100 | +300 | **false-held extension, harm** |
| Uncertain | uncertain | 0 | 0 | unresolved, unchanged |

| Focus metric | Current | Sustain-only |
|---|---:|---:|
| Held median absolute release error (ms, n=7) | 160 | 20 |
| Held P90 absolute release error (ms) | 188 | 28 |
| Held mean signed release error (ms) | -71.43 | -11.43 |
| Held early cut count (< -50ms) | 4 | 0 |
| Held excessive extension (> +100ms) | 1 | 0 |
| Non-held median absolute release error (ms, n=4) | 80 | 100 |
| Non-held P90 absolute release error (ms) | 128 | 252 |
| Non-held mean signed release error (ms) | +75 | +125 |
| Non-held excessive extensions | 1 | 2 |
| False held calls on non-held | 0 (disabled) | 1/4 |
| Held classification on held | 0 (disabled) | 6/7 |
| Focus uncertain/abstained | 0 (disabled) | 5/12 |
| Moved endpoints | 0 | 6 |
| Max abs next-onset drift | 0ms | 0ms |

The mimic case is a deliberate negative, not an opportunity to adjust
thresholds: the proxy cannot know whether a high-continuity acoustic
tail was intended as a sung vowel. Three non-held cases are abstained;
the clipped-budget and uncertain cases also remain unchanged. One
held classification is locked and cannot shift. The candidate
does not change any non-focus start either; all 24 unit onsets remain
identical. Exact ASS centisecond tag duration conservation checked by
KA04's original export checker (k/kf, positive durations, source unit
number in kf, complete line sums): 24 checks per arm, 48 total.

## KA09 comparison and limitations

| Metric | Current | Sustain-only |
|---|---:|---:|
| Line start/end/joint ±50/100 ms (each) | 12/12 | 12/12 |
| Unit start ±50/100 ms | 24/24 | 24/24 |
| Unit end and joint ±50 ms | 16/24 | 21/24 |
| Unit end and joint ±100 ms | 18/24 | 22/24 |
| Unit start median/P90 (ms) | 0/0 | 0/0 |
| Unit end median/P90 (ms) | 0/160 | 0/54 |
| CHECK | 1/12 | 1/12 |
| Reviewed units | 2/24 | 2/24 |
| Flagged time | 1400ms | 1400ms |
| Unchecked misses | 6/22 | 2/22 |
| Severe unchecked | 1 | 0 |

This is a **toy** KA09 comparator using unchanged KA04 source
geometry; the actual KA01 default/fusion worker and real runtime
are unavailable. Registry receipt
c77a81fc07f40211a2cd9595a9d46c2deeed4eb77da9e67a8c4d447678393a17
pins all synthetic source/frame inputs, exact labels separately,
fixed synthetic family split and one variant. No actual model weights.
Toy fusion status off/no fallback is not real fallback evidence.
Independent full old-skill regression receipts and actual runtime
are unavailable; corresponding KA09 gates block. Most importantly,
unit joint100 paired family gate **fails** with five better,
six unchanged and one worse (-50pp for the worst family). Aggregate
timing gains do not override non-held harm. The candidate introduces
one false sustain and worse non-held median and P90. No release,
candidate promotion, threshold tuning, actual fitting, new real
data access or frozen scoring. This is evidence that real independent
vocal vs accompaniment evidence is needed, not evidence of model gain.

## Reproduce (workspace-local only)

~~~powershell
.\workspace.bat -- -B -m unittest discover -s tests -p test_ka05_sustain.py -v
.\workspace.bat -- -B -m aegisub_ai.v2.ka05_experiment --candidate-commit 64ec9f25f72c9c7a6d390b7efaeddc00d8366402
~~~

Nine focused tests cover exact current switch parity, bounded
release shifts, held/non-held/uncertain distinction, target
independence, malformed evidence and clock/track, explicit rest/locks,
actual KA02 admission recheck, both existing ASS export tag modes,
deterministic comparison, negative subgroup and the blocked KA09 gate.
Receipt is aggregate synthetic output, with scenario names only.
Follow ADR 0072. Handoff to KA09 and #114: retain Singing V3 +
Timing V2 and unchanged KA04 control; require separately authorized
verified independent acoustic evidence, real comparison and complete
held/non-held family support before considering fitting or release.