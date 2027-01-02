# WL10 resource receipt after approved WL06 baseline (#187)

**Decision: BLOCKED for a resource release recommendation.** Restricted process-
cold direct-seam baseline measured once. Full end-to-end, warm repetitions,
paired candidate runtime, peak telemetry and complete production cleanup receipts
are unavailable. Missing measurements are not zero. No rerun or model change.

## Evidence boundary

Inference source commit: 26d5d514f5424f49908262b603532301ca459085.
Registered aggregate schema wl06-baseline-v1, SHA-256:
9ba9ca0d17534253092a7459d69dba6048a4b4d7cca33df361bf6619d7864398.
The approved NEXORA job finished once at 04:12:10.873 to 04:16:47.034 UTC
2027-01-02, SUCCESS, exit 0, total elapsed 276.161 s (parent job, not
per-track latency). Five historical verified train recordings/families,
exposure unknown; no substitute or retry, no fitting, frozen payload reads,
or external media copies. Historical annotation-only, not unseen validation.
Only installed stable path and controlled diagnostic conditions were allowed,
not trained candidate arms.

Pinned source uses CPU, track 0 of staged mono WAV, tag off, offline cached
assets, Whisper Base int8 (4 CPU threads). Exact OS build, CPU model and
full-stack precision are unavailable in the registered aggregate.

## Process-cold direct-seam wall time

Monotonic perf-counter ns around source verification, child launch and
completion; request unlink is separate. Ordinary median; nearest-rank p90
ceil(0.9*n). Not machine-cold, not complete UI upload/enqueue-to-ready.
Separate phase clocks were not captured.

| Condition | Planned | Attempted | OK (branch) | Failed/timeout/cancelled | Median (s) | p90 (s) |
|---|---:|---:|---|---:|---:|---:|
| Installed default | 5 | 5 | 5 (applied) | 0/0/0 | 29.6993563 | 37.4336198 |
| Controlled fusion off | 5 | 5 | 5 (off) | 0/0/0 | 12.4352280 | 16.1038476 |
| Controlled enhancement unavailable | 5 | 5 | 5 (unavailable) | 0/0/0 | 11.8292596 | 13.4851516 |
| Eligible candidate | 0 | 0 | 0 | 0/0/0 | unavailable | unavailable |

15 planned, attempted and completed; zero missing. Same five recordings
per condition, not 15 distinct recordings. Success means expected branch and
runner completion, not timing correctness. Diagnostic arms are not release
candidates. Do not pool or use diagnostic median ratios to claim speed gains.

Input duration distribution and per-track real-time factor unavailable in
registered aggregate. Upload, decode, feature extraction, alignment and
rendering phase clocks unavailable. No GPU allocator/device data, no synced
process-tree sampling; NEXORA peak working set reported 0, invalid as a
measured peak, hence RAM unavailable. No cross-device claim.

Locked WL10 gate: max of cold and warm medians of individual matched
candidate/default wall ratios with all registered repetitions, <=1.25.
This single process-cold repetition/track does not satisfy two cold,
three warm and warm-up. No candidate pairs; gate unavailable/blocked.

## Storage and budget

Preflight free 37.6 GiB (15 GiB minimum), memory load 84.6%, timeout
600 s per child, 64 MiB retained-output guard. A metadata-only snapshot
of the isolated run directory after completion found 20 files,
1,064,709 logical bytes; 15 result JSONs, zero remaining input packets,
zero media-extension files and no subdirectories. Aggregate reports zero
media copies. This is a point-in-time owned-output inspection, not complete
shared-cache inventory or retained growth. Before/after unique bytes,
hardlink identity, temporary peak, retained growth and failure/cancellation
retention were not measured. No deletion/pruning performed.

Separate WL10 protocol synthetic hardlink/accounting/owned cleanup fixtures
passed 7/7 in isolation via workspace Python guard. Not a real production
cleanup trial; all actual attempts succeeded. No recommendation or
deployment follows from this partial receipt. Future separately authorized
candidate must satisfy complete paired resource and cleanup contract.
Only public code/aggregate checksums and totals are included here; private
receipts, row-level telemetry, recordings, lyric text and media stay local.
