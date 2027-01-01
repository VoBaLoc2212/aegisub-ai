# ADR 0049: Explicit source-bound saved feedback snapshot

- Status: accepted
- Date: 2027-01-01
- Issue: #98

## Context

The saved Studio timeline may differ from immutable generated output,
and the visible toggle does not identify which revision a review uses.
UI flags, file paths and row indices cannot prove source identity,
correction accuracy or contribution consent. Cross-tab changes and
CHECK retry revisions require explicit stale-review detection.

## Decision

Use one on-demand in-memory comparison adapter, independent of the
currently visible result. Re-read the validated existing saved timeline
and fetch immutable job/result from existing same-origin GET endpoints
only for explicit begin/check. Bind canonical integer-centisecond
subtitle payload, source/edited digests and validated retry lineage,
track and available checkpoint digest; UI status is separate. Current
family/decoder receipts are unverified, so snapshots always unpaired.

Keep one local saved timeline key; optional source job/origin metadata
is ordinary timeline state, not a feedback event. Legacy/imported
revisions remain local-only/unpaired. Invalidate on editor opening,
save, job/source changes and cross-tab storage notifications; explicitly
re-check live source and storage before confirmation. Never create
records, perform feedback requests, or hash on ordinary Save/preview/
export/open/toggle. A missing feedback module or storage access failure
cannot block normal editing.

## Consequences

#99 receives deterministic before/after canonical rows and status
observations; #101 must ask for explicit consent on selected changes
and recheck the active snapshot before future local queue submission.
No review UI or queue is implemented here. Unknown family/decoder
identity is never fabricated and no snapshot is sufficient evidence
for training. No model, data, holdout or serving change. See
FEEDBACK_SNAPSHOT.md for API, canonical payload and failure semantics.
