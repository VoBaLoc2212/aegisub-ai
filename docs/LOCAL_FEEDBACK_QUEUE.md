# Private local feedback queue (F3)

Roadmap #96, issue #100. This is the **local-only** persistence API for
explicit review decisions described in [FEEDBACK_CONTRACT.md](FEEDBACK_CONTRACT.md).
It does not collect on save, export, playback, close, retry, or job loading,
does not send anything to a provider, and does not perform dataset admission,
fitting, or release. F2 #101 supplies the [explicit review UI](FEEDBACK_REVIEW_UI.md).

## API

Use the existing authenticated loopback backend and `X-Aegisub-Key`.
Every path is job-scoped; the global local API key authenticates the operator
and is not a multi-user ownership system. No event or job content is
returned from an incorrect job scope.

| Method | Route under /api/v1 | Effect |
|---|---|---|
| GET | /jobs/{job_id}/feedback?limit=100&offset=0 | Existing job's paginated receipt-only list and current opaque revision digest |
| POST | /jobs/{job_id}/feedback | Explicitly submit one strict JSON v1 record (128 KiB) |
| GET | /jobs/{job_id}/feedback/{event_id} | Minimal receipt; exact tombstone scope works after project deletion |
| POST | /jobs/{job_id}/feedback/{event_id}/withdraw | Withdraw and logically erase approved payload/digests |
| DELETE | /jobs/{job_id}/feedback/{event_id} | Delete payload and mark durable tombstone |

POST consumes the *one* selected-scope F0 envelope, with Content-Type
application/json, not the full result/job, source file, or lyrics outside
the selected relation. In this MVP only local_only, purpose local_review,
active explicit consent, and scopes statistics/timing/text are allowed.
Only explicit correction, deliberate confirmed unchanged, or intentional
personal style is accepted. Uncertain/skip are not submitted, and a normal
CHECK clearance or EDITED flag provides no approval. Feature/audio scopes,
remote destinations, research consent, preferences and AI assessment are
not enabled by this API. Current generated jobs are unpaired unless future
independent provenance verification is designed; F3 specifically accepts
only the unpaired local-review case.

A new POST returns HTTP 201; an exact retry (same event ID, idempotency
key, canonical body) returns HTTP 200 with the existing receipt and no new
lifecycle event. An unchanged retry to a superseded-but-not-withdrawn
receipt returns its inactive receipt. Any terminal withdrawn/deleted/
quarantined event or conflicting ID/key returns 409, never reinserts.
Other job access returns 404. Incorrect binding/consent/record returns 422,
stale CAS/source lineage or unavailable immutable source/schema returns
409, excessive body 413, unsupported media type 415, storage full 507,
other storage failure 503. Details are fixed messages, never submitted
text, paths, or tracebacks. Standard local HTTP access logs may still
contain opaque endpoint IDs; do not expose those logs publicly.

### Revision compare-and-swap

The backend independently reads the succeeded subtitle/karaoke result
artifact under the same write transaction used by history deletion.
It recomputes the canonical `studio-subtitle-v1` source projection digest
with [F1a #98](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/98)
parity, verifies job identity, track, retry lineage, and verified complete
model checkpoint receipt. It rejects a forged before-side timing/text
projection not present as an ordered contiguous source relation. Both
scopes must match the same relation. The submitted edited revision is an
opaque client digest: the backend cannot inspect browser-local saved
state. Unknown recording-family and decoder receipts stay null; neither a
source digest nor source matching confers training eligibility.

After explicit review opens, GET collection returns
`{"current_edited_revision": null, "items":[]}` initially. The first
record for a new saved revision uses optional header
`X-Feedback-Previous-Revision` equal to the previously observed current
digest (omit if current is null). CAS advances only from that current
revision to a previously unseen revision. After success, further records
for the same revision omit the header or send the new current digest,
not the stale previous value. Exact idempotent retries remain recognizable
even after advancement. A stale tab or old historical revision is rejected
instead of silently rolling back the queue; the UI must invalidate a
review when saved data changes. A legitimate revert to a historical
digest does not become an active contribution automatically. It does not
block ordinary save/export.

Equivalent projected decisions and repeated exact before-side timing or
text relations cannot independently become active feedback across
different revisions; an explicit supersession of the conflicting active
parent is needed. Repeated identical text-only relations are conservatively
treated as conflicting because no trusted row identity exists. Empty
before sides and statistics-only scopes have no identifiable relation
key; exact semantic duplicates still conflict. These are local receipts,
not independent training votes; F5 independently enforces recording-family,
task-level deduplication and eligibility.

### Receipt contract

```json
{
  "event_id": "<opaque v4 UUID hex>",
  "state": "confirmed-local",
  "created_at": "<server UTC milliseconds>",
  "updated_at": "<server UTC milliseconds>",
  "superseded_by": null,
  "active": true,
  "decision": "corrected_timing",
  "operation": "timing",
  "scopes": ["timing"],
  "history": [
    {"state":"pending","at":"<server UTC milliseconds>"},
    {"state":"confirmed-local","at":"<server UTC milliseconds>"}
  ]
}
```

No text, timing, source digest, media, feature bytes, path, model receipt,
or user identifier is returned. Collection's current revision digest is
returned only in the authenticated job context for CAS. Scope/decision/
operation are derived from stored consented content, null/null/empty
after withdrawal or deletion. `active` means confirmation has not been
withdrawn, deleted, quarantined, or superseded; it is **not** training
eligibility. Server receipt times are not the consent grant time;
the validated immutable event retains the latter.

## State diagram

```mermaid
stateDiagram-v2
  [*] --> pending: explicit POST in transaction
  pending --> confirmed_local: validate and commit together
  confirmed_local --> withdrawn: withdraw
  confirmed_local --> deleted: delete event/project
  confirmed_local --> quarantined: ancestor withdrawn
  quarantined --> withdrawn: withdraw
  quarantined --> deleted: delete event/project
  withdrawn --> deleted: delete event/project
```

The on-disk state string is confirmed-local. Pending is a transactional
stage, not a durable unapproved draft. Queued and acknowledged are reserved
schema states only; there is no transition or transport endpoint in F3.
Supersession is a receipt link, not a second independent vote:
old immutable body is retained as history with `superseded_by` and
inactive status. Direct parent must be active and transitive ancestors
must be intact, same-job, same-source and acyclic. Withdrawal of any
ancestor quarantines separately confirmed descendants (inactive, body
not silently erased; they can individually be withdrawn or deleted).
No route reactivates quarantined or terminal records.

## Persistence, migration, rollback and deletion

The local job SQLite DB contains feedback_schema (version 1) and isolated
feedback_events, feedback_revisions, feedback_parents,
feedback_relations and feedback_lifecycle tables. Create transactionally
and lazily on explicit feedback access; no migration at normal startup,
save, playback or export. No global job schema/user_version change.
Unsupported feedback versions fail closed rather than downgrade. No
new source copies; only canonical approved record plus private metadata,
relation/anti-duplicate digests, CAS head history and minimal lifecycle
receipts. The same BEGIN IMMEDIATE job DB transaction serializes
submission with project deletion; no time-of-check/time-of-use gap
between job existence/source validation and feedback append.

Withdrawal or event deletion clears body, body and semantic digests,
per-event revision and relation keys; opaque event and idempotency IDs,
job scope, state/receipt times, supersession and parent links remain
to prevent resurrection/track affected lineage. The per-job revision
head/history stays private for stale-revision protection while the job
exists. Project deletion additionally redacts all related events,
deletes parent links and revision history, leaves only opaque
anti-resurrection receipts and closes lifecycle as deleted in the same
transaction as existing history removal. Job deletion semantics/response
are preserved; transaction failure restores project and feedback together.

Older code ignores these tables and can continue ordinary job work.
If rolled-back code removes a job without the F3 hook, the next
successful F3 feedback access reconciles orphan records to deleted,
redacts and removes their revision history. Until that reconciliation,
the private payload may still exist on disk. Unknown/corrupt schema
blocks feedback and safely blocks associated project deletion rather
than leave an untracked payload; unrelated save/export remain functional.
No automatic migration or recovery grants consent.

SQLite secure_delete is enabled on feedback writes; logical redaction
is not a forensic erasure guarantee (WAL/backups/filesystem copies may
retain prior pages). No unrequested VACUUM, checkpoint, backup deletion
or external transfer. Storage bounds beyond per-record/source size are
enforced by #102; see [FEEDBACK_STORAGE.md](FEEDBACK_STORAGE.md) for limits, aggregate usage and scoped retention. Local withdrawal cannot imply a remote
obligation since F3 has no remote data; future #103/#104 must keep
separately shared withdrawal receipts instead of discarding them.

## Synthetic verification

```powershell
python -m unittest discover -s tests -p test_feedback_queue.py -v
```

Integration tests use TestClient, synthetic result artifacts and temporary
SQLite stores. They cover auth/lazy schema, source digest parity
(including exact Unicode, rest and plain units), idempotency/semantic
conflict, wrong job, stale source/revision/retry, consent bounds, restart,
selected projections, supersession, ancestor withdrawal, transaction
rollback on injected SQLITE_FULL, unsupported schema, concurrent
submission/deletion and rollback-version orphan reconciliation. No
user data, media, holdout scoring, network requests or training is run.

Studio's aggregate-only local learning status and explicit existing controls
are documented in [LEARNING_STATUS.md](LEARNING_STATUS.md) (#129).
