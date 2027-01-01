# AgentLoop data audit 03: owner-confirmed source mappings

The owner supplied eleven precise ASS/media mappings and directed that other
unmatched ASS files be skipped. All eleven resolved to exactly one local ASS
and one authorized media file. No additional source search was performed.

## Verification

- Nine mappings initially represented previously unused song-group IDs.
- Two mappings point to media already represented in the train corpus; they
  are not counted twice.
- One of the remaining mappings shares the existing train lyric text group,
  despite a different previous group ID. It is excluded rather than inflating
  the pool or assuming an independent recording.
- Eight mappings passed exact source annotation, audio bounds, PCM identity,
  transcript-group leakage checks, and the two independent onset detectors.
  The detectors agreed on all eight whole-recording lag estimates; absolute
  lag was 0–80 ms, and regional anchor absolute lag was at most 80 ms.
- The eight accepted new groups contain 234 lines, 3,865 exact timed units,
  and approximately 0.621 hours of recording duration.

No held-out example was added or reassigned. No new timing was fabricated,
no source ASS or export media was modified, and no further unmatched
subtitles were processed.

## Expanded candidate corpus

The original corpus remains unchanged. A separate local staging root
contains copied original WAV/label bytes, the eight new pairs, the original
recognition-only source, and independently verified pair index and manifest.
The expanded verifier successfully checked the explicit original V3 parent,
all original row identities, source ASS hashes, audio/label digests, duplicate
PCM, and exact frozen held-out partition identities.

| Partition / scope | Count |
|---|---:|
| Total train pairs | 108 |
| Distinct train groups | 104 |
| Timing and recognition train | 107 |
| Recognition-only train | 1 |
| Validation pairs | 12 |
| Test pairs | 12 |

This is not a training result or a 151-pair corpus. It is the verified subset
available from the owner-authorized source list. Do not repeat discovery for
the other unmatched files.

Next: implement explicit expanded trainer and evaluator context without
weakening the original provenance checks. Then perform a fresh, compute-matched
100-pair versus 108-pair comparison initialized from the same V3 parent. Use
validation for selection; only an eligible frozen candidate may run the
12-song regression. Stable serving and published weights stay unchanged.
Private corpus files, exact source mappings, lyric data, and checkpoints are
not included in the source change.
