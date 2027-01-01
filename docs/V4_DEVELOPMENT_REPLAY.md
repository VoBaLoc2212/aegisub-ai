# Phase 0 development-only diagnostic replay

Issue #38 binds the #30 control and expanded candidates with the published
SHA-256 receipts, checkpoint and lock identities from
[V4_CONTROLLED_COMPARISON.md](V4_CONTROLLED_COMPARISON.md). No new training,
test inference or deployment is part of this replay.

## Preconditions and commands

After P0.1–P0.4 source PRs merge, use the staged local CUDA runtime. The
operator must verify that Studio has no active jobs, local storage is
sufficient and the source checkout is known. Run the arms sequentially:

```powershell
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_diagnostics_replay --arm control
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_diagnostics_replay --arm expanded
```

The harness accepts only those two arms; it rejects an existing destination.
It verifies the historical model, feature receipt, V3 parent, lock and
validation bytes and the exact twelve validation identities before loading
inference features. It verifies current fixed source hashes against the
historical lock, except the original decoder and evaluator revisions which
are explicitly pinned and now contain P0 instrumentation. It separately
records current diagnostic module hashes. It never calls the historical
release gate or rewrites its lock. It rejects unexpected test artifacts.

## Replay protocol and parity

Replay the original V3 timing baseline from the verified lock and paired
validation features. Traced proposals use the same two mixed/foreground
views and local paired CTC phrase logits as the regular evaluator. Decode
the original eight configurations once per song while collecting the
trace. Replay the unchanged leave-one-song-out calibration and threshold
grid using those same evidence arrays. Require exact original baseline
counts (1,978 errors/11,786 characters and all other historical counts)
and parity across all 104 historical config/threshold candidates,
including selected CER, CHECK, joint accuracy and eligibility. This is
out-of-fold CHECK parity, not application of the full validation-fit
calibrator as if it were the historical out-of-fold score. If parity
fails, abort without publishing interpretation.

## Oracle and coverage

Reference time windows and normalized Romaji are derived from verified
ASS labels only for offline scoring. The decoder does not receive
reference text. Use the time-only positive-overlap bipartite components
from [V4_PHRASE_COVERAGE.md](V4_PHRASE_COVERAGE.md); only one-to-one
matched phrases contribute to the per-phrase four-stage oracle. Coverage
categories and unmatched predictions are counted separately. Do not
compare matched-subset edits directly with whole-song CER.

For every config report, the oracle includes identical incumbent,
generated-candidate (with incumbent fallback), surviving-candidate and
actual applied minima/edits as applicable. Filtering and design selection
loss and harmful edits are separate. Report per-song variation as counts
of songs with positive losses and min/median/max, not a statistical
significance claim.

For unresolved matched generated-oracle errors with a nonempty
reference, replay precisely the same proposal-search callback twice:
original live phrase bounds and reference bounds. It receives only the
live phrase ID and interval endpoints, not the reference ID or text.
The incumbent remains identical; score generated alternatives with the
incumbent fallback on both windows. Require the live-window oracle to
match the original trace before interpreting the paired result. Changing
reference bounds is an offline diagnostic, not an actual inference
improvement. Unmatched/split/merged/ambiguous windows are reported but
not assigned unsupported per-character segmentation errors.

## Outputs and decisions

Private outputs under `outputs/training-v4/phase0-diagnostic/<arm>/`:
- `aggregate.json`: provenance, runtime, parity, whole-song counts,
  eight config reports, coverage, paired boundary counts and selected-config
  decision inputs (losses and harm in matched subset).
- `private.json`: private trace hypotheses and per-song coverage, oracle
  and boundary rows, never commit or share outside local workspace.
- `private-phrases.csv`: private per-song/config matched phrase IDs and
  four-stage edit totals, no lyric text.

Reverify source, receipts and immutable artifact bytes after replay, before
writing the new outputs. Interpret both arms together: generated oracle
remaining error is a search/acoustic or boundary lead, not demonstrated
recoverable edits; filter loss and selection gap quantify observed
alternatives on the matched subset. A positive paired-boundary gain
suggests boundary sensitivity but may be offset by worsened pairs.
Coverage counts are not character edits. Recommend only supported Phase 1
or Phase 2 work or stop; no automatic test inference or model release.

Both real commands completed under Issue #38. See the [Phase 0 diagnostic report](V4_PHASE0_DIAGNOSTIC_REPORT.md) for aggregate outcomes, runtime and conditional experiment decision. The synthetic tests use only invented fixtures and mock source artifacts.
