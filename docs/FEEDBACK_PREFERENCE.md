# F8 #109: Synthetic blind pairwise preference protocol

**Decision: retain the incumbent / keep-original baseline.** No fitting,
real preference capture, reward modeling, model update, external provider,
frozen evaluation or production integration is authorized or performed.

Roadmap #96 prioritizes supplied-lyrics timing. F8 is a separate synthetic
mechanics experiment, not a new Studio feature turned on for the operator.
[Issue #41's historical report](V4_RANKING_BENCHMARK_REPORT.md) found **zero
better eligible R0 alternatives** on each matched subset (131 phrases).
That historical recognition/ranking evidence is not a With Lyrics test,
but illustrates that a ranker cannot invent an available better candidate.
[F5 #105](FEEDBACK_PRODUCER_MATRIX.md) has zero actual human preference
labels; its artificial authority cannot upgrade an existing local receipt.

## Protocol and workflow

Open the standalone local example
[synthetic blind A/B lab](../examples/feedback/f8_preference_demo.html)
directly from this checkout in a browser. It is not linked, installed,
or served by Studio, Docker or backend routes. It accepts no user file,
media, lyrics, free text, account, external source or real candidate.
It generates a two-second **silent** toy WAV in memory, with invented
unit IDs u1/u2 and different timing boundaries. Both sides use the
same audio object, selected track/timebase and interval 0–200 cs.
The mock proves interface mechanics only; silence cannot support an
acoustic judgment. No actual human comparison record is requested.

The separate mock workflow is:

1. Start a randomized blinded comparison. First verify the candidate
   and media context against a separate synthetic binding. Missing,
   malformed, incompatible, duplicated or ineligible alternatives
   abstain before offering a comparison.
2. The candidate identities, original/alternative roles, model receipts,
   and rank scores are hidden from the visible A/B presentation.
   An unbiased random bit from Web Crypto reverses one canonical stable
   order. Both playback buttons audition **the same common interval**,
   not each candidate's independently chosen boundaries. The same
   bounded-start/end behavior as #101 is used. Stopping early, unavailable
   media or an incorrect interval never counts as completed audition.
3. Choose explicitly: prefer A, prefer B, tie, neither, uncertain, or
   skip; choose a fixed reason. Both completed sides are required for
   either preference, tie or neither. Uncertain and skip may be marked
   without complete evidence, but are observations only.
4. Separately approve this exact mock choice; normal audition, Save,
   export, playback and closing never record anything. Canceling an
   unapproved session leaves zero records. A mock receipt exposes
   the exact presentation order and normalized winner/rejected IDs
   only after confirmation. Withdrawal requires separate confirmation.
   All mock state exists only in memory and disappears on full reload.

A repeated comparison for the same normalized pair and actor cannot
inflate votes, even when A/B order is reversed. The in-memory closed
key also prevents re-insertion after withdrawal. Successful withdrawal
redacts the record to event ID and terminal state; a private synthetic
pair/actor closure remains until reload. There are no persisted receipts,
production auth, user binding, network calls or background collection.

## Exact candidate feasibility and context

The toy verifier accepts only separately supplied
`{schema:"f8-authority-v1",mode:"synthetic",bindings:[...]}`.
Each binding is exact: pair ID, context receipt, two candidate IDs,
incumbent ID and independently allowed candidate IDs. No real authority
mode is accepted. An authority fixture simulates a future independent
verifier, not a real trusted signature or permission.

A pair contains its stable pair ID, common context, incumbent ID and two
candidates in fixed current-policy order. Context fields are exact:
recording-family and recording receipts, decoder receipt, source
revision (all opaque SHA-256 digests), audio track 0–255, time base
centiseconds and bounded positive common interval (max 30 seconds).
SHA-256 of canonical sorted-key JSON binds this context. Each candidate
has the same context receipt, model receipt, bounded integer rank
feature (or null), and 1–128 positive, ordered, non-overlapping unit
intervals fully within the common interval. Units use only invented
u1… identifiers and Boolean rest flags. Unit identities and authored
rest flags must match exactly between sides. Identical timing is not a
useful alternative even when the model receipt differs. Candidate ID is
the digest of its exact immutable body; pair ID is the digest of common
context, sorted candidate IDs and incumbent ID. Both candidates must
be independently marked eligible. The decision body cannot verify this
on its own. Order randomization changes presentation, never identity.

The common audio/context is a synthetic fixture only. Runtime ledger
audition checks the exact context digest and exact common interval plus
completion evidence supplied by the mock playback controller. The
standalone example is not a real media-provenance or human-attestation
security boundary. Future real pairing would require independently
verified #125/#126/#105 authority, explicit rights and consent, and
separate approval before collection.

## Preference schema

Machine-readable shape:
[f8_preference_schema.json](../examples/feedback/f8_preference_schema.json).
The JS protocol additionally validates cross-field candidate membership,
interval equality, playback, duplicate keys and normalized winner.
All active fields are required; unknown fields are rejected.

| Field | Semantics |
|---|---|
| schema, mode | f8-preference-v1, synthetic |
| event_id, session_id | Independent opaque RFC 4122 v4 UUID hex |
| actor | human or agent (both **simulated** in the fixture; distinct ledger namespaces) |
| pair_id, context_receipt, group_receipt | SHA-256 synthetic immutable bindings |
| interval_cs | Exact two-integer common playback interval |
| presentation | Ordered two distinct stable candidate digests: index 0 = A, index 1 = B |
| decision | preferred_a, preferred_b, tie, neither, uncertain, skip |
| reason | timing/rest/other (preference); equal (tie); both_poor (neither); insufficient_evidence (uncertain); skipped (skip) |
| chosen_id, rejected_id | Actual stable IDs for A/B preference; both null otherwise |
| auditioned | Unique observed completed A/B sides; both required for preference/tie/neither |
| approved | true only after explicit separate confirmation |
| training_eligible | always false |
| state | mock-confirmed |

Withdrawal removes all fields except schema, mode, event_id, state
withdrawn and training_eligible false. A tie is explicit equivalence,
not a preference for either side. Neither means neither candidate
is suitable; uncertain means evidence is insufficient; skip means no
decision. They are **not negative votes**. No inferred choice from
manual edits, CHECK, playbacks or activity counts; no agent choice is
a human vote. The fixture agent diagnostic is excluded from the human
denominator.

This protocol is **not** a F0 envelope or F5 admission record. F0
preference supports preferred_a/preferred_b/tie with verified
`{task,candidate_a,candidate_b}` scoped projection; F8's presentation
order would need an independent corresponding binding, not inferred
from sorting or a saved edit. F0 does not define neither as a preference;
neither/uncertain/skip stay nonlabel observations. No F0 adapter,
queue submission, lifecycle upgrade, consent or training target is
provided here. Future actual human/agent role authority and independent
candidate verification must be approved and audited separately.

## Fixed synthetic diagnostic

[Fixture and scripted choices](../examples/feedback/f8_synthetic_cases.js)
contains 8 invented pairs (16 candidates), 4 independent synthetic
recording-family groups, and an independent fixed reference boundary
for each pair. Explicit mock decisions come from a separate script,
not reference-error labels inferred from a Save or playback. Candidate
features, order and eligibility are fixed before scoring. Neither
strategy sees reference or choices when selecting.

Preflight: 7/8 comparable eligible pairs, 4/4 groups with at least one;
3/8 raw better alternatives, only **2/8 better eligible** (2/7 eligible
pairs, 2/4 groups). One raw improvement is blocked by candidate
eligibility. Of these two opportunities, only 1/2 has a decisive
or tie simulated human decision. Four comparable explicit human votes
(three A/B preferences and one tie) span 3/4 groups; one neither,
one uncertain, one skip, one missing; one separate simulated agent
diagnostic. Actual independent real human labels: **0**. These
denominators are much too small to support fitting or measured release.

Policies:

- **Keep original:** always retain incumbent / abstain.
- **Current order:** first independently eligible candidate in the fixed
  toy order, incumbent fallback when alternatives unavailable.
- **Fixed scorer:** illustrative training-only comparison, not fitted.
  Score from toy candidate rank feature only; choose an eligible
  alternative exactly when alt score minus incumbent score ≥2.
  Missing feature, equal score, insufficient margin or infeasibility
  retains incumbent. This is not an actual model score or a serving policy.

Applied timing error is integer sum of absolute unit start and end
errors versus independent synthetic annotations, in centiseconds.
Correct-incumbent damage counts cases whose incumbent error was zero and
applied error positive. Review volume is the count of applied changed
alternatives requiring review, not measured manual workload; retained
error cases separately show unfinished work. Preference accuracy is
computed only on the four verified simulated human preferences/tie.
A tie is satisfied by abstention/keep-original, not a forced change.

| Strategy | Applied error (cs) | Changed / review volume | Improved | Harmed | Correct-incumbent damage | Retained error cases | Preference matches / denominator |
|---|---:|---:|---:|---:|---:|---:|---:|
| Keep original | 18 | 0 | 0 | 0 | 0 | 5 | 3/4 |
| Current order | 14 | 4 | 2 | 1 | 1 | 4 | 3/4 |
| Fixed scorer | 20 | 3 | 1 | 2 | 2 | 6 | 2/4 |

Current order reduces toy errors but damages a correct incumbent;
fixed scorer worsens error and accuracy, damages two correct incumbents.
There is no positive safe applied gain over the deterministic baseline.
No candidate selection, training, benchmark promotion, model release or
reward modeling is justified. These are invented examples, not observed
real improvement or evidence that a ranker generalizes.

A future **separately approved** fitted scorer would freeze the candidate
universe and eligible opportunity first, use independently consented
human pair labels and recording-family-separated train/validation groups,
learn a pairwise score difference on training only (e.g. logistic pairwise
loss), explicitly handle ties rather than converting missing/skip to
negatives, and retain an incumbent score with validation-only abstention
margin. Keep reference errors out of features. Preregister adequate group
support, thresholds, decision calibration and applied safety gates before
fitting; require positive applied gain, stable no-harm/correct-incumbent
and review-volume gates versus simple controls. Stop if better eligible
opportunities or independent labels are insufficient. #110/#111 remain
conditional; no real data or fitted scorer is delivered now.

## Reproduce

Within the isolated workspace:

```powershell
node --check examples/feedback/f8_preference_lab.js
node --check examples/feedback/f8_preference_demo.js
node --test tests/f8_preference.test.cjs
```

12 focused Node tests cover the fixed aggregate, inversion, stable IDs,
candidate/context/authority validation, unit/rest identity, equal completed
audition, separate approval, tie/neither/uncertain/skip, duplicate and
withdrawal, human/agent separation, shape and production isolation.
The existing required CI gains one dedicated Node command. The initial isolated preparation ran only syntax/logic tests while the heavy dispatcher was active. The actual isolated Chrome verification is recorded below; full Python is deferred to required CI. Existing
Studio/F0/F5 code and asset allowlists are unchanged. No data, model,
holdout, actual fit or real collection is touched.

Optional actual standalone Chrome smoke (run after heavy dispatcher
finishes, from this same isolated worktree):

    node tests/f8_preference_smoke.cjs

This harness uses a fresh local Chrome profile under worktree outputs,
opens the example via file URI (not Studio/backend), drives native
keyboard A/B controls, checks interrupted/completed common auditions,
separate approval, tie, withdrawal, duplicate guard and uncertain.
Persistence/network APIs are instrumented to reject any use; page
network requests must be file/blob/data only. No production server
or actual record is used. Actual isolated Chrome passed 10/10 checks after rebasing onto #104 merge 23b8281c7d1d7031986b910ca767764ec671717a: standalone file, blind common interval, interrupted audition blocked, equal bounded A/B, keyboard separate approval tie, explicit withdrawal redaction, duplicate after withdrawal blocked, keyboard uncertain with no vote, zero persistence/network/production route, and zero runtime exceptions. No real data or backend was used.