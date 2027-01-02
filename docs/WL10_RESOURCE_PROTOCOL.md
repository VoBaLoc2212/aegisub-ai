# WL10 resource protocol — #187 (protocol portion)

Status: **registered before WL06; actual measurement unavailable**. This
document, the pure accounting module `aegisub_ai.v2.wl10_resources` and
the [public aggregate schema](wl10-resource-v1.schema.json) establish the
resource contract for Roadmap #177. No actual audio, historical private
ASS/lyrics, frozen-test payload, weights, candidate, or owner feedback
was processed. No serving or model change.

Rules digest:
`241bf0da715a82872187354b97b2e6fa6af39f239fc7ed61c0f41d0f888f6e30`
(canonical compact sorted UTF-8 JSON from `digest(rules())`).

## Registration before measurement

- Pin an owner-authorized development population: opaque recording/track
  keys and positive integer decoded duration (nanoseconds). Keep the
  local manifest and any row-level telemetry inside the workspace. The
  split/exposure classifications from WL01/WL03 and reference separation
  from WL02 remain prerequisites and cannot be inferred from resource data.
- Pin hardware (GPU and CPU model, installed RAM), OS/build, software
  versions, execution device, precision, common parent/lineage and common
  inference settings, selected audio track and sample-clock condition,
  and each arm's distinct executable/model artifact receipt. The registry
  binds the ordered-independent population, environment and artifact
  receipts with a local digest; retain the original manifest digest in
  the run ledger before any result is inspected. Do not export private
  artifact identities in public aggregates.
- Compare identical track, device, precision and settings except the
  preregistered isolated candidate change. Never substitute another device,
  track or fallback for a missing matched arm. A controlled fusion-off or
  missing-enhancement diagnostic gets its own registration, not pooled
  into the installed default. Record effective serving path and failures
  in the WL06 ledger. Unknown actual hardware/clock/lineage blocks measured
  registration, not a license to infer values.
- Cold: two repetitions per track/arm, a fresh isolated worker/process
  with no loaded inference state before each attempt. Do not clear shared
  installed caches or OS page cache; label cold as process-cold, not
  machine-cold. Warm: one unscored warm-up per track/arm, then three scored
  repetitions with a retained worker and the same settings. Record
  warm-up outcome; failed warm-up is a failure and missing scored rows are
  explicit, not retried after observing results. Alternate baseline and
  candidate order by track/repetition (even pair baseline first, odd pair
  candidate first), record order locally, no overlapping benchmark runs.
- Before executing actual approved measurements, pin exact input subset,
  attempt and wall-time budget, disk free-space reserve and process/GPU
  memory limits in the local run ledger. Stop on resource overrun without
  retry-based selection. This synthetic protocol does not approve
  processing media or fitting, reserve a GPU, or establish a measured
  candidate. Budget specifics depend on the eligible WL06 cohort and
  owner scope.

## Clock and telemetry

Use monotonic perf-counter nanoseconds. Start before the upload/enqueue
boundary and stop when the result/error/cancellation and owned staging
cleanup are observable. For synthetic and actual paths record the separate
nonoverlapping upload, decoder, feature extraction, alignment and render
durations; queue, startup, worker IPC, cleanup and other overhead remain
in total wall time and are not silently allocated to a phase. Missing
instrumentation is null (not zero). Failed partial attempts can retain
the completed phase clocks; they are not successful timing samples.
`TrialClock` rejects overlapping/repeated phases and returns completed
durations even during a failure; caller-owned lifecycle instrumentation is
required at the actual implementation seam.

Pin the sampling interval (recommended 100 ms) before trials. Poll the
owned process tree for peak resident working set/RSS, reporting the sum of
live worker RSS at synchronized observations (shared pages may be counted
more than once; do not call this unique process memory). GPU framework
peak allocated and reserved bytes are process allocator metrics where
supported; reset counters only in the isolated benchmark process. Device
peak used bytes (for example NVML device-level sampled usage) are separate
from allocator data and include unrelated activity. Capture device baseline
and concurrent activity in private telemetry; invalidate uncontrolled
contention. Missing provider, counter or unsupported CPU GPU readings are
null, not zero. The pure aggregate records per-metric support counts, not
actual telemetry collection. A sampled peak is a lower bound; report
method and interval.

## Comparison, arithmetic and gate

The paired unit is (track, cold/warm mode, repetition). No duplicated,
unregistered or mismatched duration/environment/artifact row can enter an
arm. Every planned repetition has an outcome (ok, failed, timeout,
cancelled, invalid, or missing receipt). Report each arm's exact planned,
attempted and missing counts, terminal status counts, input duration
distribution and support. Median wall time, nearest-rank p90 (ceil(0.9*n)),
and real-time factor (wall/duration) are per mode on successful samples,
with counts. Phase and telemetry summaries keep their own observed denominators.
No values are imputed and no cross-device speed claim is permitted.

The single locked primary comparison is the maximum of the separate cold
and warm medians of the individually paired candidate-wall/base-wall ratios.
Each pair contributes once (same registered repetition count per track).
Use exact rational arithmetic: if both modes have every planned successful
pair, maximum ratio <= 5/4 (1.25) passes. Strictly greater fails, including
one tick above the threshold. A missing, failed, cancelled, timed-out, or
invalid attempt in either arm blocks the runtime gate as unavailable even
if observed successful pair ratios look favorable. Do not pool cold and
warm or use a ratio of pooled means/medians. Any other resource or quality
gate remains independently binding. Synthetic pass is mechanics only;
it cannot establish a measured resource recommendation.

## Disk and retention

The sampler accepts an explicit allowlist of owned run-relative files,
never enumerates the workspace or reads content. Before measurement the
caller must establish the complete owned run inventory contract (including
temporary files and cancellation outputs); unaccounted paths or incomplete
inventory block the measured storage gate outside the pure helper. Record
logical sum, known unique bytes by device/inode (hardlinks count once),
unknown-identity bytes separately, and regular file count, at pre-run,
temporary peak and after cleanup. Reject absolute/escape paths, duplicate
entries, symlinks/reparse ancestors and nonregular files. Missing explicitly
listed files count zero. Unknown identity or missing snapshots block storage
eligibility. Peak is sampled lower-bound; retain max observed snapshots and
event-based peak checks after major phase allocations. Per trial, known
retained unique growth must match a separately justified allowed retained
artifact count, not merely an unexplained residual. Require zero retained
raw media; cancelled/failed trials must also reconcile after cleanup. No
global cache or active project/model files are pruned, and this module never
deletes anything. Logical bytes and identity-deduplicated bytes are not
physical allocated bytes or a prediction of space reclaimed via deletion.

Synthetic fixture tests create temporary owned files and a hardlink,
simulate success/failure/cancellation, remove only the explicitly created
temporary/link files, and check identical before/after snapshots. This
is not a production cleanup or proof of real worker retention behavior.
No persistent media copy is created.

## Results and handoff

Synthetic tests cover 2 opaque tracks x 5 scored repetitions per arm (4
cold, 6 warm), exact threshold pass/fail, unequal duration pairing,
failure and missing/invalid rows, manifest/artifact pinning, unsupported
telemetry, raw retention, unexplained growth, hardlink counting, owned
cleanup and sequential phase receipt. Test command from a guarded isolated
worktree: `python -B -m unittest tests.test_wl10_resources -v`.

Real baseline and candidate counts, duration distribution, measured
runtime/peak/storage summaries, cleanup receipts and resource gate are
**unavailable** until WL06 and eligible candidates have actual approved
matched trials. The synthetic counts are not actual song counts, wall
performance or storage metrics. No recommendation or deployment follows
from this protocol. Hand WL06 the registry, phase-clock and per-arm
accounting contract, and finalize WL10 against those saved measurements
(or explicit blocked disposition) without repeated inference.
