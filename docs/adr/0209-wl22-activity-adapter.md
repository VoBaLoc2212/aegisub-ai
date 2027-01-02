# ADR 0209 - Separate local activity from training evidence

## Context

Roadmap #177 requires bounded local accounting for six Studio actions
while retaining one prospective consent dialog. Job lookup, saves, export
dispatch and numerical edits cannot prove correctness, human approval,
recording identity or receiver authorization.

## Decision

Retain timing-only-local-v1; validate strict karaoke-activity-v1 numeric
payload separately from private lookup and operation lifecycle. Record only
observed successful hooks; count skipped/truncated evidence rather than
assuming zero edits. An initial LocalStorage-only implementation lost a
concurrent update in repeated two-tab verification despite Web Locks;
renderer-local caches can be stale on lock handoff. Use a committed
IndexedDB workspace value as authority; keep LocalStorage only for legacy
migration and a small invalidation signal. Validate before migration,
clear the obsolete copy after commit and use null tombstones for withdrawal.
Serialize capture with Web Locks, recheck authoritative session and epoch,
bound retention and reject corrupt payload. Leave independent review
receipts and isolated receiver untouched; no sender or mounting.

## Consequences

Synthetic tests show ordinary Save and ASS output unchanged with collection
off, on or unavailable. Activity is neither a training label nor a complete
effort census. Storage failure may leave completeness unknown. Legacy
activity is not evidence. No fit, transfer, model or frozen evaluation.
