# ADR 0062: Separate synthetic task admission from local feedback and fitting

- Status: accepted (synthetic contracts only)
- Date: 2027-01-01
- Issue: #105 / Roadmap #96 / F5 / CL09

## Context

The same song may be saved, imported, regenerated and exported repeatedly.
F0 and F3 store explicit scoped local review, not a verified sample.
A consented text correction alone is not acoustic evidence, a CHECK
clearance is not proof of correctness, and personal preferences or AI
judgments cannot be counted as human reference labels. A repeated source
or translated track can inflate votes; a withdrawn parent invalidates
derived approvals. Real producer adapters and held-out evidence are not
authorized by this synthetic roadmap phase.

## Decision

Expose a pure, versioned synthetic admission interface with an independently
supplied authority object, exact F0 body and provenance, active lifecycle,
transitive lineage and moderation, verified train-family split, canonical
source-unit span and language, and matching source/reference clock. Require
separate explicit consent scopes and research/personal authorization.
Do not infer labels from drafts/history/raw AI or route AI assessment into
human targets. Personal style stays separate and local; preference
requires verified candidate pair and explicit human choice.

Use an independent authorized acoustic receipt with exact recording,
track, decoder, integer centisecond clock, approved extractor and covered
target window; missing/invalid/waveform evidence blocks acoustic tasks
without granting permission or silently altering source timing.

Deduplicate within each recording family and task by independently
verified normalized source-unit range, never by saved revision alone.
Identical target agreement counts once; conflicts/overlapping ranges or
inconsistent canonical family maps quarantine. Base-target conflicts also
block their paired acoustic route. Supersession requires authoritative
old parent link; moderator rejection resolves only through a fresh rebuild,
never overriding consent, withdrawal or provenance.

Produce a deterministic private, canonical manifest receipt, aggregate
source/task dispositions and recording-group counts, with fresh revocation
recheck before any downstream use. Accept terminal tombstones without
a retained body. Changed authority/content/evidence invalidates previous
manifest and reports affected task counts. No actual use is authorized
even if synthetic mechanics pass.

## Consequences

Actual F0/F3 local_review/unpaired receipts, future #120 drafts and #123
history remain ineligible unless a separately approved verified producer
produces an eligible explicit correction. #125/#126/#127 must supply
trusted paired mapping and acoustic receipts; adapters are not implemented
here. Unknown or unapproved producer versions fail closed without
blocking normal Save/export/queue operations.

Private receipts are not anonymization, signatures, proof of source truth
or permission to fit. A real transactional recheck/authorized runner,
independent recording-family evidence and owner approval remain necessary.
We conservatively quarantine partial overlaps and conflicting mappings
rather than artificially increase data volume. No actual holdout access,
weights, external transfer, fitting or model activation is performed.

See [F5 admission contract and synthetic report](../FEEDBACK_ADMISSION.md).
