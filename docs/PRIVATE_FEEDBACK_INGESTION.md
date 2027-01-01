# Private feedback ingestion contract and local mock (F4a)

Roadmap #96 / issue #103. This is a **synthetic-only local design and
service test**. It is not mounted by the production backend, does not
provision a provider, collect a real contribution, connect a cloud
account or train anything. The existing Studio local review remains
unchanged. In particular, an F3 local-only receipt does not authorize
sharing.

## Storage decision

The current recommendation is to keep the **local SQLite mock** for
tests. If a separate owner decision later authorizes shared ingestion,
prefer **private object storage plus an authoritative transactional
metadata database and application service**, not a shared writable
model file. The comparison below is architectural, not a quote,
live provider audit or claim of current plan-specific capabilities.

| Concern | Private Drive (operator-managed files) | Private object storage + metadata DB | Self-hosted private service + DB/filesystem |
|---|---|---|---|
| Tenant isolation / access | Private access-controlled folder or files; still need server-side identity and a separate ownership ledger. Broad file-write grants and public links are unacceptable. | Private namespaces and narrow service identities; application authorizes every event, status and deletion against DB owner mapping. Never rely on guessing an object key. | Application and host filesystem/DB access controls; owner must isolate services/users and restrict host admin access. |
| Concurrent writes / idempotency | File IDs and revisions do not by themselves enforce per-record CAS, unique event keys or immutable decisions. Requires a service + DB; no shared file edits. | DB unique keys and transaction govern acceptance/withdrawal; conditional immutable object writes and checksums; reconciler handles non-transactional object/DB boundary. | One transactional DB can handle small projected JSON, with immutable files if needed. Multiple workers require coordinated leases and recovery. |
| Withdrawal / audit | Application tracks file versions, sharing grants, trash and deletion receipts; verify actual account policy before promising removal. | DB tombstone first denies access; reconcile object generation/version deletion and retained copies against retention rules. Durable status and auditable minimal transitions. | Transactional logical deletion and explicit backup/journal retention. Host admin controls erasure and restore policy. |
| Quotas / cost | Account and API allowances, available storage, upload/download limits, operator administration and possible subscription costs; exact terms depend on chosen account/plan and must be checked. | Bytes stored, requests, metadata DB capacity, outbound transfer, keys, monitoring, backup and support; choose caps and lifecycle to bound spending. | Hardware, storage space, bandwidth, TLS, maintenance, uptime, backup and recovery labor; capacity remains finite without provider billing. |
| Recovery | Restore selected private files **and** consistent metadata; test orphan and revision conflict handling. File storage alone cannot restore a trustworthy ledger. | Versioned private objects plus consistent DB backup/restore, integrity reconciliation, durable withdrawal tombstones and restore tests. | Test consistent DB/files backup, disaster recovery, disk-pressure, availability and patching; a single host is a failure domain unless redundancy is designed. |
| Operational tradeoff | Reasonable for operator-controlled archival/package distribution candidates, not the authoritative multi-contributor ingestion ledger. | Best fit for independently scoped small records, concurrent receipt operations and policy-enforced object isolation; adds DB/service/ops complexity. | Simplest during small private experiments if the owner accepts host security and ongoing operations; no implicit public exposure. |

Drive is not ruled out for separately authorized immutable package
distribution. That is a different reader/publisher lifecycle (#112/#113).
The ingestion identity must never have write access to weights, model
packages, release manifests or channels. Clients never write a mutable
shared model. Model loading/downloading and future adapters require
their own versioned release, cache, recovery and promotion gates.

No prices, API request quotas or transfer limits are asserted here;
they are provider-, region-, plan- and time-dependent. Before vendor
selection, verify current official pricing/terms, account permissions,
data retention, quota and deletion behavior. No provider calls were
made for this architecture decision.

## Provider-neutral operations

The Python protocol is `PrivateIngestionAdapter` in
`aegisub_ai.feedback.ingestion`. The implementation is
`LocalMockIngestion` with an explicitly injected synthetic
`MockAuthenticator`. It is not an HTTP endpoint; a later transport
wrapper must authenticate independently and preserve these semantics.

| Operation | Inputs (credential separate) | Result |
|---|---|---|
| `begin` | Immutable exact submission manifest | Reserve capacity atomically; return staged or existing receipt. |
| `append` | Event ID, integer offset, bounded bytes (1..32768) | Append only contiguous or byte-identical overlap; return current receipt. |
| `finalize` | Event ID | Read stored bytes, validate actual payload and lineage, then acknowledge transactionally, or quarantine. Incomplete transfer stays staged. |
| `create` | Manifest and exact complete bytes | Convenience begin/append/finalize; idempotently resumes a matching staged transfer or returns existing terminal receipt. |
| `status` | Event ID | Owner-scoped minimal receipt, no record/body download. |
| `withdraw` | Event ID | Cancel stage or remove accepted payload/manifest; stable logical deletion receipt and anti-resurrection tombstone. |

All operations first authenticate. Owner identity is derived from
the server-injected mapping, never from request data or event claims.
The test-only mapping has no default credentials, live IAM, network,
secret persistence or Studio embedding. An incorrect authenticated owner
gets the same missing response as an unknown event on status/append/
finalize/withdraw. Cross-owner identity collisions and different
manifest/key reuse return a fixed conflict, not another user's
receipt. The global opaque UUID identity registry also rejects event/
idempotency key cross-field collisions. A future production system
requires proper authentication, key rotation and rate/abuse controls.

### Exact manifest (v1)

- `event_id`, `idempotency_key`: distinct lower-case RFC 4122 v4 UUID hex.
- `size_bytes`: positive integer, bounded by configured cap and the
  F0 128 KiB hard maximum.
- The checksum field (JSON key sha256) contains a 64-character lower-case hexadecimal digest of the exact canonical UTF-8 record bytes.
- `content_type`: literal application/json.
- `destination`: literal authorized_share (never local_only).
- `consent_version`: integer 1.
- `scopes`: nonempty unique ordered list of timing, text, statistics.
- `purposes`: nonempty unique ordered list of model_research,
  aggregate_statistics; aggregate requires statistics, and
  aggregate-only purpose permits statistics scope only.

Unknown fields, owner override, path/key/URL, attachment and model
release properties are rejected. No audio, feature or media scope
is accepted, not even a binary digest reference. Timing-only bodies
do not carry lyrics; text-only bodies do not carry exact timestamps.
Aggregate-only storage still contains F0 private metadata, not an
anonymized or publication-ready event. Future aggregate publication
requires minimum cohort/disclosure checks separately.

`prepare_submission(record)` returns the manifest and actual canonical
bytes only when the supplied F0 record already has an eligible explicit
sharing consent declaration. It does not convert local_only to
authorized_share. A future #104 confirmation must construct a new,
separately reviewed immutable F0 event with the exact approved scope,
purpose, rights and unique event/key; do not overwrite a local-only
receipt, invent provenance or assert sharing from Save/EDITED/history.
This synthetic API does not itself grant permission to run live sync.

During finalization the **actual stored** bytes must have the declared
length/checksum, parse through the strict F0 validator, equal canonical
encoding and match every declared event/key/consent version/destination/
scope/purpose. Only active, rights-confirmed explicit corrected timing,
corrected text or deliberately confirmed unchanged are accepted. No
unconfirmed, skip, uncertain, ambiguous, personal-style, preference
or AI assessment branches are enabled. Parent reference ownership,
active direct parents, chronology, immutable source declarations and
the bounded transitive accepted lineage are checked transactionally;
supersession marks the older receipt inactive. The service does not
resolve real recordings, verify family/decoder/model identities or
validate source jobs against another machine. An acknowledgement is
**storage receipt, never dataset admission**: even claimed paired
data have not been independently verified here. #105 handles that
separate gate and recording-family/semantic deduplication.

### Idempotency and states

```mermaid
stateDiagram-v2
  [*] --> staging: validated manifest + capacity
  staging --> acknowledged: complete stored bytes valid
  staging --> quarantined: integrity/scope/lineage invalid
  staging --> withdrawn: cancel and logically erase
  acknowledged --> quarantined: ancestor withdrawn
  acknowledged --> withdrawn: withdraw and logically erase
  quarantined --> withdrawn: explicit deletion
```

A receipt contains only owner-scoped event ID, state, opaque acknowledgement
ID (null before acceptance), opaque removal ID (null before withdrawal),
fixed reason code, received byte count, active boolean, supersession ID,
`deletion_verified`, `training_admitted:false`, and bounded state history
(server UTC time, state and fixed reason code). No body, filename, owner
identifier, auth credential, checksum, model receipt or storage path.
Supersession is inactive acknowledgement, not a second automatic vote.
No state history is fabricated by the client.

Exact repeated manifest with same owner/event/key is idempotent; overlapping
already-staged bytes must be identical. A hole, overrun or conflicting
bytes fail without acceptance. Incomplete finalization does not release
an acknowledgement. A restarted service can resume staged transfer.
After successful acceptance, lost response/retry returns the same
acknowledgement and does not write a second object. On quarantine or
withdrawal the manifest is erased, and exact owner/event/key replay
returns the terminal receipt without storing new bytes, regardless of
the newly declared body. It cannot reactivate or turn a rejected attempt
into an accepted example. Use a new explicit decision and fresh IDs if
another record is independently warranted.

Withdrawal removes staged/accepted bytes and manifest, keeps minimal
tombstones, verifies no body remains in either logical table and returns
a stable removal ID. Withdrawal of an ancestor redacts/quarantines live
acknowledged descendants rather than admitting invalid lineage; pending
children cannot finalize against a withdrawn parent. This is logical
local verification, not immediate physical erasure of filesystem blocks,
journals, backups or prior copies and not retrospective unlearning.
Neither #103 nor its receipts authorize a model change.

Fixed error categories for a future transport: unauthenticated (401),
missing scope (404), invalid manifest/body (422), conflicting identity/
offset/incomplete transfer (409), capacity (507), storage unavailable
(503). These are suggested mapping semantics only; no such HTTP route
is registered in production. Invalid fully staged projection/lineage
gets a durable quarantined receipt rather than an accepted status.

## Local mock storage and resource bounds

The caller must explicitly instantiate a dedicated directory in a
synthetic test workspace. The fixed private mock SQLite file is separate
from the live backend and F3 job DB. Logical tables isolate staged bytes,
accepted bytes, quarantine reason metadata, parent links and lifecycle/
receipt metadata. Quarantine retains no malformed payload. In a single
SQLite transaction, finalization validates the staged bytes, writes
accepted bytes and acknowledgement, removes staging and records the
transition. Injected failures roll back the entire operation. No
provider credentials or user-submitted paths enter storage.

Default policy limits (independent of the real F3 queue):

| Limit | Default |
|---|---:|
| Record body hard cap | 128 KiB |
| Chunk cap | 32 KiB |
| Owner charge budget | 8 MiB |
| Total charge budget | 64 MiB |
| Owner records including tombstones | 1024 |
| Total records including tombstones | 8192 |
| Owner open stages | 32 |
| Total open stages | 512 |
| Free disk reserve | 256 MiB |

The admission charge reserves the complete declared body length plus
36 KiB per receipt (4096 bytes base + worst-case 64 parent links at
512 bytes each). This is a conservative logical policy charge, not an
exact SQLite page attribution. Byte and record limits, including
staging reservations, are checked under BEGIN IMMEDIATE to prevent
concurrent overcommit. Free disk is checked before reservation and
new chunk/promote writes. Withdrawal/redaction releases body reservation
but not anti-resurrection receipt count/metadata. Duplicate retry never
consumes another reservation. No background cleanup or timer runs.
An incomplete transfer remains bounded and resumable until explicitly
withdrawn; #104 must handle expiration/retry and user-visible cancel
without silently accepting or resurrecting it.

The mock uses secure_delete for writes, rejects linked/reparse root or
aliased database, and does not traverse user-submitted paths. It is
not a claim of isolation against a malicious process with host store
write privileges. SQLite transactionality is only the test implementation;
a future object/metadata service must use private staging, immutable
object generations, independently verified reads/checksums, conditional
status transitions and an orphan/deletion reconciler. No distributed
atomicity is assumed.

Logging records only validated opaque event IDs and fixed transition
names. No request body, submitted value, owner ID, token, key, checksum,
path or raw exception traceback is logged. Durable lifecycle retains
minimal state/reason/time; access is owner-scoped. In deployment,
restrict log access and avoid identifiers in public telemetry; minimum
cohort aggregation is not solved by this interface.

## Explicit owner decisions before any provisioning

1. Authorize the actual provider/account and region/data residency,
   private network boundary and monthly budget; review current terms,
   quotas, billing and cost alerts independently. This issue makes no
   purchase, account connection, provider selection commitment or upload.
2. Approve identity/auth model, least privilege, key management/rotation,
   separate ingestion and publisher roles, TLS, tenant isolation, rate
   limits, abuse and security/threat-model review. Never embed provider
   service credentials in Studio.
3. Approve exact data scope, consent wording/version, purposes, proof
   of contributor rights, retention and backup/deletion policy including
   all known copies. Raw media/features remain disabled absent separate
   authorization. No implicit migration of local drafts or receipts.
4. Approve recovery, restore and withdrawal reconciliation tests,
   monitoring with redacted logs, incident response and operator access.
   Do not claim deleted/verified unless the actual adapter can prove
   the approved logical/retention semantics.
5. Separately approve any real research/admission/fitting, evaluation
   gates and release decision. Keep frozen holdouts and current serving
   unchanged; acceptance here is not authorization or accuracy evidence.

## Synthetic evidence

```powershell
python -m unittest discover -s tests -p test_feedback_ingestion.py -v
python -m unittest discover -s tests -p "test_feedback*.py" -v
```

Sixteen new synthetic tests exercise real local receipt persistence
and restart, duplicate IDs/key/payload and cross-field conflicts,
cross-owner access and ancestry, explicit local-only rejection,
scope/purpose/rights checks, aggregate-only minimization, unknown
fields and binary/malformed/noncanonical JSON, actual stored-byte
checksum tampering, partial/resumed/duplicate chunk transfer,
post-promotion injected rollback, concurrent capacity, disk reserve,
terminal withdrawal and cascading quarantine, aliased database
protection, content/log canaries, and production-route absence.
A network-denial socket mock surrounds complete local replay/status.
One valid submission and duplicate retry result in exactly one
accepted body and one receipt; interrupted/failing transfer has zero
accepted bodies; withdrawn/cascaded payloads are removed logically.
No real provider, contributor data, transport, model, frozen scoring
or external storage was used.
