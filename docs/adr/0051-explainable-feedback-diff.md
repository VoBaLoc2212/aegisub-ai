# ADR 0051: Explainable offline subtitle correction relations

- Status: accepted
- Date: 2027-01-01
- Issue: #99

## Context

Manual subtitle revisions can edit, split, merge, add or remove rows.
Matching solely by array index or lyric string is unsafe, especially
for repeated choruses. F1a canonical snapshots do not provide durable
row-level edit lineage. F0 requires exact scoped payloads and does not
allow unpaired revisions to become acoustic training labels.

## Decision

Use a pure deterministic sequence diff with unique exact anchors,
time/text-aware bounded grouped alignment, explicit gaps and ambiguity
detection. Every row appears in exactly one relation; unresolved and
repeated alternatives remain visible and excluded by default. Keep UI
status separate from actual content changes, preserve exact Unicode,
whitespace and rests, expose signed centisecond deltas only where
comparable, and classify intentional style independently.

Provide a single-relation scope projection which emits only requested
timing, text and/or exact count fields; refuse incompatible or ambiguous
decisions. Text scope fails closed for exact unit-concatenation mismatch.
The client cannot prove consent, acoustic pairing or source identity;
current relations are unpaired, with no automatic training eligibility,
and the server must verify authoritative contiguous source membership.
This script is inert without explicit use, with no storage or network
side effects and no new review action.

## Consequences

The #101 review UI can show before/after relations and ask for explicit
decisions/consent. Alignment is a conservative heuristic, not sufficient
evidence of acoustic truth. Bounded unresolved regions remain available
for local inspection. Synthetic fixtures establish accounting,
scope-minimization and F0 contract interoperability; no data/model or
production change. See FEEDBACK_DIFF.md.
