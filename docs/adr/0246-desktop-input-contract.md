# ADR 0246: Validate desktop timing and bound multipart training inputs

## Context

Issue #246: the legacy desktop renderer accepted a generic list of
dictionaries and delegated malformed input directly to the ASS renderer.
The profile-training route let FastAPI parse/spool an arbitrary multipart
body and read each uploaded file without a byte limit, then retained every
decoded input. Invalid recognition structure could also reach model logic.

## Decision

Use explicit strict nested Pydantic timed-line/unit models on the desktop
`/render/ass` route. Require positive dialogue durations, integral bounded
centiseconds, ordered contained units, string text and boolean review/plain
flags; permit adjacent/zero-length units, pauses, plain rows without units,
and overlapping independent dialogue rows. Ignore unused metadata at render
time; do not change the common ASS renderer or persistent Studio contract.

For `/train`, use Starlette's multipart parser with bounded request stream,
part count, per-file/aggregate content and part header callbacks before
spooling any excess bytes. Maximums are 256 files, 8 MiB/file and 64 MiB
aggregate, with a 1 MiB additional wire budget and 16 KiB part header cap.
Require the closing boundary, close all upload spools on success/failure,
and run the existing synchronous fitter in its threadpool. Read spools
defensively in bounded chunks, preserve BOM handling/case-insensitive pairing,
validate the recognition format and required word fields, and release each
decoded JSON after parsing. Keep established safe error handling: 413 for
limits, 400/422 for malformed inputs as appropriate; unknown I/O/backend
failures remain generic 500. Never expose raw payloads or paths.

## Consequences

Common valid clients continue to render plain, k or kf from the same timing
and fit a profile from valid pairs. Malformed input now fails deterministically
before rendering/fitting; unsupported coercions and out-of-line external
karaoke units are rejected, not silently clamped. Legacy desktop profile
training is a bounded text-metadata operation, not media ingestion or
checkpoint training. The fitter still requires parsed pairs in memory:
limits bound one request's bytes rather than total heap or concurrent
requests. The parser uses Starlette's spool registry for cleanup compatibility
with versions that do not close on every parser failure. Existing loopback
host/token and security response headers remain intact. Focused HTTP
regressions use synthetic fixtures and test both error boundaries and
successful payloads; no production media, checkpoints, datasets or frozen
tests are accessed.