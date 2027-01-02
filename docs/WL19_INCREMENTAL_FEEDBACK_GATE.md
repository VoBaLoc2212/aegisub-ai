# WL19 — Incremental supervised feedback gate (#194)

**Prospective protocol / BLOCKED actual fit. Not a final issue closure.**
This pure synthetic gate tests a proposed consumer contract from the #196
draft and #212 downstream requirement. It does not implement a trainer,
connect to browser storage, open receiver databases, schedule #128 proposals,
read real feedback or grant fitness authorization. Final verification must
wait for integrated #196 membership and the separately dated #212 downstream
receipt pinned to its exact current version, plus #192/#195 dispositions.
The earlier consent-only UI opt-in concerns local activity, not fitting.

## Actual evidence and reasons to retain stable

#177 requires a valid WL16 control (#192), WL18 admission (#196), a locked
WL20 regression protocol (#195), successful downstream lifecycle verification
(#212) and explicit separate owner fitting authorization. The verified
historical Phase B baseline had 15 completed processes, 9 invalid scoring
attempts, 2 scoring-valid paired families per arm and a failed workload
gate. Historical recordings are not new owner feedback and cannot satisfy
the new-feedback minima. No new real owner correction, separately authorized
fitting, paired independent label support or qualified feedback/control
comparison exists in this draft.

| Task | Minimum independent groups fit/development/evaluation | Actual demonstrated new groups |
|---|---:|---:|
| Timing-only | 12 / 4 / 4 = 20 | 0 |
| Text-only | 12 / 4 / 4 = 20 | 0 |
| Acoustic timing | 24 / 8 / 8 = 40 | 0 |
| Acoustic text | 24 / 8 / 8 = 40 | 0 |

Actual admitted real examples and measured model runs are not inferred by
this helper. The present design consumed **0 actual examples**, **0 actual
runs**, **0 actual optimizer steps**; model scores, measured owner benefit,
older-family effects, relative editing-effort reduction, and incremental
gain are unavailable, not zeros. No frozen test access, new media, recipient,
reward model, reinforcement exploration, candidate weights, or automatic
promotion. No real owner permission was sought or obtained in this draft.

## Prospective boundaries

The only proposed trainer input is a currently authorized, task-specific
#196 admission manifest. Raw browser activity is not a label; a receiver
acknowledgement is not a review; #211 screening is not human confirmation;
#196's synthetic example is not actual training authority. The contract
chain for a future real study is:

1. #209 observed activity; #211 dispositions and distinct comparable timing
   changes; #197 independently confirmed corrected targets and exact scope.
2. #196 current permitted membership, deduplication, verified family and
   contributor splits, lineage and expiry/revocation receipts. Historical
   replay belongs to a separate approved cohort.
3. #212 downstream invalidation verification after #196, bound to the exact
   membership/eligibility receipt, not just equal support counts. A prior
   checkpoint or one-step local browser consent cannot satisfy this.
4. Separate signed/verified authority for the exact task, membership,
   parent, resource budget and expiration; #192 valid stable/control
   evidence, #195 locked regression and old-skill checks.
5. Fresh authority recheck immediately before resource allocation and at
   each safe interruption/checkpoint, including before committing a
   candidate. Stop and quarantine on stale/withdrawn/expired membership,
   changed parent, leakage, missing scope or resource overrun. Re-consent
   never revives a prior snapshot; no retrospective labels.

The proposed synthetic contract in `aegisub_ai.feedback.wl19_fit_gate`
reads only provided fixture dictionaries. It validates exact WL18 synthetic
manifest and receipt schemas, canonical membership, family/split and receipt
digests, task permit, earliest member expiry and fresh recheck equality.
It rejects duplicate target IDs and family/contributor overlaps; recomputes
rather than trusting declared support. No browser, database, active project,
training corpus or model reader exists. All dependency and authorization
receipts in the fixture are invented, trusted by the test in order to
exercise shape and equality, not authenticated operational permissions. The
current WL18 snapshot explicitly carries `training_allowed=false`; the
gate refuses all non-synthetic inputs. A mock-eligible fixture is still
`decision=blocked`, `training_allowed=false` and produces only an invented
checkpoint counter, no real scheduling or resource allocation. The mock
counter is not a permission or proof of real stop behavior.

Final integration must call the *actual* #196 recheck against current
authority and verify the #212 dated downstream receipt over that identical
snapshot, not synthesize independent boolean receipts. It must compare
fresh authenticated parent, task and resource scope; no instance of a
test dictionary can be used as real authorization. #195's locked protocol
must be verified, not replaced by a fixture string. If #192 is blocked,
there is no valid adaptive control and no fit. A failed or unavailable
downstream checkpoint is independently blocking. Actual cancellation,
logical revocation and disposition of an already-fitted artifact require
separate operational review; this draft does not implement those actions.

## Frozen comparison proposal (no actual fitting)

Follow #107 three-arm pattern, pending prospective review and exact control
eligibility. Stable serving reference has zero updates. No-feedback and
verified-feedback arms share identical parent, task/head, preprocessing,
optimizer, evaluation cohorts, paired family split, historical replay mix,
and fixed seeds 931, 1733, 2909. Each adaptive seed has 120 updates, batch
8 and 960 sampled slots (480 common historical replay, 480 task slots).
Replace task slots in the no-feedback control with eligible matched
historical nonfeedback examples, never protected split identities or
repeated saves counted as new families. Record repeated slots separately
from independent groups and exact sample allocation. Do not substitute,
pool seeds to hide failing arms, tune on evaluation or grant extra updates.
Whether this design is feasible is itself gated; no recipe or checkpoint
exists. This is not a frozen real-fit preregistration; no authorization to
run follows.

Compare feedback to both stable and no-feedback controls using #177 timing,
integrity and runtime rules, #195 old-skill/rollback checks, #184 verified
workload denominator and severe-review burden. Use identical registered
paired families and failure accounting; report exact hit and coverage
denominators, signed and absolute timing outcomes, family uncertainty and
per-seed costs. Require every safety gate plus >=15% actual verified
manual-operation reduction or >=10% timing MAE reduction, with exact
support; zero baseline/missing paired support is unavailable. Lower CHECK
or fewer Saves alone is not measured effort. Only private version receipt
and independently reviewed candidate could progress; missing evidence
retains stable.

## Synthetic results and reproduction

Nine focused tests exercise: valid 20 invented timing groups (12/4/4);
40 invented acoustic groups (24/8/8); insufficient task support; raw browser
event, accepted receiver receipt, unreviewed candidate and dry-run proposal
negative controls; duplicate targets, contributor leakage, changed parent,
stale equal-count swaps, withdrawn and expired snapshots, tampered hashes,
missing #192/#195/#212 receipt, wrong snapshot pin, no separate fitting
choice, unequal budget or resource gate. At a synthetic safe checkpoint,
a valid fixture records one invented mock checkpoint; fresh stale
recheck suppresses the next. All denied cases schedule no mock checkpoint;
all positive and negative cases have zero actual optimizer steps,
zero actual runs and no scores. This is unit-level contract evidence
only; no downstream integrated verification is asserted.

Guarded isolated test suite at base
`9819d0dd4147902dc61ffdbd9635a7fa55582131`:

```text
python -B -m unittest tests.test_wl19_fit_gate --verbose
```

9/9 passed in the workspace environment (2027-01-02 UTC; exit 0).
Final PR head and required CI receipts to be appended after integration.
No public identity, raw timing/lyric data, local receipt digest deriving
from private content, media, trace, weights or path evidence published.

**Disposition:** BLOCKED, retain stable. Do not mark #194 complete or
claim actual fit until the integrated #196/#212 downstream lifecycle,
#192/#195 and separate fit decision have been audited. Even then no
fitting is authorized absent adequate owner-approved verified independent
task support and all gates. Handoff to WL20/WL21: no actual candidate,
old-skill or rollback measurement, actual workload, or release decision
in this draft.

### Dated integrated gate disposition — 2027-01-02 12:24 ICT

The committed #196 admission module (PR #221, merge 5763e466) and #212
downstream invalidation (PR #222, merge d6479a6) are now present.
With the prospective #195 protocol preserved, exact integrated synthetic
checks passed: 9/9 WL19, 9/9 WL24 downstream including both previously
skipped WL19 cross-checks, 7/7 WL20 and 13/13 disposable Node rollback.
This is a fail-closed contract, not a trainer or execution authority.
Actual eligible groups, observed training runs, optimizer steps, real
candidate artifacts and regression evaluations are all zero. The absent
owner authorization, independent support and failed/unavailable measured
gates keep actual fitting BLOCKED. Retain stable.
