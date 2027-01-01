# ADR 0060: Optional on-device unapproved correction drafts

- Status: accepted
- Date: 2027-01-01
- Issue: #120 / Roadmap #96

## Context

F0–F3 separate an ordinary manual Save from explicit confirmation.
Repeated user edits may make review work easier if the local operator
chooses to retain changed relation candidates. Existing historical
projects, CHECK status or an unreviewed imported reference do not
authorize collection or labels.

## Decision

Use a dedicated off-by-default, browser-local document and scoped
Web Lock per existing local workspace store identity. Expose that
opaque filesystem identity receipt only on the existing private
bootstrap, not the path or key. Selecting timing/rest and/or text
scope and enabling is deliberate. Pause, changing scopes and confirmed
erase invalidate pending capture with fresh generation tokens.

Trigger capture only after an actual changed successful timeline Save,
outside the existing transaction, using the pure F1a/F1b contracts and
already-loaded immutable source. Compare previous and current saved
relations; persist only selected changed projections and previously
captured exact prior relations. Distinguish editor from imported
origin through undo/redo as well as Save. Keep profile/display-copy
operations and uncommitted ASS preview outside capture. Retain only one current draft per job, enforce bounded size,
count and logical lifetime, and supersede/revert without touching
F3 receipts. Missing synchronization/storage, stale local bytes, retry
or source mismatch fail closed. No whole-project copies or transport.

Review drafts by deliberately opening the existing #101 comparison.
Its actual current authenticated snapshot—not the stored draft—remains
the only input to explicit user review, selection and consent. Do not
preselect anything, automatically create an F3 record or imply model
learning. No background scan/backfill, timer, provider, new server
storage or training branch is activated.

## Consequences

The draft is an optional review aid and is local to this browser profile
and namespace. Browser quota/lock limitations can prevent capture,
without changing successful Save, preview or export. Ordinary writes
do not wait on draft locks; stale retained drafts cannot match another
revision. Unconfirmed drafts are not admission inputs. Their logical
expiry and explicit erase are independent of ordinary timelines and
confirmed feedback withdrawal. Details and synthetic evidence are in
[FEEDBACK_DRAFTS.md](../FEEDBACK_DRAFTS.md).
