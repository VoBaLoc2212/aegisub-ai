# F10b / CL12 reversible synthetic model update and recovery (#113)

**Synthetic local mechanics only.** No model download, live registry, shared
weights, real signing, cloud, training, frozen-set access or rollout. The
new controller is standalone Node 22 and is not imported by the existing
worker, setup, catalog, feedback routes or Studio startup. Every verification
and update disposition has no production entitlement. Existing legacy
installation and offline Studio remain unchanged.

## Components and trust boundary

- F10a (#112) immutable signed package and separate stable/candidate pointer
  contract is reused unchanged. The mock registry supplies only the checked-in
  invented signed fixture. Ed25519, exact byte/digest checks, component
  inventory, compatibility and channel policy are actually verified by the
  existing verifier; all signatures use its existing pinned test-only public
  roots. No new signing credentials.
- The known-good mock version is a 23-byte invented legacy fixture pinned
  to the parent receipt, not the user's actual legacy model. Its synthetic
  version is 5.0.0; the signed adapter fixture is 5.0.1. This allows an
  offline rollback through a distinct immutable known-good installation
  without requiring additional private test keys.
- regression_gate.js implements the existing exact #63/#73 five-quality
  gates with integer rational arithmetic and compares the legacy float
  calculation. update_mock_receipts.js supplies local synthetic F6 (#107)
  and CL11 (#128) receipt shapes; these are **not actual** outputs of a
  training run or a scheduler. A future authorized producer must independently
  validate actual evidence; these mock receipts are never a release gate.
- update_controller.cjs performs filesystem operations only in new disposable
  roots named synthetic-model-update-* beneath the configured workspace
  outputs directory. Initialization refuses an existing path. A separate
  marker and known directory structure are required to reopen. Model
  installation paths are derived from verified digests, never arbitrary
  client paths. All paths, staging names, links and metadata are bounded.
  No API, client publication or provider connection exists.
- examples/model_packages/update_demo.html is a keyboard-accessible standalone
  **mock presentation**, with no file writes or transport. It uses the
  exact same gate and mock receipt module; file staging and health transitions
  in this demo are simulated. The Node controller tests exercise actual
  signature/hash and local atomic-state mechanics. The page is not served by
  production Studio and is not an update prompt on startup.

## CL12 eligibility before a synthetic stage

A proposal is an explicit reviewed cl11-mock-proposal-v1, synthetic-only,
with candidate digest, current active parent digest, dataset, reference,
split, replay and frozen-exclusion receipts, at least two independent
invented groups/five examples, one comparison budget, storage cap, current
consent and rollback requirement. The f6-mock-supervised-receipt-v1 must be
complete, bind the same proposal identities/receipts and the package's
evaluation receipt digest, and carry stable, no-feedback and candidate raw
counts plus a separate older-skill replay comparison bound to the declared
replay input. Missing or stale fields block. All named task guards
(fixed reference, paired groups, independent split, untouched holdouts,
equal budget, current withdrawal, correct-line harm, locked boundaries
and resources) must be present and true; no default pass.

The counts are abstract synthetic cohorts (not the historical #60 fixed
11,786/5,920/363 cohort). Each applicable comparison must use identical
reference characters, units, reference lines, duration and job totals.
Actual predicted line and unchecked counts are each arm's own
denominators; fixed-window receipts also require unchanged predicted
lines. Undefined denominator or impossible counts block. Require output
unit conservation, absolute CHECK/review units/union flagged duration
non-increase, <=110% runtime and no additional fallback. Older-skill
comparison has the same non-regression and workload requirements but
need not improve if identical. Candidate must be non-regressive and
meaningfully improve against both stable and no-feedback control.

Quality gates are exact CER <=, CHECK rate <=, correct text+onset joint
100ms >=, severe unchecked count <=, unchecked miss rate <=, and at least
one meaningful gain: CER >=0.10 pp lower, CHECK >=1 pp lower, joint
>=0.20 pp higher or severe unchecked >=2 fewer. Exact/legacy float
disagreement blocks. The Python parity test calls actual
v4_validation_decision.exact_gates and v4_eval.eligibility on seven cases
and all three comparisons to verify the standalone JS implementation.
Raw numerators/denominators, rational values and signed deltas are returned
for every supported metric; missing evidence returns a reason, not 0%.

These are #63/#73-style legacy quality diagnostics in CL12, not an attempt
to optimize ASR or supersede the newer With Lyrics KA09 gates. Production
with supplied lyrics still requires its independently authorized timing
and workload evidence, which is unavailable here. Guard booleans and
receipts are invented mock assertions; no actual measured quality or
consent is implied.

### Invented decision cases

| Case | Disposition |
|---|---|
| Improved | Synthetic review-only; explicit confirmation still required |
| Identical | No meaningful improvement, blocked |
| Regressed | CER fails, blocked |
| Stale parent | Binding fails, blocked |
| Missing / incomplete | No older skill or missing receipt, blocked |
| Reference or replay mismatch | Receipt mismatch, blocked |
| Older skill regresses despite improved new data | Blocked |
| CHECK denominator drift | 20/100 -> 21/120: rate decreases but absolute count rises, blocked |
| Unchecked denominator drift | 40/400 -> 39/300: numerator falls but rate rises, blocked |
| Undefined unchecked denominator | Blocked, not zero rate |
| Exact float threshold disagreement | 100 -> 99 errors / 1,000 chars: exact 0.10 pp, legacy float disagrees, blocked |
| Guard failed, withdrawn, fixed-line drift | Blocked |

The improved fixture deliberately compares 100/1,000 -> 90/1,000 CER
errors (10% -> 9%); CHECK 20/100 -> 18/100; joint 450/500 -> 455/500;
severe unchecked 5 -> 3; unchecked errors 40/400 -> 36/410
(10% -> approximately 8.78%). Review units 100 -> 90, flagged 2,000 ->
1,800 cs, runtime 100 -> 105 fixture ms, fallback 0 -> 0. Counts are
invented, not a benchmark. Exactly one passing synthetic receipt shape
is used; no real candidate is eligible.

## Explicit update runbook

No update checks or transfers occur on opening/status or ordinary job pin.
No background timers or consent coupling. All actions below refer to the
disposable mock controller, not actual Studio:

1. Create a fresh disposable marked root under workspace outputs; retain
   known-good legacy fixture and atomic state. Never initialize an existing
   owner installation. Read current/last-good, staged, pending-health and
   pinned-job state.
2. Invoke explicit check on the mock registry with the current mock
   proposal/evaluation. In offline mode continue current known-good,
   no transfer. Display proposed version, source, declared compatibility,
   size/reserve, synthetic evaluation and reasons. Check does not verify
   package bytes or switch the pointer; it yields a digest-bound plan.
3. Explicit stage: recompute the plan against current active and current
   evidence; check real available workspace bytes (or lower injected mock
   cap) and proposal cap. Reverify incumbent known-good. Isolate transfer
   in a unique owned staging directory; cancellation, transfer failure,
   invalid signature/bytes or stage health failure keep the active pointer
   unchanged. Verify package before and after atomic move to its immutable
   digest directory; never replace an existing version. Retain ledger and
   channel high-water after verified stage even if canceled.
4. Activate only with separate explicit confirmed plan digest, no active
   pinned jobs, unchanged parent/evaluation, live gate and disk recheck,
   and reverified stage and incumbent. Pre-switch mock health failure
   keeps the old pointer. Persist candidate active + pending-health recovery
   record in one state replacement. Startup health is a deliberate synthetic
   fixture flag, not actual model loading. On success mark candidate known
   good. On failure reverify previous known good and restore it atomically
   offline; if unavailable try verified legacy fallback, otherwise remain
   blocked with pending-health (no new jobs).
5. If interrupted during stage or after pointer switch, reopen the marked
   root and explicitly Recover offline. Discard only the known owned
   abandoned transfer. Pending health blocks any new job pin until
   rollback/recovery. A second writer cannot acquire the lock; never
   auto-break a live or ambiguous lock. Explicit dead-lock recovery
   requires confirmed installation marker and demonstrably dead PID.
6. Explicit rollback chooses retained previous known-good after checking
   no job pins, digest/signed receipt and revocations. It does not reset
   version ledger, channel sequence floor or revocation. Local rollback
   may use the retained old channel receipt only; remote replay remains
   rejected. Cancel clears staged intent but retains verified immutable
   versions. No automatic cache deletion, no edits/receipts recovery from
   guessed data.

Atomic pointer and ledger are one canonical bounded state file, written
to a same-directory unique temporary file with file synchronization then
same-volume rename. POSIX directory synchronization is best effort; Windows
power-loss semantics are not validated. Tests simulate interruption at
controlled transfer and pointer boundaries, not actual OS/kernel crashes.
A single-writer lock serializes mutations, job pins survive reopening;
pin release is explicit. An orphaned or unfamiliar staging path, unexpected
link or unknown version is retained/fails closed rather than swept. Local
state is not an adversarial tamper-resistant ACL/cryptographic ledger;
future deployment requires an independently protected directory and
durability review.

## Disk measurement and protected scope

Actual logical fixture bytes in the Windows probe:

| Point | Active version bytes | Total retained version bytes | Staging bytes |
|---|---:|---:|---:|
| Fresh known-good | 23 | 23 | 0 |
| Verified stage (not activated) | 23 | 2,574 | 0 |
| After healthy mock activation | 2,551 | 2,574 | 0 |
| After offline rollback | 23 | 2,574 | 0 |

Package components are 262 bytes; manifest/channel/signature metadata adds
2,289 bytes, transfer total 2,551. F10a component planning is 786 bytes
(installed+stage+rollback). The F10b conservative free-space preflight is
70,900 bytes: 786 + 2 x 2,289 metadata + 65,536 state/overhead reserve.
If the retained current package is larger than the declared rollback
minimum, use that larger size. Actual local filesystem available bytes are
queried at check/stage/activation; the lower injected cap tests insufficiency.
Usage is logical file size, not measured filesystem allocation. State is
reported separately and grows only with bounded transition receipts, not
raw job data. Staging partial bytes are measured and recoverable only in
owned transfer directories.

Protected synthetic edit timeline, AI original, feedback receipt, personal
profile and training-reference sample files are checked byte-identical by
tests after every failure/rollback. The controller never scans those
directories, existing model caches, historical outputs or real project
data. Retained versions, active and pinned versions are never deleted.
Automatic reclaim = 0. Future cache cleaning requires separate scoped
retention rules (#102); no cleanup of the owner's workspace occurs here.

## Keyboard mock demo

Open the standalone local example update_demo.html in a permitted local
browser. Tab through controls, Enter to check/stage/activate/recover/rollback,
Space for the separate confirmation or simulation checkboxes. No automatic
checks, no external resources. The live status explains blocked/failed
cases and preserves the current known-good label. A pinned-job or missing
confirmation disables activation; recovery is explicit. The demo is a
simulation and is not the actual FS installer/serving UI.

## Reproduce and handoff

Use Node 22 and existing workspace Python; no new dependencies:

    node --check aegisub_ai/model_packages/update_controller.cjs
    node --test tests/model_update.test.cjs tests/model_packages.test.cjs
    python -m unittest discover -s tests -p test_model_update_parity.py

The standalone browser keyboard smoke entry is tests/model_update_demo_smoke.cjs
for the local Windows isolated Chrome fixture (no backend/account/network).
Local focused verification: F10b 12/12 Node, F10a 12/12, Python exact parity
2/2. Root integration will separately record browser and full CI receipts.
No actual model or production code changed. #114 should retain Singing V3 +
Timing V2 / With Lyrics default and record synthetic-only eligibility,
rollback and refusal evidence. Real provider choice, private key custody,
measured qualification, consent, deployment and owner release approval
remain independent decisions.
