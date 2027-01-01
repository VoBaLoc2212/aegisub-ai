# Optional local review priority (CL03 #123)

Roadmap #96, after #101 and #121. This is a **review navigation aid**,
not recognition, correction, human preference, reward, training admission
or learning. No model behavior or ordinary Studio history order changes.

## User workflow

Open **Review priority** next to History privacy. Its separate switch
starts off. An explicit confirmation enables future activity only;
there is no backfill, startup scan, keystroke observation, or timer.
It is independent of optional correction drafts (#120), local Generate
statistics (#121), the personal profile (#106), and explicit review
consent (#101). Enabling one never enables another.

The panel shows aggregate counts, available loaded-history project
suggestions with reasons, and recorded per-project one-bit indicators,
including abstained projects. Choose Open explicit review to open an
existing job's unchanged #101 review. Nothing is selected/consented
automatically. The separate scope and decision confirmation remain.
Pause keeps prior indicators but stops new ones; reset requires a
separate confirmation, deletes this activity namespace and disables it.
Neither changes saved edits, draft policy, statistics or receipts.

## Privacy and scope

Only a completed direct With Lyrics (`subtitles`, mode `align_romaji`)
source job with a valid loaded original timeline is eligible.
Legacy karaoke, automatic transcription, derived/apply-retry jobs
and invalid metadata are not eligible. The private operational link
uses an opaque existing job ID and a separately random v4 project key.
Links are not part of the count record. Each record uses exactly the
four #121 allowlisted fields (project key, categorical model version,
line_count 1–30,000, check_count 0–line_count), plus four one-bit flags:

| Indicator | Successful operation boundary |
|---|---|
| export | Studio file prepared and dispatched to the browser download handler, including Manual Editor export; not evidence of final filesystem completion |
| retry | explicitly started CHECK retry succeeded, its result was loaded in the observing tab and contained a usable candidate |
| regeneration | explicitly applied one or more regenerated candidates; the derived result succeeded and was loaded, credited only to the eligible immutable source |
| edited_save | explicit changed Save successfully persisted browser timeline; content/timing differs from previous saved revision and result remains edited; CHECK-only, no-op and exact reversion are not counted |

All flags can be 0 or 1, independent of repeat count, never a vote.
A failed or canceled operation never completes its token. A retry job
that completes without a usable candidate is not a successful retry
indicator. Navigation away, reload, failed source load or opt-in change
discards pending observation rather than scanning completed jobs later.
Derived projects whose direct source was not in the loaded eligible
history are not captured. Normal Generate, play, close, rename, profile
copy/export, explicit review and project open have no event hook.
The browser cannot know that its download dialog was canceled *after*
dispatch; the indicator therefore represents dispatch, not a saved file.

The separate localStorage namespace uses the existing opaque workspace
bootstrap receipt. No new backend schema, endpoint, telemetry or
network request; normal Studio API calls are unchanged. No lyrics,
filenames, song names, ASS text, paths, media, hashes, input events,
timestamps, account/device IDs, per-line records or outcome decisions
are retained. Only categorical #121 model versions are allowed
(default, default + fusion, fallback, custom). Counts come from AI
original, not from inferred truth. The panel identifies jobs by neutral
existing opaque prefix rather than aliases.

Maximum 200 distinct projects and 256 KiB serialized bytes.
No automatic eviction or background collection. Web Locks serialize
cooperating tabs; an epoch invalidates in-flight activity on pause,
reenable, reset and confirmed project deletion. Disabled or unavailable
storage is fail-closed and independent of ordinary work. New events
are skipped at capacity, existing flags deduplicate. Successful Studio
history deletion removes the private link and record; current loaded
history is independently intersected with existing records, so absent
jobs never produce suggestions. External deletion in a different
browser/API may leave private browser-local indicators until explicit
reset; they are never shown for absent jobs and are not server data.
No forensic-erasure claim.

## Deterministic rule and synthetic comparison

For each loaded eligible job:

`score = 3 * retry + 2 * regeneration + 2 * edited_save`

Show the present actionable reasons. Export-only and Generate-only
abstain (score 0); no signal proves correctness. Positive scores
descend; ties preserve exact supplied history/review order; abstained
jobs retain their relative order. If all abstain, the entire order is
unchanged. Suggestions are a separate view (at most 20 at once), not a
reordering of the normal history or #101 relation list. CHECK count is
available as a diagnostic, not a priority score input.

The checked-in synthetic fixture
[examples/feedback/v1-activity-sessions.json](../examples/feedback/v1-activity-sessions.json)
contains 12 scripted jobs in fixed newest-first order, A through L.
Independent scripted decisions specify five corrections, four confirmed
unchanged, two missing and one uncertain. The priority rule sees only
activity flags; no decisions are available to any ordering policy.
CHECK-only orders descending CHECK count (same original-order tie);
chronological takes the existing order. Equal review budget K=4 of 12,
selected before decisions inspected. Missing/uncertain are not negatives,
and unreviewed is not confirmed unchanged.

| Strategy | Top K | Reviewed explicit decisions | Corrections | Confirmed unchanged | Missing | Uncertain | Reviewed error yield | Known-decision yield | Correction coverage | False suggestions (confirmed unchanged among reviewed) |
|---|---|---:|---:|---:|---:|---:|---|---|---|---|
| Activity | D,H,C,G | 3/4 | 2 | 1 | 1 | 0 | 2/4 (50%) | 2/3 (66.7%) | 2/5 (40%) | 1/4 |
| CHECK-only | I,F,G,J | 4/4 | 2 | 2 | 0 | 0 | 2/4 (50%) | 2/4 (50%) | 2/5 (40%) | 2/4 |
| Chronological | A,B,C,D | 3/4 | 2 | 1 | 1 | 0 | 2/4 (50%) | 2/3 (66.7%) | 2/5 (40%) | 1/4 |

All three review 4/12 jobs; eight are unreviewed (three known
corrections each remain unreviewed). Activity can miss real errors
with no action evidence (F/I), and can suggest unchanged G.
No measured error-yield or correction-coverage gain; known-decision
yield differs because missing decisions differ. The fixture validates
mechanics and denominators only, not deployment quality, learning,
or a reason to replace the CHECK review sequence. A future measured
evaluation requires independent explicit decisions and owner approval;
no pseudo-label, preference, reward or training records are generated.

## Verification

Focused Node command: `node --test tests/studio_review_activity.test.js`.
Ten tests cover off/no backfill, four action flags, duplicate completion
and 10 repeated exports, canceled/failed actions, cross-tab epochs,
project deletion/reset, malformed storage/lock/quota/capacity,
#121 allowlisted fields, deterministic ties/abstention and the exact
synthetic comparator results above. All Studio Node tests: 147/147. Focused Python Studio asset/auth, static i18n and Docker tests: 18 total, 17 passed, 1 host-dependent Windows symlink skip.
The optional isolated Chrome smoke
`node tests/studio_review_activity_smoke.cjs` uses an actual local synthetic
backend with worker disabled, synthetic timelines and browser-only fake
retry/apply responses. Nine checks cover real edited Save/export,
CHECK-only and repeat dedup, explicit consent independence, failed export,
scripted retry failure/cancel/success/apply, opening review with zero
implicit feedback POST, deletion/reset and zero runtime exceptions.
Download/profile files are confined to isolated workspace outputs.
No actual user project, media, data collection, model, provider call,
holdout, training or production change was used. English/Vietnamese
dynamic panel labels follow Studio locale with English fallback; no static
UI text/catalog count was changed. ADR 0073 records the decision.

### Integration with CL04 / #124

The full ASS track selection and separate replacement confirmation stay
unchanged. Preview, cancellation, in-memory replacement and standalone
ASS export do not collect activity. Only a successful changed job-bound
Save after the #124 saved-revision CAS can complete an edited-save token;
the existing #120 draft hook runs independently. A failed/stale save
does not produce either activity or a revised timeline. The normal
profile/ASS export behavior and standalone dirty-state handling remain
intact. Combined Node checks after rebasing onto efc3b72124cfed206e0923f993cc2e2fb17adbae: 159/159 including the separate KA08 workflow command. Targeted Python static/API/Docker/i18n: 17 passed, 1 Windows symlink skip. Browser smoke evidence above predates integration; rerun on integrated head is required before merge.