# ADR 0072: Separate sustain release decisions from duration allocation

- Status: accepted
- Date: 2027-01-01
- Issue: #138 / Roadmap #96

## Context

Length alone cannot distinguish a held vowel from repeated attacks
or silence. KA04 context allocation harmed a held-final challenge.
KA02 has only three admitted synthetic sustain annotations and no
independently matched acoustic features for this task.

## Decision

Keep KA04 unchanged current control. A single off-by-default
synthetic sustain-only intervention uses independent vocal,
continuity, attack and breath proxy frame scores, never targets.
Bound scan and endpoint movement, abstain on uncertain release,
repeat or breath evidence. Keep all starts, line anchors, explicit
rests, locked endpoints and unit identity. No training, combining
KA04/context, production integration or real data. Evaluate with
KA09 and preserve every failure; use exact existing ASS render
duration conservation.

## Consequences

Synthetic held errors improve, but one accompaniment mimic is
falsely classified as held and extended, worsening the non-held
subgroup and failing the paired-family gate. Actual default
comparator/runtime and full legacy parity are unavailable. Retain
stable regardless of aggregate toy gain; no fitting, rollout or
post-hoc retuning. Require independent real vocal/acoustic evidence
and separate owner authorization before measured comparison.