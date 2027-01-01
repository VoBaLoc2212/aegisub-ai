# ADR 0059: Interpretable on-device display timing baseline

- Status: accepted
- Date: 2027-01-01
- Issue: #106 (F11/CL10) / Roadmap #96

## Context

A human may want display subtitles early or hold them after singing.
Those choices are not necessarily acoustic corrections; CHECK, Save
and Generate history cannot establish such semantics. The shared
feedback queue does not represent consent for an on-device profile.

## Decision

Offer an off-by-default, browser-only display profile separate from F2
review and ordinary timeline editing. Only explicit confirmations
of unambiguous 1:1 display-edge changes with identical lyrics and
absolute units/rests can enter a strict bounded store of opaque receipts
and integer offsets. Upsert by source-bound row key; supersede by
confirmed revision and discard incompatible prior group receipts on
confirmed source change. Withdrawal, disable and reset are explicit.
Use same-origin Web Locks, exact profile bytes and saved-revision guards.

Recompute robust median from at least five examples spanning two local
job groups, clamp each offset to 500 ms. This is a display baseline, not
independent recording evidence. Apply only to an explicit in-memory
copy, bounded by existing neighbor gaps, media and absolute karaoke
unit intervals. Skip ambiguous, CHECK, overlapping, inverted or
unsupported rows. A/B comparison and copy-only export preserve both
AI and saved timeline bytes. Mark display exports and reject known
marked copies at correction import. No profile capture in normal
Save/history, no network call, acoustic label, or model update.

## Consequences

The profile may return neutral or change no rows; Web Locks or browser
storage failures do not interfere with ordinary editing. Output is not
a lossless ASS project and a stripped marker is not proof of acoustic
provenance. Future admission must independently verify provenance and
consent. KA08 receives a reproducible median baseline; actual adapter
fitting and promotion remain separate.
