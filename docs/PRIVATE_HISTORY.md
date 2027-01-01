# CL02: Private project history and minimized local statistics

Status: local synthetic implementation (Roadmap #96, issue #121).
No change to alignment, model weights, export timing or legacy job identity.
No sync, external transfer, implicit correctness label or training.

## User interface and data boundaries

Studio's History privacy panel (Riêng tư lịch sử) defaults new and old
projects to a neutral Project + first ten characters of their opaque job
ID. The job ID is still necessary for navigation, never a song name or
statistics identity. Optional song title and ASS basename are independent.
Song title affects displayed title only; ASS alias affects ASS download
filename only. Other exports remain neutral. Duplicate display names are
allowed and still select distinct jobs. Duplicate explicitly chosen ASS
basenames are subject to normal browser download-name handling.

Choose a project, then deliberately open the panel. The preview shows
the neutral name and old operational media basename locally. Saving
optional names is explicit and revision-checked; redaction confirmation
removes ONLY the optional display aliases, not the original media
basename, timeline, history or feedback receipts. A stale preview cannot
erase a newer alias. No startup migration rewrites old projects.
An existing media basename, size and (for temporary video) content hash
remain needed for reattachment/retry validation. A display alias cannot
replace those. Reopened projects retain the immutable original and
browser-local edited timeline keys, even without attached media.

Local Generate statistics are separate and default off. Explicitly enable
future counting in the panel; do not infer consent from history, Generate,
Save, export, or choosing display names. The setting is local to this
backend workspace, persisted across restarts and shared by the browsers
connected to that workspace; it is not an account or device registry.
Disabling stops reserving counts and cancels incomplete reservations;
existing counts remain visible until separately erased. Clear counts
also invalidates outstanding reservations, preserves the enable preference,
ordinary jobs, video cleanup and feedback receipts. No backfill.
The browser-only [optional correction drafts](FEEDBACK_DRAFTS.md) policy
is independent of this backend statistics consent. Enabling or pausing
either does not change the other; alias edits never create a draft or a
confirmed feedback receipt.

## Trace and residual identifiers

| Surface | Private operational need | Counter behavior |
|---|---|---|
| Generate upload | submitted media, original basename, lyrics, track/options/model ID | direct new Studio With Lyrics request is eligible only with separate local opt-in |
| Store enqueue | opaque job ID, status, fixed internal filenames/config | bounded pending slot inside transaction |
| Worker finish | result summary, stage, artifact and checkpoint receipts | bounded result manifest read; count successful opted-in direct Generate only |
| Retry/apply | source/retry/media job IDs, media matching metadata and digests | no reservation, no labels |
| History API / reopen | job params/result manifest; optional alias in separate metadata | ordinary reads do not create schema or counters |
| Browser Save / Manual Editor | current and legacy per-job saved timeline keys | no counter update, sync or implicit label |
| ASS/export | user-requested subtitle text; actual artifact remains private | no counter update or correctness label |
| Worker logs | private diagnostic paths, internal IDs or error text; keep raw logs local | new feature logs no names, paths, IDs, hashes or row records |
| History deletion | exact confirmed IDs and existing safe quarantine/GC | remove aliases, linked counter and pending reservation; preserve feedback tombstones |

The existing authenticated job API is **not** a minimized statistics
export; it retains actual private operational metadata (old filenames,
job IDs, artifact names, digests and result values) for compatibility.
The current attached-media view may show its real basename. For a user
who needs these residual operational identifiers removed, first export
needed work, then explicitly delete the job using the existing safe
history flow. Original media outside the job store is not changed.
Browser compatibility keys may remain; remove browser site data only
when no saved local revisions are needed. Feedback withdrawal/delete
retains anti-resurrection receipts under #100. Logical SQLite removal is
not forensic erasure of WAL snapshots, backups, caches or filesystem
recovery data. No vacuum or unrelated cleanup is performed.

## Counter schema, consent and bounds

The local jobs database has independent lazily created namespaces:

- studio_history_display: operational job key, optional song and ASS
  alias and independent revision. 200 aliased projects maximum; each
  field at most 120 Unicode code points / 480 UTF-8 bytes. ASS names
  must be safe basenames, not paths, controls or Windows reserved names
  (optional .ass suffix removed).
- studio_statistics_settings: local enabled flag and rotating random
  opt-in epoch. Empty reads and default jobs do not create schema.
- studio_statistics_pending and studio_statistics_links: private
  operational job links to epoch and random statistics identity for
  exact deletion and deduplication. Never serialized into stats.
- studio_statistics_counters: exactly four allowlisted fields:

| Field | Definition |
|---|---|
| project_key | independent UUID v4 random hex, never derived from job ID, name, media or hash |
| model_version | fixed categories timing-v2-default, timing-v2-default+manual-acoustic-fusion-1, timing-v2-default-fallback, timing-v2-custom |
| line_count | exact integer 1 to 30,000 |
| check_count | exact nonnegative integer at most line_count |

Custom model job IDs, names, actual checkpoint digests and source paths
are not valid statistics model versions. The categorical version is not
a provenance receipt or training identity. No account IDs, stable
device IDs, time stamps, media, lyrics, file names, paths, raw hashes,
tags, per-line data, correctness or other free-form strings are captured.
Both backend projection and frontend aggregate reader validate exact row
fields and counts, UUID version and allowed model category. The response
contains enabled, limit, retained, pending and records only. The panel
shows totals (not project keys or private links).

200 simultaneous retained plus pending slots maximum. No automatic
eviction, retention backfill or history migration. Full capacity skips
reservation while Generate, Save and export remain independent.
Invalid/missing/oversized manifest, failed/canceled job, changed consent
epoch, absent reservation or duplicate completion produces no new count.
Manifest reads bounded at 128 KiB under exact private job directory,
reject symlinks and reparse points. No media read or copy for counts.
SQLite transactions serialize reservation, completion and deletion. Corrupt counter rows block fresh reservations and completion; explicit erase remains available, and disabling commits even if the corrupt projection cannot be returned.
Optional capture uses a savepoint so optional failures cannot invalidate
ordinary job work, unless the underlying job DB itself cannot commit.
Recovery purges stale terminal reservations before new reservation,
never counts old jobs. These caps are separate from #102 feedback/staging.

## Local authenticated API

Under existing key-authenticated /api/v1 same-origin routes:

- GET jobs/{job_id}/history-display: explicit private preview.
- POST jobs/{job_id}/history-display: song_title, ass_basename and
  expected_revision; explicit update (empty aliases remove).
- POST jobs/{job_id}/history-display/redact: exact
  REDACT_DISPLAY_ALIASES confirmation and expected_revision.
- GET studio/local-statistics: allowlisted records and totals.
- POST studio/local-statistics: explicit boolean enabled preference.
- POST studio/local-statistics/clear: ERASE_LOCAL_STATISTICS
  confirmation. Retains enabled preference and invalidates pending.
- Direct Studio Generate sends studio_statistics=true, an eligibility
  flag, NOT consent. Only separate explicit enable plus a newly submitted
  eligible align_romaji job captures. Existing API clients omit flag,
  no count even when preference is on. Legacy karaoke endpoint, other
  modes, retry and apply never reserve.

No external provider or sync. The counts may help later local review
prioritization (#123) but do NOT constitute correctness or labels for
admission (#105). Silence, no CHECK, Generate, retry, export and naming
remain insufficient to infer correctness.

## Synthetic evidence

Seven focused Python tests cover actual authenticated enqueue, simulated
worker artifacts with normal exporter, transactional finish, duplicate
aliases, preview/redaction CAS, operational identity, auth, default off/no
migration, real temporary video cleanup, no label or old-history backfill,
direct and legacy exclusion, canaries in names/tags/paths/account/raw hash
excluded from serialized stats and health/usage diagnostics and actual ASS
body, failed/canceled/invalid summary, epoch pause/reenable, erase pending,
capacity and deletion reuse, corrupt-row fail closed, and exact deletion
of counter/alias while an existing local withdrawn feedback receipt
retains its redacted tombstone and withdrawn/deleted lifecycle.
A remote pending-withdrawal service is not yet implemented in this
checkout; #104 must retain additional remote receipts. CL02 never mutates
feedback tables outside the existing history deletion hook.

Ten isolated browser checks passed: neutral legacy history and zero
automatic privacy traffic; duplicate names; Manual Editor edit/Save/reopen
without media and explicit alias ASS export without feedback; separate
confirmed alias reset and retained operational media identity; independently
opted-in browser drafts and backend statistics leave the other policy untouched; opt-in
then actual Studio Generate on a fixed fixture worker counted once; strict
stats no canary/job ID; disable and project deletion clears count; VI/EN
panel; zero runtime exceptions. The sidebar action is bound to the full 35-locale catalog; the modal itself uses EN/VI and English fallback. An additional integrated browser assertion verifies the Japanese sidebar label and English modal fallback (11/11).
The fixed fixture worker has no actual model or decoding.

Local focused commands:

    node --test tests/studio_history_privacy.test.js tests/studio_history.test.js tests/studio_with_lyrics.test.js
    python -m unittest discover -s tests -p test_private_history.py -v

The separate reproducible smoke in
[studio_history_privacy_smoke.cjs](../tests/studio_history_privacy_smoke.cjs)
uses a unique isolated local synthetic service and headless browser profile,
with the workspace wrapper, and does not access live or personal data.
Python regression group (backend, history, Studio, Docker, retry, feedback
queue/storage and private history) 85 tests, 83 pass and 2 host-dependent
symlink skips. Node focused 11 pass. No real-media/model/frozen-set
access, training or production change. This evidence establishes mechanics,
not learning or timing-quality improvement.

## Integration verification (CL01 parent)

Reintegration on CL01 #120 exact parent 8a6d17dff858afabd9ae011256f21b067784b868
preserved the existing Manual Editor save/draft hook, personal profile
guard, ASS track preview and playback-position updates. The asset allowlist
and required Node CI test list contain both CL01 and CL02 files.
Combined Studio Node tests: 135/135. Targeted Python group covering
backend, history, Studio, Docker, retry, feedback queue/storage/admission
and private history: 134 total, 132 passed and 2 host-dependent skips.
Actual isolated Chrome tests: private history 10/10, local drafts 12/12,
explicit review 17/17, ASS track preview 8/8, personal profile 10/10.
This includes an explicit browser test proving that opt-in drafts and
statistics are independent, alongside ordinary save/export and review
privacy. No live project, migration, model, media or holdout was accessed.