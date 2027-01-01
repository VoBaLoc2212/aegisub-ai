# ADR 0079: Reuse F1b for verified reference alignment with strict scope gates

- Status: accepted for synthetic review only
- Date: 2027-01-01
- Issue: #126 (CL07)

## Context

A whole ASS replacement changes row and karaoke unit counts.
Row index is not a stable identity. Existing F1b comparison is
explainable but local Studio snapshots remain unpaired. Even verified
association does not grant correction or research consent.

## Decision

Require a fresh CL06 receipt and exact canonical timeline revisions
before running the actual F1b engine on bounded synthetic data.
Account for both original row denominators, preserve original
centiseconds and abstain on unsupported, reordered, unmatched,
zero-overlap and ambiguous groups. Add conservative monotone unit
correspondence with explicit rests and unresolved units. Use fixed
synthetic ledger receipt to reject previously used source spans in
manual and import workflows. Explicitly bound grouped review approval
and exceptions to the fresh report, and delegate permitted scope
projection to F1b. Prohibit timing projection when exact text or unit
correspondence is uncertain. No real capture, producer, queue or
admission is introduced.

## Consequences

Synthetic 85-to-80 mapping and uncertainty cases are reproducible
without private data. Deduplication is a preview mechanism, not an
atomic persistence guarantee. Future real admission still requires
independent F0/F3/F5 authority and normalized range mapping,
verified rights and acoustic evidence. Existing Studio editor,
preview/export, A/B audition, stable models and holdout remain
unchanged. See [CL07 report](../REFERENCE_ALIGNMENT.md).
