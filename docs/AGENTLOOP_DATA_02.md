# AgentLoop data audit 02: local filename and recording aliases

Issue #13 follows the owner's clarification that all source ASS files are in
the local `Aegisub Full Project` folder. Only the workspace and the previously
authorized export media source were used. No external subtitle folder was read.

## Results

The recursive inventory confirms 306 ASS files and 668 distinct media basenames.
86 ASS files have at least one exact/normalized stem match. After removing
already-used ASS/media identities and known held-out groups, 16 potential
filename pairs remain (15 distinct ASS, 7 exact and 9 suffix-normalized).
The older reference/alias inventory contributes 12 further suggestions; the
union contains 27 distinct ASS/media proposals, not 28 verified pairs.

The prior header audit was cross-checked against the current ASS files: 292
explicit audio references (all agree with the old audio basename hints), 301
video references, and 217 audio references that match an available media
basename. Audio and video references were handled separately. The header join
adds two ASS-to-media associations (four audio/video-reference rows) pointing
to an already screened recording; they do not add a new recording. The
original audio reference for that recording has a previously measured
independent onset discrepancy of 200 ms. Do not infer a new pair from an old
AVS path, similar filename, or muxed filename alone.

| Final disposition | Proposal count |
|---|---:|
| Near-duplicate recording (first screen) | 11 |
| Duplicate recording across edit lengths | 6 |
| Repeated candidate PCM | 1 |
| Passed onset sync but confirmed same recording in final review | 2 |
| Independent sync outside conservative timing gate | 5 |
| Held-out lyric-group collision | 1 |
| Insufficient exact karaoke annotation | 1 |
| New verified timing pairs | 0 |

The first screen used exact source Romaji karaoke annotations, a minimum of five
valid lines and 75 units, held-out text-group overlap checks, PCM hash and
localized audio matching. Surviving candidates were copied temporarily into
the workspace before decoding. The second screen used global waveform matching
across edits of different lengths and the existing two onset detectors. Five
timing candidates exceed the established 120 ms lag limit (140–540 ms). Two
were initially onset-compatible (0/20 ms), but anti-aliased waveform matching
on five independent windows showed correlations above 0.90 at consistent
offsets for **all** windows, so both are alternate encodings/edits of already
represented recordings. This confirms why a duration change or positive onset
score alone is not proof of a new recording.

## Decision

The real verified pool remains **100 train pairs / 96 train groups (99 timed,
1 recognition-only)**, with exact 12 validation and 12 test groups unchanged.
No new checkpoint or test scoring was run. The minimum requested 151-pair
target therefore remains 51 verified pairs away. There may be a recognition-only
lead with a source timing mismatch, but it is not counted without separate
exact-text/clip evidence. A future allowed source of matching media for the
unmatched annotated ASS would materially help; do not request another ASS
directory merely because an obsolete AVS reference points there.

PR #12 enables staged 100–199 corpus preflight, not expanded model training.
Do not weaken holdout provenance or run a nominal new training experiment with
duplicated exports to reach the numeric target. Expanded checkpoint/evaluator
lineage is still required before training a genuinely larger verified pool.

Private workspace audit reports retain counts, individual evidence and source
identities. No source ASS, lyrics, media, recordings, checkpoints, or private
dataset manifests are included in this source commit.
