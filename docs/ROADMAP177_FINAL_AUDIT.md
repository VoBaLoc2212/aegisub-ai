# Roadmap #177 — WL21 final evidence and release audit

**Decision: RETAIN STABLE.** Engineering, diagnostic and synthetic protocol
dispositions are complete for the 23 prerequisite child issues at audited
main revision `6e262df473c49769b376dce3f4bee93cbd32524c`.
WL21 (#198) is the 24th distinct child and is not counted as merged in this
pre-merge document. Its own exact-head CI, merge, local sync and completion
receipt must be recorded separately after merge. Supporting PRs and unrelated
UI hotfixes are excluded from child counts.

## Independent evidence

- [Prerequisite inventory, per-issue PR/CI and closure reconciliation](WL21_PREREQUISITE_AUDIT.md)
- [Model, dataset, measured baseline, scope and release gate audit](WL21_MODEL_SCOPE_AUDIT.md)
- [Consent, screening, admission and withdrawal integration audit](WL21_CONSENT_AUDIT.md)
- [ADR 0198: separate product, consent, evidence, fitting and release decisions](adr/0198-wl21-v51-release-decision.md)

The independent auditors reviewed the committed source and accessible evidence
without reading frozen payloads, owner browsing/storage, raw lyrics, media or
model weights. This report summarizes the aggregate and verified dispositions,
not new predictions, an independent holdout evaluation, or a model update.

## Executive decision table

| Decision area | Disposition | Reason |
|---|---|---|
| Local Studio product | Retain existing With Lyrics generate, edit, preview and export | Ordinary operations and synthetic non-regression checks are preserved; not proof of timing accuracy on arbitrary real recordings. |
| Timing-only local contribution | Synthetic integration verified; live pilot blocked | Prospective optional consent and bounded transactional storage; misleading training wording, inaccessible independent legacy opt-outs and absent pairing/authorization block real collection. |
| External transfer | Not enabled; no release authority | No automatic sender, external recipient, live collection or receiver consumer. |
| Evidence quality | Historical annotation diagnostic only | Five historical families, exposure unknown; only two valid paired families, no independent acoustic gold or actual effort. |
| Dataset readiness | Blocked | New verified owner-feedback labels/groups zero, not enough 20 timing/text or 40 acoustic independent groups. |
| Model fitting / gains | Blocked / not demonstrated | No real fit, evaluated candidate, optimizer update, or actual regression comparison. |
| Model distribution | Retain stable, no promotion | Existing Singing V3 + Timing V2 and With Lyrics fusion/fallback retained. No real rollout or rollback. |

## Measured baseline and why a new fit is not justified

The only actual model inference in this roadmap is the owner-authorized,
registered WL06 baseline on five already verified historical train-annotation
families, three equivalent conditions, fifteen scheduled and completed
attempts. The original 108-pair / 104-family inventory and locked 12 validation /
12 frozen identities remain unchanged; 102 noneligible historical timed entries
were excluded before this diagnostic. No new data or frozen payload was used.

| Metric | Installed default | Fusion off / controlled missing enhancement |
|---|---:|---:|
| Engine attempts succeeded | 5/5 | 5/5 each |
| Scoring-valid recordings | 2/5 | 2/5 each |
| Line coverage | 74/159 | 74/159 |
| All-reference line Joint100 | 31/159 = 19.50% | 24/159 = 15.09% |
| All-reference karaoke-unit Joint100 | 790/2688 = 29.39% | 738/2688 = 27.46% |
| Matched units | 938/2688 | 937/2688 |
| CHECK on judged predicted lines | 27/74 = 36.49% | 53/74 = 71.62% |
| Severe unchecked proxy lines | 38 | 20 |
| Direct stable seam process-cold median / p90 (s) | 29.699 / 37.434 | 12.435 / 16.104 (off), 11.829 / 13.485 (missing) |

See [WL06/WL07 exact receipt](WL06_WL07_MEASURED_RECEIPT.md),
[WL08/WL09 attribution and workload](WL08_WL09_BASELINE_RECEIPT.md) and
[WL10 resource receipt](WL10_RESOURCE_RECEIPT.md). These count all eligible
references, including failed/invalid predictions; matched-only metrics
(such as 790/938) are conditional, not all-reference accuracy. Historical
training annotation membership does not establish exposure to the exact
deployed model or independent generalization. Actual manual correction
effort, full end-to-end/warm performance, reliable peak telemetry and
matched candidate resources are unavailable, not zero.

The post-hoc saved-output [invalid-stage diagnostic](WL06_INVALID_STAGE_DIAGNOSTIC.md)
reproduced all three original score aggregates and found every one of the
15 saved results passed adaptation; 9 first-rejected attempts (3 per arm,
same three families) failed only the exact duration identity guard because
prediction duration was +1 cs (10 ms) versus reference. No later matching
outcome is established for those attempts. Static floor versus ceil
conversion is a conditional explanation, not a measured decoder root cause.
The registered scores, denominator, artifacts and invalid counts were
preserved. No rerun, retrospective tolerance, repair or new quality claim.

Consequently default CHECK reduction alone fails workload safety
(severe unchecked 38 versus 20), two matched families are below the
registered minimum of three, and there is no independent acoustic evidence
or matched resource/effort gate. All measured and unavailable gates remain
visible. WL11–WL15 real timing interventions are deferred, WL16 supervised
comparison and WL19 incremental fit are blocked; WL15's synthetic
segmentation contract is not production acceptance or an actual candidate.

## Learning evidence: do not confuse activity and training

The one-step local contribution path distinguishes observed Generate, save,
saved ASS replacement, retry, regeneration and export from comparable timing
deltas, reviewed corrections, task-specific admission and actual fitting.
A Save can be zero or many edits; an export click does not prove file delivery.
Synthetic 36 × 5 screening decisions are not production precision/recall.
The independent source audit found a genuine wording conflict: the opt-in
button refers to training while the footer says local only, nothing sent and
no training. The executable action only enables the timing-only local inbox.
The old draft, review, privacy/statistics and display controllers still have
independent prior opt-ins, but their launchers are hidden; new withdrawal does
not revoke these old gates. Prior settings and prevalence were not inspected.
The combined consent experience is not certified for a real pilot; ordinary
local editing can continue.

The owner pilot fixture and F5/WL18/WL19 positive mock controls exercise
contracts only. The two #212 checkpoint receipts and final #223 integration
checks test withdrawal / expiry and revocation without authorizing a live
pilot or real data processing.

| Actual outcome under this roadmap | Count / state |
|---|---|
| New confirmed real owner-feedback labels | 0 accepted |
| Actual admitted new feedback groups | 0 |
| Real pilot sessions / independently adjudicated effort | 0 sessions; effort unavailable |
| Real candidate fit / optimizer updates | 0 / 0 |
| Real comparative candidate evaluation | 0 |
| New model weight promotion, release or deployment | 0 |
| Frozen payload reads, score / tuning | 0 |
| Actual external contribution transfer | 0 |

Counts describe observed work and scope, not estimates of future performance.
All local full-suite checks are distinguished from short focused checks and
GitHub CI. Recent full local reruns were deferred at sustained >90% memory
load, while exact focused validation and required Windows/Ubuntu CI and
CodeQL passed. No memory protection bypass or owner process interruption.

## Recommended next roadmap (not activated here)

1. Qualify the sample clock and duration identity contract prospectively with
   synthetic edge cases, exact metadata/track identity and separate approval
   before any new authorized measured development comparison. Preserve the
   original registered baseline and all failures; no frozen test or
   outcome-selected retry.
2. Correct the misleading training-consent wording and resolve inaccessible legacy opt-outs without silent deletion of unrelated
   records, and obtain separate authorization and verified live pairing before
   any real owner feedback pilot.
3. Only after independent paired support, task eligibility and measured
   workload/resources pass, consider a single registered timing intervention
   versus matched stable/no-feedback controls. Never count actions or
   synthetic fixtures as training examples or claimed achieved accuracy.
4. Complete the separate Security & Quality remediation phase when directed
   by the owner. Keep all enabled rulesets, required CI/ADR and CodeQL active;
   no bypass. Preserve private data and models.

No new model candidate, promotion, provider, external sender or automated
training is authorized by the closing audit.
