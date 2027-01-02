# WL08 — annotation error attribution protocol (#185)

Status: **locked pre-outcome protocol; actual analysis pending WL06**.
No real inference, audio access, fit, candidate score, or acoustic ground-truth claim
in this issue's protocol implementation. WL02's five-recording strict annotation cohort
is fixed; all 107 candidate dispositions remain as recorded by WL02. This describes
ASS display-time errors on that cohort, not new songs or independent vocal onsets.

## Exact definitions

Use WL07 target-blind forced monotone matching and exact canonical unit spans.
The private adapter takes trusted WL07 matched index pairs (reference/prediction);
never matches by time, reinvents prediction identities, or uses source labels in
inference. A missing/invalid attempt has no eligible prediction pairs. Every
reference line and every reference unit gets one primary category. Extra valid
predicted lines/units are separately reported; never include them in the reference
denominator. WL07 retains invalid prediction and attempt counts separately.

Signed endpoint bias = prediction minus annotation, integer cs. Duration
residual = end bias minus start bias. For matched pairs, primary classification:
1. Both absolute endpoint differences <= 5 cs: within_50ms.
2. Exactly one endpoint exceeds tolerance: signed early/late start or end.
3. Both exceed tolerance and same sign with absolute duration residual <= 5 cs:
   early/late shift.
4. Otherwise duration_distortion.
5. Unmatched references use unmatched_reference independently, without imputing
   any timing error.
Each reference has one category; categories sum to reference count. Optional overlapping
descriptors: early/late start/end, duration_error if abs residual >5 cs; drift if
matched unit residual relative to its matched line start bias exceeds 5 cs.
Internal drift is a descriptive residual, not an acoustic cause or prediction
of actual edit operations. Errors use signed means, interpolated q50/q90 and support;
absolute pooled endpoints have their own distribution. No support means null.
The number outside within_50ms is a diagnostic opportunity count, not measured
user workload or proof that a candidate can recover them.

## Frozen strata

Labels are independent of candidate output. Tempo is unknown unless independently
supplied BPM (<=90, 91–139, >=140); never infer musical tempo from caption duration.
Line durations <=200, 201–500, >500 cs; spoken units per line <=8, 9–16, >16.
Repeat means exact text repeated in the recording; rests derive from reference
annotations. Unit duration >=100 cs is a long annotation, not a sustained vowel;
held/not-held/uncertain must be independently adjudicated or unknown.
Report exact denominators and overlapping strata separately. Sparse = fewer than
3 recording families or 10 reference items; sparse strata remain visible but do
not support an experiment-priority or generalization claim. These are descriptive
support floors, not a substitute for Roadmap #177 learning gates.

## Paired stable versus fusion-off

Fixed view: intersection of reference identities matched in both arms; same
reference items in both endpoint-MAE estimates, count intersection and arm support.
Rematched view: each arm's own matched reference items, potentially different
support, so compare only alongside absolute coverage. Per-family difference =
other minus stable (positive harm), with family-balanced mean, q50, q90,
worst-family and nonempty support. No data-dependent timing rematching. Full
reference denominators, extras, primary causes and per-arm matched support remain
in the per-arm summaries. No statistical significance or causal conclusions.
Use WL09's actual confirmed operations only if separately collected; do not equate
CHECK or error descriptors with work. No new experiment if failure mode lacks
adequate support; compare isolated candidate with stable, not pooled arms.

## Reproduction and handoff

`python -B -m unittest tests.test_wl08_attribution -v` in a guarded isolated
worktree. Synthetic gold exercises all primary categories, overlapping descriptors,
reference/extra conservation, unknown/sparse strata, fixed vs rematched support,
bad mapping, missing arm and null denominator. Rules digest from `protocol_digest()` before baseline results:
`ba3ac68b690cfe7c3684cc9776f1bb162f285014fd580a2b6c723bf4d06a1688`. WL06 should retain WL07's private
matched index ledgers for each registered attempt; report only aggregates publicly.
No filenames, personal IDs, lyrics, or raw references are published.

Real results, actual family effects, and rank of WL11–WL15 are unavailable until
WL06 attempts are registered and scored. Only after actual descriptive results
can a priority be selected; absent support records an explicit defer. Keep stable
and all prior negative dispositions unchanged. No fit or release.
