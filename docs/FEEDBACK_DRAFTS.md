# Optional local correction drafts (CL01)

Roadmap #96 / issue #120. The feature extends the explicit local F0–F3
review path, not model training. The default remains **off**.

## User flow and scope

1. In Studio, choose **Local drafts** (Bản nháp local). Read the local
   retention/scope notice. Timing/rest and text/segmentation scopes are
   both initially unchecked. Choose scopes, then explicitly enable.
   Nothing is collected or scanned when opening that dialog or enabling.
2. Edit a completed project in Manual Editor and commit **Save changes**.
   Only a successful changed Save can initiate a draft. Cancel, playback,
   Generate, Preview, export, CHECK-only and failed saves create no
   new example. Saving an existing unchanged timeline repeatedly does
   not update the draft or its retention time.
3. A compact current revision draft contains only the opted-in changed
   relation projections. Timing scope has no lyrics, and text scope has
   no timestamps; unselected rows are not copied. The draft is **neither
   approval nor training eligibility**. Imported ASS revisions carry a
   distinct imported origin, not a verified human reference. ASS preview,
   track selection and cancellation alone do not capture. Undo/redo also
   restores its origin, so undoing an import cannot mislabel a later manual
   edit. Personal display-profile examples, apply/copy/undo/export and
   marked personal display ASS copies are kept outside this capture path.
4. The settings dialog lists local draft projects and group counts, and
   provides an explicit Open project for review action. The ordinary
   [Review corrections](FEEDBACK_REVIEW_UI.md) flow recomputes and
   authenticates the live saved/source comparison. A current draft match
   is informational only. Its stored payload is never replayed into F3;
   all selection, decision and scope controls remain unchecked. The
   existing separate consent confirmation is still required for each
   batch of reviewed relations. Drafts do not constrain independent
   manual review and confirmation does not silently erase drafts.
5. Pause capture preserves existing drafts, but prevents new ones.
   Changing selected scope explicitly clears old drafts (no broadening
   old scope or resurrecting old data). Erase all drafts requires a
   separate confirmation, then disables capture and removes the workspace
   draft state only. Existing saved timelines, ordinary exports and
   confirmed feedback receipts are unaffected.

This is local-browser storage for the current authenticated loopback
Studio workspace, not a server or cross-device profile. The backend
bootstrap provides an opaque SHA-256 receipt derived from the existing
private store directory's filesystem identity, not its path or auth
key. No new identity file is written; remote/non-bootstrap pages get
no receipt and cannot activate this feature. The browser storage key
and Web Lock are namespaced by that receipt within the browser origin.
Distinct existing store directories at the same localhost origin do
not inherit one another's opt-in or drafts. Recreating/restoring the
directory can change this receipt; the old namespace will not be
backfilled or reactivated, and browser site-data controls can erase it.
No workspace receipt is sent by capture or included in F3 requests.

## Lifecycle and resource bounds

The single private localStorage document is separate from the ordinary
timeline and from the [bounded local F3 queue](FEEDBACK_STORAGE.md).
It holds policy and one current draft per opaque project ID. Limits
are 64 projects, 256 KiB per draft and 4 MiB total (UTF-8 logical
serialization estimates). The settings view shows aggregate logical usage. A draft is valid for 30 days from changed
capture. Expired entries are ignored on reads and removed on the next
eligible draft write or explicit policy update. There is no background
timer, automatic collection, or filesystem operation. Logical expiry is
not forensic erasure; explicit Erase is available at any time.

After existing Save succeeds, capture is invoked outside that transaction
with the exact committed storage bytes, immutable already-loaded AI
source and previous saved rows. It never calls the networked F1a review
adapter, reads media, uploads a feature, or modifies the backend queue.
F1a's pure snapshot projection and F1b's bounded relation comparison
supply the local draft; job/source/revision, track, retry parent and
editor/imported origin bind it. Compare the previous revision too:
unchanged pre-opt-in corrections are excluded unless already captured,
so a later CHECK-only save or unrelated small edit cannot silently
backfill the entire old revision. Uncertain/ambiguous and status-only
relations do not become draft entries. Before/after values refer only
to changed scoped relation groups, not two full project snapshots.

A new changed revision supersedes that project's earlier unapproved
draft; reverting to the immutable source removes the draft rather than
creating a negative label. Previously captured relation scopes may
carry forward when the exact prior revision still matches. Identical
committed revision/payload fingerprints deduplicate and do not extend
expiry. Draft removal after confirmed project-history deletion is
best-effort and separate from deletion's existing backend transaction.

The browser Web Locks API serializes draft state/policy changes across
cooperating tabs. Fresh random policy generation tokens prevent pending
capture from writing after pause, erase, scope change or re-enable.
Before projection and during the lock, verify exact saved bytes, source
identity, active job navigation sequence and retry state. Cross-tab
ordinary saves are not blocked by draft locks: if another writer
changes the timeline, an older draft can remain physically retained but
cannot match the current #101 comparison. The explicit review always
revalidates with the backend. Browsers without Web Locks, unavailable
storage, corrupt data, over-budget data or quota exceptions fail closed.
Ordinary timeline, preview and export keep working subject to their own
storage availability. No hidden retry, overwrite of confirmed receipts,
network transfer, admission, fitting or promotion is possible here.

## Synthetic evidence

Run within the workspace-controlled environment:

```powershell
node --test tests/studio_feedback_drafts.test.js
node tests/studio_feedback_drafts_smoke.cjs
node tests/studio_feedback_review_smoke.cjs
python -m unittest discover -s tests -p test_studio.py -v
python -m unittest discover -s tests -p test_docker_config.py -v
```

Synthetic isolated tests: 11 controller cases pass, covering disabled
capture, identical revisions, 10 retries, text/timing minimization,
CHECK-only/backfill exclusion, replacement and reversion, imported
origin, scope changes, pause/erase, quota/unavailable lock and stale
two-tab/generation races, retention and separate workspace namespaces.
The real isolated Chrome fixture covers the same edit with capture off
and on (0 vs 1 current draft), bilingual explicit enable, 10 repeated
saves (1 draft), CHECK-only, canceled split, failed ordinary Save
(0 new draft), failed draft quota (normal timeline/preview/export
still works), explicit review with zero POSTs, reversion, pause and
erase. No private project or media is accessed. The ordinary review smoke, ASS track preview/undo/explicit committed
import smoke and personal profile smoke verify integration: capture stays
at zero before import Save, subsequent manual timing is attributed to the
editor after undo, a committed opted-in import is attributed to imported,
and display-profile operations or reimport of a marked display copy never
create a draft. Exact static-asset/Docker allowlists are also checked;
external provider calls, real storage capture and training are not part
of these tests.
