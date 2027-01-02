# ADR 0097: Fail-closed consent and receipt lifecycle preflight

## Context

Roadmap #177 issue #212 separates synthetic consent preflight from later
downstream invalidation. Local activity consent must not authorize a
receiver, training or changes to ordinary project state. Previously an
unknown receiver withdrawal could succeed without storing a tombstone,
and expiry removed the replay barrier.

## Decision

Use a serialized receiver transaction and bounded digest-only tombstones
for both withdrawal and expiry. Reject new receipts at capacity instead
of evicting replay barriers. Keep the receiver disconnected from Studio
and training; exercise only in-process synthetic requests. Verify the
browser policy, session, workspace and failure handling independently.
Keep existing legacy policies separate; report currently inaccessible
opt-outs without resetting unrelated data. Deliver a second receipt only
after #196 synthetic downstream invalidation is verified and before #194.

## Consequences

Withdrawal and expiry remove live receiver payloads logically, not
forensically. Tombstones consume bounded capacity; a future deployment
would require a separate approved migration and replay-resistant
retention protocol. One-step browser opt-in does not prove consent for
a remote recipient or correctness. No owner pilot, fit or release is
authorized by the synthetic preflight, and legacy opt-out gaps remain
a gate. See [WL24 lifecycle](../WL24_CONSENT_LIFECYCLE.md).
