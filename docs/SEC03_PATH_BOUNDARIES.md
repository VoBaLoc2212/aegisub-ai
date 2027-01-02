# SEC03 — Backend path capability boundaries (#229)

**Decision:** remediation candidate implemented against the audited main
`d8d3df23257bd8ed6fd23129b822752807744b46`. All 21 baseline findings are
still **pending exact-head CodeQL analysis and fresh default-branch alert
state verification**. This document does not dismiss a finding or claim
that a successful job eliminates a specific alert. Existing security
rules remain in force. No private data, models, recordings, frozen
payloads, credentials, training or live user projects were read or used.

## Source audit and remediation

The baseline was read on the exact pre-change revision. Protected CodeQL
flow details and locations are linked by ID on #229; no sensitive trace
or exploit payload is reproduced here. Some sinks already had partial
validation (UUIDs, manifest names, locale allowlists, history tree guards).
The security improvement is to bind the selected persisted identity to
the exact authorized filesystem capability, not merely move the sink or
hide a tainted variable.

| Alert | Baseline sink | Existing guard / gap | Remediation at the actual sink | State |
|---|---|---|---|---|
| 16 | api.py:271 log is_file | DB lookup and UUID, no leaf/ancestor guard | Persisted job ID; guarded regular worker.log path; missing file empty response | Pending rescan |
| 17 | api.py:273 log open | Same | Open canonical job log only; unsafe path 404 | Pending rescan |
| 18 | api.py:274 log stat | Same path could alias another file | Size from opened descriptor (os.fstat), no repeated path stat | Pending rescan |
| 19 | api.py:291 artifact resolve | Manifest name and parent comparison, redirected artifact root accepted | Manifest exact identity, portable leaf, canonical guard rooted at exact job | Pending rescan |
| 20 | api.py:292 base resolve | Following base could redefine boundary | No independently resolved user-controlled base; exact job artifacts component | Pending rescan |
| 21 | api.py:292 artifact is_file | Only final resolved parent/regular check | Require regular unaliased file and nonredirected parent at each component | Pending rescan |
| 22 | api.py:294 FileResponse | Existing path check insufficient | FileResponse receives the guarded manifest leaf, not the request's raw name | Pending rescan |
| 23 | api.py:310 render read_text | Completed job and advertised result.json, no path guard | Persisted job ID + fixed guarded result.json; default safe error | Pending rescan |
| 24 | api.py:393 dataset manifest read | Catalog selection but unchecked redirect | Canonical catalog path and guarded fixed manifest leaf | Pending rescan |
| 25 | catalog.py:29 dataset manifest is_file | Built-in map or successful dataset job | Built-in configured path exact; persisted job ID and exact dataset/manifest capability | Pending rescan |
| 26 | catalog.py:43 model is_file | Built-in map or completed training job | Configured exact file or persisted job ID + fixed model.pt guarded path | Pending rescan |
| 27 | store.py:34 is_link/lstat | Recursive history-link check and prior UUID/parent rules | Persisted row identity, canonical job/quarantine root, full owned-tree link checks before mutation | Pending rescan |
| 28 | studio.py:82 resolve | Exact asset allowlist; leaf path equality | Static mapped asset/locale identity passed to owned capability with exact path spelling | Pending rescan |
| 29 | studio.py:83 is_file | Existing parent and regular-file checks | Shared exact no-redirect regular-file guard including parent components | Pending rescan |
| 30 | studio.py:94 FileResponse | Exact static asset allowlist | FileResponse only receives path from fixed server-name map plus guarded frontend root | Pending rescan |
| 31 | studio.py:112 FileResponse | Locale allowlist and locale-root resolve check | Fixed locales component + exact mapped catalog name and no-link root/leaf guard | Pending rescan |
| 32 | store.py:267 path.resolve | Prior direct-child/equality check, generic path parameter | Reconstruct expected path from persisted ID / quarantine namespace; no caller-selected tree path | Pending rescan |
| 33 | store.py:269 lexists | Generic tree candidate | Checked expected path; lstat only after exact ancestor/leaf guard, missing remains allowed for recovery | Pending rescan |
| 34 | store.py:280 is_dir | Generic tree candidate | Directory kind required by owned path; recursive regular-entry/link checks remain | Pending rescan |
| 35 | store.py:370 quarantine lexists | Candidate UUID, existing quarantine check | Persisted row ID selects guarded quarantine directory; no unchecked path check | Pending rescan |
| 36 | worker.py:24 digest open | API retry job UUID and existing result checks | API uses persisted source/retry identity and guarded fixed result leaf; worker hashes exact regular canonical file | Pending rescan |

Protected detailed path #27 specifically connects API DELETE job_id,
remove_history, Store.delete_history and selected history planning to
Store.directory and the recursive is_link lstat. Both planning and
mutation now use the looked-up SQLite row's ID. The new tree helper takes
a job ID and a quarantine selector, not a free Path. It derives both
normal and recovery names from exact lowercase UUID hex, validates
service/job/quarantine components and checks every nested entry before
destructive or restore operations. Unknown quarantine trees remain
unpurged; committed recovery marker and active-reference checks are
unchanged. A failed rollback leaves recovery work for the safe
transactional recovery path.

Protected detailed path #36 specifically connects API retry_check
job_id through submit_retry to digest of the source result.json. The
digest input now comes from the stored source row, then Store.job_path
with exact fixed artifacts/result.json; both guard and digest verify
regular canonical files. Apply retry and worker rechecks use stored
source/retry rows too. No API accepts a client filesystem path.

## Boundary rules and compatibility

- Startup-authorized Store and Studio roots are canonicalized once.
  A configured external service directory remains supported. Built-in
  catalog keys select trusted configured paths, not arbitrary input
  path strings. Exact built-in model/data paths may use existing
  authorized hardlinks; additional hardlink aliases are rejected for
  app-owned regular files. No corpus or model copy is made.
- Portable component validation rejects separators on both hosts,
  traversal, absolute/drive-relative/UNC tokens, ADS colon,
  Windows reserved devices, trailing spaces/dots and control bytes.
  Exact canonical spelling and containment are checked at filesystem
  use, with explicit lstat checks for symbolic links and Windows
  reparse points for all existing ancestors and the leaf.
- Artifact downloads match a server-owned manifest leaf exactly before
  path access. A trusted custom worker may still publish additional
  **regular** leaf names (e.g. a text report); paths, alternate case,
  nested children, ADS, redirects and aliases cannot become authority.
  Studio's exact static asset/locale allowlists remain explicit; the
  index is now checked too. Media storage names are server-selected
  allowed names, never a display upload filename.
- Apply the same guard to immediate readers/writers (Store metadata,
  retry/fixed lineage, manager log/progress/manifest, feedback/history
  readers, and worker inputs/outputs), avoiding an unguarded alternate
  route. Worker entry rejects foreign queue creation and requires
  existing canonical job layout, a running persisted row and exactly
  matching config before work. Atomic JSON uses an exclusive
  same-directory temporary file and atomic replacement instead of
  overwriting a predictable temp alias.
- Newly allocated upload cleanup checks that the persisted row is
  absent and the tree is safe; otherwise leave it for explicit
  operator review. No new feature, source scan or global root policy
  is introduced. ZIP/member extraction has its own path contract;
  this change does not rewrite that independent remediation.

The contract assumes the service-owned root and ordinary process
permissions prevent an untrusted local writer from racing the backend.
It rejects pre-existing static redirects and aliases but does not claim
a kernel sandbox or complete descriptor-relative race resistance
against a concurrent local administrator. FileResponse and downstream
external tool APIs consume paths; authoritative local admin replacement
between check and open is outside this threat boundary. Deployment
must keep private storage non-shared and access-controlled. A future
untrusted concurrent writer model would require OS-specific
descriptor/handle confinement rather than relaxing these guards.

## Verification receipt (local bounded, synthetic only)

Final focused command from the authorized isolated workspace, using its
Python guard and synthetic temporary files:

```text
python -B -m unittest tests.test_sec03_path_boundaries tests.test_backend tests.test_studio tests.test_studio_history tests.test_check_retry tests.test_private_history tests.test_feedback_queue -v
```

- Existing scope: 66 tests, 64 pass and 2 skips (host lacks symlink
  creation privileges). Windows real junction history test passes.
- New SEC03 scope: 14 tests, 13 pass and 1 directory-symlink skip
  (same host restriction). Real cross-job hardlink artifact/log denial,
  configured hardlink inventory compatibility, portable name and case
  collision rejection, mocked reparse guard, unsafe upload root with
  no write, catalog, worker config, and legacy temp alias checks pass.
- Combined final run: **80 tests, 77 pass, 3 skips, 0 failures**.
  Existing valid upload/export/retry/Studio/history/feedback behavior
  remained green. No claim that skipped real symlink tests passed;
  cross-platform CI must execute available symlink coverage.
- Required PR/push Windows and Ubuntu tests, ADR, CodeQL and review
  resolution remain pending. Recheck all 21 baseline alert IDs after
  analysis, verify exact main scan and local/remote parity after merge.
  Preserve any unresolved finding and evidence explicitly; do not
  manually dismiss or weaken checks.

No model fitting, media processing, actual database/user records,
network contribution, release or external transfer occurred.

### Hosted Windows fixture compatibility follow-up

Initial PR #237 Windows CI (job 164939071420, head 30a1079)
reported 9 assertion failures and 1 error among 1,081 tests; Ubuntu
and ADR passed. All ten failures were in fixtures that patched built-in
catalog entries to paths under unresolved temporary directories:
model selection returned 422 (nine failures); dataset metadata was
unavailable (one missing splits key). The exact hosted temporary path
spelling was not recorded in the log.

The production catalog has no operator or HTTP override of its constant
maps. Its paths originate in the canonical `PROJECT =
Path(__file__).resolve().parents[2]`; unlike this registration, the three
failing fixture setup methods constructed paths from raw temporary names.
Windows can supply a valid alternate case or short-name ancestor
spelling. A local synthetic regression reproduces the same catalog
rejections using an actual differently cased ancestor; registering its
resolved root restores both model and dataset selection, and subsequent
reparse-attribute substitution still fails closed. The six original
production path validators and guards are unchanged.

The three affected fixture roots and two additional equivalent test
fixture registrations now explicitly resolve the trusted temporary root
before constructing catalog paths. Service/frontend startup root
canonicalization remains separate from request selection; arbitrary
request path, case alias, redirect and cross-job checks remain strict.

After merging SEC04's main head, the bounded local integrated test
command included both SEC02 and the synthetic With Lyrics baseline:
101 tests total, 98 passed, 3 host symlink-privilege skips, zero failed;
the new Windows ancestor alias regression passed. The hosted Windows
rerun must still independently confirm the ten failures are fixed.

### SEC03 follow-up #241: SQLite sidecar lifecycle

A later exact-main Windows push CI (SEC06, main 8c43d82,
run 53264728317, job 164951482471) failed 1 of 1,090 tests:
the synthetic successful worker stopped at the optional sidecar
guard in Store.connect with Noncanonical path. Prior SEC03 catalog
fixture failures had been fixed; this is a distinct concurrent
transient-sidecar path. The precise leaf and spelling were not
logged, so the native race is inferred, not claimed as directly
reproduced on the runner.

ADR 0241 introduces a narrowly scoped absence-aware guard for
SQLite's three fixed sidecar leaves, leaving generic strict path
checks unchanged. A bounded observed-transition retry uses
a revalidated canonical parent, strict resolution for an existing
leaf, identity comparison, and repeated absence observation.
Stable aliases, redirected entries, hardlinks, nonregular files,
and exhausted inconsistent observations fail closed.

At the initial local implementation, 89 focused tests completed
with 86 passed and 3 host symlink-privilege skips. A separate run
executed 8 deterministic boundary/Store tests plus 20 repetitions
of the exact synthetic worker-success test: all 28 passed.
The deterministic absent-leaf schedule first demonstrates the
old generic check raising the same error. Remote exact-head CI
and default-branch CodeQL must be independently verified before
closure; no security alert is dismissed or assumed fixed anew.
