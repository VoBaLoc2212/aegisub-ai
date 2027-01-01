# ADR 0077: Separate sharing approval and bounded local mock sync

Status: Accepted for isolated synthetic testing; production disabled.
Issue #104 F4b, Roadmap #96; depends on #101, #102 and #103.

## Context

Local F0/F3 confirmation, CL01 draft capture and CL02 history/activity
are not remote consent. A timeout can occur after server acceptance.
Deletion must not discard a pending acknowledgement or imply unlearning.

## Decision

Use a standalone mock-only client and separate current-review authority.
Require a fresh explicit scope/destination/purpose/retention/revision
preview and rights confirmation before creating a new immutable sharing
envelope. Keep the local source unchanged. Default paused; dispatch only
an explicit mock tick and verify authority before/after attempts.
Persist bounded canonical bytes, idempotency, claim, retries and minimal
ack/deletion receipts; prioritize withdrawal and stale cancellation.
Use #103 SQLite mock service exclusively. Forbid audio/features and
unselected fields. Add a separate synthetic browser demonstration, not
a real Studio route. See [F4b report](../MOCK_SYNC.md).

## Consequences

Save and export never trigger a transfer or depend on the queue.
Lost acknowledgements can reconcile exactly, and terminal or stale
consent cannot silently resurrect. Offline deletion is explicitly
unverified; logical mock withdrawal is not forensic erasure or
retrospective unlearning. No production activation, provider,
credentials, actual data or fitting. Live integration requires separate
approval, privacy/security review, actual source authority, durable
retention and storage operations and measured safeguards.
