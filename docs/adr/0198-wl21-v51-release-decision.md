# ADR 0198: Separate With Lyrics product, consent, evidence, fitting and release decisions

- Status: accepted evidence disposition; own PR/CI and detached receipt pending
- Date: 2027-01-02
- Issue: #198 / Roadmap #177

## Context

Roadmap #177 completes 23 prerequisite dispositions and a separately audited
WL21 closing item. The historical 108-pair / 104-family inventory is not a
pool of new confirmed feedback. The 12 validation and 12 frozen identities
remain protected. The authorized WL06 baseline used five historical train
annotation families, 159 lines and 2,688 reference units over 15 registered
process attempts; exact deployed-model exposure is unknown. Nine attempts
were scoring-invalid; saved-output diagnostic identifies an exact 1 cs duration
identity mismatch (same three families in all three arms), not evidence of
failed generation or acoustic cause. Only two paired scoring-valid families
remain, below the registered three-family support floor. Original registered
scores and denominators are immutable.

The local one-step timing-only consent/inbox is prospective and bounded.
Synthetic tests verify default off, transactional storage and withdrawal, no
sender, screening, independent admission, exact downstream invalidation and
fail-closed mocked fit prerequisites. The training-facing opt-in wording conflicts with the local/no-training disclosure. Existing independent legacy consent
opt-outs remain inaccessible. No actual owner pilot was authorized, and
activity counts cannot establish correction effort or actual labels.

## Decision

1. **Local product:** retain the existing With Lyrics generate/edit/export
   path, optional fusion and fallback. Synthetic integration is verified, not a
   claim of timing accuracy on arbitrary recordings.
2. **Consent / distribution:** retain the optional local-only timing activity
   design; real pilot remains blocked by misleading training wording, unreachable independent legacy
   opt-outs, missing verified pairing and separate owner authorization.
   No external sender, recipient, transfer or automatically inferred consent.
3. **Evidence:** retain the registered historical annotation diagnostic,
   including invalid rows. No independent acoustic labels or measured paired
   owner effort, and no matched production cold/warm resource gate. The
   annotation-only CHECK reduction cannot pass the workload safety gate.
4. **Training / model:** **RETAIN STABLE** Singing V3 + Timing V2 and existing
   With Lyrics serving/fusion/fallback. WL11–WL15 real candidates are deferred;
   WL16 and WL19 fitting blocked. Actual confirmed/admitted groups, fitting
   runs, optimizer updates, evaluated real candidates and model promotions are
   zero. No release recommendation.
5. **Next prospective qualification:** audit the source media sample-clock
   convention and identity contract under separate approval, with exact
   versioned metadata and target-blind synthetic controls before any new
   authorized measurement. Do not relax the original scorer, retrospectively
   rescore, rerun by outcome, expand the corpus, or read/score frozen data.
   Correct the training-facing wording and resolve legacy opt-outs explicitly before an authorized live pilot.
   Broader Security & Quality remediation belongs to a separate owner-directed
   phase; all enabled merge and security checks remain in force.

## Consequences

Engineering completion is not a quality or training win. All 23 prerequisite
dispositions and WL21's one separate post-merge receipt are required for the
24-child inventory. Link independently verified PR heads, merges, CI, CodeQL
where applicable and local evidence; label full local checks unavailable where
resource protection prevented rerunning. Do not publish private identities,
lyrics, media, weights, per-event traces or raw receipts. No automatic model
update, release, transfer or deployment; separate authorization and new
evidence are required for any future real trial.

See the English WL21 final audit and independent scope, consent and prerequisite
receipts. WL21's own final exact head/merge/CI shall be documented in a detached
post-merge issue receipt, not self-attested in this pre-merge ADR.
