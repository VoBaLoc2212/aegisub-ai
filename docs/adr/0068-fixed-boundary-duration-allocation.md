# ADR 0068: Lock fixed-boundary duration controls before candidate outcomes

- Status: accepted (synthetic experiment; no promotion)
- Date: 2027-01-01
- Issue: #133 / KA04 / Roadmap #96

## Context

The current With Lyrics acoustic decoder may use optional installed
duration-1 and onset fusion. Line endpoint accuracy alone does not
establish internal karaoke timing. Explicit source lyrics, rests,
gaps and timing anchors are constraints, not available duration.
The KA01 actual comparator and real acoustic authorization are absent.

## Decision

Use unchanged synthetic source allocation as fixed-boundary control,
a minimum-first uniform diagnostic and one preregistered context
candidate. Do not change serving or installed prior. The candidate
uses only current spoken durations, a source median tempo, fixed
phonetic text-class and final-position weights, conservative duration
caps and exact integer centisecond capacity-constrained largest-remainder
rounding. Preserve line bounds, exact source IDs/text/locks/review,
explicit rests and existing implicit gaps. Split adjacent spoken runs
at these fixed constraints; require at least 8 cs per feasible sung unit.
If any run cannot satisfy the minimum or bounds, abstain on the
entire line unchanged, not a partial retiming.

Consume the fresh F5-backed KA02 duration view and independent fixed
synthetic challenge cases only. Freeze parameters before outcome;
use references for scoring only, not allocation. Report inclusive
line/unit start/end/joint hits, length vs endpoint q50/q90, class
and scenario support, workload, all abstentions and k/kf export
conservation. Uniform is not a second registered candidate. KA03
alignment, KA05 sustain and KA06 pause candidates stay off.

## Consequences

On the fixed synthetic cases, context improves pooled joint50 but
challenge hit count is unchanged and held-final duration error worsens.
Uniform increases severe unchecked misses. Actual acoustic comparator,
runtime and independent old-skill receipts are unavailable; #131 gate
does not authorize review or promotion even for an otherwise passing
toy score. Keep stable/default off, do not fit, relax capacities or
tune on these results. Retain unchanged source fixed-duration control
for independent sustain/pause work; preserve explicit rests.

No actual media, weights, user feedback, corpus, validation/frozen
set, provider or serving path is opened or modified. See
[KA04 report](../KA04_FIXED_DURATION.md).
