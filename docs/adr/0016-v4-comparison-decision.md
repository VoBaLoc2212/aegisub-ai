# ADR 0016: Reject matched-budget V4 candidates and diagnose decoder coverage

## Context

The verified expansion adds eight train pairs without changing held-out
identities. A fresh, equal-budget control/expanded comparison (Issue #30)
completed 2,500 updates each. Expansion improved paired-view phrase-window
CTC CER by 0.1103 percentage points at stage C but selected end-to-end
validation CER was unchanged at 16.7826%. CHECK declined by two lines
relative to control while two joint hits were lost; both selected no
recognition rewrite and failed the meaningful-gain gate. See
[V4 controlled comparison](../V4_CONTROLLED_COMPARISON.md).

## Decision

Retain Singing V3 + Timing V2 as production; archive both candidates
privately with their original immutable ineligible locks. Do not run the
frozen regression test, promote a candidate, repeat the experiment merely
to obtain a favorable score, or tune CHECK thresholds against historical test
errors. The next recognition experiment must first quantify incumbent,
generated-before-filter, surviving, and actually applied candidate error on
the same development reference denominator. Distinguish correct-incumbent
harm and missing/split coverage; use reference-window scoring only as an
offline segmentation diagnostic. No reference-derived information may
enter deployed generation or ranking.

## Consequences

This avoids confusing small known-window gains with end-to-end improvement
or lowering CHECK by hiding errors. Recognition, ranking, segmentation or
timing changes will be selected according to the measured development
bottleneck and independently gated. Stable serving assets and data remain
unchanged; no test budget is consumed. Retain the cache/receipt/parent
dependencies so validation remains reproducible.
