# Studio source and saved-revision snapshot (F1a)

Roadmap #96 / #98. The feedback comparison is an explicit, local review
operation. It is not a feedback event, upload, or permission to train.
No review UI or queue submission is added by this issue. The future
#101 Review corrections action uses the adapter below.

## Source and saved revision

Studio preserves the original generated result in `state.originalResult`
and the restored edited result in `state.editedResult`, regardless of
the AI/edited view toggle. An explicit review resolves the current job
and immutable result with the existing authenticated same-origin GET
routes `/api/v1/jobs/{id}` and `/api/v1/jobs/{id}/artifacts/result.json`.
The result must be a successful subtitle or karaoke job, not a raw
CHECK retry being compared. The fresh job and artifact must agree with
the loaded original (payload, status observations, lineage and known
checkpoint receipts). Applied retry jobs have their own ID and artifact;
the immediate original source job and retry job IDs must agree between
job params and artifact retry_revision. Legacy missing or stale lineage
fails closed for review without changing the ordinary result.

The existing browser timeline loader and the review adapter share a
single saved revision read. The preferred key is
`studio.manual.timeline.v1:{job_id}`; the old `studio.manual.v1:{job_id}`
key remains readable when the preferred key is absent. Strict review
rejects corrupt storage, unknown versions and mismatched source-job
metadata. The normal editor retains its tolerant restore behavior.
A save writes the same existing key and rows, with two small optional
metadata fields: source_job_id and origin (editor, imported, legacy).
This is ordinary local timeline metadata, not a feedback event or
digest calculation. An ASS import remains imported through subsequent
editing; old records without metadata remain legacy. An exact return
to the original resets editor-origin changes to editor. A deliberate full
ASS import (#124) preserves imported origin even if the canonical payload
matches the original; it still supplies no correction or pairing proof.
Undo restores the prior origin. Undo/cancel never turn
an imported or legacy record into a verified acoustic pair.

A stale tab whose loaded edited timeline differs from the newest saved
revision must reopen the job before starting a fresh review. There is
no second persistent copy of the AI result or saved timeline.

## Canonical subtitle payload

The shared Python/browser digest input is exactly:

- Object with format = "studio-subtitle-v1" and lines = ordered rows.
- Each line: start_cs, end_cs, text and units.
- Each unit: start_cs, end_cs, text and rest (boolean; derived from
  ECMAScript trim of text being empty, including empty bare gaps).
- All times are safe positive ordered integer centisecond intervals
  within ASS bounds. Missing/null words are empty units. If any raw
  word has the Studio plain flag, the line has no karaoke units.
- Preserve exact text, Unicode and spacing, row order, repeated rows,
  gaps and unit order; never deduplicate or silently trim.
- For karaoke, concatenation of unit text trimmed at the two ends
  must equal trimmed line text, the current editor compatibility rule.
  Exact untrimmed mismatch is preserved (not normalized); downstream
  text-scope projection must exclude/flag that relation rather than
  claim an exact text target until the contract's exact concatenation
  rule is met.

Use F0's `StudioFeedbackContract.canonicalDigest` (SHA-256 over
compact sorted ASCII-key UTF-8 JSON, no Unicode normalization) for the
source_revision and edited_revision digests. UI CHECK/EDITED flags,
confidence, model display chips and review reasons are not subtitle
payload. Status observations are separate arrays in the snapshot. The
review token additionally binds source/edited digests, status arrays,
origin, job/retry lineage, track and available checkpoint digest. The
synthetic shared fixture `examples/feedback/v1-snapshot.json` has
digest `ae26c6cc2e3e73d802fce017938e94acd0c43b5944bd78bdec8861f431008fd2`.

When every recorded checkpoint has a valid name, ID and lowercase SHA-256,
model_receipt is the digest of the sorted list of {name,id,sha256}.
Names match ASCII [A-Za-z0-9_.-] length 1–64; IDs are nonblank strings
at most 512 Unicode codepoints; incomplete receipt sets remain null.
The track is the job's integer track 0–255, otherwise null. There is no
independent recording-family or decoder verifier in current Studio.
Both values remain null, regardless of purported raw artifact fields,
and all current snapshots are explicitly unpaired. Do not infer family
from filenames, media hash, row index, lyric similarity or job ID.
This allows informative local review but never establishes a positive
training example. #125 defines a separate synthetic-only [pairing contract](REFERENCE_PAIRING.md); the real adapter is unchanged and remains unpaired. Legacy/imported snapshots retain explicit reason
codes so a reviewer knows why the evidence is unpaired.

## Adapter handoff (#99 and #101)

`StudioFeedbackReview.begin()` is called only by a user's explicit
review action. It returns an immutable, memory-only snapshot:
`{version,review_revision,provenance,source,edited,source_status,
edited_status,has_correction,has_status_changes,unpaired_reasons}`.
Source and edited are canonical payload objects with `lines`. Status
arrays preserve per-row canonical status and bounded original reason
codes. `has_correction` is false when content digests match, even if
CHECK was cleared. `has_status_changes` separately describes UI status
differences. A verified source-equal save is not a correction.

Before submitting any future local review selection, call
`await StudioFeedbackReview.check(snapshot)`. It accepts only the
currently active snapshot object. It checks live source/job and saved
revision again, including asynchronous races. It throws a field-only
`FeedbackSnapshotError.code` on failure. The review UI should subscribe
with `StudioFeedbackReview.onInvalidate(reason => ...)` (returns an
unsubscribe function) to disable confirmation and close/reopen as
appropriate. It must discard the active snapshot upon closing; call
`StudioFeedbackReview.invalidate()` to release it. No record is created
by these functions. #99 consumes canonical payloads and statuses;
#101 builds per-selection scope projections and explicitly records
consent through the private queue after check.

Opening the manual editor (even a clean editor), pending split/drag,
unfinished saves, history clearing, source/job change or an active
CHECK retry block explicit review. Successful save, result clear/reload
and matching browser StorageEvent invalidate the active review. Two
tabs can never silently confirm against a changed saved revision.
If another process deletes an immutable source without a shared
storage event, no polling is added; the explicit confirmation check
re-fetches the source and rejects the deleted job. A failed storage
write leaves the previous persisted revision intact and the open
editor unreviewable. Ordinary editor behavior is unaffected by Web
Crypto or feedback module failure; the explicit review is unavailable.

Suggested fail-closed user display (English; future UI localizes):
- editor_busy: "Close or save the Manual Editor and finish CHECK retry."
- saved_revision_missing/invalid: "No valid saved timeline to review."
- saved_revision_changed/review_stale: "Timeline changed; reopen and review again."
- source_unavailable/source_changed/invalid_source_job/stale_retry:
  "The original source is unavailable or no longer matches this job."
- feedback_unavailable: "Review unavailable. Editing/export still work."
- unpaired_reasons: "Local review only — verified recording-family
  and decoder receipts are missing; not eligible for model training."

The source-index CHECK retry controls and original/edited preview/export
remain unchanged. Save, reopen, preview, toggle and export create no
feedback records, hashing or additional source reads, nor do they make
any contribution API requests. Only explicit begin/check read the
immutable result; the asset scripts are inert on load and contain no
feedback writes or transport. No automatic feedback storage exists.
No real user data, external service, training, holdout or model change
was used in this implementation.

## Verification

Offline Node tests cover canonical fixture, receipts, exact source and
UI status distinction, duplicate row order, stale retry, no-op revert,
corrupt/missing storage/source, save failure isolation, canceled split,
async race, two-tab invalidation and inert integration facade.
The isolated browser proof uses only synthetic text/PCM and a local mock
job service to exercise existing Manual Editor interaction, explicit
review from both toggles, save failure, two actual Chrome tabs,
deleted source and source-equal revert. Asset allowlists in backend
and frontend container proxy expose only the two new static scripts.

`node --test tests/studio_feedback_snapshot.test.js tests/studio_feedback_contract.test.js tests/studio_manual.test.js`

`python -m unittest discover -s tests -p test_studio.py -v`

`python -m unittest discover -s tests -p test_docker_config.py -v`
