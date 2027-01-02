# Phase 5 integrated regression (#248)

## Scope and exact evidence boundary

This is a synthetic engineering regression, not a model-quality experiment.
The test-only PR depends on four separate implementation PRs. It deliberately
does not repeat their code or test changes. The following exact revisions
were combined in an isolated **local detached worktree** (not on main):

| Issue | PR | Tested head |
|---|---|---|
| #244 | #250 | a35d9116082f2971a5d684712eb5726483ef7579 |
| #245 | #249 | f762dc790fc555297f02ae6264358759f53f51fe |
| #246 | #252 | 4ce107858a7a844c5e11edb1e69934794505f51c |
| #247 | #251 | 52f7393aa2d933ad79c673608c03fd706af05988 |

The common base was 71b96c1f7e83ae53d0e766ea67005454f2a39363.
Local composite c1867dfd8dbde17b74f89b3f6724339608da7435
includes the four heads above. No PR was approved or merged; this is
not verification of the default branch after merge. If any head changes,
reassemble and repeat the regression before owner merge.

## Fixtures and acceptance evidence

The new tests/test_quality_integrated.py has three independent tests:

1. **Media to ASS:** generate a two-second non-musical PCM16 mono square-pulse
   WAV, 16 kHz and 32,000 samples; mux the same audio with 32x32 black
   frames into lossless MKV using real local FFmpeg. Send both via the
   authenticated desktop /read endpoint and decode both in production
   FFmpeg code. Substitute only the ASR engine with a fixed three-word
   "ta na po" transcript at 25–65, 85–120 and 130–165 centiseconds,
   plus probabilities. No Whisper engine/weights are loaded. Real RMS,
   recognition extraction, phrase grouping and the existing export APIs
   run. A synthetic profile expands the line to 20–170 cs. Parse exact
   event text, order, bounds and tags for plain ASS, k and kf. All
   durations are nonnegative and total 150 cs, including leading (5),
   internal (20 and 10) and trailing (5) rests. Check that output-only
   /render/ass agrees with /export, explicit zero-duration units
   retain k0/kf0, independent rows can overlap, plain lines need no
   units, and an overlapping unit within one row is rejected with 422.
2. **Cache through paired upload:** write a deliberately truncated JSON
   recognition cache using the real batch key, regenerate once by
   decoding the same WAV with the ASR engine stub, verify the second
   lookup is a valid hit and the resulting cache JSON is complete with
   no temporary sibling. Feed the recovered words and a rendered ASS
   as a BOM-encoded, case-insensitively paired multipart upload. The
   actual parser/validation/dispatch run; the trainer itself is stubbed
   to return the fixed synthetic profile. Render its resulting profile
   and assert exact kf text/totals. A paired upload one byte above the
   documented 8 MiB file cap reaches 413 without trainer dispatch or
   leaking the filename.
3. **Training evidence integrity:** in a new temporary directory create
   dummy checkpoint bytes (identity only, not a usable model), synthetic
   aggregate counts, source hashes, validation report, lock and linked
   test report. Patch the source-hash provider and subprocess runner.
   First adopt valid evidence; replace the validation lock; then
   assert rejection and a failed registry with release eligibility
   false. Every evaluation subprocess is prohibited by the stub;
   no frozen data is accessed.

No production checkpoint, actual media collection, label, feature cache,
validation or frozen-test row, or training data is read. New fixture
files are created at runtime in an ignored worktree-local outputs
directory and removed by the tests. The existing full suite also uses
its own synthetic fixtures or tracked demo records; it includes
mocked/synthetic model and profile operations. It does not train a
production model or score a real holdout.

## Failing-before and correction

On the unchanged base (with only the new tests), the focused test command
failed as expected: 2 assertion failures and 1 error across 3 tests.
The overlap payload incorrectly returned HTTP 200 instead of 422,
a stale V4 lock was accepted, and truncated cache JSON raised
JSONDecodeError. These are the exact dependency failures expected
for a test-only branch before the four implementation PRs merge.

The first local composite (0410a49245adbdf25caf752cf289065b7d5a67d2)
found an additional **integration** regression between #245 and #246:
the existing #246 suite passed a valid zero-duration whitespace unit
through the typed API, but the then-current #245 exporter rejected
it and yielded 500 for both k and kf (9 test methods, 2 failing
subtests). #245 corrected the shared exporter to accept explicitly
ordered, in-bound zero-duration units while retaining rejection of
reversed or wholly excluded positive intervals. With the revised
#245 head f762dc7, all 9 desktop input methods passed including both
previously failing subtests; the new phase-5 test asserts k0/kf0.
Separately, #244 corrected a synthetic Windows path fixture after
its prior hosted CI failed; the composite uses the corrected head
a35d911. Neither historical failed run is counted as a pass.

## Reproducible commands

Use an existing Python 3.12 environment with project dev/V2 dependencies,
local FFmpeg and Node 22. No install, model download, Docker image pull
or production service restart is needed. From the repo workspace, create
a new local test worktree within its outputs folder, combine the exact
prerequisite revisions above, then apply only the #248 test/docs commit:

```powershell
git worktree add --detach outputs/phase5-repro 71b96c1f7e83ae53d0e766ea67005454f2a39363
Set-Location outputs/phase5-repro
git merge --no-edit a35d9116082f2971a5d684712eb5726483ef7579 f762dc790fc555297f02ae6264358759f53f51fe 4ce107858a7a844c5e11edb1e69934794505f51c 52f7393aa2d933ad79c673608c03fd706af05988
git cherry-pick test/248-end-to-end-regression
New-Item -ItemType Directory -Force outputs/test-tmp | Out-Null
$env:TEMP = (Resolve-Path outputs/test-tmp).Path
$env:TMP = $env:TEMP
$env:PYTHONUTF8 = "1"
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:HF_HOME = "$PWD\outputs\offline-hf"
$env:TORCH_HOME = "$PWD\outputs\offline-torch"
$env:XDG_CACHE_HOME = "$PWD\outputs\offline-cache"
$env:OMP_NUM_THREADS = "2"
$env:MKL_NUM_THREADS = "2"
$python = "..\..\.venv\Scripts\python.exe"
& $python -m unittest discover -s tests -p test_quality_integrated.py -v
& $python -m unittest discover -s tests -p test_desktop_inputs.py -v
& $python -m unittest discover -s tests -v
& $python -m aegisub_ai reflow examples/demo.words.json --profile examples/demo.profile.json -o outputs/demo.ass
& $python scripts/check_doc_receipts.py
& $python scripts/check_adr.py --base 71b96c1f --head HEAD
node --check frontend/studio.js
node --check frontend/i18n.js
node --test tests/studio_karaoke.test.js tests/studio_theme.test.js tests/studio_history.test.js tests/studio_i18n.test.js tests/studio_preview.test.js tests/studio_manual.test.js tests/studio_manual_interactions.test.js tests/studio_feedback_contract.test.js tests/studio_feedback_snapshot.test.js tests/studio_feedback_diff.test.js tests/studio_feedback_ui.test.js tests/studio_ass_tracks.test.js tests/studio_with_lyrics.test.js tests/studio_personal_profile.test.js tests/studio_feedback_drafts.test.js tests/studio_history_privacy.test.js tests/studio_review_activity.test.js tests/ka08_personal.test.cjs tests/model_packages.test.cjs tests/f8_preference.test.cjs tests/model_update.test.cjs tests/studio_learning_status.test.js tests/studio_wl24_lifecycle.test.js tests/synthetic_smoke_launcher.test.cjs
docker compose config --quiet
```

These Git commands operate only on a local detached worktree. The PR branch
itself is test/docs-only and targets main, with no prerequisite commits.
After the owner merges #244–247, repeat the same test commands against
the then-current branch with all prerequisites incorporated; confirm
exact CI and review results again before marking #248 ready. Do not
skip, weaken, or conditionally bypass the new tests to make premature
standalone CI green.

## Results (local Windows, integrated revisions)

| Verification | Result |
|---|---|
| New integrated Python test module | 3/3 pass |
| Existing desktop-input test module after correction | 9/9 pass |
| Full Python unittest discovery | 1173 total: 1170 pass, 3 skip, 0 fail/error (111.164 s) |
| Full Node CI test inventory (22.23.2) | 234/234 pass, no skip/fail |
| JavaScript syntax check | studio.js + i18n.js pass |
| Docker Compose v5.6.0 configuration | exit 0; configuration only |

The three local skips are pre-existing host capability checks, not
phase-5 skips: test_cross_job_symlink_artifact_directory_is_not_followed,
test_locale_assets_reject_symlinked_file_and_directory, and
test_unsafe_symlink_job_and_nested_symlink_are_not_followed.
Directory/symlink creation was unavailable in this Windows execution
context; no permission changes were made.

## Readiness and limitations

* The integrated regression covers actual media decode, timed subtitle
  transforms, safe input validation, bounded upload dispatch, cache
  recovery and fail-closed evidence reuse. Cache thread/process write
  racing and malformed multipart boundaries remain in the dedicated
  predecessor unit tests included in the full discovery run.
* The fixture is deliberately tiny: it is not a latency/throughput
  benchmark, acoustic accuracy assessment, actual model fit, video
  editor rendering assessment or real inference. Resource checks
  verify bounds and no unexpected dispatch, not sustained workload.
* Full local tests cover Windows only; hosted Windows/Ubuntu CI and
  CodeQL must still be reviewed at each current head. Docker config
  validates syntax and interpolation only, not image builds, startup,
  runtime networking or GPU support. No Docker container was built or
  started. The running application was not restarted.
* There is no unrelated production code change in this PR. The
  cross-phase zero-duration mismatch was fixed on the respective
  #245 branch; no remaining confirmed regression was observed in the
  exercised exact local composite.
* Recommended merge order: #244, #245, #246, #247, then #248. Owner
  retains approval/merge authority. #248 remains a draft until the
  prerequisites are integrated in the default branch and its CI is
  rerun. Do not claim integrated local results as post-merge main.
