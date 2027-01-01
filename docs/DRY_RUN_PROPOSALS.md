# CL11 dry-run proposal controller (#128)

**Synthetic-only proposal and review receipt implementation. Actual
fitting, optimizer, scheduler, production queue, activation, sync,
provider, real capture and frozen evaluation remain disabled.** This
extends the F5/CL09 decision matrix and F6 protocol; no actual
model, project, corpus or model cache is opened. The existing
With Lyrics serving and all 108 verified training pairs (104 groups),
12 validation and 12 frozen test remain unchanged.

## Locked policy and upstream evidence

The exact [F5 final producer audit](FEEDBACK_PRODUCER_MATRIX.md) has
15 synthetic input dispositions: 3 admitted fixture targets (timing,
text, personal; one recording family), duplicate 1, quarantine 5,
exclude 6. Real approved examples = 0. #127 supplies no actual usable
acoustic producer. #107 explicitly blocks measured fitting, even
where its arithmetic fixtures pass. The public CL09 aggregate is
read by F6's aggregate_start_decision and this controller's
inspect_public; it never stands in for a private approved snapshot.

Locked receipts:

- CL09 synthetic manifest canonical SHA-256:
  `461e1a616c287fc26099366293926581e0caa145d5dbe6e763d88b05bf7ffbda`.
- #107 F6 protocol canonical SHA-256:
  `b7833b203dbc72d8ccff064f50a68e4ddd3b6f6eaf2cec3e12b46f3bcc77a956`.
- CL11 synthetic trigger policy canonical SHA-256:
  `d3e590062ac1bd1960ae425c9c624164d32193ad690d6d926ced20255e9bc2b2`.

Thresholds below are **preregistered engineering pilot parameters**,
not statistically powered sample sizes, measured performance or
authorization. They are fixed before fixture outcomes. Changing a
threshold requires a prospective separately reviewed version and new
receipt; no tuning on evaluation outcome or repeated failures.

| Task | Independent fit/dev/eval groups from F6 | Minimum newly approved target keys / new independent groups |
|---|---:|---:|
| Timing only | 12 / 4 / 4 = 20 | 4 / 4 |
| Text only | 12 / 4 / 4 = 20 | 4 / 4 |
| Acoustic timing | 24 / 8 / 8 = 40 | 8 / 8 |
| Acoustic text | 24 / 8 / 8 = 40 | 8 / 8 |
| Personal style / preference | Unsupported by F6 | Not a research trigger |

Cooldown is 86,400 seconds (24h logical clock) per task/policy after
a proposal, including one later canceled. Count only distinct
F5-approved target keys and recording families never in earlier
proposals of that task/policy; a changed label/revision/receipt,
duplicate import, repeated Save, withdrawn/reintroduced old target,
draft/activity or original AI does not create a new vote. Distinct
ranges in one family may increase targets but not independent groups.
Contributor and recording-family splits are validated by F6. A
heldout family collision blocks the proposal rather than counting
it. The first eligible snapshot must meet both F6 group minima and
new-approval thresholds.

| Resource/ledger cap (synthetic declared preflight) | Value |
|---|---:|
| Free disk reserve | 15 GiB plus work/staging/rollback |
| Maximum combined work + staging + rollback | 2 GiB |
| Maximum GPU / CPU budget | 3600 s / 1800 s |
| Minimum free VRAM | 4 GiB |
| Private synthetic ledger | 1024 rows, 8 MiB logical charge |
| Max row charge (body + sets + mock receipt + overhead) | 512 KiB |
| Per-row logical metadata allowance | 4096 bytes |

These resource numbers are proposed limits, not measurements of
GPU, disk or runtime. The controller consumes synthetic numeric
receipts and never probes hardware or creates weights. Ledger caps
are logical serialized bytes, not exact SQLite page/WAL/disk
allocation. If even a blocked reason cannot fit a bounded ledger,
return an explicit capacity refusal without adding a row or doing
work. No automatic pruning or background cleanup.

## Private proposal and state machine

Standalone module aegisub_ai.feedback.dry_run_proposals; explicit
construction requires synthetic=True and a canonical isolated ledger
path. No production route, startup hook, task scheduler, backend
worker, Workboard integration, model loader or real executor. The
caller explicitly invokes consider and review with fixed fixture
authority and fresh F5 input. A later automatic caller is not
enabled here.

- Before proposing and again under the SQLite transaction, rebuild
  F5 using its actual recheck_before_use. Stale/withdrawn/changed
  authority never supplies rows. Call actual #107 preflight and
  validate exact task plan, independent split and contributor
  receipts. Preserve F6's no-measured-authorization reason and
  fit_authorized false. Only for a **synthetic mock proposal**, the
  expected no-fit reason alone does not prevent the planning receipt.
  All other F6 or CL11 prerequisite errors block or wait.
- Independently verify pinned immutable parent vs current parent,
  preprocessing, recipe receipt, historical replay receipt,
  matched historical control receipt, old-skill and exposure
  receipts, contributor and split mapping, evaluation receipt and
  retained known-good package. Require a synthetic exclusion
  registry with 12 distinct validation and 12 distinct frozen
  fixture family IDs, no overlap with participants; verify its
  canonical receipt equals F6 frozen_exclusion. These invented
  identifiers are not the actual 24 historical recordings and do
  not authorize opening them.
- Proposal contains exact manifest and policy receipt, raw F6
  preflight, plan and context digests, immutable parent/package,
  scope/task, counts, resource snapshot and caps, full pinned plan,
  independent source/group/contributor receipts, #113 rollback
  requirements and evaluation plan. Receipt/pin metadata is private;
  this synthetic ledger does not store real lyric/timing rows.
  Publishing it would expose private identifiers. Share only the
  public aggregate in this issue.
- Key is canonical digest of task + manifest receipt + policy
  receipt. SQLite BEGIN IMMEDIATE and the unique key serialize
  cooperating concurrent calls. A changed prerequisite before
  proposal may move a waiting/blocked row to one proposal. An old
  proposal is canceled when parent, policy, manifest or immutable
  plan/context changes; never silently re-propose the same key.
  Keep the historical proposal count and mock receipt if any.
  Resource availability may change but must pass caps again.

| State | Meaning |
|---|---|
| waiting | Evidence/new-group floor or cooldown not met; no proposal |
| blocked | Invalid/missing/stale prerequisite or resource refusal; no proposal |
| proposed | One immutable synthetic planning receipt; no actual scheduled work |
| reviewed | Explicit mock executor receipt; not a candidate, score or approval |
| canceled | Stale/withdrawn/changed parent/pin or failed pre-review/commit guard; never resurrect same key |

The synthetic mock executor returns deterministic private receipt
metadata only, score_performed false, candidate_package null,
optimizer_calls 0 and work_scheduled 0. Review rechecks F5/F6 and
pins under the transaction, and rechecks at commit after the pure
mock receipt calculation. Withdrawal during mock review discards the
receipt and cancels it. A previously reviewed receipt is invalidated
on a later changed authoritative check, but historical receipt count
remains for audit. A restarted/concurrent identical request returns
the same proposal/review receipt, not another action. Invalid inputs
without a valid snapshot key cannot be persisted as a proposal.
No real execution is implemented or mock approval transferable.

## F6 comparison and #113 rollback handoff

Preserve the exact F6 stable/no-feedback/candidate arms: seeds
931, 1733, 2909; stable zero updates; each adaptive arm 120 updates,
batch 8, 960 sampled slots/seed including identical 480 historical
replay slots and 480 approved-task or matched nonfeedback slots.
Same parent/preprocessing/historical mix, matched optimizer recipe
in a separately approved future implementation, no cherry-picked
seed, extra update, tuning on evaluation or candidate combination.

Every private proposal contains the fixed evaluation requirements:
paired whole-song per-seed/group comparisons versus both controls,
raw CER errors/reference characters, CHECK counts with each
predicted-line denominator, joint hits with reference-unit
denominator, severe unchecked count, unchecked miss and its actual
denominator; absolute CHECK/review units/union flagged duration,
changed-line harm, invalid lines, runtime and KA09 input/lock safety,
old-skill replay and paired group uncertainty. #60/#63/#73 exact gate
semantics and stricter #107 workload constraints remain applicable.
Missing, undefined or unevaluated evidence blocks. CL11 does not
produce or fabricate evaluation counts.

#113 is a dependent mock update contract, not a tested actual
installation here. The proposal must explicitly carry requirements
for immutable signed package/parent compatibility, isolated staging
and integrity, storage including last-known-good rollback, no mid-job
activation, exact count nonregression + meaningful gain against both
controls, workload and older-skill regression gates, independent
owner approval before atomic switch, health failure recovery and
offline rollback preserving pinned jobs, saved edits and feedback
receipts. Missing compatibility/verification/health-recovery receipts
or confirmation-only/no-activation flags blocks even the synthetic
proposal. A real #113 run will require actual independently verified
package/evaluation evidence and explicit approval, not this mock
receipt.

## Synthetic observed cases and reproduction

Public machine-readable aggregate:
[cl11-dry-run-aggregate.json](../examples/feedback/cl11-dry-run-aggregate.json).
This contains only aggregate counts/decisions and fixed synthetic
policy/protocol/manifest identifiers, no private proposal metadata.

| Case | Observed result |
|---|---|
| Actual public CL09 aggregate | 1 timing / 1 text / 0 acoustic timing / 0 acoustic text groups, real examples 0, proposals 0, optimizer work 0 |
| 19 invented timing groups | Waiting, 0 proposals |
| 20 invented timing groups (12/4/4) | One synthetic proposal; restart identical |
| Three concurrent identical workers and three concurrent mock reviews | One proposal, one deterministic mock review receipt, zero actual work |
| 24 invented timing groups with four new families | Waiting during cooldown; one new proposal at exact 24h boundary |
| Repeated equivalent target / four new ranges in old family | No new eligible trigger |
| Withdrawal after proposal | Canceled; no mock receipt committed |
| 41 invented acoustic fixture groups (24/8/9) | One synthetic planning receipt; not an actual feature producer |
| Low disk, excessive compute, heldout/contributor leakage, same parent mismatch, unequal budgets, missing old-skill/rollback, malformed plan, capacity | Blocked or canceled; zero work |
| Withdrawal during / after mock review | Canceled; no new receipt or use |

The aggregate timing ledger has three historical rows (below, equal,
and new snapshot), two historical proposals and one mock review
receipt, zero actual work. These are state-machine fixture counts,
not approved actual proposals, samples or model scores.

```powershell
python -B -m unittest discover -s tests -p test_dry_run_proposals.py -v
python -B -c "import sys,json; sys.path.insert(0,'tests'); from test_dry_run_proposals import aggregate; print(json.dumps(aggregate(),sort_keys=True))"
```

Sixteen focused Windows synthetic tests pass, including fixed
policy/aggregate golden, fresh F5/F6 boundary checks, thresholds,
restart, concurrency, resource/holdout/rollback, idempotency,
withdrawal before/during/after review and canonical storage. Keep
temporary paths within the workspace; no broad training or GPU test.

## Future automation decisions

Actual use remains NO-GO. #129 can display these aggregate states
and distinguish proposals from actual scheduled/fitted/evaluated/
released work; here real counts all zero. #113 and #114 consume the
pinned evidence requirements and negative disposition, not a
candidate model. Before any independent live automation, owner must
separately authorize real producer/rights and authenticated consent,
actual compatible acoustic evidence where required, independently
verified sufficient task cohort, real source-family/contributor/
holdout and historical replay receipts, exact implementation and
resource preflight, durable revocation-aware scheduler/transaction
design, actual controlled measured experiment and later owner-approved
release/rollback. Do not infer consent or attempt to meet thresholds
from the skipped source inventory or frozen set. No automatic
training or promotion.
