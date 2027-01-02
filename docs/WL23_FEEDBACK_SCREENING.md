# WL23 - Synthetic screening and quarantine (#211)

**Status: synthetic rules implemented; production admission unavailable.** This
is a pure in-memory, fail-closed filter for the local WL22 activity adapter.
It is not a collector, receiver endpoint, correction labeler, training
manifest, model updater, or authorization to collect data. WL18 (#196) is
the sole admission decision. WL09 (#184) separates observed activity from
independently adjudicated errors and actual human-confirmed corrections.
The screen never confers either type of judgment.

## Frozen v1 rule contract

Module: `aegisub_ai.feedback.wl23_screening`. Rules digest:
`1a0ac54bfe1cf6b95f4ba8a40e83eeb95d86370539675b605e3daca3101c883a`.
The contract is frozen for the synthetic pilot, not tuned against actual
observations. `screen(observations, authority)` accepts at most 1,000
observations and only `mode=synthetic` with explicit fixture time. There
are no DB/media/files/network dependencies or side effects.

Ingress is an opaque synthetic observation receipt (64 lowercase hex) and
exact WL22 `karaoke-activity-v1` event: kind, lines, checks, evidence status,
compared/unchanged/skipped/truncated counts and changes. A bounded change is
`[oldDurationCs,startOffsetCs,newDurationCs,beforeUnits,afterUnits]`, with
units `[relativeStartCs,relativeEndCs,rest0or1]`. Complete comparison
requires compared = lines, zero skipped/truncated, and compared =
unchanged + retained changes + truncated. The exact committed WL22 adapter (#209, PR #217 head 3eb8d82cf08ad5abc5d615f9ff17065cd95db753) also bounds comparison counts to 60,000, retained changes to min(64, lines) and compact change JSON to 48,000 characters. Incomplete requires skipped or truncated support and compared + skipped >= lines. For 85-to-80 replacement, compared=0, skipped=85, no deltas. Incomplete comparison abstains
even if it included a plausible-looking subset. No row-index, title,
filename or nearest-time pairing. A locator into the exact event digest
only transports a previously and independently bound change, not a
source identity. Unbound additional deltas cannot create candidates.

Separate synthetic authority keyed by observation receipt binds the
exact event digest, locator, verified family, track, immutable source
revision, half-open canonical source span, current/parent revision,
absolute source start and independently verified neighbor bounds,
anchor mapping, exact recording match, clock/evidence receipt,
source availability, family split, scope, current consent and time/expiry.
The binding is fixture authority, not a browser assertion. Every scope
has one independently supplied root/current-head graph of exact revision
and parent/target receipts, current consent and at most 64 nodes. Reject
cycles, missing parents, mismatched before/after receipts, stale retries
and unresolved competing revisions. Explicit root reversion is excluded;
non-head chain revisions are superseded. Scope withdrawal invalidates
an old active observation. No pre-consent, expired, future, unknown or
held-out observations become candidates. Held-out collision checking
uses split metadata only (no frozen payload opened).

The numeric WL22 transport allows ordered relative units with gaps. That is valid observed activity, not a complete review budget. After independent binding, WL23 additionally requires contiguous budgets, quarantining a gap as noncontiguous_unit_budget without inventing rests. Absolute targets use exact integer centiseconds, positive durations,
non-overlapping neighbor bounds, and contiguous karaoke-unit budgets
from zero to line duration when units exist. No floats, bool-as-int,
infinity, NaN, reversed, negative or overlapping boundaries, gaps,
lost explicit rests or karaoke anchors. No silent repair. A change
without karaoke units on either side may be line-only; both structures
cannot disappear or appear silently. A verified mapping may change
segmentation or introduce rests, but lost explicit rests fail closed.
No real recording mapping is currently available from the WL22 payload.

## One primary disposition per observation/task

Fixed task labels: line-timing (changed line endpoints), unit-timing
(changed units/absolute placement without changed segmentation), segmentation-rest
(changed unit count or rest structure), acoustic-timing (timing target
plus independently matched recording, clock and evidence receipt),
personal-offset (rigid shift in separately authorized personal-only scope).
Personal scope is excluded from all general tasks. No text/preference/reward
targets are produced. Activity and WL23 candidate review never become WL09 confirmed operations. The locked prospective WL09 v2 effort contract (digest 9f080f11060aa3fbacef9840d19f5cd27dd98b7d826d82b3cd44a984acd8b181) separates activity identity, net change, independently reviewed operations and measured time. An independently confirmed forward/reverse manual edit may count as two effort operations even when the net candidate target is reverted/excluded. Repeated Save observations can remain distinct activity counts while duplicate candidates never multiply votes. A missing/incomplete comparison is not zero effort or independent judgment. Bulk ASS replacement is separate from manual operations. No WL23 disposition is used to infer effort, time, acoustic truth or user consent.

Ordered primary checks (all later checks are unreachable after a failure):

| Priority | Disposition | Rule / primary reasons |
|---:|---|---|
| 1 | quarantined | malformed_observation, repeated_observation_id; strict keys, event/count/unit validity |
| 2 | excluded | terminal_consent, heldout_metadata; authoritative terminal/holdout metadata |
| 3 | activity-only | passive_workflow (Generate, Retry, Regeneration, Export), unchanged_save_or_import, comparison_unavailable (legacy/not-compared); CHECK changes alone are not targets |
| 4 | quarantined | incomplete_comparison, binding_missing_or_invalid, event_receipt_mismatch, invalid_span, invalid_anchor, invalid_acoustic_evidence, unknown_family, invalid_consent_clock, scope_mismatch, source_unavailable, unverified_anchor_or_recording, change_locator_invalid |
| 4 | excluded | missing_current_consent, preconsent, expired_or_future |
| 5 | quarantined | noncontiguous_unit_budget, invalid_absolute_interval, illegal_neighbor_overlap, lost_explicit_rest, karaoke_anchor_loss, lineage_unknown, stale_retry, revision_target_mismatch, conflicting_revision |
| 5 | activity-only | unchanged_delta |
| 5 | superseded | superseded_revision |
| 5 | excluded | reverted_to_source, terminal_consent or missing_current_consent from current scope graph |
| 6 | excluded | personal_scope, not_personal_scope |
| 6 | activity-only | no_task_target |
| 6 | quarantined | unmatched_acoustic_clock (clock or evidence unavailable) |
| 7 | quarantined | conflicting_target across otherwise valid candidates to same verified scope/task |
| 8 | duplicate | repeated_verified_target; one deterministic representative across manual/import |
| 9 | candidate-for-review | review_only; independent human judgment still missing |

Secondary heldout/terminal metadata reasons are separate, never second
primary dispositions. A missing/malformed binding does not override another
valid observation. Dedup uses verified family/track/source revision/span
and absolute target receipt, not passive events, source names or transport
row indexes. Identical target chooses the lowest opaque observation receipt
deterministically, and never multiplies independent family counts. Different
tracks/spans may yield different review requests but family support is
reported distinctly. Same verified scope with divergent targets cannot
silently replace an earlier valid target. Reordering identical authoritative
revision semantics gives an identical sorted private decision ledger/digest.

## Handoff to WL18 (#196)

Only the following exact object is produced for a candidate in
`private_review_candidates`:

```text
schema: wl23-review-candidate-v1
observation: opaque 64-hex receipt
task: one of the five registered task labels
scope_receipt: digest of verified family, track, source revision, span
target_receipt: digest of exact absolute start, duration, unit budget
judgment: missing
admission: not-evaluated
```

This is sanitized local metadata, not a transferable event or training
example. Independent WL18 review must rebind this candidate to current
revision, scope, evidence and authorized human decision, verify active
consent and separate admission authorization. Personal-only is never a
general model target. Unknown/withdrawn or duplicate input stays excluded.
The public result is only aggregate counts, rule/decision digests, zero
confirmed labels and false training_eligible. The private decisions/candidate
objects remain local; no raw inputs, identifiers, per-event traces or
owner data in public receipts.

## Synthetic verification

Run in the workspace's guarded Python environment:

```powershell
python -B -m unittest tests.test_wl23_screening -v
```

Nine tests passed in the isolated workspace. Main hand-labeled corpus:
36 observations x five tasks, 180 decisions. Each task reconciles to 36.

| Task | Known positive | Known negative | False accept | False reject | Quarantined/abstained | Excluded | Activity-only | Review |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| line-timing | 1 | 35 | 0 | 0 | 17 | 8 | 10 | 1 |
| unit-timing | 5 | 31 | 0 | 0 | 17 | 8 | 6 | 5 |
| segmentation-rest | 1 | 35 | 0 | 0 | 17 | 8 | 10 | 1 |
| acoustic-timing | 4 | 32 | 0 | 0 | 19 | 8 | 5 | 4 |
| personal-offset | 1 | 35 | 0 | 0 | 17 | 13 | 5 | 1 |

A direct cross-language test loads the committed frontend module under Node and builds seven invented activity events (complete, 85-to-80 replacement, 65 changes truncated to 64, noncontiguous gap, unchanged Save, Export, not-compared legacy Save). With no separate bindings all seven produce zero review candidates. A separately bound synthetic complete edit reaches review, while a transport-valid gap is quarantined. Counter/payload malformed tests enforce the exact adapter caps. Node is optional in Python-only environments; the direct test passed locally with the exact PR217 source and never touched IndexedDB, storage or real activity. All three source files remain unchanged in the producer worktree. Primary corpus has zero duplicate/superseded rows; separately exercised
manual/import duplicate, distinct track same family, supersession/revert,
scope withdrawal, duplicate observation ID, invalid exact types, mismatched
revision/event receipt. The main corpus includes same-title alternate cut,
shifted ASS, 85-to-80 replacement, truncated delta, race, lost rest,
malicious extra field, invalid overlap/gap/time, holdout collision metadata,
passive workflow, valid import, missing clock/evidence and valid examples.
Reorder digest:
`e8bb5f611c33af5bb9806d05eca95764bfc8cac99181bf9876008f2831cdfce0`.

Per-source support (positive/negative, quarantined; false accepts and
false rejects are zero for every pair):

| Task | Save | Import | Invalid schema | Generate, Retry, Regeneration, Export (each) |
|---|---|---|---|---|
| line-timing | 1/27, 14 | 0/2, 1 | 0/2, 2 | 0/1, 0 |
| unit-timing | 4/24, 14 | 1/1, 1 | 0/2, 2 | 0/1, 0 |
| segmentation-rest | 1/27, 14 | 0/2, 1 | 0/2, 2 | 0/1, 0 |
| acoustic-timing | 3/25, 16 | 1/1, 1 | 0/2, 2 | 0/1, 0 |
| personal-offset | 1/27, 14 | 0/2, 1 | 0/2, 2 | 0/1, 0 |

Rates with zero support are null, not zero. Unverified examples produce
zero confirmed human labels, zero training eligibility. No real media,
real feedback or actual human adjudication was used. No frozen payload,
training, optimizer, release, capture, network or production receiver.
Synthetic acceptance verifies rule behavior only, not real-world
screening accuracy or any improvement to timing/CHECK/model performance.
Production authority binding is still unavailable; keep real candidates
unadmitted and review collection paused until separately approved.
