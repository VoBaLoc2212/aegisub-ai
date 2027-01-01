# ADR 0007: Treat media-name aliases as candidates, not training pairs

## Context

The owner clarified that 306 ASS files are already in the workspace. Some old
AVS references point at locations not needed for the current task. A numeric
151–199 target must not count duplicate encodings or mismatched annotation
tracks.

## Decision

Use existing local ASS and authorized export media only. Generate exact,
normalized and reference-based filename leads; distinguish audio and video
references. Verify source annotations and recording identity before accepting
a pair. Exclude held-out group collision, insufficient annotations, repeated
recordings (including differing edits/encodings), and timing discrepancies.
When onset-compatible candidates remain, compare several anti-aliased waveform
windows to detect identical recordings with changed encoding or duration.
No training, held-out scoring, or model promotion is triggered by name matching.

## Consequences

The 27 reviewed proposals yield zero new verified timing pairs. The verified
pool remains 100 and the target gap is 51. A single source timing mismatch may
warrant separate recognition-only verification; it is not counted here.
Candidate provenance, stable model assets and exact holdouts are preserved.
The report contains only aggregate results, with private evidence in local
ignored outputs. Future matching media may expand the pool without padding.
