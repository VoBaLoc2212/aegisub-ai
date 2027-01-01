# CL07: Verified reference alignment and scoped review (#126)

## Status and boundary

Synthetic-only offline implementation; no actual verified reference
producer, new Studio capture, persistence, contribution, fitting,
transfer, test-set evaluation or serving change. Existing F2 Review
corrections and A/B audition remain available for ordinary local review
and never activate this synthetic verifier. CL07's optional audition is
not implemented; its result is a structured review object containing
both sides, exact centisecond deltas, correspondence, provenance and
rejected reasons, not a new production widget or training label. The real
pairing producer remains unavailable as documented in
[CL06](REFERENCE_PAIRING.md).

## Reusing the alignment and review contracts

The Python entry point is aegisub_ai.feedback.reference_alignment:
review_reference(source, reference, request, authority, pair_receipt,
history). Before inspecting lyric content, it revalidates the exact CL06
receipt against the separate synthetic-mode authority. It then validates
bounded canonical payload shape, integer media-duration bounds and
recomputes both F1a canonical revision digests. A stale/unpaired/rejected
or ambiguous receipt returns a blocked disposition with a reason and
structural unresolved row denominators; no alignment, lyric projection
or scope is emitted. A verified receipt alone never grants rights.

The fixed examples/feedback/cl07_diff.cjs private stdin/stdout adapter
imports the actual #99 frontend/feedback_diff.js (no duplicated row
matcher). Node 22 is available in the existing CI; the synthetic tool
requires a local Node executable. It never takes arbitrary script
paths or media paths, does not retain input or output, and maps process
failure/timeout to bounded alignment_unavailable. The original F1b
dynamic-programming bound is 100,000 cells and group bound 6. CL07 also
bounds each timeline to 512 rows, input to 1 MiB, units per line to
512, grouped unit diagnostics to 4,096, and subprocess duration to
20 seconds. No production backend, API or dependency configuration
is changed.

F1b combines unique exact-payload anchors, time overlap, normalized
text affinity, monotone dynamic programming and ambiguity detection.
CL07 additionally requires every constituent row to overlap an actual
row interval on the other side (not merely a large envelope across
gaps). Chronologically reordered input, one-sided insertion or
omission, uncertain/repeated text, many-to-many, zero overlap and
duplicate spans are rejected as positive corrections and remain visible
with exact original rows. The original row order is never sorted or
rewritten. Exact matches may inform alignment metrics, but unchanged
rows are not corrections and cannot be approved as corrections.

Each relation has its F1b operation, zero-based original source and
reference row indices, before/after content, signed centisecond envelope
and comparable unit deltas, ambiguity reason and explicit review_reason,
relation_kind, pairing receipt and projection_scope_availability.
Relations reconcile both denominator arrays in monotone original input
order. The separate conservative unit diagnostic flattens units within
each relation with zero-based row-local/unit-local indexes. It requires
exact joined text, actual time overlap for each participant, never merges
an empty/nonvocal rest into a vocal group and tests alternative exact
1:1/split/merge matches of at most six units. Repeated overlapping
same-label competitors, incompatible labels, many-to-many or other
nonunique correspondences abstain rather than invent unit deltas.
Unmatched units and the unresolved remainder remain in both unit
denominators; no changed time is applied. The local unit diagnostic is
not an acoustic verifier and does not claim a normalized F5 unit range.

## Explicit grouped approval and deduplication

history is a separate, synthetic-mode cl07-history-v1 ledger with
entries containing workflow (manual_save or imported_replacement),
recording_family, source_revision, audio_track, source_indices and
event_receipt. This models a trusted list of previously used source
spans, not live queue data or authority a client can assert. A source
span shared across generated/edited revisions is reserved once,
regardless of workflow; any overlap excludes the whole current relation.
Unknown source revision in the same family/track blocks review rather
than guessing normalized unit correspondence. Repeated ledger receipt,
malformed entries or unavailable authority fail closed. This is more
conservative than a future unit-range-specific ledger and can reject
legitimate non-overlapping unit corrections within a reused line.
History is not persisted or mutated by this prototype; callers cannot
treat repeated preview calls as a durable idempotent transaction. Actual
F3/F5 lifecycle, reservation, lineage, withdrawal and admission would
be separately required before any producer activation.

The review receipt binds the exact report including source/edited,
ASS/selected-track and pairing receipt, recording family, audio ordinal,
and history digest. project_group freshly regenerates that review and
requires schema cl07-approval-v1, exact review_receipt, explicit
confirmed=true, per-relation selections of id/scopes/decision and an
explicit exceptions list. No implicit approval of unlisted neighbors;
duplicate ids and selected exceptions reject the entire group.
The actual #99 projectRelation adapter yields F0 fragments with only
approved scopes. Corrected timing requires unambiguous relation and
conserved exact text, with no unresolved unit correspondence; changed
or uncertain units can still be shown but cannot yield timing scope.
Text and statistics have the existing F0 bounds and exact text
concatenation requirements. Timing-only projection contains only
integer times and rest flags, no lyrics, unit text, full row, or
unselected data. Fragments lack the actual F0 event identity, consent,
model receipt, independent normalized unit range, moderation and
acoustic evidence: they are review-only, never admitted. No user
consent is inferred from synthetic confirmation or verified pairing.

For future F2 integration, expose the same reason and scope availability
without modifying existing editor, source payload, selected reference,
saved timeline, or audition track. Use the exact scope token, fresh
snapshot check and independent F5 authority; do not invent model
receipts or let CL07 operate on unpaired real snapshots. See
[explicit review](FEEDBACK_REVIEW_UI.md) and
[F5 admission](FEEDBACK_ADMISSION.md).

## Fixed synthetic evaluation

Twelve invented, hand-labeled cases in alignment_fixtures.py, no real
lyrics, recordings or dataset access. Relation precision = exact
(source-index group, reference-index group) matches / predicted positive
mappings; recall = exact matches / hand-labeled unambiguous mappings.
Unchanged exact matches count toward alignment metrics only. Ambiguous,
unpaired or unmatched relations are not positive mappings. Row-index
baseline pairs equal indices until the shorter timeline ends, never
abstains, and does not support split/merge.

| Case | Source | Ref | Gold | CL07 correct/positive | Index correct/positive | Abstained relations |
|---|---:|---:|---:|---:|---:|---:|
| Shift and rest | 1 | 1 | 1 | 1/1 | 1/1 | 0 |
| Split | 1 | 2 | 1 | 1/1 | 0/1 | 0 |
| Merge | 2 | 1 | 1 | 1/1 | 0/1 | 0 |
| Insert | 2 | 3 | 2 | 2/2 | 1/2 | 1 |
| Omit | 3 | 2 | 2 | 2/2 | 1/2 | 1 |
| Repeated near | 2 | 1 | 0 | 0/0 | 0/1 | 2 |
| Repeated far | 2 | 2 | 2 | 2/2 | 2/2 | 0 |
| Zero overlap | 1 | 1 | 0 | 0/0 | 0/1 | 1 |
| Reordered | 2 | 2 | 0 | 0/0 | 0/2 | 3 |
| Many-to-many | 2 | 2 | 0 | 0/0 | 0/2 | 1 |
| Unrelated | 1 | 1 | 0 | 0/0 | 0/1 | 1 |
| 85 to 80 | 85 | 80 | 79 | 79/79 | 1/80 | 0 |
| Total | 104 | 98 | 88 | 88/88 | 6/96 | 10 |

CL07 precision 100% (88/88), recall 100% (88/88), source mapped
95/104 (91.35%), reference mapped 90/98 (91.84%). Both denominators
fully reconciled, 104/104 and 98/98. Row-index precision 6.25%
(6/96), recall 6.82% (6/88), nominal source coverage 96/104
(92.31%) and reference coverage 96/98 (97.96%), illustrating why
coverage alone is unsafe. The large fixture has 72 unchanged mappings,
six merges and one split: 79 relations accounting for all 85 and 80 rows.
Ten abstained relations in the negative cases; all unavailable/unmatched
rows remain visible. Repeated execution returns identical results.
Unit-level tests cover shifted boundaries, explicit empty rest and
unfilled gap, split, incompatible 2-to-2 segmentation, and timing-only
scope minimization. Structural fixtures deliberately exercise the
implemented mechanics and do not establish real-song performance,
generalization, actual human rights, recording identity or release
quality. Usable real training samples: zero.

## Reproduce

From the isolated checkout with workspace Python and Node:

    python -m unittest discover -s tests -p test_reference_alignment.py -v
    python -m aegisub_ai.feedback.alignment_fixtures
    node --test tests/studio_feedback_diff.test.js

The focused CL07 tests cover exact scope and paired revision binding,
stale/deleted authority, actual overlap, deterministic mappings,
deduplication across manual/import, group exceptions, unapproved scope,
timing-only payload, unchanged originals, unit-denominator reconciliation
and hand-labeled fixture comparison. No Chrome, full-suite, real data,
media, frozen test, model fit or inference is part of this isolated run.
