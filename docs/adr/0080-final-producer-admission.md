# ADR 0080: Close CL09 synthetic producer seams without enabling real admission

Status: Accepted for synthetic audit only.
Issue #105 F5/CL09, following ADR 0062 and #120/#123/#125/#126/#127.

## Context

Local Save, import and Generate history now provide separate local
mechanics, but none is authority to train. CL06 and CL07 verify only
synthetic reference fixtures and return review-only projections.
CL08 bounded acoustic evidence failed its synthetic recall gate.
A real producer must not be fabricated to satisfy an admission target.

## Decision

Exercise the existing producer interfaces on one fixed invented
source, including local-only F0 event creation and actual isolated
F3 queue duplicate/withdrawal behavior. Keep local-only events
unpaired and unavailable to F5 research; model independent explicit
synthetic research and personal authority with separate fixture
records, not upgraded local receipts. Reuse the existing F5 gate
without production changes. Publish only the synthetic aggregate and
decision report ([producer audit](../FEEDBACK_PRODUCER_MATRIX.md)).
Verify cross-source deduplication, conflicts, supersession, withdrawal,
unavailable producer and incompatible acoustic evidence.

## Consequences

Three fixture task targets, one family per task, zero usable acoustic
or preference targets and zero real examples. No sharing, training,
actual model improvement or promotion. All downstream actual-use
gates remain NO-GO until separate owner authorization and independently
verified real evidence. Normal editor, export, local queue and
historical held-out data remain unchanged.
