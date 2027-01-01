# ADR 0020: Separate temporal coverage from V4 recognition diagnostics

## Context

A decoder oracle cannot distinguish a missing word from a missing live phrase
window. Matching by lyric similarity would contaminate oracle recall. A
reference-window experiment is useful only as a validation diagnostic, not
as a deployable timing mechanism or a whole-song CER result.

## Decision

Define an independent, time-only bipartite graph between the reference and
live phrase intervals in integer centiseconds. Intervals are half-open;
every strictly positive intersection creates an edge. Touching boundaries
do not overlap. Classify reference phrases using connected components:
one-to-one matched, reference-only uncovered, one reference to multiple
predictions split, multiple references to one prediction merged, and
multiple references to multiple predictions ambiguous. Keep unmatched
predictions separately. Equal overlaps retain all edges, rather than using
text or an arbitrary winner. Sort all output IDs and reject invalid windows
and duplicate IDs within either side.

The reference-window helper is validation-only and accepts only explicit
unresolved one-to-one IDs. The caller owns a frozen candidate search and
incumbent fallback; it receives the live phrase ID and window endpoints,
not labels or reference IDs. Search both windows with identical settings,
then compare minimum character edit counts after generation using the
same Latin normalization and distance as the V4 oracle. Require a live
oracle miss; distinguish edit-count improvement, equality and worsening
from exact recovery. Return private rows and additive aggregate counts;
never write or alter deployed predictions.

## Consequences

All reference phrases reconcile to exactly one category and predictions
reconcile to overlapping or unmatched. Tiny overlaps can conservatively
produce split/merge/ambiguity; such cases are not silently selected.
Reference labels and times remain in the offline diagnostic only. The
paired denominator is distinct from whole-song metrics. This code does
not perform real replay, establish a new training target, or claim model
improvements. The next diagnostic runner must verify frozen context, search
identity and parity with the original live oracle before interpreting
paired recovery results.
