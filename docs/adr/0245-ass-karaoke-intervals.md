# ADR 0245: Validate ASS timing before karaoke serialization

- Status: Proposed
- Issue: #245
- Date: 2027-01-02

## Context

The shared ASS renderer previously used independent expressions
for a word's start and end: the start was clamped to the preceding
cursor, while the end was clamped to the dialogue end. A second word
ending at 140 cs after a cursor at 150 cs would produce a negative
karaoke duration, move the cursor backwards and distort the duration
budget. Wholly out-of-dialogue, reversed and overlapping intervals
could also produce malformed karaoke, while invalid line timestamps
could reach ordinary ASS. An empty word list in karaoke mode produced
only a silent tag, dropping otherwise valid line text.

The legacy recognition/reflow path intentionally adjusts line heads
and tails using a timing profile, while retaining original recognition
word spans in the timeline. It must not lose valid lyric text when the
first/last word is partially trimmed by its line. Aligned lyrics and
manual edits normally already have word intervals contained within the
line. The accepted timestamp unit remains integer centiseconds.

## Decision

- Validate nonnegative integral centisecond timestamps (excluding
  booleans) and positive dialogue duration in the shared renderer,
  including plain export. This is not a global ban on overlapping
  dialogue lines, which ASS can represent.
- In karaoke mode, require raw ordered, non-overlapping nonnegative word
  intervals; explicitly supplied zero-duration units are valid only
  inside the dialogue, including touching endpoints, and retain their
  k0/kf0 tag and text. The only supported clipping is the existing legacy
  outer-edge projection: intersect the first word with the dialogue
  start and the last word with the dialogue end, and reject either
  if a positive word's intersection is empty rather than creating a
  new zero-duration unit. A single word may have both edges
  trimmed. Do not reorder, suppress, or truncate interior overlaps.
  Preserve the original timeline; the projection affects only the ASS
  string.
- Serialize each validated word span and its positive preceding gap in
  cursor order; add a trailing gap if needed. Thus emitted durations
  telescope to the dialogue duration. Preserve internal implicit gaps,
  explicit empty/whitespace rests, k and kf modes, CHECK flags, and the
  existing ASS text escaping. Normalize leading ASR padding only when
  it is absent from the supplied line text; preserve authored leading
  whitespace and whitespace-only rests.
- Ordinary export and the existing unaligned-word fallback serialize
  the line text without individual tags. Extend this fallback to empty
  word lists instead of dropping their text.
- Invalid dialogue or karaoke intervals fail explicitly with ValueError;
  the existing backend saved-timeline endpoint maps rendering errors
  to a safe conflict. Desktop API boundary schema/limits are separately
  tracked in #246; the legacy internal outer-edge projection does not
  imply that arbitrary external timed payloads should be accepted.

## Consequences

Validation and cursor emission are linear in the number of words; no
recognition, alignment, training, model weight or reference data change
is needed. For supported legacy profile inputs the same valid
first/last trims and dialogue endpoints remain. Overlapping/reversed,
wholly excluded or nonintegral word spans that previously
happened to render are deliberately rejected rather than silently
clamped. Ordinary ASS still does not depend on word geometry, and plain
fallback lines carry no karaoke tags.

The focused tests exercise both the shared low-level writer and
subtitle export entry points with synthetic inputs, including the
150/140 containment case and gaps/rests. Existing randomized reflow
coverage tests 100 synthetic profiles with inward/outward edge offsets.
No production checkpoint, recording or frozen test data is needed.
Windows/Ubuntu CI and CodeQL must still pass on the exact PR revision.
