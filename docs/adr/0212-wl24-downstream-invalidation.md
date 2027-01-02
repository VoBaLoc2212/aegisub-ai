# ADR 0212: Explicit WL18 membership pin for synthetic proposal lifecycle

## Context

A #128 synthetic proposal pins the previous F5 manifest and F6 plan.
WL18 adds independent confirmation expiry, revocation, lineage and scope.
An unchanged legacy receipt is insufficient to authorize a WL18-dependent
mock proposal after independent confirmation withdrawal.

## Decision

Add an explicit optional WL18 context to the synthetic ledger, persist its
exact receipt digest, verify current membership against F5 and the exact
task/targets/label/family/contributor/split plan on every consideration and
review and again before mock receipt commit. Omission or mismatch on a
bound row fails closed and cancels that row, which cannot reopen. Legacy
unbound synthetic rows retain their old behavior. No real executor,
training or network consumer is attached.

## Consequences

Synthetic fixtures can demonstrate zero active membership for revoked
examples and zero executable proposals. Historical canceled rows may
retain mock audit receipts; no secure erasure claim is made. Real
authorization requires independent durable authority and separate approval.
The final #212 receipt must use integrated #196 and be recorded before
#194; repeat the gate cross-check when #194 is integrated.
