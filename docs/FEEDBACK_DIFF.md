# Explainable offline subtitle diff (F1b)

Roadmap #96 / #99. This module compares the explicit in-memory
[F1a snapshot](FEEDBACK_SNAPSHOT.md). It does not open storage, fetch
media, submit feedback, change the timeline, grant consent, or train.
The existing canonical snapshot deliberately lacks durable per-row edit
lineage. No relation here claims such lineage.

## Public browser / Node API

`StudioFeedbackDiff.compare(snapshot)` returns a frozen
`{relations, counts, has_correction}`. Every source and edited row is
accounted for once, in original sequence order. IDs (`r1`, `r2`, ...)
are transient within one comparison. Source/edited indices are zero-based.
Each relation exposes exact before/after canonical rows and separate UI
status observations, operation, change reasons, the signed envelope and
where comparable per-unit deltas, ambiguity reason, available scopes,
and explicit decision options. Status-only changes are not corrections.
A byte-equivalent canonical timeline produces no corrections even if
status changes; undo/all edits returned to original is a no-op. Original
canonical rows are copied, not mutated. A relation may be a candidate for
review but all have `default_included=false` and
`training_eligible=false`.

Unique exact payload anchors establish monotone sequence boundaries.
Between anchors a bounded dynamic program scores time overlap/proximity
and textual affinity with explicit gaps and groups of up to six rows.
The algorithm detects optimal alternative alignments and nearby repeated
lyrics; it does not declare a winner when evidence is ambiguous.
Adjacent opposing gaps are shown together as ambiguous rather than
pretending to know whether two unrelated rows are replacements. Splits,
merges, insertions, removals and many-to-many relations are visible.
Large unmatched blocks exceeding the 100,000-cell bound are reported
as unresolved rather than doing unbounded work. Exact repeated rows in
an otherwise identical sequence are a no-op, not an ambiguity to resolve.
Alignment-only whitespace folding and codepoint bigrams are not label
normalization. Unicode graphemes, spaces, punctuation and nonvocal rests
are retained exactly. Missing durable lineage and possible near-equal
alternative alignments are fundamental limitations; this is not a
semantic or acoustic correctness oracle.

The signed integer centisecond deltas use after minus before: start,
end and duration. Unit deltas are provided only for comparable aligned
unit sequences, not fabricated for different segmentation. Rest flags
and positive-duration spaces/gaps remain distinct. The global timing
envelope uses the earliest start and latest end; rows remain in exact
canonical order. An intentional style choice remains a non-acoustic
decision. No status flag, including CHECK/EDITED, can establish a label.

## Selected payload projection

For a single explicitly selected relation,
`StudioFeedbackDiff.projectRelation(diff, relationId, scopes, decision)`
returns the F0 `{event_kind, operation, decision, relation_status, payload}`
fragment, not a complete event. The caller supplies fresh snapshot
identity/digests, scope-specific consent and contract metadata only after
explicit user confirmation. A separate selection must be projected per
relation; no unselected neighboring rows or source indices are included.
The queue is responsible for validating identity and exact contiguous
before-source membership against its own authoritative source receipt,
not trusting this client.

* Timing contains only line/unit bounds and rest flags, never lyrics.
* Text contains only the exact line/unit text, segmentation and rest flags,
  no timestamp/duration values. If canonical row text is inconsistent
  with the exact F0 concatenation of its unit strings (including whitespace),
  text scope is unavailable; no silently reconstructed labels.
* Statistics contain exact before/after line and unit counts only.
* Ambiguous, skipped or uncertain relations cannot be projected for
  correction. Unchanged confirmation is an explicit separate decision,
  not automatic consent. Status-only is not a contribution.
* The adapter rejects inappropriate scope/decision combinations and
  limits projected JSON size to leave headroom under the F0 envelope cap.
  Current F1a snapshots are unpaired; the relation remains unpaired even
  when its review alignment is ambiguous. It cannot gain training
  eligibility through projection.

This is an offline visibility and data-minimization interface for #101;
the current module provides no new action on ordinary Studio editing,
saving, preview, reopening, export or toggling. The script is loaded
inertly through both direct backend Studio and the Docker frontend.
See [FEEDBACK_CONTRACT.md](FEEDBACK_CONTRACT.md) for the validated F0
envelope and consent requirements.

## Synthetic verification

Fixtures are checked into `examples/feedback/v1-diff.json` and contain
only invented text. The matrix covers exact and duplicate no-op,
timing with gap, Unicode replacement, split, merge, insert, remove,
repeated-text tie, many-to-many, nonvocal rest, status-only, whitespace
mismatch, reorder and unrelated replacement. Across 15 fixtures:
25/25 source rows and 24/24 edited rows accounted for, 25 relations,
14 changed, 7 ambiguous, 1 status-only and 8 correction candidates.
Every relation is excluded by default, with 0 training-eligible.
Ten synthetic scope-projection envelopes exercise the shared F0
validator, canonical source membership, consent/scope minimization and
unpaired rejection from training admission. Node tests also exercise
signed unit deltas, exact whitespace, timed rests, intentional style,
explicit unchanged confirmation, ASS k/kf roundtrip and bounded blocks.
These are fixture results, not real-song model accuracy or validation.
No media, training dataset, checkpoint or frozen holdout is accessed.

CL07's synthetic-only reference alignment, grouped review projection and
deduplication boundary are documented in [REFERENCE_ALIGNMENT.md](REFERENCE_ALIGNMENT.md).
