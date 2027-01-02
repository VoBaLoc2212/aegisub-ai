# WL06 — Registered historical annotation-only baseline runner (#183)

**Status: implementation and synthetic tests only. No real inference, fitting,
or release has been executed by this change.**

Explicit owner permission is limited to the verified historical timed train
local reference and baseline. WL02 fixed 5 recordings/5 families, 159 lines,
2,688 units including 137 rests. The 102 exclusions remain in WL02 accounting.
WL03 metadata lock selects the first 2 admitted families for parity, then
the remaining 3. Each has exactly one default, fusion-off and controlled
missing-enhancement attempt; all 15 planned rows are accounted, with expansion
cancelled on any pilot branch mismatch/failure. No substitution or retries.

The runner checks private WL02 cohort and WL03 split receipts, the explicit
train-only owner scope and exact staged WAV SHA-256. It preregisters WL07
scoring references and protocol byte receipts before any attempt, including the prospectively versioned WL09 inbox effort extension; the baseline remains independent of capture. Each child
process receives only a local staged WAV path, its digest, unsegmented
target-blind plain lyric text and the condition, plus pinned installed asset
receipts. No reference timings, private label packet, or reference-derived
segmentation enter the stable aligner. Result files and detailed receipts
are ignored local outputs. Only aggregate counts may be published.

Use the stable worker normalization and uncertainty-review markings with
the actual align.run path, track 0 of admitted staged mono WAV, CPU, tag off.
This avoids copying media via the API upload. It is a direct stable seam,
not a full UI end-to-end latency or a new acoustic truth measurement. Base
encoder loading is restricted to the pinned cached local snapshot, Whisper
Small safetensors to the existing pinned revision, and FFmpeg to a local
workspace executable. The optional fusion binding digests must match the
installed declared versions. Offline environment required, no network
fallback; child socket connections disabled. Missing enhancement is simulated
only by passing a nonexistent duration asset path to the ordinary
apply_installed call, never by modifying model files or returning invented
scores. Validate effective default applied / off / unavailable branch per
condition; failures are counted, not silently dropped.

Limits: CPU condition, 600 s per process, fixed 15-attempt budget, minimum
15 GiB free at start and before every attempt, 64 MiB retained-output guard.
No concurrent inference jobs; parent must verify idle compute and resource
budget. Process-cold elapsed wall time is recorded for each attempted row.
No warm repetitions, full upload timings, RAM/GPU sampling or storage
release recommendation is claimed. Follow WL10 preregistered protocol
for complete resource measurement; missing evidence is unavailable, never
zero. No fit, independent exposure or generalization claim.

After all WL02/WL03/WL07–10 protocol prerequisites and runner tests
are integrated into a clean isolated worktree and the owner scope is
reconfirmed by parent, keep the data working directory at the primary
workspace root. Do not import the owner working branch. Explicitly set
the source path and exact verified commit, and verify Git HEAD/status
before invocation. For example, in PowerShell (replace the placeholders
with the verified clean worktree and its full commit SHA):

    $source = 'F:\aegisub-ai\outputs\roadmap177\<worktree>\worktree'
    $sha = '<40-character lowercase Git commit>'
    $bootstrap = "import runpy,sys; from pathlib import Path; source=Path(sys.argv.pop(1)).resolve(); sys.path.insert(0,str(source)); runpy.run_module('aegisub_ai.v2.wl06_baseline',run_name='__main__')"
    .\workspace.bat -- -I -B -c $bootstrap $source --source-root $source --source-sha $sha --owner-approved --out outputs/roadmap177/wl06/run-v1

The runner requires source to resolve below outputs/roadmap177, not
the primary workspace; Git worktree root, HEAD and clean status must
match before parent/each child inference and post-run aggregation.
The child bootstrap independently checks the isolated source before
importing, uses Python -I to exclude inherited PYTHONPATH and cwd, and
imports the same pinned source. Data/model paths stay relative to the
primary workspace; no checkout or owner branch changes are needed.

The flag records explicit permission and is not authority by itself.
Use a fresh exclusive output directory, review the aggregate and all
attempts before any separate candidate planning. Do not rerun based on
unfavorable timing. Score all references including failed/cancelled rows;
actual measurements remain pending.
A preflight-only command validates the registered reference schema,
local scope, asset hashes, offline cache and protocol imports without
starting inference, and prints only a readiness count:

    .\workspace.bat -- -I -B -c $bootstrap $source --source-root $source --source-sha $sha --owner-approved --preflight-only

It reads approved local receipts and staged WAV bytes for identity verification,
so run only under the same explicit scope. No new files or attempts.
