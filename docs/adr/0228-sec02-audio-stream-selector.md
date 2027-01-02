# ADR 0228: Bound FFmpeg stream selectors at the shared decoder

## Context

SEC02 (#228) owns a critical CodeQL command-line injection finding in
the local recognition decoder. Desktop multipart, persistent worker,
CLI and internal callers eventually select an input audio stream.
Validation solely at individual entry points is insufficient for an
internal Python caller or malformed persisted request.

## Decision

Require exact built-in integer ordinals 0..100 at the common decoder;
select from a finite server-owned option table, never caller formatting.
Apply the same range at HTTP and CLI entry points. Use a checked local
absolute executable from the installed fixed-name FFmpeg dependency, no
Windows command/batch wrappers, structured argv and explicit non-shell
process creation. Preserve existing input file and timing/channel behavior.

## Consequences

Valid stream ordinals use identical FFmpeg selectors; legacy values
above the existing persistent API maximum are rejected consistently.
Installed FFmpeg and operator environment remain trusted; this is not
a general file-system sandbox or assurance against unrelated demuxer
vulnerabilities. Synthetic local regressions verify behavior without
model loading. The critical alert remains unresolved until required
exact-head CodeQL and fresh default-branch evidence confirm remediation.
