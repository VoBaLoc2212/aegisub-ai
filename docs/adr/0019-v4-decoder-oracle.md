# ADR 0019: Validation-only V4 decoder oracle with fixed matches

## Context

The same whole-song CER can result from no useful hypothesis being
generated, proposal filtering, design policy rejection, or selection of a
different hypothesis. #35 supplies stable generated-candidate IDs and stage
outcomes. An oracle must not change the phrase assignment to flatter any
hypothesis, use held-out labels in generation, or mistake stage gaps for
causal ranking effects.

## Decision

Implement a pure schema-1 in-memory validation scorer that requires a caller's
pre-frozen 1:1 phrase-to-reference ID mapping, independent of candidate text.
Reject non-validation inputs before access, reject ambiguous/unknown matches,
and report both sides' unmatched coverage. Normalize with existing
`latin` and calculate exact character Levenshtein distance without importing
the model or feature stack. Include the incumbent in both candidate minima,
but exclude the implicit fallback from candidate-only exact recall.

Sum integer edit counts over the same matched reference character denominator
and derive nonnegative generated-to-surviving filter loss and
surviving-to-applied design selection gap. Treat generation survivors as
proposal-generation-filter survivors; design policy rejection and
not-evaluated outcomes are separate evidence, not proof of ranking causality.
Report actual normalized changes, improvement/harm, initially correct harm,
and precision with explicit denominators and null undefined ratios.

Require consistent selected IDs and final normalized text. Aggregate reports
only for matching design configs/split/schema/run and omit private rows from
aggregates. Keep private IDs and per-phrase rows local. Document the comparison
against concatenated whole-song CER and provide synthetic-only tests.

## Consequences

The oracle provides bounded diagnostic estimates for #37 and #38, not a new
production metric, calibration gate, model score or candidate promotion.
Actual validation replay and independent split/match verification remain
responsibilities of the later diagnostic runner. Unmatched reference/trace
rows need boundary analysis and must not skew paired scores. No test features,
training, raw media, checkpoints, existing evaluation functions, decoder
behavior, lock fingerprints or serving paths are modified by this decision.

See [metric glossary](../V4_DECODER_ORACLE.md) for API and metric definitions.
