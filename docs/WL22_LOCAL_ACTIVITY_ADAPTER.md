# WL22 (#209) - Local karaoke activity adapter

## Decision and scope

Implemented an explicitly local, prospective timing-only activity adapter for
the existing Studio consent dialog. No new controls, statistics panel, server
route, sender, contribution transfer, model fitting, or real feedback inputs.
Synthetic infrastructure only, not a claim of learning.

## Hook trace

| Event | Start and successful capture boundary | Negative cases |
|---|---|---|
| generate | submit after local validation, before upload; loadResult after a matching successful With Lyrics result loads | rejected input/upload, cancel, failed result, changing jobs, old job reopening, interrupted observation |
| save | manual Save before async validation; record only after a changed timeline revision is successfully written | no-op, provisional edit, invalid input, stale revision, timeline write failure |
| import | same Save transaction, only after a newly accepted full ASS replacement is saved; pending import serial follows undo/redo | cancel preview/confirmation, unsaved replacement, invalid ASS, repeated no-op Save; later ordinary edits of imported timeline are Save |
| retry | begin before request, matching successful retry comparison with at least one candidate | failed/canceled request, no candidate, stale source or navigation |
| regeneration | begin before apply-retry request, matching successful applied result | no selection, failed/canceled request, stale source or navigation |
| export | successful ASS blob and anchor dispatch, main and manual editor | failed fetch/validation, canceled overlap confirmation, stale project, standalone ASS and non-ASS artifacts |

Export dispatch is not a verified completed file download. Generate/retry
capture UI-observed completion, not every backend execution. No backfill on
load. Navigation/reload may interrupt observation; absence is unknown,
not proof of no activity. Legacy review activity and explicit #100 receipts
remain independent.

## Schema and field purposes

Local canonical payload retains version 1 and policy timing-only-local-v1.
The numeric event is a strict versioned allowlist:

| Field | Purpose | Limit |
|---|---|---|
| schema | karaoke-activity-v1 | fixed |
| kind | generate/save/import/retry/regeneration/export | action, not label |
| lines, checks | result or source counts as observed at hook | 1-30000; 0-lines |
| evidence.status | not-compared / complete / incomplete | no correctness conclusion |
| compared | rows with equal lyric sequence and supported timing | includes unchanged, changed, truncated |
| unchanged | equal starts/ends and relative units | not quality evidence |
| skipped | incompatible or unsupported rows | explicit unknown |
| truncated | changed comparable rows omitted by cap | explicit unknown |
| changes | relative timing-only arrays | 64 rows, 128 units per side, 48000 numeric JSON chars |

Each change is [oldDurationCs,startOffsetCs,newDurationCs,oldUnits,newUnits].
Each unit is [relativeStartCs,relativeEndCs,restBit]. Integer centiseconds,
ordered within the line, bounded. Exact same text is compared locally only;
different text or unsupported unit layout is skipped. Unequal row counts
produce incomplete evidence with skipped equal to the larger count, which
may exceed result lines. Compared = unchanged + retained change count +
truncated. Complete requires compared equal to lines, zero skipped and zero
truncated. Not-compared has zero counters, indicating unknown not no edit.

Outer item is {at,lookup,operation,event}: timestamp for expiry, private job
lookup for deletion, opaque operation token for bounded replay detection,
numeric event. Never publish/export outer records, identifiers, text, media,
filenames, paths or timestamps. Private lookup cannot establish selected track,
source or revision. Adapter does not resolve independent authority; future
binding must use #98-100 and verified provenance with no implicit labels or
backfill. Legacy rows migrate to activity only, discarding old unqualified
deltas; corrupt new-schema data fails closed and remains withdrawable.

Synthetic event example (not transferable evidence):

    {"schema":"karaoke-activity-v1","kind":"save","lines":1,"checks":0,"evidence":{"status":"complete","compared":1,"unchanged":0,"skipped":0,"truncated":0,"changes":[[70,0,65,[[0,70,0]],[[0,65,0]]]]}}

Export action has same structure, kind export, evidence not-compared, all
comparison counters zero, changes empty. Neither is a training candidate.
Isolated receiver uses DIFFERENT policy timing-only-v1 with independently
constructed synthetic receipt/action and dedicated authorization. No browser
conversion, receiver mounting or network sender.

## Storage and accounting

Consent is sampled from a local cached session at operation start, then
rechecked against canonical IndexedDB under the workspace Web Lock. The
first implementation used shared LocalStorage and failed a repeated
two-tab test: renderer cache visibility could lag the lock handoff,
causing a missing write. The fix uses a committed IndexedDB transaction
for canonical state, not timing sleeps. LocalStorage retains only a tiny
invalidation signal; other tabs queue a refresh behind the same lock.
A stale cache can miss an operation but cannot authorize completion.
Existing v1 inbox state migrates only after validation/normalization,
retains original consent and counts, removes the legacy copy after commit,
and never creates a new consent or backfilled event. A committed null
tombstone blocks resurrection from an obsolete legacy mirror. Off-state
does not create an inbox record. IndexedDB or Web Lock unavailability
fails closed; ordinary editing remains available. Withdrawal removes local data; new consent creates a new session.
Project deletion removes records and increments session-wide epoch,
conservatively invalidating all outstanding operations. Duplicate retained
operation IDs do not create another record. Reopening does not replay.
Retention 30 days, 500 events and 2 MiB UTF-8 JSON. Capacity rejection retains
previous records. Expired items are ignored on read and physically pruned
on maintenance/next write.

Private diagnostic summary: observed completion invocations, retained,
duplicates, dropped (invalid/capacity), expired, deleted, incomplete,
legacy. Observed = retained + duplicates + dropped + expired + deleted.
Incomplete overlaps unique observed Save/Import unknown comparison (including
legacy), not correctness or effort. Ledger session-scoped. Stale/revoked,
off-state, interrupted or unavailable-lock operations excluded from observed.
Dedup covers retained records, not expired/dropped tokens. Aggregate cannot
certify completeness across navigation, crashes, quota failure or reload.
Failed-write tab pauses capture with unknown summary until withdrawal and
new consent; storage failures cannot durably persist a loss marker.
Ordinary editing/export remains available.

## Synthetic verification and reproduction

Run the existing Node test entry tests/studio_learning_status.test.js with
the --test option, then the headless fixture entry
tests/studio_learning_status_smoke.cjs with Node from the project worktree.

Targeted Node 15/15: six kinds, concurrent replay (12 invocations, six retained,
six duplicates), stale session and epoch, legacy and corruption, no locks,
quota, 500 limit, byte cap, expiry, incompatible rows, 64 truncation, counts-only
runtime, canonical async retrieval despite stale cache, and unavailable authority.
Synthetic benchmark 100 one-row saves: 0.45 ms off and 61.10 ms on in the
in-memory harness (0.607 ms per-operation excess). Not a production
latency or full-inbox guarantee.

Headless UI fixture 13/13 in three consecutive runs: actual Generate/retry/apply functions with
synthetic mock job transport; actual Save, saved ASS replacement, ignored
cancel/no-op, export dispatch; identical off/on canonical rows and ASS;
quota and missing locks leave Save/ASS intact; two real same-origin tabs each submit 20 operations concurrently (40/40 retained
in each of three repetitions), old deletion and withdrawal tokens fail,
legacy migration and tombstone prevent resurrection, reload no replay; one bilingual consent dialog with keyboard opening/closing; zero
contribution requests; no runtime exceptions. Local fixture uses no model
or real media processing. Receiver tests exercise independent synthetic
authorization, replay/conflict/withdrawal; WL24 owns receiver lifecycle
improvements. No real submissions, weights, admitted examples, frozen
test scoring, or release.

## Remaining limits

UI activity is incomplete observational evidence, not revision-bound human
review; source/track/rights/clock guarantees absent. No automatic admission
or scoring. Local opt-in is not transfer permission. Real pilot separately
authorized by #197.
