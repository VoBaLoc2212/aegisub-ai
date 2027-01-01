# ADR 0024: Audit phrase annotation and matching before model changes

## Context

The frozen Phase 0 validation replay matched 131 of 363 reference
phrases one-to-one under a strict positive-overlap graph, covering
3,773 of 11,786 reference characters. The remaining references include
split, merge, ambiguous and uncovered components. A small overlap can
connect otherwise plausible windows. Interpretation requires independent
audit of owner-supplied ASS label conventions and sensitivity to
matching rules, not more fitting or a favorable metric alone.

## Decision

Workstream A constructs a versioned, private **training-only** label
manifest. Verify expanded corpus receipt, approved pair and recording
group isolation, and timing supervision eligibility before extraction.
Inspect source ASS events with existing parser/lyric-layer and karaoke
grammar; bind raw events to verified staged lyric units using
authoritative event identity or a unique exact unit signature. Preserve
original display and derived unit boundaries, centisecond gaps and
overlaps, tag consistency, dispositions (retained, excluded,
quarantined), quality flags and separate start/end/gap eligibility.
Never silently repair ambiguous or malformed source events. Keep
negative gaps for analysis; retain valid overlaps without assuming
they are errors. Recognition-only material is not timing supervision.
Use receipt metadata to verify held-out isolation without loading
held-out audio, ASS contents, labels or features. Require a canonical
manifest digest and aggregate count reconciliation. Neither display nor
karaoke timing alone measures actual acoustic onset; report acoustic
accuracy as unavailable absent independent verified evidence.

Workstream B is separate and reads only the authorized fixed Phase 0
validation windows and available reference character counts. Require
published aggregate SHA receipts, identical minimal projections across
both arms, and exact B0 reconciliation before comparisons. Preserve
all positive or threshold-qualifying temporal edges for B0–B4; report
all prespecified absolute-intersection and IoU thresholds, B0 category
transitions, component sizes, actual zero overlap versus stricter edge
loss, and short-window sensitivity. B5 is a separate maximum-cardinality,
maximum-total-IoU assignment per song, with deterministic stable-ID
ties and exact costs. Independent start/end event matching at inclusive
50 and 100 ms maximizes count then minimizes absolute error. Report all
denominators, undefined values as unavailable, and reference character
coverage only when known, never reconstructed from lyrics.

The two audits use distinct fresh workspace-local output destinations.
No model, media replay, feature extraction, held-out test scoring,
training, model selection, serving change, or deployment follows from
the audit itself. Private label manifests, traces, identities and
individual timing rows stay local. Publish only code, synthetic
fixtures and aggregate English documentation.

## Consequences

Training label quality and sensitivity to measurement conventions can
be assessed independently; validation timing windows must never enter
the training manifest. A higher match count is not proof of better
segmentation. Persistent split/merge evidence together with reliable
training labels may justify #43 only after a separate decision; genuine
omission claims (#44) require independent evidence of missed vocal
phrases. If compatible input evidence is unavailable, mark the affected
workstream incomplete rather than inventing labels or windows. No
existing checkpoint, lock, source or historical replay is overwritten.

See the [boundary sensitivity protocol](../V4_BOUNDARY_SENSITIVITY.md)
for B's formulas, variant definitions, output schema and commands.
## Measured decision (2027-01-01)

Both audits completed. The training-only manifest retains 3,147/3,161
verified staged labels and reproduces its canonical digest on repeat;
3,147 start/end and 2,717 gap labels are eligible. Display/start offsets
and non-text timing are documented, with acoustic onset unavailable.
B0 reproduces 131/363 one-to-one references; B5 temporal assignment
matches 349/363, demonstrating substantial sensitivity to the
conservative graph. Split/merge persists with minimum overlap thresholds,
and independent endpoint F1 at 100 ms is 62.30% start versus 34.94% end.
See the [measured report](../V4_BOUNDARY_AUDIT_REPORT.md).

Recommend a separately authorized #43 controlled boundary-predictor
benchmark using verified annotation-proxy labels and prespecified
metrics. Defer #44 absent independent omitted-vocal evidence (only two
strictly zero-overlap references). No automatic fitting, production
change, test inference, model release or selection of a favorable
matching rule.
