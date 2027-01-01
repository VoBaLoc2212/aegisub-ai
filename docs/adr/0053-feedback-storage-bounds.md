# ADR 0053: Bounded feedback admission and explicit scoped retention

- Status: accepted
- Date: 2027-01-01
- Issue: #102 / Roadmap #96

## Context

Private F3 receipts share a database with ordinary jobs. Repeated edit
snapshots, receipt metadata, staging files and hardlinks can make
unbounded capture or misleading free-space estimates dangerous. Ordinary
editing and exports must not depend on contribution; no historical
project/training cleanup is authorized.

## Decision

Charge canonical approved delta bytes plus bounded metadata allowance and
parent-link overhead. Enforce configurable project/global byte and record
caps, inclusive of tombstones, and a disk reserve under the existing
BEGIN IMMEDIATE admission transaction, after any idempotent retry check.
Capacity failure is an explicit HTTP 507 and never evicts data or
implicitly grants consent. Withdrawal and reads bypass admission caps.
Report shared SQLite bytes separately; do not claim exclusive page cost.

Report metadata only for a dedicated flat, bounded feedback-file store.
Staging primitives reserve before write and retain references and
protected states. Unknown files and directories, linked or reparse
objects, changed identities, active jobs, pending transfers and retained
evidence are protected. A dry run has no data mutation. Cleanup requires
the explicit confirmation header and exact project-scoped candidate
token, recomputed while locked; candidate identity is rechecked before
unlink. Report projected and successfully unlinked unique logical bytes
and observed free-space delta separately. No automatic cleanup, real
producer, outside directory scan or transport is activated.

Show aggregate usage locally only when the explicit review is opened;
browser timeline bytes are local-only estimates. Storage availability
does not govern Save or export. Document limits, recovery, retention and
cooperating-writer assumptions in [FEEDBACK_STORAGE](../FEEDBACK_STORAGE.md).

## Consequences

Receipt counts can remain full after withdrawal. Increase an approved
cap or reduce body bytes through explicit withdrawal; never erase
anti-resurrection receipts merely to reclaim count capacity. A crash
before registration leaves protected unknown staging material; crashes
during cleanup can leave a protected missing registry entry. Physical
allocation may differ from logical bytes. The local workspace owner
must exclude adversarial concurrent filesystem mutation by third-party
writers. Future batch capture and sync must reuse this admission and
retention interface without silently enabling them.
