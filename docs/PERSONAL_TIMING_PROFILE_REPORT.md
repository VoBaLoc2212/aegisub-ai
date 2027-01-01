# F11/CL10 synthetic evidence and handoff

Issue #106 / roadmap #96. No private data, real feedback, provider call,
optimizer fitting, model deployment or frozen-set access.

## Local verification

- 8/8 focused Node cases: neutral/disabled, strict schema/history ignored,
  minimum support and outlier robustness, incremental equality with clean
  recomputation, duplicate and superseding revisions, source replacement,
  withdrawal/reset, imported explicit style versus lyrical/unit edits,
  safety clamps/locks/overlap/CHECK/inversion, copy idempotence and marker.
- All Studio Node tests at this branch: 105/105, including With Lyrics and
  existing canonical/preview/editor regressions.
- Isolated Windows Chrome synthetic two-project fixture: 9/9 checks.
  Manual Editor Save causes no collection; explicit enable plus three
  separately selected examples remains neutral; duplicate confirmation stays
  at three. Six examples across two fixture projects activate -100/+200 ms
  medians. Apply/undo/export leave AI and saved revision byte-equivalent;
  the marked display copy cannot become a correction. Withdrawal to four
  restores neutral, reset removes the key, zero profile/feedback network
  requests and runtime exceptions.
- Tests establish synthetic behavior only, not model accuracy.

## Separate target fixture measurement

Five confirmed fixture examples from two synthetic profile groups
(including one +160/-160 cs outlier) produce median -10/+20 cs.
Evaluate four held-out synthetic rows, with target line-edge display
preferences stipulated separately and one CHECK held unchanged:

| Metric | A (unmodified) | B (profile proposal) |
|---|---:|---:|
| Median absolute display-edge deviation over all 8 edges | 100 ms | 0 ms |
| Manual edge adjustments to reach stipulated target | 6 | 0 |
| Exact requested preferences on evaluable rows | 0/3 | 3/3 |
| CHECK skipped and unchanged | 1 | 1 |
| Karaoke/rest-unit movement | 0 | 0 |

Separate safety cases exercise overlap (2 skipped), CHECK (1 skipped),
out-of-media (2 skipped), locked and inverted (1 each). Clamp cases
retain original source bytes and absolute unit clocks. These invented
targets establish only arithmetic correctness and a reproducible control
for KA08, not workload/quality on real songs.

## Reproduce

    node --test tests/studio_personal_profile.test.js
    node --test tests/studio_*.test.js
    node tests/studio_personal_profile_smoke.cjs

The last command runs a fresh loopback-only synthetic backend and isolated
Chrome profile inside the workspace worktree; no real project, media or
model is used. See [PERSONAL_TIMING_PROFILE.md](PERSONAL_TIMING_PROFILE.md)
and ADR0059. #137 can compare a synthetic candidate to this explicit
median control; actual fitting remains separately gated. Profile-only
exports must stay display-only through later ASS import/feedback changes.
