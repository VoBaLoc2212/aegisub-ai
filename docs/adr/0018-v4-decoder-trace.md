# ADR 0018: Private, opt-in V4 decoder proposal tracing

- Status: accepted
- Date: 2027-01-01
- Issue: #35 (P0.2)
- Roadmap: #33; downstream #36 and #37

## Context

The V4 decoder's final proposal list loses generated hypotheses and their
first rejection rules. Empty lists may indicate a search shortcut, no
candidate evidence, a conservative paired-view filter, or segmentation
failure. A filtered proposal can pass generation yet fail a design or
remain unvisited after an earlier correction applies. These cases must
be separated before offline oracle scoring.

## Decision

Use an explicit DecoderTrace in v4_decode.proposals and design.
Preserve generation, ranking, gating and fallback behavior; use the
original tie order and record the actual rule visited. Deduplicate text
while recording every executed source label. Assign deterministic local
phrase/candidate identities independent of ranking; attach surviving rank
to the record. Account for search skips separately and every unique
candidate through first rejection or survival, then every survivor through
the design's rejection/applied/not-evaluated outcome. A collector can
record several designs without rerunning searches.

The trace is returned only by explicitly calling to_dict. Normal decode
and serving results do not contain traces. Reference text must not be
provided to generation/ranking; downstream scoring can use trace records
only in separate offline code. Keep records private in the authorized
workspace; report aggregate counts, not actual candidate strings.

See docs/V4_DECODER_TRACE.md for schema, usage and conservation checks.

## Consequences

This diagnostic instrumentation is not a new recognition model and does
not change training, test splits, serving locks, calibration policy or
release status. Tracing uses memory proportional to candidates and designs;
only enable it on bounded offline workloads. Synthetic tests establish
mechanics and exact trace-on/off parity. Actual oracle scoring, coverage
analysis and any performance claims remain downstream work.

## Alternatives considered

- Store traces on normal serving artifacts: rejected for privacy and
  interface stability.
- Generate more candidates whenever tracing is enabled: rejected because
  resulting oracle coverage would not represent the actual decoder.
- Count early skipped searches as rejected candidates: rejected because
  that invents candidates and breaks denominator interpretation.
- Treat unvisited design survivors as threshold failures: rejected because
  those comparisons were not executed.
