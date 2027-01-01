# Feedback storage budgets and scoped retention (F12)

Roadmap #96 / issue #102. This extends the local-only F3 queue. It does
not enable draft capture, transport, acoustic evidence or learning. The
normal subtitle job, browser-local Save changes, playback and export do
not depend on feedback storage availability.

## Default limits and accounting

Set these optional positive decimal integer environment variables for the
local backend; absent values use the following defaults. Invalid values
fail closed only when using feedback storage. Existing data is not evicted
when a limit is lowered.

| Variable (prefix `AEGISUB_FEEDBACK_`) | Default |
|---|---:|
| QUEUE_BYTES | 67108864 (64 MiB) |
| PROJECT_BYTES | 8388608 (8 MiB) |
| QUEUE_RECORDS | 8192 |
| PROJECT_RECORDS | 1024 |
| FREE_RESERVE_BYTES | 268435456 (256 MiB) |
| STAGING_BYTES | 67108864 (64 MiB) |

Every new accepted event consumes its exact canonical selected-scope body
bytes, a conservative 4096-byte logical metadata allowance (event, relation,
revision and lifecycle/index overhead), and 512 bytes per parent link.
Both global and project limits and the local free-space floor must pass
inside the same job DB write transaction as admission/CAS. No duplicate
row or revision is created on refusal; exact accepted retries do not
consume capacity. Withdrawals and receipt reads are still available when
new submissions are refused. The record count includes retained
tombstones; this prevents creating unbounded receipts via withdrawal loops.
The sizes are policy charges, not exact SQLite page attribution: the job
database and its WAL/SHM are shared with ordinary projects, and reported
separately as logical on-disk bytes. No VACUUM, checkpoint or DB deletion
is prompted by this feature.

The review dialog makes a best-effort explicit aggregate read. It shows
the queue/project charged bytes versus caps, current project's browser-local
timeline UTF-8 bytes (including old key if retained), managed-file logical
bytes and estimated eligible abandoned bytes. It does not read unrelated
project timelines, send timeline payloads, scan the wider workspace or
automatically invoke cleanup. Browser bytes are an encoding size estimate,
not the browser's actual quota accounting; ordinary timeline persistence
retains existing browser quota handling. The API also exposes aggregate
counts and per-category staging, temporary audio, logs and diagnostics
metadata. No paths, file IDs, content or job IDs appear in a usage report.

File accounting is restricted to the dedicated flat `feedback-files`
directory under the private backend store. No such directory is created
until a future explicitly authorized producer calls the staging primitive.
Inventory is bounded to 4096 entries and reads metadata only. Logical bytes
sum regular-file directory entries; unique bytes count known device/inode
pairs once (per-category subtotals are independently deduplicated and may
not sum to the global unique total). Unknown identity is never claimed as
unique or reclaimable. Multi-link files are intentionally protected even
if both names are in this store, rather than estimating external references.
Historical media, model caches, training outputs and job logs are never
traversed or included in feedback staging totals.

## Retention matrix

| Material | Automatic collection? | Eligible for confirmed cleanup? |
|---|---|---|
| Saved browser timeline / original project / export | No | Never |
| Local queue body, CAS state, active and superseded receipts | Explicit review only | Never through this tool; existing deliberate withdrawal can redact body |
| Withdrawal or deleted tombstone | No new body | Never; anti-resurrection lineage retained |
| Pending or interrupted transfer, active job, referenced file | No producer enabled | Never |
| Retained diagnostic or training evidence | No producer enabled | Never; reference/state must remain protected |
| Unknown, missing, linked, reparse-point or changed staging file | No | Never |
| Registered, expired, abandoned, unreferenced, unchanged single-link file of a terminal project | No producer enabled | Only after exact dry run + independent confirmation |

Future staging code can use `FeedbackFiles.stage` for bounded exclusive
writes, entering pending with a reference. Before writing it reserves
global staging bytes under the SQLite write lock. A producer may update
state/reference metadata using `register`; owner/category and identity
cannot change. All cooperating producers must observe that lock and
register their reference state before use; no mapping of arbitrary
filesystem paths is accepted. An interruption before registration leaves
an unknown protected file, still counted toward the staging cap. New
write reservations may fail until an operator resolves unknown files.
There is no enabled real producer in F12 and no automatic retention timer.

## Explicit invocation and recovery

Existing loopback authentication (`X-Aegisub-Key`) protects these routes:

- `GET /api/v1/jobs/{job_id}/feedback-usage`: aggregate report; no feedback
  schema migration or filesystem write.
- `GET /api/v1/jobs/{job_id}/feedback-cleanup`: dry run; reports counts,
  eligible logical bytes and opaque plan token. No file or ledger mutation.
- `POST /api/v1/jobs/{job_id}/feedback-cleanup`: separate operator action.
  Provide exactly the fresh token in `X-Feedback-Cleanup-Plan` and
  `X-Feedback-Cleanup-Confirm: DELETE_EXPIRED_ABANDONED_FEEDBACK_FILES`.
  No filename/path argument, history scope or wildcard exists. The server
  recomputes the exact candidate set and metadata under a write transaction.
  A changed scope or candidate fingerprint returns 409; inspect a new plan.
  Immediately recheck regular-file identity/link count before each unlink.
  Individual OS failures are counted, not retried. The response reports
  projected bytes, actual successfully unlinked unique logical bytes,
  removed/failed files and observed filesystem free-space delta. The last
  figure may be noisy because of allocation, compression or other activity;
  logical bytes are not a promise of physical free space.

The directory is flat, links/reparse points are rejected (including the
dedicated root itself), and directory entries are never traversed.
The transaction excludes cooperating Studio/feedback writers, including
leases registered by future producers. This does not claim safe concurrent
cleanup against an adversarial local process with write privileges over
the same private store: such processes must not alter this directory. A
crash after unlink but before SQLite commit leaves a missing protected
registry entry, reported on the next dry run; there is no automatic
deletion/recreation of historical evidence and no assertion of forensic
erasure. Corrupt/oversized inventory fails closed.

On HTTP 507, Studio explicitly reports the failed contribution and keeps
the existing timeline, partial successful receipts and local retry identity.
Save and export remain available if their own storage has room. Inspect
usage, withdraw unwanted consented bodies if desired, increase an approved
logical quota if receipt count is exhausted, or free unrelated space
through the normal operating-system tools independently. Do not delete
historical projects or tombstones to bypass admission. Physical disk
exhaustion can affect any operation; F12 cannot manufacture free space.
Offline review and ordinary exports do not require external connectivity.

## Synthetic verification

Run from the workspace-controlled test environment:

```powershell
python -m unittest discover -s tests -p "test_feedback*.py" -v
node --test tests/studio_feedback_ui.test.js
node tests/studio_feedback_review_smoke.cjs
```

Synthetic Windows fixtures test 12 F12 cases, including concurrent
admission (one 201 and one 507), idempotent retry while full, global and
project limits, low disk, withdrawal and unaffected ordinary render,
hardlinks across staging/outside fixtures (42 logical bytes, 21 unique,
zero reclaimable), actual Windows symlink/junction protection, absent
registry, protected references/pending jobs, stale plans, exclusive
pre-write reservation and exact confirmation. One cleanup fixture predicts
and unlinks 11 unique logical bytes; every protected file is unchanged.
The existing real isolated Chrome fixture verifies aggregate usage appears
only on explicit review and the 507-specific message via synthetic HTTP
response; separate API fixtures exercise the real 507 backend. All
previous 15 browser smoke checks remain. No actual historical cleanup,
private content, external transfer, model fitting, or frozen scoring.
