# V4 phrase coverage and paired boundary diagnostic

## Purpose

Issue #37/P0.4 separates temporal coverage failures from recognition
errors before making decisions about decoder search. It is an offline
companion to #36's candidate oracle, not a change to V4 inference, CHECK,
training, karaoke, model selection, or serving.

## Deterministic temporal matching

Call `classify_coverage(references, predictions)` once per song. Each input
is an iterable of `PhraseWindow(phrase_id, start_cs, end_cs)`, containing
no lyric text. IDs are nonempty strings unique within their own side;
the same ID may occur in both namespaces. Times are nonnegative integer
centiseconds, and end must be strictly greater than start. Boolean,
fractional, reversed and zero-length intervals are rejected.

A reference interval R and prediction P are linked iff

```text
max(R.start_cs, P.start_cs) < min(R.end_cs, P.end_cs)
```

All positive overlaps create edges. No text, overlap threshold, nearest
neighbor, or best-candidate tie-break is used; equal overlap is retained.
Connected components classify each reference exactly once:

| Category | Component reference : prediction count |
| --- | --- |
| matched | 1 : 1 |
| uncovered | 1 : 0 |
| split | 1 : more than 1 |
| merged | more than 1 : 1 |
| ambiguous | more than 1 : more than 1 |

A component's rows include all member IDs, even if their direct overlap
sets differ. Prediction-only components are counted as unmatched
predictions. Row order, component member order and unmatched ID order
are deterministic (lexicographic IDs). `CoverageReport.aggregate()`
contains only counts; `coverage.matched_pairs()` yields 1:1 ID mappings
for `v4_oracle.score_trace`. The sum of the five category counts equals
reference_total. The sum of unmatched_predictions and
overlapping_predictions equals prediction_total. Counts are per reference
or per prediction as named, not component counts. A small overlap can
join independent phrases and create ambiguity, intentionally favoring
conservative diagnosis over optimistic matching.

## Paired experiment API

The next runner uses a single validation-only, frozen song context.
It should build windows from verified reference labels and the actual
live phrase IDs and search intervals used for the candidate trace, not
post-design timings that differ from the original generation window.
Keep candidate search independent of reference text. Obtain unresolved
IDs from the one-to-one oracle rows with positive generated_min_edits.
Then call:

```python
report = paired_boundary_diagnostic(
    split="validation",
    coverage=coverage,
    reference_text=reference_text_by_id,
    search=frozen_search,
    unresolved_reference_ids=unresolved_ids,
)
```

`frozen_search(predicted_phrase_id, start_cs, end_cs)` returns an iterable
of raw candidate strings. The caller must freeze the model, features,
incumbent text, search budget, candidate construction, and all other
settings. Include the same incumbent fallback in both arms to reproduce
#36's generated oracle. If no candidates and no fallback are returned,
the distance is the number of normalized reference characters (all
deletions); no hidden alternative is added.

The helper rejects any non-validation split before invoking search,
rebuilds the supplied coverage report from its time-only rows to verify
membership, and rejects missing, duplicated or non-1:1 unresolved IDs
before any callback. For each ID it calls the same callback first with
the live window and then the reference window, using the same predicted
phrase ID. It generates both arms for all IDs before reading reference
text values. It normalizes with `latin` and scores each candidate using
the pure shared `v4_oracle.cer_distance` function. Empty normalized
references are invalid for this paired diagnostic. Live oracle exact
hits are rejected: this is explicitly a miss-only cohort.

The runner must independently ensure the rerun live edit count equals
the frozen #36 generated_min_edits for the same ID. A divergence signals
a search/context mismatch and invalidates the experiment. This helper
cannot prove purity of an arbitrary caller closure, as it intentionally
does not load any model, files or features.

## Output, privacy, and interpretation

`BoundaryReport.rows` contains private IDs, live/reference windows,
character denominator, minimum edits, exact flags, and outcome. No
candidate or reference text is included in returned rows. Even these
rows must stay inside the authorized workspace. Only aggregate output
is appropriate for an English public report. The aggregate includes:

- pairs, chars (the normalized reference character denominator);
- live_edits/reference_edits and live_exact/reference_exact;
- recovered (fewer edits), unchanged (equal edits), worsened (more edits);
- exact_recovered and exact_lost (exact transitions; exact_lost must be
  zero on a valid miss-only cohort).

Recovered + unchanged + worsened = pairs. Reference exact hits are
a subset of recovered. Across songs, sum these additive counts before
calculating rates; if the denominator is zero, report the rate as
unavailable. Paired CER is edits/chars on the selected matched misses,
not the full validation corpus CER. Coverage totals include all
references, while paired replay excludes all split, merged, ambiguous,
uncovered and already-resolved phrases.

Recommend a boundary-focused experiment (#42) only if the paired
recovery evidence warrants it; omission-focused work (#44) requires
evidence of uncovered reference phrases. Ambiguity alone cannot
establish which intervention is needed. Neither reference timestamps
nor text may enter live inference. Never substitute reference-window
results for deployed predictions.

## Verification and limits

Synthetic coverage tests cover zero overlap, touching intervals, empty
lists, exact IDs in separate namespaces, equal overlap/ambiguous graphs,
split, merge, order permutations, duplicate IDs, invalid intervals,
reconciliation, callback validation gates, reference access after
generation, normalization, fallback treatment, and edit-count versus
exact recovery. No private replay, audio feature extraction, training,
held-out evaluation, or model release is performed here. Real coverage
and paired results are deferred to #38.
