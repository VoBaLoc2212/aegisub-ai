# ADR 0069: Segmentation suggestions are reversible synthetic proposals

- Status: accepted for prototype; production deferred
- Date: 2027-01-01
- Issue: #135 (KA07)

## Context

KA02 exposes text-scoped synthetic split/merge structures, while KA01 maps
Romaji source spans and Japanese row readings. KA09 explicitly requires
fixed source unit IDs; a changed segmentation cannot be scored as the same
unit merely because its text or timing is similar.

## Decision

Rebuild the fresh KA02 synthetic projection and use only exact text plus
existing cut pattern matches. Conflicts, unseen text, unverified/uncertain
Japanese readings, explicit pipes, confirmed marks, illegal character
cuts, gaps, rests and anchored unit boundaries abstain rather than infer a
reading or consume pause time. Preserve original surface and normalized
source text, unchanged unit clocks and positive spans; new boundaries use
mechanical allocation and new proposal IDs.

Provide a separate synthetic editor-preview module with explicit
accept/reject/undo on a local copy, not loaded by the product. No change
to the user's actual timeline or any learning labels. Report independent
segmentation cut metrics and unchanged KA09 fixed-ID structural diagnostic
separately; retain the alternate same-text counterexample and fail the
production decision instead of weakening the protocol.

## Consequences

The synthetic heuristic can suggest a wrong merge and the fixed-ID
diagnostic detects unmatched/extra units and unchecked misses. Real
producer integration, independent #126 pairing, a preregistered new
projection/version and owner-authorized evidence are prerequisites for
further research. Keep existing tokenizer, serving and holdouts unchanged.
