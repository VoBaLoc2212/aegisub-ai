# ADR 0071: Synthetic bounded personal unit context table versus line offsets

- Status: accepted experiment; candidate rejected, retain #106
- Date: 2027-01-01
- Issue: #137 (KA08) / Roadmap #96

## Context

A local line-display offset does not capture all desired karaoke unit
boundaries. However, a style choice is not acoustic truth. Learning from
ordinary Save, generated copies, history or shared contributions risks
amplifying mistakes and contaminating the training corpus.

## Decision

Prototype a strictly synthetic, caller-owned, off-by-default local context
table only from F5-confirmed personal-style examples excluded by KA02 from
shared acoustic/text routes. Use deduplicated source-bound receipts, robust
family medians, minimum support and agreement, a bounded 80 ms adjustment,
30-day expiry, explicit withdrawal/reset and 64 KiB budget. No raw text or
audio persists. Compare the actual #106 profile alone and the same copied
line profile plus one unit-boundary intervention over disjoint invented
families, with no evaluation target timings provided to the candidate.

Preserve supplied identities/text, absolute rests, explicit locked cuts,
line and unit anchors, positive ordered nonoverlapping spans and CHECK
dispositions. Only shift existing contiguous unlocked spoken boundaries,
clamp or revert. Require explicit copy apply; mark copy as nontraining and
forbid repeated application or implicit admission. Undo, disable and reset
restore the source. Keep runtime, UI and stable model untouched.

The pre-outcome fixed synthetic comparison clears incremental workload
reduction but fails unit +/-100 ms, per-family safety, unchecked misses and
severe unchecked gates. Consequently retain the simpler #106 profile.
Do not activate the candidate or fit an adapter.

## Consequences

Synthetic gains are arithmetic behavior, not model accuracy. Actual
runtime, real independent family evidence, producer authorization and
arm-specific compatibility evidence remain unavailable. Further research
requires separate authorization and a fresh independently locked comparison;
shared model weights, real feedback stores and frozen holdouts stay unchanged.
