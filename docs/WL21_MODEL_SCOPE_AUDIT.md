# WL21 independent model, evidence and consent-scope audit

**Decision: RETAIN STABLE.** Audit cut: `6e262df473c49769b376dce3f4bee93cbd32524c`, 2027-01-02. #177 has 23 prerequisite dispositions before #198. This is the independent model/scope portion of WL21, not its own post-merge receipt, not a release authorization, and not a renewed experiment. The companion prerequisite audit owns exact per-issue/PR CI reconciliation; WL21's own head, merge and checks must be recorded separately after merge.

## Audit boundary and direct checks

I created a detached-from-product issue worktree at the exact audit cut, inspected the live #177/#198 requirements, public aggregate receipts, tracked source and source history, and ran only narrowly scoped synthetic tests. I read **only** the saved WL06 aggregate JSON, not raw private result/reference objects; its current SHA-256 directly matches the frozen receipt:

`9ba9ca0d17534253092a7459d69dba6048a4b4d7cca33df361bf6619d7864398`

No skipped source was scanned; no media, lyrics, weights, new owner data, protected payload, inference, optimizer, re-fit, model replacement, external submission or frozen score was accessed or produced in this audit. Prior immutable receipt statements about identity, operations and actual outcomes remain receipt evidence, not a newly measured assertion about every file or every private repository. In particular, the original private result replay was conducted in the separately authorized post-hoc diagnosis, not repeated here.

Direct tracked-source comparison from the pinned baseline source `26d5d514f5424f49908262b603532301ca459085` to this audit cut shows **zero changed files** in ordinary backend and lyric inference directories and the inspected alignment entry points. Compared to the Roadmap #96 final audit revision `cfb7ff18284adcfefed67d1ed6f92914d78f72e8`, the tracked model/dataset/setup paths inspected show zero changes and the full changed-path list contains zero binary-like model/media/ASS paths. The backend has no import of the new WL15/WL17/WL18/WL19/WL20/WL23 modules or isolated karaoke receiver. The only ordinary package cross-reference among these new research/receiver modules is the optional WL18 recheck imported by the existing synthetic-only dry-run proposal ledger. Frontend and local feedback safety code **did** change. This is source evidence that the existing stable serving seam is retained, not a fresh hash audit of installed checkpoint bytes or an independent live audio benchmark.

## A. Corpus and evidence lineage

| Stage / unit | Measured count or receipt | Exclusions / evidence class |
|---|---|---|
| WL01 inventory, recording slots/families | 108/104 | Historical metadata, not submitted feedback; 107 timed/103 families + one weak recognition-only slot/family. |
| WL03 protected identities | 12 validation, 12 frozen; prior identity receipts verified | No frozen payload opened or scored. No new or duplicate group is authorized. Counts are verified **identity receipt** assertions, not a fresh payload audit. |
| WL03 timed folds (metadata slots) | 22/22/22/21/20 = 107 | Deterministic family grouping does not make the installed serving model out-of-fold; zero independent rows or fold-specific fits. |
| WL02 strict historical reference preparation | 5/107 recordings and 5 families | 8 staged labels not retained + 94 unsupported bound captions = 102 excluded. Of the latter first recording-level rejection reasons, 93 nonempty Effect fields and one invalid karaoke duration; not 93 proven wrong timings. One weak slot was already excluded. |
| WL02 admitted annotation references | 159 lines, 2,688 units = 2,551 text + 137 explicit rests | Historical display-time annotations, no implicit rests, not independently verified acoustic truth or live original-stream pairing. |
| WL03 exposure | 107/107 timed rows unknown for each serving condition; 5/5 measured families unknown | Historical boundary/control/expanded receipts describe earlier components, not exact deployed artifact ancestry. No independent-generalization claim. |

The [WL01 aggregate](../examples/feedback/wl01-historical-inventory-aggregate.json) and [WL03 exposure aggregate](../examples/feedback/wl03-exposure-aggregate.json) reconcile these counts independently; the [WL02 annotation aggregate](../examples/feedback/wl02-annotation-clock-aggregate.json) accounts for all 107 candidates before inference. Staged support across all 107 is 3,161 lines and 52,078 staged timed text units; only 159 and 2,551 respectively passed the strict primary reference contract, so results cannot characterize all 108 songs. The 137 reference rests are additional offline units, not additional source text. Scope was separately granted only for existing authorized local historical reference preparation and baseline measurement; no live pairing, feedback, fit, copy or transfer authority follows.

[WL04](WL04_IMPORT_COMPATIBILITY.md) synthetic six attempts (one exact, two partial, two rejected, one ambiguous), exact source events 2/9 and exact units 6/27, are not actual compatibility rates. [WL05](WL05_RESELECTION_PROTOCOL.md) synthetic known-positive pairing 2/2, known-negative 13/13 rejected, 12 unknown unpaired and two ambiguous; comparable synthetic 4/4, target recall 9/9 and p90 10 ms. Actual live pairing attempts 0, actual pairing accuracy/landmark support unavailable. Synthetic retention: 6,000 modeled peak disposable bytes and zero afterward does not establish actual zero retained audio. Actual independent original-stream/clock/annotation binding for live use remains unavailable.

## B. Measured baseline and gate recomputation

From the verified saved aggregate: 15 planned/15 attempted/15 runner completions, five registered attempts each for installed default, controlled fusion off, controlled enhancement unavailable; same five recordings/families, no additional candidates or retries. Effective branch completed 5/5 in each. Scoring validity is only 2/5 each: 6/15 scoring-valid and 9/15 invalid, not 15 valid results. No arm is an independent no-feedback supervised control. These are historical annotation diagnostics only.

I checked all 12 aggregate level rows (three arms × lines, all units, spoken, rests). In every row, reference = matched + unmatched; raw prediction = valid + invalid; valid prediction = matched + extra; all six hit-column denominators equal the eligible reference count. Invalid/missing rows count as misses, not excluded easy-only denominators. Exact core timing table derives from [WL06/WL07 receipt](WL06_WL07_MEASURED_RECEIPT.md) and the unchanged local aggregate.

| Arm/level | Ref | Valid/raw pred | Matched | Missed refs | Extra valid | Start50 / End50 / Joint50 | Start100 / End100 / Joint100 |
|---|---:|---:|---:|---:|---:|---|---|
| Default lines | 159 | 74/159 | 74 | 85 | 0 | 18 / 29 / 6 | 55 / 44 / 31 |
| Either control lines | 159 | 74/159 | 74 | 85 | 0 | 16 / 29 / 4 | 47 / 41 / 24 |
| Default all units | 2688 | 1019/2651 | 938 | 1750 | 81 | 556 / 560 / 421 | 865 / 843 / 790 |
| Either control all units | 2688 | 1016/2650 | 937 | 1751 | 79 | 557 / 569 / 406 | 834 / 817 / 738 |
| Default spoken | 2551 | 1001/2582 | 927 | 1624 | 74 | 550 / 560 / 421 | 858 / 833 / 784 |
| Either control spoken | 2551 | 1001/2582 | 927 | 1624 | 74 | 552 / 568 / 406 | 828 / 808 / 733 |
| Default rests | 137 | 18/69 | 11 | 126 | 7 | 6 / 0 / 0 | 7 / 10 / 6 |
| Either control rests | 137 | 15/68 | 10 | 127 | 5 | 5 / 1 / 0 | 6 / 9 / 5 |

Joint100 on full reference population: default lines 31/159 = **19.50%**, all units 790/2688 = **29.39%**. Either control 24/159 = 15.09%, 738/2688 = 27.46%. Default unit matched-only Joint100 790/938 = 84.22% is conditional, not an accuracy claim: 1,750 reference units were unmatched. Identical controls have identical aggregate observed metrics, not demonstrated identical individual outcomes. This is supplied-lyrics timing, not CER and not automatic recognition accuracy.

[WL08/WL09 aggregate](WL08_WL09_BASELINE_AGGREGATE.json) and [receipt](WL08_WL09_BASELINE_RECEIPT.md) directly recompute matched endpoint supports and show fixed/rematched paired family MAE differences (off minus default) line +22.02 ms, unit fixed +6.62 ms and rematched +7.04 ms. Only **two** valid matched families, below preregistered minimum three. Marginal default matched-only MAE 420.34 ms lines /271.62 ms units versus 444.93/278.83 ms either control cannot establish a 10% improvement; no eligible candidate evaluation or independent acoustic truth. All 2,688 sustain labels and tempo strata are unknown; only one family has supported matched rests. Neither acoustic category assignment nor recoverable error fraction follows.

### Clock diagnostic without altering the baseline

[WL06 invalid-stage diagnostic](WL06_INVALID_STAGE_DIAGNOSTIC.md) reports the earlier authorized saved-result analysis: all 15 adapter/shape/chronology first checks passed; exactly 9 first failures at exact duration/recording identity guard, 3/5 in each arm, +1 centisecond (10 ms) prediction duration vs reference in the same three families; zero observed ID/adapter/shape failures. Later matching/budget is not reached in rejected rows. This is not proof that all other checks would pass if the guard were removed.

I independently inspected the pinned source: WL02 historical reference uses `getnframes() // 160`, while stable align uses `(len(audio)+159)//160`. At 16 kHz, 160 samples per cs, floor/ceil differ by exactly one when the same sample count is not divisible by 160. Actual raw sample counts/decoder PTS behavior have not been measured here; arithmetic is a conditional explanation, not a confirmed physical root cause. Do not retroactively accept a tolerance, replace registered duration, rescore old arms, drop failures, or re-run selectively. Historical aggregate hash verified intact. The next recommended **separately authorized** experiment is prospective target-blind clock qualification, not another timing-model fit.

### CHECK/workload gate

Directly re-derived from counts in the tracked WL08/WL09 aggregate (scoring-valid predictions only; 85 unmatched reference lines and 1,750/1,751 unmatched units remain separately counted):

| Measure | Default | Either control |
|---|---:|---:|
| CHECK rate | 27/74 = 36.49% | 53/74 = 71.62% |
| Flag precision (annotation disagreement) | 27/27 = 100% | 52/53 = 98.11% |
| Flag recall | 27/68 = 39.71% | 52/72 = 72.22% |
| Severe unchecked predicted lines | 38 | 20 |
| Unchecked unit misses | 115/613 = 18.76% | 49/258 = 18.99% |
| Review units / valid predicted units | 406/1019 | 758/1016 |
| Flagged union duration | 15,532 cs | 26,552 cs |
| Unmatched eligible reference units | 1,750 | 1,751 |

Review + unflagged valid predicted units exactly reconcile (406+613=1019; 758+258=1016). A lower CHECK count is not safety or less manual work. Off/unavailable reduce severe misses but increase flags, review units/union, unmatched reference units, unchecked miss rate and have 3 invalid attempts; both workload gate dispositions are false. Default itself has substantial severe unchecked risk. No actual owner editing session, independently adjudicated manual operations, measured active time, or comparable owner effort denominator; actual effort is unavailable, not measured zero. The 15% target cannot be assessed.

### Runtime and release gates

[WL10 measured resource receipt](WL10_RESOURCE_RECEIPT.md) reports process-cold direct seam only, support five each: default median/p90 29.699/37.434 s; fusion off 12.435/16.104 s; missing enhancement 11.829/13.485 s. Parent wall 276.161 s is not track latency. No actual candidate, matched warm/cold paired ratio, upload-through-render latency, RTF, RAM/VRAM peak, unique byte growth/cleanup evidence. Invalid zero peak telemetry is unavailable, not zero RAM. 20 output files, 1,064,709 logical bytes, zero residual input/media files are snapshot metadata only. Registered <=1.25 candidate/resource gate unavailable. Diagnostic ratios are not speed improvements or eligibility.

## C. Decisions for model experiments

| Proposed change | Disposition | Reason |
|---|---|---|
| WL11 acoustic alignment | DEFER | Clock-contract invalidity, inadequate paired families, no acoustic onset ground truth. |
| WL12 duration prior | DEFER | No qualified matched independent duration population; prior held-ending harm. |
| WL13 sustain | DEFER | No verified held/non-held labels; no safe new duration control, prior subgroup harm. |
| WL14 pause | DEFER | 137 offline rests, only 11 default matched; no acoustic pause truth or qualified control. |
| WL15 segmentation | Synthetic isolated protocol complete, actual DEFER | Missing verified target/owner acceptance; does not connect to production alignment/control or generate candidates. |
| WL16 supervised comparison | BLOCKED | No eligible supervised data, real control/candidate or separate fit authority. |

See [WL11](WL11_ACOUSTIC_ALIGNMENT_DEFER.md), [WL12](WL12_DURATION_PRIOR_DEFER.md), [WL13](WL13_SUSTAIN_DISPOSITION.md), [WL14](WL14_PAUSE_DISPOSITION.md), [WL15](WL15_SEGMENTATION_PROTOCOL.md), [WL16](WL16_SUPERVISED_DISPOSITION.md). No actual candidate selected, fitted, evaluated, rolled back or promoted. Historical negative and synthetic findings remain separate from current real baseline.

## D. One-step contribution and current authority

Source inspection of `frontend/learning_status.js` and `frontend/studio.js` confirms separate workspace-keyed `timing-only-local-v1` browser inbox. Init is independent of local opt-in; begin/commit guarded by current session/epoch and Web Locks; IndexedDB authoritative writes, localStorage legacy migration/invalidation only, stale operation rejects. Numeric allowlisted event schema contains kind, line/CHECK counts and timing deltas (relative unit endpoints/rests, duration). Opaque local lookup/operation identifiers permit deletion/dedup, not independently verified track or human judgment and must not be forwarded. Caps 500 retained records, 2 MiB serialized, 30-day expiry; deletion invalidates tokens and successful withdrawal clears only new-policy state with null tombstone. Incomplete comparisons (e.g. changed text, row mismatch, truncation), quota, missing locks or lost accounting cannot be silently interpreted as complete verified effort. Ordinary editing/export remain available if capture fails. No sender or ordinary receiver mount is introduced; the new inbox calls local storage only. Routine Studio job traffic is not a contribution. [WL22 receipt](WL22_LOCAL_ACTIVITY_ADAPTER.md) 15 Node /13 Chrome checks including repeated synthetic two-tab 40/40 counts each of three runs, six action hooks, zero contribution requests; no real owner browser inspection here. One successful Save is not one timing correction.

Independent WL23 replay of the hand-labeled synthetic test on the exact audit cut returned the same 36 observations × five task decisions, zero false accepts/rejects on defined fixture support:

| Task | Positive/negative fixtures | Quarantine | Excluded | Activity-only | Review candidates |
|---|---:|---:|---:|---:|---:|
| Line timing | 1/35 | 17 | 8 | 10 | 1 |
| Unit timing | 5/31 | 17 | 8 | 6 | 5 |
| Segmentation/rest | 1/35 | 17 | 8 | 10 | 1 |
| Acoustic timing | 4/32 | 19 | 8 | 5 | 4 |
| Personal offset | 1/35 | 17 | 13 | 5 | 1 |

Each row sums to 36, total decisions 180. Aggregate primary dispositions 87 quarantine +45 excluded +36 activity-only +12 review decisions =180. Review decisions are task-level and overlap, not 12 independent families/examples. Duplicate/superseded zero in this main corpus; separate dedup/revert/conflict and unknown-binding tests in [WL23](WL23_FEEDBACK_SCREENING.md) preserve one target and separate family counts. No actual confirmed/admitted labels; absent positive/negative support means null rate, not proven zero false accept. Unverified input stays activity/quarantine; browser consent does not authorize external transfer or model training.

[WL24 preflight](WL24_CONSENT_LIFECYCLE.md), exact merged #219, measures synthetic 8/8 Node, 7/7 narrow bilingual Chrome, 10/10 combined receiver lifecycle checks; CodeQL shell-launch finding fixed and reevaluated before merge. Receiver has separate auth/policy, serialized withdrawal tombstones/replay, no automatic sender or live mount. Logical deletion is distinct from physical byte erasure. **Unresolved independent legacy opt-outs** for local drafts, review activity, history statistics and personal preferences are hidden by the one-dialog UI. New consent cannot enable these older policies; new withdrawal does not erase or revoke an independently enabled legacy policy. Source still installs prior controllers; no owner state inspected. Do not silently erase unrelated projects/consent, and do not certify full consent readiness: actual pilot remains BLOCKED pending narrow accessible revocation disposition, pairing and separate owner authorization. Existing explicit current-project receipt review/withdrawal remains distinct.

[WL17 pilot](WL17_OWNER_PILOT_PROTOCOL.md) v2 synthetic 20 observed actions = 6 retained +10 duplicates +2 N/A +1 withdrawn +1 stale, three comparable timing changes, one distinct synthetic confirmed target, one synthetic handoff family. Actual real pilot sessions/confirmed targets zero collected, actual effort unavailable. [WL18 admission](WL18_FEEDBACK_ADMISSION.md) task-specific current exact membership and authority requires 20 independent timing/text groups (12/4/4 fit/dev/eval) or 40 acoustic groups (24/8/8), contributor/family split isolation; actual verified groups and real labels 0. Task counts overlap, do not sum; 40 simulated groups are not measured readiness.

Two dated WL24 checkpoints counted under #212 once: #219 consent preflight; #222 [downstream](WL24_DOWNSTREAM_INVALIDATION.md) after committed #196, 7 core pass +2 temporarily skipped until #194, 16 legacy proposal checks. #223 integrated #194 passed all nine downstream checks (two former skips now passed), 9 WL19, 7 WL20, 13 Node disposable rollback. Independent targeted replay at audit cut confirms nine downstream (no skip), nine WL19 and seven WL20. Expiry, withdrawal, changed/tampered snapshot, stale authority, omitted binding, mismatched same-count scope, replay and racing synthetic withdrawal cancel before use. No trainer/scheduler/actual consumer. Unbound legacy #128 behavior is not alternative WL18 authority. #194 synthetic-positive mock checkpoint is not a real fit and may never use raw browser/receiver activity. No actual proposal execution, optimizer, candidate/weights or fit; publication/rollback remains synthetic only. [WL19](WL19_INCREMENTAL_FEEDBACK_GATE.md), [WL20](WL20_REGRESSION_PROTOCOL.md) prospective gates locked; pooled synthetic improvement hides prior-skill harm and correctly blocks promotion.

## Audit reproduction and final verdicts

Direct aggregate validation above used PowerShell Get-FileHash, ConvertFrom-Json and exact integer conservation checks, not the earlier private verifier. Direct tracked source scope used Git diff/name-only/name-status, git grep and the pinned floor/ceiling source. Independent narrow workspace-managed Python test replays: WL23 hand-labeled corpus **1/1**; unittest discovery patterns test_wl24_downstream.py **9/9**, test_wl19_fit_gate.py **9/9**, test_wl20_regression.py **7/7**. A first combined dotted-module attempt failed because the downstream test imports a sibling fixture module by unqualified name; discovery is the registered invocation and completed successfully. No code/test assertions changed. Full local suite not repeated due high memory; integration CI and its exact receipts are tracked in the companion audit. No raw payload/test set used.

| Verdict | Outcome |
|---|---|
| Local product readiness | Retain existing working With Lyrics serving and Manual Editor/ASS export. Synthetic UI/feedback safety improved; real compatibility/reselection and timing qualification remain incomplete. Not a broad independent product acceptance or new end-to-end quality claim. |
| Consent and transfer | New-policy local-only synthetic consent/lifecycle mechanisms verified; legacy opt-outs unresolved, real pilot BLOCKED. External destination/transmission not authorized and not implemented. |
| Dataset and training readiness | Historical inventory preserved by existing identity receipts; actual new labels/groups 0, real fitting/optimizer runs 0, not authorized. Independent support and lineage missing. |
| Model benefit and regression | No eligible evaluated candidate; timing integrity 2/5 per arm, workload gate failed, independent acoustic and owner-effort support unavailable, resource gate unavailable. Regression/rollback verified synthetic only. |
| Release | No actual releases or promotions under #177; **RETAIN STABLE**. No weight publication, automatic rollout or frozen score. |

Next priority: obtain separate scope approval and qualify the recording/track/sample-clock contract prospectively with synthetic boundary/rounding and wrong-track counterexamples; only then register a fresh allowed development diagnostic retaining every failure, with exact source/lineage/resource rules. Do not change current baseline or protected sets. Resolve legacy opt-out reachability without restoring unwanted personal tooling or auto-deleting unrelated state; obtain separately verified pairing and explicit owner consent before any pilot. Require sufficient independent confirmed labels, paired quality/effort and runtime gates before choosing a candidate or fit. Repository-wide security/quality remediation was deferred until #177 completion (new PR findings were fixed before merge); active security rules remain in force. A future roadmap or promotion is outside this audit.
