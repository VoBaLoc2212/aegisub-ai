# Explicit local correction review (F2)

Roadmap #96 / issue #101. The Studio **Review corrections** action appears
beside Manual editor / saved timeline controls for completed results.
It is optional and never runs automatically when editing, saving, reopening,
playing, exporting, closing or changing projects.

1. Save a manual timeline and close the editor. Open **Review corrections**.
   The source-bound saved snapshot is independently rechecked.
2. Inspect original and saved rows/groups, original CHECK reasons, signed
   start/end/duration differences in milliseconds, unit changes and rests.
   With locally attached media, each side has a bounded audition button;
   missing media does not prevent review.
3. Select individual eligible relations and a deliberate decision.
   Corrected timing requires timing scope; corrected text requires text scope.
   Personal style and explicitly confirmed unchanged are separate decisions.
   Uncertain, skip, ambiguous and status-only observations are not submitted.
4. Choose only desired scope(s): statistics, timing, text. All begin unchecked.
   Preview the projected fields. Confirm the exact local contribution
   separately; nothing is sent before this confirmation.
5. A minimal receipt appears for each successful relation. Explicitly choose
   Withdraw and confirm to redact that event's data. Submitted selections
   are disabled; reopen to make a new review.

The existing private backend authenticates requests with its existing API key.
Only the selected F0 envelope goes to the loopback backend, not full lyrics,
media, filenames, paths or feature files. The preview includes projected
payload and decision fields; the actual envelope additionally has opaque
source-bound job/revision metadata, consent and independent event/idempotency
UUIDs. Local-only means this backend, not a cloud contribution. No training
consent, research eligibility, external service or training operation is
enabled by this MVP.

## Partial results and stale state

Collection receipt listing is explicit. For a batch moving from head A to B,
the first POST uses observed A; subsequent POSTs use B. Every POST first
rechecks the snapshot. If a later request fails or data changes, earlier
successful receipts remain confirmed; unsent relations are not recorded.
A network failure may have committed: pending shows its exact event ID and
can be resolved by receipt lookup or explicit idempotent retry with unchanged
snapshot/body/header. No automatic retry/rebase or blanket rollback occurs.
The retry envelope stays only in process memory; reload can recover committed
receipts but not an uncommitted exact retry body. Receipt lists are job-scoped.
Storage blocked, changed jobs, changed saved bytes or deleted source prevent
new submissions. Existing receipt withdrawal is independent of stale review.

## Validation

- Node synthetic controller tests: grouped CAS A→B, second request failure,
  lost response after commit and exact idempotent retry, stale second
  submission, rejected uncertain/skip, scope privacy, list reconciliation.
- Optional Windows Chrome synthetic browser smoke:
  `node tests/studio_feedback_review_smoke.cjs` in the isolated Roadmap F2
  worktree under F:\aegisub-ai. It uses the root workspace wrapper, a disposable
  loopback backend with worker disabled and synthetic fixture text only.
  No real job data or live backend is used.
- Backend and frontend static asset allowlists and Docker assets are updated.

See [FEEDBACK_CONTRACT.md](FEEDBACK_CONTRACT.md),
[FEEDBACK_SNAPSHOT.md](FEEDBACK_SNAPSHOT.md),
[FEEDBACK_DIFF.md](FEEDBACK_DIFF.md), [LOCAL_FEEDBACK_QUEUE.md](LOCAL_FEEDBACK_QUEUE.md)
and [ADR 0052](adr/0052-explicit-local-review-ui.md).

CL01 optional unapproved local drafts, disabled by default, are documented
in [FEEDBACK_DRAFTS.md](FEEDBACK_DRAFTS.md). Explicit review remains independent.

CL07's synthetic-only reference alignment, grouped review projection and
deduplication boundary are documented in [REFERENCE_ALIGNMENT.md](REFERENCE_ALIGNMENT.md).
