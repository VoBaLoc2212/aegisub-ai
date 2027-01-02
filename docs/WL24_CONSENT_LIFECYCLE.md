# WL24 consent and withdrawal lifecycle preflight (#212)

Roadmap #177 · Singing V5.1 · Phase D · P0

**Checkpoint 1, 2027-01-02 UTC: synthetic preflight only.** Development
base: `3f2c58b864da79a9517abdfa24a9efb1f210b9c4`, with the isolated
WL22 adapter head `3eb8d82cf08ad5abc5d615f9ff17065cd95db753`
integrated for the browser checks (rechecked 2027-01-02 04:43 UTC). This is not a pilot receipt.
Final integration PR head and required CI/ADR links must be attached by
the integrator; no unverified head or CI claim is made here.

**Checkpoint 2, pending #196 and before #194:** downstream manifest
invalidation is NOT RUN. #212 must remain open until a separately dated
receipt records the downstream decision. See handoff below.

## Scope and state machine

| State | Write eligibility | Transition and authority |
|---|---|---|
| Off / no policy record | None | Single explicit opt-in; close, decline and ordinary operations do not opt in |
| Enabled locally | Eligible future operation with matching session/epoch; no historic backfill | Browser origin and backend workspace-specific namespace; no cross-workspace or recipient permission |
| Invalid or incompatible policy / corrupt record | None | Fail closed; withdraw existing local data explicitly, then a new opt-in |
| Storage unavailable / quota | No reliable collection or pilot completeness | Editing, Save and Export independent; no success claim after a failed consent/withdrawal; failed accounting requires explicit recovery |
| Expired | Records at or beyond 30 days excluded; maintenance prunes them | This is record retention, not a new purpose or consent extension |
| Withdrawal | No capture; pending local inbox removed on successful storage operation | Stale operation tokens invalid; no ordinary project or export deletion |
| Re-consent | Future operations only, new session | Prior operation tokens invalid; no prior event restoration |
| New workspace / origin / destination / policy | No inherited authorization | Recipient authorization must be explicit and separate; no external sender or destination configured |

The local policy is `timing-only-local-v1`, not a training authorization.
A receiver envelope uses distinct `timing-only-v1` plus a dedicated receiver
secret. Browser-only consent neither constitutes permission for external
transfer nor creates an acoustic correctness label. Browser storage uses IndexedDB as authority; Web Locks serialize
workspace commits, while localStorage is a legacy source and notification
signal only. A committed null tombstone blocks old mirrors and operation
tokens. Browser inbox metadata may retain an opaque local lookup key for deletion; that key must not be
forwarded. Routine local Studio requests are not contribution requests.

## Independent legacy consent paths

The hidden former launchers are deliberately not reintroduced as
configuration tabs, personal dashboards or statistics in the AI training
dialog. The #120 local drafts, #123 review activity and #121 backend
statistics policies are independent, default off and cannot be enabled by
this one-step action. Withdrawal removes only the new inbox. Existing
independent review receipts and personal display preferences survive it.

| Prior mechanism | Existing independent revocation behavior | Current reachability |
|---|---|---|
| #120 local drafts | Controller `policy(false, scopes)` pauses, `erase()` removes its own namespace | Launcher hidden; affected existing users lack normal reachable opt-out |
| #123 review activity | Controller `setEnabled(false)` pauses, `reset()` removes own namespace | Launcher hidden |
| #121 history statistics | Authenticated local-statistics disable and clear are distinct; never clear ordinary jobs | History privacy launcher hidden |
| #106 personal display profile | Disable retains examples; explicit reset removes its own profile | Launcher hidden; not a contribution |
| #101 explicit review receipt | Current project Review corrections -> receipt withdrawal independently | Review entry point remains available for current eligible project |

Do not reset a browser origin indiscriminately: it can erase saved project
timelines. Do not automate legacy revocation or auto-delete records. The
owner must decide the narrow legacy opt-out path before collecting any
real owner-pilot data; this is a preflight **gate**, not an instruction to
re-enable all former controls. Existing authorized local mechanism behavior
is not silently changed. Node tests demonstrate independent local policies
can remain enabled after new-policy withdrawal, so the new action is not
a universal privacy reset.

## Isolated receiver lifecycle hardening

The earlier receiver updated an existing row to withdrawn but did not
create a tombstone for an unknown receipt. A withdraw arriving before a
submit could therefore return success and later admit the submit. Expiry
also deleted the receipt, permitting a delayed replay.

The synthetic receiver now serializes expiry, duplicate check,
withdrawal and submit with an immediate SQLite transaction. Unknown
withdrawal creates a hashed receipt tombstone; known withdrawal removes
the event body but retains the digest. Expired event bodies are made
inactive at the exact 30-day boundary. Duplicate content receives one
acknowledgment without a new record; conflicting, withdrawn or expired
receipt replay returns 409. A bounded full receiver rejects new receipts
or unknown withdrawals with 507 rather than silently evicting tombstones
or reporting success. Existing receipts remain withdrawable. Tombstones
count toward the 10,000-receipt cap and do not retain payload. The
32 MiB charge is the serialized event-body budget; physical database
size may differ. Tombstones have no automatic purge in this isolated
design, because expiry of a tombstone would allow replay of an otherwise
indistinguishable old receipt.

This remains **logical deletion**. SQLite freelists/backups and browser
storage or operating-system backups may retain prior bytes. No secure
erasure claim is made. Purging tombstones or moving databases cannot be
treated as a safe receiver migration without a new replay-resistant
protocol. Do not mount this receiver, distribute credentials or attach a
sender, network destination, collector or training consumer.

## Reproducible evidence: synthetic only

From the local isolated worktree after integrating WL22:

```text
node --test tests/studio_wl24_lifecycle.test.js
node tests/studio_wl24_lifecycle_smoke.cjs
python -B -m unittest tests.test_karaoke_inbox tests.test_wl24_receiver_lifecycle -v
```

Use the workspace-managed Python/Node configuration; all synthetic
profiles, database and logs reside beneath the worktree outputs. The
browser fixture disables the model worker and opens a disposable
loopback-local Studio with synthetic results. The receiver uses
in-process TestClient requests only (no network listener). No real
recordings, lyrics or private projects are read; no frozen payload, fit,
optimizer, owner collection or release is involved.

| Check | Local result | Evidence boundary |
|---|---|---|
| Lifecycle Node suite | 8/8 | Off/no backfill, separate workspace, reload, queued save/withdraw both orders, deletion stale operation, incompatible/corrupt state, unavailable/quota/failed withdrawal, expiry, replay and legacy isolation |
| Chromium CDP synthetic smoke | 7/7 | Real narrow EN/VI keyboard opt-in/withdraw/failed authoritative IndexedDB commit/retry, Escape cancel, corrupt IndexedDB revoke, ordinary Save/export, hidden legacy launchers, zero contribution/external request classes, no runtime errors |
| Receiver Python suites | 10/10 | Existing three + seven lifecycle tests; auth/policy/allowlists, limits, unknown withdrawal, 8 submit/withdraw race pairs, exact expiry, replay, destination secret and absence of receiver Studio route |

A synthetic canary is used only by tests, not a real input. The receiver
asserts rejected payloads do not emit its value in error responses or
captured logs, and its stored bodies do not contain it. Browser reports
contain booleans only; no IDs, event traces or request content. The
receiver and tests have zero active training membership and return
`training_eligible: false` for accepted synthetic events.

WL22 is responsible for all six actual Studio hooks and representative
counts/coverage receipts; this lifecycle suite checks their privacy and
session contract, not their model value. The Node fixture exercises a
shared serialized storage adapter; the Chromium smoke independently
checks user controls. A quota fault can lose accounting while leaving
ordinary editing intact. Aggregate completeness is not certified after
unrecordable storage faults; in-memory failure state must not be
misrepresented as a durable cross-tab pilot audit.

## Gate and next receipt (#198 handoff)

Preflight technical synthetic checks above are reproducible, but owner
pilot remains blocked pending integration verification, legacy opt-out
disposition, and the separate WL23/#197 requirements. No live owner
consent or actual contribution is included. A passing synthetic test or
receiver acknowledgement is not permission to capture/transfer/fit.

Second checkpoint NOT RUN: when #196 provides the synthetic manifest,
insert a manifest-linked example and a pending #128 proposal; withdraw
or expire the exact example; verify zero active membership in all
dependent snapshots and zero executable proposals before any fit gate.
Re-consent starts a fresh session, never validates a revoked snapshot.
If a past fit existed, logical deletion is insufficient: mark affected
model lineage and downstream use for separate disposition, do not
silently erase model history. #194 is blocked until this second receipt
passes and the owner explicitly authorizes any subsequent fit. #198
must report both dates, exact integration PR heads, CI links, aggregate
counts and absent real evidence.
