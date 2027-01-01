# F4b — optional sharing queue, isolated local mock

Issue #104 / Roadmap #96. **Simulation implemented; production remains
disabled.** The real Studio, API, worker, local review, export and
storage paths are unchanged. No live endpoint, provider credentials,
real project, media, capture, external transfer, admission, fitting,
model publication or frozen evaluation. This is a separately launched
synthetic browser demonstration and durable local test interface, not a
production sharing panel.

## Explicit approval and its boundary

The prerequisite is a current, independently verified local F0/F3
explicit confirmation, not a Save, draft, edit status, activity counter,
history entry, personal style, agent judgment or generated prediction.
The mock authority models that check without reading the real F3 DB.
It invalidates a review when its committed revision changes, is revoked
or its synthetic project is deleted. The underlying F0 local record
remains immutable and local_only. No automatic migration to shared
consent.

1. Choose scope and purpose on an initially unchecked separate form.
   Scope may be timing, text or statistics, only if present in the
   current local review. Raw media and acoustic feature references are
   forbidden, not merely unchecked. A correction cannot remove the
   scope required by its decision. Aggregate statistics alone may not
   stand in for a timing/text correction.
2. Preview the exact scope field summary, envelope provenance field
   names, estimated UTF-8 canonical bytes, edited revision, destination
   local-mock-v1, policy f4b-mock-policy-v1, consent version 1 and proposed
   retention (maximum seven days). The preview does not enqueue or submit.
3. Explicitly confirm rights and the unchanged preview within five minutes.
   Scope, purpose, destination, policy, retention, revision, source
   receipt or estimate changes require a fresh preview and confirmation.
   Unsupported destination or policy is refused. A stale preview cannot
   queue a submission. An exact duplicate confirmation returns the same
   queued event; a restart drops unconfirmed previews.
4. Only now create a new immutable F0 authorized_share simulation
   envelope with independent event/idempotency IDs and exact selected
   projection. The source local event ID and private receipt are kept
   in the client ledger, not sent as remote parent IDs: #103 rejects
   unknown remote parents. No training authority is inferred. A new
   consent for an already-active local event requires withdrawal of
   the previous one, including pending deletion reconciliation.
5. Queue starts paused. Explicit resume and a simulated online dispatch
   are required. There is no background scheduler. Save/export stay
   independent; the browser demonstration includes an independent
   local-only editor simulation to show failure handling. Actual Studio
   is not mounted by this demo.

Operational media filenames, paths, user IDs, arbitrary job parameters,
raw uploaded bytes and unselected payload fields are never forwarded.
No credential is persisted or returned to the browser; the isolated
test transport uses a random injected ephemeral mock principal. A
selected text scope can disclose the selected text itself (including
whatever a contributor deliberately entered); do not claim anonymous
data. F0 provenance still contains opaque job/source/model/track receipts.
The queue's exact canonical source hash is private and is not a proof of
real recording identity, anonymization or permission to train.

## Durable mock queue and recovery

The standalone module aegisub_ai.feedback.mock_sync has a fixed
PRODUCTION_SYNC_ENABLED constant false, no production loader/route and
no network adapter. Explicit construction requires synthetic mode,
SyntheticAuthority and MockTransport backed by the already implemented
#103 LocalMockIngestion. The queue exists only in a caller-selected
isolated private SQLite store, never in the real job store or F3 queue.
SQLite writes use BEGIN IMMEDIATE, secure_delete and reject linked or
reparse-point queue root/database sidecars. This is a synthetic local
implementation, not a distributed security or durability claim.

| Policy | Value |
|---|---:|
| Max canonical F0 projection | 128 KiB (#103) |
| Global/project queue charge | 64 MiB / 8 MiB |
| Global/project records (includes receipts) | 8192 / 1024 |
| Conservative per-row logical metadata charge | 4096 bytes |
| Free-disk floor before enqueue | 256 MiB |
| In-memory previews | 32, expire after 300 seconds |
| Consent retention | 1–604800 seconds |
| Automatic attempts per explicit dispatch sequence | 5 |
| Backoff | 2, 4, 8, 16, 32 seconds (capped at 60) |
| Crash claim | 60 logical seconds |

Queue charge is canonical body bytes plus logical metadata, not exact
SQLite page/journal accounting. Acknowledgement clears the queued body;
withdrawal clears body and manifest immediately, preserves minimal
event/ack/removal receipt and private local mapping for anti-resurrection.
Local confirmed records are not erased. No automatic eviction, no
general cleanup, no deletion of historical project or model files.
The #103 service applies its independent storage and lineage quotas.
If a queue/disk cap rejects collection, ordinary Save/export is still
available. Production integration would require #102 staging/actual
disk accounting and reference-safe recovery.

A single explicit tick reconciles all current active records but calls
the local mock service for at most one selected operation (receipt
status lookup plus replay/resume if required). Consent is checked while
offline, before each dispatch, and after an acknowledgement or failed
attempt. A write transaction persists the attempt marker and bounded
claim before the service can accept; a second transaction verifies the
claim and current consent. Pending claim expiry handles a simulated
interruption. Retry looks up status first, only sends exact bytes and
idempotency key again if absent/staging. Timeout after acceptance does
not produce another event. The service itself guarantees idempotent
replay; acknowledgement is validated, persisted and never marked
training-admitted. Malformed receipts do not imply acceptance.

| Visible state | Meaning |
|---|---|
| queued | Explicit local sharing confirmation, no successful dispatch yet |
| retry | Bounded backoff after uncertain/failed attempt; exact event retained |
| blocked | Retry budget exhausted; user can explicitly retry current consent |
| acknowledged | Mock confirms active immutable event, acknowledgement ID stored |
| cancelled_unsent | Revoked/stale before any attempt; body removed, no remote operation |
| pending_deletion | Attempt or acknowledgement might exist, local payload removed; remote deletion unverified |
| deletion_blocked | Deletion attempts exhausted, receipt retained for explicit recovery |
| deleted_verified | #103 proves logical withdrawal and returns stable removal ID |
| remote_absent | Mock cannot find event; no verified deletion receipt, never resend |

Pause stops new submission/retries; explicit withdrawal reconciliation
remains available when simulated online, even paused. Project deletion
or stale/revoked/expired consent immediately cancels unsent events or
marks attempted events pending deletion; the next explicit online tick
prioritizes deletion. An attempted operation with no receipt is not
assumed unsent. Deletion retry is bounded independently; no pending
deletion is dropped on exhaustion. Offline deletion does not pretend
the service complied; expiry is client-enforced on the next tick, and
cannot guarantee remote wall-clock removal while offline. A live
service must enforce retention server-side independently.

Deletion receipt is logical deletion of accepted/staging content in
#103, not proof of forensic erasure, deletion of backups or retrospective
unlearning. This roadmap has no trained shared model. Future training
would need a separate authority, model lineage and withdrawal impact
review; never promise that deletion instantly removes an influence
from already fitted weights.

## Reproducible evidence and browser demonstration

Run with the workspace Python; keep temp/cache paths within an isolated
workspace test directory:

```powershell
python -B -m unittest discover -s tests -p test_feedback_mock_sync.py -v
node --check tests/studio_mock_sync_smoke.cjs
node tests/studio_mock_sync_smoke.cjs
```

The 17 focused Python tests pass in the Windows isolated worktree.
They use invented records only and real local SQLite mock client/service.
Cases include default off, Save creates zero queue/transfer, exact
preview mutation/reconfirmation, timing-only minimization canaries,
text opt-in, rejected audio/features, offline/restart/pause, timeout
after acceptance and status reconciliation, partial resume, durable
claim interruption and restart, invalid acknowledgment, retry bounds,
revocation during retry or acceptance, unsent vs acknowledged project
deletion, expiry, low disk/quota, deletion receipt retry and recovery from
blocked deletion. One accepted event remains one receipt across lost
responses and restart; withdrawal removes its mock body and preserves
receipt. Pending or absent deletion never claims verified removal.
A socket-denial guard surrounds a complete local transfer. No live
connection was made.

The optional Chrome smoke starts a separate loopback-only fixture
tests/mock_sync_browser_fixture.py, two isolated synthetic stores and
tests/mock_sync_demo.html in a throwaway workspace Chrome profile.
It verifies six end-to-end checks: default-off + Save causes zero mock
requests; scope preview/cancel creates zero queue records; explicit
confirmation persists offline and restart; lost acceptance response
and exact receipt recovery while local Save works during failure;
offline withdrawal only becomes verified upon reconnect (even paused);
no JS exceptions and local editor content retained. This is a mock
browser demonstration, not actual production integration. Run it
separately before accepting the PR.

## Operational checklist before any live destination

- [ ] Separate owner approval of actual provider/account, destination,
      authentication, region, allowed purposes, policy and budget.
- [ ] Versioned consent copy, independent current F3 source/revision and
      rights verification; per-event review and no background enable.
- [ ] Real isolated transport threat model, TLS, tenant authorization
      and rate limits, credential rotation and no embedded credentials.
- [ ] Transactional local lease/clock handling across processes and
      restarts, explicit offline semantics and server-side expiry;
      monitor only aggregate redacted counters.
- [ ] Integrate #102 actual disk accounting and test failed writes,
      process crash, conflict handling, deletion reconciliation,
      backups/restore, receipt retention and maintenance.
- [ ] Real Studio accessibility/localization, actual editor Save/export
      failure-injection smoke; no contribution dependency.
- [ ] Verify privacy scope, source pairing, admission and separate
      fitting/release authorization before any real research. Preserve
      frozen holdouts and current With Lyrics serving.

No live provider, real contributions, deployment or training is
authorized by successful mock tests.
