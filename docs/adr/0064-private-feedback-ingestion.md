# ADR 0064: Provider-neutral private ingestion with a synthetic local adapter

- Status: accepted
- Date: 2027-01-01
- Issue: #103 / Roadmap #96

## Context

Sharing a mutable model file or allowing users broad Drive write access
does not enforce per-record owner binding, scoped consent, replay-safe
receipt state, withdrawal, or model publisher isolation. Local F3
confirmation is not permission to share. The owner has authorized only
synthetic local research interfaces, not a provider, real transfer or
model update.

## Decision

Keep existing Studio and F3 untouched. Define a provider-neutral
authenticated begin/append/finalize/create/status/withdraw protocol,
with injected synthetic authentication and a separate private SQLite
mock. Verify exact declared manifest, size/checksum, canonical F0
projection, active authorized_share consent, rights, selected scopes/
purposes, owner and parent lineage. Reject local-only, unapproved
binary/assets and model release writes. Reserve per-owner/global
capacity before staging, keep separate stage/accepted and metadata-only
quarantine tables, and issue acknowledgement only after validated
stored bytes commit atomically. Exact replay returns the same receipt;
partial or interrupted transfer is never accepted.

Withdrawal redacts payload/manifest, records logical deletion and
retains minimal anti-resurrection receipts. Invalid descendants become
quarantined. No payload or auth material is logged; no record is
admitted to training by a storage receipt. Do not activate any route,
provider credentials, new external access, fitting or release.

For a separately approved shared service, recommend **private object
storage plus a transactional metadata database and application service**.
Drive may be useful for separately approved operator-managed archives
or immutable package distribution, but a shared writable file cannot
act as the authoritative multi-contributor ledger. A self-hosted
private DB/filesystem is appropriate for small controlled tests if
the owner accepts host security, capacity and operational recovery.
Object storage adds DB/object consistency and billing complexity;
use staging, conditional immutable objects, integrity checks, an
authoritative ownership/lifecycle ledger and reconciler rather than
assuming distributed atomic writes.

## Consequences and owner gates

The present implementation is synthetic-only: no live provider,
account, billing, cloud connection, production endpoint or actual
sharing. A later owner decision must select provider/account/region
and budget after checking current quotas/terms, approve authentication,
security/access/key design and publisher separation, exact sharing
scopes/rights and retention/deletion policy, recovery/monitoring and
real-data research admission. Review object-version and backup deletion
semantics; logical mock withdrawal is not forensic erasure or
retrospective unlearning. Details, comparison and reproducible checks
are in [PRIVATE_FEEDBACK_INGESTION.md](../PRIVATE_FEEDBACK_INGESTION.md).
