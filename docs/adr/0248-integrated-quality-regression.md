# ADR 0248: Preserve an independently reviewable integrated regression

- Status: proposed; depends on owner merging #244–247
- Related issue: #248 (Phase 5)

## Context

Four independent correctness fixes change V4 evidence reuse, ASS timing
validation, desktop input handling and recognition cache publication.
Each PR can pass alone yet disagree with other updated boundaries;
the initial integrated test exposed a zero-duration karaoke interval
that the typed API accepted but the shared renderer rejected.

## Decision

Keep the new cross-phase test and its public synthetic receipt in a
separate test-only PR. Execute its fixture on a local detached composite
of exact prerequisite revisions; retain the dependency failures on the
unchanged base and do not add a skip or bypass. Exercise real FFmpeg,
recognition extraction, grouping, authenticated HTTP parsing and ASS
export from generated non-musical PCM/MKV media. Stub the learned ASR
engine, upload training callback, V4 source hash provider and V4
subprocesses; never load production weights or evaluate frozen data.

Parse the ASS event payloads independently and assert exact text,
order, start/end, rest tags, nonnegative durations and duration sums.
Check overlapping rows, zero-duration in-line units, invalid within-row
timing, a recovered cache through paired upload, oversized upload
rejection and stale V4 release evidence revocation.

## Consequences

The test-only PR can be reviewed independently without duplicated
prerequisite code. Its CI is expected to fail before the prerequisite
PRs land; keep it draft until main incorporates them, then rerun.
A successful isolated composite does not establish model quality,
production service deployment, or post-merge CI success. See
[Phase 5 regression receipt](../QUALITY_PHASE5_REGRESSION.md) for
exact revisions, failing-before observations, commands and local
results.
