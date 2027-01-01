# ADR 0050: Local feedback queue and transactional withdrawal

- Status: accepted
- Date: 2027-01-01
- Issue: #100

## Context

F0 defines a strict minimal feedback contract. Saving subtitles must not
implicitly collect feedback. Explicit local confirmations require a
separate lifecycle, authenticated job scope, idempotence, and safe
withdrawal even when project deletion races submission. No remote
transport or training is authorized for this milestone.

## Decision

Create namespaced versioned feedback tables lazily in the existing
private job SQLite DB. Use the same BEGIN IMMEDIATE transaction for
source validation, CAS revision checks, feedback append and job history
deletion. No new job schema migration or full duplicate timeline.
The immutable result digest, lineage, track and complete model receipt
are independently bound; unsupported provenance remains unpaired.
Only selected approved local-review projections are written. No upload,
research purpose, model admission, or remote state transition.

Use opaque event/idempotency keys and guarded semantic/before-relation
duplicate checks. Explicit supersession preserves prior receipt while
marking it inactive. The edited revision is browser-local opaque
evidence; compare-and-swap prevents stale tabs advancing from old heads
but cannot prove the browser's saved content. F1a/F2 invalidate stale
reviews.

Withdrawal/deletion removes approved content and digests, preserves
minimal tombstone/lifecycle, and prevents retries from resurrecting it.
Ancestor withdrawal quarantines dependent confirmations without
silently removing their separate local consent. Project deletion
redacts and clears its revision/parent history transactionally. Rollback
to older software leaves feedback tables inert; next successful F3
operation reconciles jobs deleted by old software.

## Consequences

Existing generation, Save, export, playback and history APIs remain
independent of contribution. F3 adds explicit authenticated routes only.
The database schema is local, and secure_delete is best effort:
backups/WAL are not guaranteed forensic erasure. No raw text or source
paths are returned in receipts. Future F4/F5 still need separate owner
approval and final evidence/consent/admission rules. Synthetic tests
are the only exercised feedback; no real data, network or model changes.
