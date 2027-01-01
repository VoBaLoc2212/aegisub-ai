# ADR 0057: Freeze supplied-lyrics timing gates before candidate outcomes

- Status: accepted (synthetic protocol, measured decision pending)
- Date: 2027-01-01
- Issue: #131 / Roadmap #96

## Context

The default Studio entry point now aligns supplied lyrics, not automatic
recognition. Recognition CER and historical V4 checkpoint experiments do
not establish accuracy of supplied karaoke units. A changed denominator,
lost unit, relaxed anchor or suppressed CHECK can manufacture a gain.
A comparator that fails part of the input contract cannot be represented
by a silently filtered success subset.

## Decision

Lock the KA09 v1 protocol as pure, exact integer-centisecond scoring,
with reference source IDs and normalized lyric/rest identity fixed before
outcomes. Preserve explicit anchors, compare both endpoints at inclusive
50/100 ms, count unmatched references as misses and count extras
separately. Report matched q50/q90 with support, actual CHECK and
unchecked denominators, absolute review units and duration, severe
unchecked, missing/invalid jobs, runtime and fallback. Group recordings
by family and report paired family deltas and local burden changes.

Bind the KA01 source, default model/config, normalization, input case
audit, reference cohort, family split, per-recording effective fusion
and each isolated candidate variant to a canonical receipt. An invalid
or unscorable input, receipt drift, unknown evidence, old-skill suite
mismatch, use of reference timing, or non-synthetic scope is ineligible.
No reference-based rematching or combination search.

Freeze zero timing/safety/burden regression margins, no new fallback,
runtime at most +10%, and an explicit meaningful improvement requirement
(0.20 pp joint hit gain; 1 pp and one fewer CHECK; 5% and one fewer review
unit; or two fewer severe unchecked), plus no per-family joint100
decrease. Equality is accepted only for a non-regression constraint.
The scorer uses exact arithmetic and returns false for missing support.

Only synthetic development is implemented; even a mechanics pass
always retains the stable model and cannot trigger production. Real
input access, training, untouched family evaluation or publication
requires a separate owner-authorized evidence decision.

## Consequences

A changed normalization/segmentation contract cannot be slipped into
the benchmark after candidate results. Optional segmentation or rest
suggestions need independently verified reference projection before
a new preregistration version. Strict controls can block a plausible
intervention; that is a valid negative outcome, not a reason to weaken
the gate. The protocol cannot attest producer truth or registration
chronology by itself; receipts are reproducibility, not signature or
consent. Full measured dispositions and independent old-skill regression
remain pending #131 and #114.

The cross-task synthetic KA01 receipt is auditable: the same Japanese
explicit-pipe boundary case is invalid on every path, so the full
comparator is blocked despite successful synthetic timing among the
valid cases. See [KA09 protocol](../KA09_REGRESSION_PROTOCOL.md).
