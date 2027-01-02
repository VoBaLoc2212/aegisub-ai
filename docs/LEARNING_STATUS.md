# CL13 local learning activity and reversible controls (#129)

## One-step local contribution

Open **AI training**. One optional consent button starts a local inbox
for new With Lyrics activity in this browser and workspace. There are no
setup tabs. The dialog only shows the contribution terms, local status and the
consent or withdrawal button. No statistics, personal tools or requests
to the aggregate route are part of this flow.

The inbox records counts for completed generation, saved edits, saved
ASS replacements, retries, applied regeneration and export actions.
It compares rows only where the text and row count match. Store numeric
relative timing and rest patterns for up to 64 changed rows per save.
No lyric text, media, account, paths or file names are copied. A local
job key enables project deletion. These events are unverified signals.
They are separate from review receipts and cannot authorize training.

The browser keeps up to 500 events or 2 MiB. Expired events are excluded
after 30 days and pruned at startup and on write. Capacity failure leaves
editing intact. Withdraw removes this inbox and invalidates pending writes
without touching saved timelines, review receipts or separate draft settings.
There is no network transport or remote collector attached. Future transfer
requires a named destination and fresh approval.

## Isolated receiver for local integration tests

The separate factory in `aegisub_ai/feedback/karaoke_inbox.py` provides a
loopback-only FastAPI intake for synthetic integration tests. Studio does
not mount it or send to it. It requires a dedicated bearer secret. The
test client uses a temporary database without opening a network socket.

A record contains an action, a fresh random per-event receipt (64 hex
characters), the policy `timing-only-v1`, and for submissions a numeric
event with kind, line count, CHECK count and timing changes. Each change
holds old duration, signed start delta, new duration and the before/after
lists of relative unit starts, ends and rest bits, all in centiseconds.
The receiver rejects browser inbox records, extra fields, local-only
consent and malformed timing. Acknowledgement does not authorize fitting.
Withdrawal (even before a submit arrives) and 30-day expiry remove the
active event body and retain a bounded receipt-digest tombstone to prevent
replay. The receiver serializes these transitions. Its 10,000-receipt cap
includes tombstones; intake also limits 32 MiB of serialized event bodies.
On capacity exhaustion it fails closed, never evicting replay barriers.
Expiry runs on intake, not as a background job. This is logical deletion,
not secure erasure. See [WL24 lifecycle](WL24_CONSENT_LIFECYCLE.md).

No remote deployment or credential distribution has been configured.
Before future integration, supply a trusted destination, separate user
authorization, revocation handling and a verified admission process.
Do not forward the browser storage object or its local job key.

## Historical CL13 implementation (superseded UI)

The original #129 interface is described below for reference. The
consent-only dialog above supersedes that dashboard. The backend
aggregate endpoint remains available to authenticated clients.

Studio has a Vietnamese/English **AI training** dialog in the Studio
header, using English fallback for other interface languages. Opening
it reads only current local-browser aggregate controllers; there is no
request, collection, upload, new review record, or storage mutation on
open. Existing independent Studio connection health polling is unchanged.
The user may explicitly select **Load local counts** to read one
authenticated aggregate snapshot from the local backend. Closing,
reopening, or an unavailable source does not silently request, retry or
reuse an earlier remote snapshot. Load again to update stale counts.

The panel explicitly distinguishes different units and scopes. Counts
are not additive across columns, stores, workflows or selected scopes.

| View | Unit | Authoritative source |
|---|---|---|
| Unapproved drafts | One live current revision per project, plus captured groups and logical bytes | CL01 #120 controller; excludes expired revisions |
| Imported ASS draft count | Subset of current opted-in draft revisions with imported origin | CL01; does not count all imported projects or verified references |
| Count-only history | Projects, pending projects, line/CHECK counts | CL02 #121 statistics snapshot |
| Workflow indicators | Distinct flagged projects per action, potentially overlapping | CL03 #123 controller; no revision or correctness evidence |
| Active local approvals | Receipts and distinct (job, edited revision) pairs | F3 #100 active confirmed-local queue |
| Approval scope | Receipts and distinct project revisions per selected scope | F3 active consented scope, overlaps allowed |
| Quarantine, withdrawal, deletion, supersession | Receipt rows/tombstones | F3 authoritative lifecycle |
| Queue usage | Logical policy-charged bytes and records, including tombstones | F12 #102 queue usage and configured budget |
| Personal display | Explicit display examples and opaque project groups | #106 browser display profile; never acoustic evidence |
| Verified references, learning eligibility, community | Unavailable | CL06/CL07 and F5/CL09 currently synthetic-only |
| Proposal, fit, release | Unknown / no verified receipts | #128, no installed independent real receipt source |

There is no total "learned" counter based on Generate, Save, CHECK,
history, draft or confirmed-local approvals. Even a paired synthetic
fixture is not actual approved evidence, and synthetic producer metrics
are never shown as customer activity. F5's
[producer matrix](FEEDBACK_PRODUCER_MATRIX.md) has no enabled real
producer. The status route's real_admission has available=false and
null evidence/proposal/trained/release receipt fields; it never reads
research outputs or guesses from file presence. Future proposal/release
visibility requires separate actual authority integration.

## Explicit aggregate route and privacy boundary

GET /api/v1/studio/learning-status uses the existing local API key in
the same authenticated router as #100. The dialog calls it only after
explicit Load local counts activation. It opens a read transaction,
checks existing queue schema without migration, reads the F3 lifecycle
metadata, aggregates unique job/revision pairs inside SQLite, and uses
SQLite JSON extraction only for active consented decisions and allowed
scope names. It never deserializes or emits raw lyrics, timing arrays,
names, IDs, paths, source or model receipts, event payloads or audio.
It reuses the authoritative #121 statistics snapshot and reduces it to
counts without returning any project identity; #102 logical queue
charges use the existing budget accounting, not a wider filesystem scan.
No staging directory, profile, queue record or statistics entry is
created. Unsupported/corrupt schema, malformed active receipt or
unavailable statistics return null for that source, not an invented
zero. Empty valid namespaces are zero only after explicit load.

The browser aggregate adapter selects only known status flags, bounded
integers and scope counters (validates reconciliation; no unknown
fields rendered). Current server scopes and browser summaries are kept
separate. Stored draft bytes may include expired entries waiting for
cleanup; expiry is logical, not forensic erasure. A failed or interrupted
review request may already have committed: inspect its actual receipt in
existing Review rather than assuming either success or rejection. The
dashboard does not repeat writes or invent pending client counts.

## Reversible controls and accessibility

Native modal dialog uses an explicit accessible name and description,
semantic headings and definition lists, polite live status, labeled
buttons, visible keyboard focus, native Escape cancel and focus return.
The same theme and logical layout support light/dark, narrow screens
and RTL locales. Opening the panel does not change current selection,
media playback, saved timeline or editor state. A failed explicit read
shows an error without echoing request or private details.

The permissions section delegates to the existing owner-facing controls:
- Draft pause or erase through #120, with existing independent scope and
  erase confirmation.
- Server statistics opt-out or erase through #121.
- Workflow activity pause or reset through #123.
- Current project #101 receipt review/withdrawal, where separate explicit
  confirmation and stale receipt checks remain in force.
- Personal display reset through #106.

Unavailable current-project controls are disabled; open a completed
project normally to use them. The dashboard is not a new consent
mechanism, bulk withdrawal, destructive project action or automatic
reset. Clicking a settings link closes only the aggregate dialog and
opens the original control; canceling that control preserves state.
There is no project deletion, original source modification, ASS
export change, global model change, or experiment promotion here.
The existing local feedback withdrawal removes approved payload while
retaining anti-resurrection tombstones, not forensic erasure.

## Fixed synthetic lifecycle table

Controller fixture replay (browser-local mock summaries plus server
aggregate fixtures with actual queue semantics). Count units shown below;
every step has real-admission unavailable, not zero trained examples.

| Step | Current drafts | Imported draft revisions | Draft groups | Activity projects | History projects | Active receipts | Active revisions | Withdrawn | Quarantined |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Empty | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Generate only | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| Changed Save | 1 | 0 | 2 | 1 | 1 | 0 | 0 | 0 | 0 |
| Imported Save | 2 | 1 | 3 | 1 | 1 | 0 | 0 | 0 | 0 |
| Exact retry | 2 | 1 | 3 | 1 | 1 | 0 | 0 | 0 | 0 |
| Pause | 2 | 1 | 3 | 1 | 1 | 0 | 0 | 0 | 0 |
| Local approval, two scoped groups | 2 | 1 | 3 | 1 | 1 | 2 | 1 | 0 | 0 |
| Withdraw + quarantine | 2 | 1 | 3 | 1 | 1 | 0 | 0 | 1 | 1 |
| Logical expiry | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 1 | 1 |

Additional actual disposable FastAPI/SQLite F3 tests demonstrate:
unauthenticated denial; empty Generate-only queue without creating
feedback schema; exact retry produces one receipt; two active
relations of a single revision count 2 receipts/1 revision; same
digest from another job counts 3 receipts/2 revisions; failed CAS
does not increment any count. Supersession retains 1 active revision
and 1 inactive parent; withdrawal quarantines descendants and both
active counters become zero. Deletion redacts feedback only; original
synthetic result bytes are unchanged. Unsupported schema makes queue
unavailable independently of history and opt-out/erase remain explicit.
All disposable files reside in the isolated workspace and are cleaned.

The mock DOM fixture verifies accessible name/description, focus,
Escape cancel without requests, explicit-load-only one request, disabled
unavailable action, settings/withdraw delegation and failed-read error
with no automatic retry or private detail. The 45 combined Node tests
include the original draft/activity/history/personal/review controllers
for their cancellation, reset and pending semantics. The actual Chrome harness in tests/studio_learning_status_smoke.cjs
uses the existing disposable local fixture (worker disabled). All nine
checks passed after integration on base 23b8281: keyboard/focus and
cancel with no extra fetch on open; explicit aggregate load and unknown
evidence; bilingual narrow layout; changed Save with one draft and zero
approval; explicit F2 approval (one receipt/one revision); cancel and
confirmed withdrawal; canceled and confirmed draft erase with identical
timeline/export; failed read without retry; zero runtime exceptions.
This is real native-dialog and keyboard verification, not a claim of
native screen-reader testing.

## Reproduction

From the isolated workspace environment:

    node --test tests/studio_learning_status.test.js
    node tests/studio_learning_status_smoke.cjs  # optional isolated Chrome
    node --test tests/studio_feedback_drafts.test.js tests/studio_feedback_ui.test.js tests/studio_history_privacy.test.js tests/studio_review_activity.test.js tests/studio_personal_profile.test.js
    python -m unittest discover -s tests -p test_learning_status.py -v
    python -m unittest discover -s tests -p test_studio.py -v
    python -m unittest discover -s tests -p test_docker_config.py -v

Observed: 5/5 new Node cases, 45/45 combined Node cases, 4/4 new
backend cases, Studio 7 passed + 1 Windows symlink capability skip,
Docker 8 passed, actual isolated Chrome 9/9 checks. Exact direct and Docker static-asset allowlists updated.
No real user data was read or modified in tests; no media, training,
private weights, frozen test, provider communication or serving model
change.
