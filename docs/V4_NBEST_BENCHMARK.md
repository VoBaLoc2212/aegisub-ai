# V4 bounded N-best validation benchmark (#39)

## Scope

This development-only experiment tests whether additional completed CTC
hypotheses or removing the all-greedy agreement shortcut increases
corrective coverage. It does not tune CHECK, change the held-out split,
train, deploy, or alter production decoding. The two existing #30 arms
remain ineligible; the production V3 + Timing V2 system is unchanged.
See [Phase 0 report](V4_PHASE0_DIAGNOSTIC_REPORT.md).

## Preregistered protocol

| Variant | Prefix beam width | Returned complete hypotheses (up to N) | Agreement |
|---|---:|---:|---|
| E0 | 5 | 1 | Existing exit |
| E1 | 5 | 1 | Bypass all-greedy agreement only |
| E2 | 5 | 3 | Existing exit |
| E3 | 5 | 5 | Existing exit |
| E4a | 10 | 5 | Existing exit |
| E4b | 10 | 10 | Existing exit |

E5 is omitted: an optional joint interaction has not been independently
preregistered, and no outcome-dependent configuration is selected.
Frame token top-k is fixed at 5, distinct from beam width (active
prefixes) and return N (distinct completed prefixes). The historical
length/insertion penalty 0.25, CTC blank/repeat rules and stable prefix
insertion/traversal order for equal scores are preserved. Each candidate
retains its original source attribution, including duplicates across
raw/foreground/mixed greedy and beam; incumbent fallback is always
available to the scorer. No other guard or filter changes.

Run from the repository workspace, sequentially on the same CUDA device:

~~~powershell
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_nbest_benchmark --arm control
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_nbest_benchmark --arm expanded
~~~

A ComputeLock protects each run. Both use fixed original 12 validation
songs, seed 931, four Torch CPU threads, one warm-up and three timed
repetitions. Preflight requires at least 4 GiB free CUDA memory. Maximum
allocated Torch GPU memory must be <=4 GiB; a candidate's median
end-to-end V4-stage time must be <=2 times E0 to be eligible for
recommendation. These limits are fixed before reading experiment results.
The protocol JSON records commit, source hashes, hardware, OS, Python,
Torch, CUDA, NumPy, policy and repetitions before inference. A failed or
interrupted run leaves its protocol record; an existing destination is
never overwritten. Keep partial output private; investigate drift rather
than deleting or rerunning without an explicit decision.

## Isolation and parity

The harness checks both #30 models, parent, receipts, immutable
historical locks and validation reports using the #38 verification.
It verifies exact Phase 0 aggregate **and private report hashes**, including
the existing matched IDs, source lineage and unchanged diagnostic oracle/
coverage code. Only the declared opt-in decoder/beam implementation
differs; all current code fingerprints are recorded and checked again
before output. No frozen-test path is exposed. Per-song baseline windows
and incumbent text must agree with Phase 0 for all live phrases. Exact
time-only *matched* identities, character counts, and incumbent edit
counts must agree with Phase 0 for all variants.

E0 is run and reconciled across the complete cohort before any alternative
is evaluated. The original whole-song baseline counts, all live trace
records (after stripping only new search/beam metadata) and original
selected design decisions must match. Required matched denominators and
E0 oracle counts:

| Metric | Control | Expanded |
|---|---:|---:|
| Live phrases (timing/search workload) | 507 | 507 |
| One-to-one matched phrases | 131 | 131 |
| Matched reference characters | 3,773 | 3,773 |
| Erroneous incumbents | 92 | 92 |
| Incumbent edits | 482 | 482 |
| Generated minimum edits | 377 | 377 |
| Surviving minimum edits | 400 | 397 |
| Generated and surviving corrective exact hits | 3 | 5 |

Use only the verified live windows and cached acoustic logits for
generation, existing proposal filters, and locked selected design
(mode none, Control radius 3 / Expanded radius 2). References and
annotated times are only for offline scoring/identity checks, never
passed to generation/ranking. Repeated identical inputs must produce
identical complete traces. No calibration or threshold selection is run.

## Measurement

Cache V4 full and per-live-window raw/foreground logits once per song
after one extraction warm-up. Measure three further extractions,
requiring exact array equality, and reuse the immutable CPU arrays across
all search settings. No waveform, raw hidden tensor, or model weights are
copied to output. Warm each song/policy once, then perform three timed
candidate generation/selection workloads. Synchronize CUDA before and
after the measurement components. All live phrases are timed; oracle
scoring is restricted to the fixed 131 matches. Report median/p95 and
sample count (three sums, each covering all 12 songs).

- **Beam-only**: CPU elapsed time only inside attempted prefix-beam calls,
  summed across the full cohort per repetition.
- **Proposal**: synchronized greedy preparation, beam, filters and
  trace instrumentation on cached logits; **design**: synchronized fixed
  design including timing refinement and feature calculation.
- **V4-stage end-to-end**: sum of same-repetition measured common
  V4 acoustic extraction, proposal and design components. Common
  extraction time is reused identically for every variant, not claimed
  as separate real execution for every variant. Excludes common V3
  baseline generation, feature I/O/loading, offline scoring and
  trace serialization; this is not total Studio or user-job latency.
- Report maximum measured Torch peak allocated bytes in timed components,
  separate from maximum *sampled* device-wide used bytes. The latter is
  not a continuously sampled driver-wide peak. Absolute runtime is
  descriptive, not a significance estimate.

Compare each variant to E0, and E3 to E2 / E4a to E3 / E4b to E4a
for isolated marginal changes. Report counts/denominators and oracle
CER, generated and surviving exact corrective recall, newly/lost exact
alternatives on erroneous incumbents, improved/unchanged/worsened
phrases and gross saved/lost/net edits. Per-song variation is summarized
by min/median/max/p95 and positive/negative songs without identities.
Count triggered, attempted, skipped beams by reason, invalid/recovered
guards, short lists, ties, distinct candidate contributions and source
duplicates over all live phrases. Also report actual applied changes,
harm to correct incumbents and correction precision (undefined if no
change). Extra V4-stage seconds per net surviving edit is undefined if
net edit savings are nonpositive; a net speedup can be negative seconds.

A candidate merits follow-up only if it improves corrective exact recall
or reduces generated edits, preserves measurable benefit after generation
filters, and stays within declared runtime/memory limits. Prefer smallest
useful setting; examine disagreements and regressions between arms.
Do not interpret oracle improvement as deployed recognition improvement,
or an action gap in mode none as evidence of defective ranking.

## Outputs

Exclusive destinations: `outputs/training-v4/phase1-nbest/control` and
`.../expanded`. `protocol.json` and `aggregate.json` are aggregate-only;
`private.json` and `private-phrases.csv` include local song/phrase IDs,
candidate traces, and per-song comparisons and must never be published.
The Markdown result report is written separately after authorized real
runs and must show every run, including negative outcomes. All model
checkpoints, original validation/Phase 0 files and serving code remain
unchanged. No actual data replay is part of the synthetic unit suite.

## Actual results

Both arms passed E0 parity and all preregistered configurations completed.
See [final benchmark report](V4_NBEST_BENCHMARK_REPORT.md). E2 is the
lowest-cost useful development setting; neither arm is promoted.
