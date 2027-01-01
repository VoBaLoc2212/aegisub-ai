# ADR 0074: Defer bounded acoustic capture; prefer explicit reselection research

Status: Accepted for the isolated synthetic prototype, not production.
Roadmap #96 / #127 CL08; prerequisites #97, #102, #121.

## Context

Studio removes temporary videos. Manual timing edits do not, by
themselves, provide acoustic evidence. Features can encode identifying
information even without raw media. Existing F0 source pairing and
consent requirements are not waived by a new representation.

## Decision

Keep capture disabled. Implement a standalone synthetic-only versioned
local scope proposal with explicit single-use pre-Generate authorization,
purpose, rights, expiry, fixed clock/track/window and storage limits.
Use a virtual bounded registry with exact integrity checks, pending
recovery and dependent invalidation. No real media reader or provider
and no production call site. Compare no capture, reselection and bounded
windows at fixed toy gates. Prefer research into explicit reselection
as it retains zero feature bytes; no real activation until separately
authorized and supported by independent pairing and privacy evidence.
See [CL08 report](../ACOUSTIC_EVIDENCE.md).

## Consequences

Bounded windows miss two of nine synthetic targets and fail the recall
gate despite low storage. Do not promote them to acoustic learning.
Neither candidate demonstrates real singing alignment. Durable
transactional #102 storage integration, real deletion/crash checks,
recording-family verification, consent migration and owner approval
remain prerequisites; never retain raw data as fallback. Existing
Generate, video cleanup, Save and ASS export remain unchanged.
