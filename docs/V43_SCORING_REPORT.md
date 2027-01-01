# Issue #63 — Historical aggregate workload and exact-gate parity

Verified 52 full-validation rows, 12 excluded matched oracle rows, 11 distinct five-metric outcomes and 0 prior regression candidates. New workload-aware review candidates: 0. Retain Singing V3 + Timing V2.

The original 12-song reference totals are 11,786 characters, 5,920 units and 363 phrases. Stable has 507 predicted lines. CHECK and unchecked rates use actual output denominators, not fixed counts in segmentation experiments.

## Historical evidence example

| Variant | CER edits / chars | CHECK lines / predictions | CHECK % | Absolute CHECK change | CHECK pp change | Review units | Joint hits / units | Severe unchecked | Unchecked misses / units |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Stable | 1978/11786 | 158/507 | 31.1637 | 0 | 0 | 1635 | 4361/5920 | 18 | 877/4431 |
| endpoint | 1934/11786 | 161/507 | 31.7554 | +3 | +0.5917 | 1656 | 4355/5920 | 17 | 865/4393 |
| split_merge | 1944/11786 | 184/588 | 31.2925 | +26 | +0.1288 | 1704 | 4354/5920 | 19 | 841/4350 |

The split/merge rate is close to stable but adds 26 CHECK lines and 69 review units. Endpoint adds 3 CHECK lines and 21 review units. Both fail quality and absolute-burden safeguards.

| Variant | CHECK lines/song | CHECK lines/minute | Unique flagged duration | Paired uncertainty |
|---|---:|---|---|---|
| Stable | 13.1667 | N/A | N/A | N/A |
| endpoint | 13.4167 | N/A | N/A | N/A |
| split_merge | 15.3333 | N/A | N/A | N/A |

N/A means the approved historical aggregate records do not contain recording lengths, final flagged interval unions, paired recording-group rows or actual rewrite cross-tabs. Nothing has been imputed; missing workload evidence blocks future candidate review. Flagged interval duration would quantify exposed timeline, not measured editing time.

Exact non-regression and meaningful-gain gates were recomputed from integer counts and matched the unchanged production evaluator for every historical actual row. Branch-specific admissibility was preserved. Oracle-only results were excluded. No model/feature/private trace/raw source was opened and no new inference or training ran.

Receipt checks:
- `outputs/training-v4/phase3-validation-decision/run1/aggregate.json`: `2d16f9763f866445065bcc42cbbc68d27a6acc784101c0066d32aa1706e6f80f`
- `outputs/training-v4/phase2-boundary-predictor/run1/aggregate.json`: `716cbb96d3f682c67c17d3c68742c7817b2b8c0ee5a4c433b0da81dee7b6fdea`

See [scoring field dictionary](V43_SCORING.md) and [ADR 0032](adr/0032-v43-shared-exact-scoring.md).
