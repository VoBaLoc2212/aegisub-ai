# V4 validation decoder counter dictionary

Issue #34 / P0.1 addresses reporting, not decoder changes. A lower CER
does not reveal how many lines were edited. The shared historical field
is retained; new V4 operation counters are recorded separately.

| Field | Source and meaning |
| --- | --- |
| `candidates[].counts.corrected` | Legacy recognition counter from `recognition_v2_eval.metrics`, which reads `result.recognition_v2.corrected_lines` (default 0). `segment_eval.score`, `singing_eval.measure` and `timing_eval.assessment` propagate it. Not the V4 rewrite count. |
| `candidates[].counts.v4_corrected_lines` | Sum of V4 `design` accepted rewrite operations, one per corrected line, across all validation songs for this config. |
| `candidates[].counts.v4_moved_lines` | Sum of V4 `design` successful timing refinement operations, one per moved line. A line may contribute to both V4 counters. This is not every word-boundary change induced by a rewrite. |
| `validation-decode-counts.json` | Exclusive aggregate diagnostic artifact; one entry per configuration, with per-song IDs and both operation counts. |
| `configs[].counts` in sidecar | The same V4 totals as all threshold variants of that configuration. |
| `configs[].measured_songs` | Per-field number of songs with explicit measured counters. |
| `configs[].songs[ID]` | Two V4 operation counts for an individual song; nullable independently. |
| `validation.json.decode_counts_artifact` | Filename and SHA-256 of the separate diagnostic artifact. |

The new operation values are integers when all contributing metadata is
present. A measured zero means the decoder reported no such operation;
null means the metadata was absent for that field on at least one song
and no complete total is known. Do not coerce null into zero or infer
either operation from CER. Invalid negative/noninteger/out-of-range
metadata fails validation rather than silently producing false statistics.

The evaluator decodes once per song/config, before calibration threshold
sweeps. Therefore all variants of a config repeat the same totals; they
must not be summed across thresholds. CHECK calibration does not change
the operation counts. Rewrites and timing-only motion can overlap, so
adding the counters is not a count of unique changed lines.

New validation reports and sidecar files are write-once. Historical
reports/locks are untouched. The sidecar is diagnostic and is not used
for candidate ranking, gates or inference. The existing lock authority
remains the validation report and locked source fingerprints; historical
locks that fingerprinted an older evaluator revision remain tied to that
revision and are not reissued or weakened by this change.

Synthetic regression checks cover accepted/rejected sparse edits, no-op,
timing-only, simultaneous rewrite and movement, missing metadata, two
songs with multiple thresholds, metrics/eligibility parity, and the
validation entry point with mocked source/evidence/calibration.
No actual corpus inference or holdout scoring was performed.
