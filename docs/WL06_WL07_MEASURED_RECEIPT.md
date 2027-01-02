# WL06 / WL07 measured historical annotation receipt (#183, #186)

**Decision: registered baseline measurement completed; Phase C remains blocked
on diagnostic integrity, validation independence, and the outstanding workload
and resource gates.** This is not a new model, release candidate, improvement
claim, or release approval. It documents the one completed run, not an
instruction to repeat it. See the predeclared
[WL06 runner](WL06_BASELINE_RUNNER.md) and
[WL07 scoring protocol](WL07_SCORING_PROTOCOL.md).

## Receipt and scope

- Execution source: `26d5d514f5424f49908262b603532301ca459085`, independently
  pinned clean isolated checkout, with source/protocol checks before each
  registered attempt and post-run aggregate.
- Existing local aggregate (not checked into Git):
  schema `wl06-baseline-v1`; SHA-256
  `9ba9ca0d17534253092a7459d69dba6048a4b4d7cca33df361bf6619d7864398`.
  This receipt was derived from the verified aggregate only, without opening
  the underlying reference/prediction payloads or starting another inference.
- WL07 rules digest:
  `320e98363b2e4f3cb4549f1aef3e865326d94b1e7cf4749084675566a3389db7`.
- The approved WL02 subset is **5 historical train recordings in 5 families**,
  not all 107 historical timed-train entries and not all 108 verified train
  pairs. 102 WL02 candidate exclusions remain excluded. Each measured arm
  contains the same 159 annotation lines, 2,688 karaoke units (2,551 spoken,
  137 rests). Exact 12 validation / 12 frozen test membership is unchanged.
- Evidence class is `historical_train_annotation_only`, an in-development
  historical-annotation diagnostic, conservatively not a blind or independent
  evaluation. The registered WL03 model exposure category is **unknown** for
  all 5 recordings/families in each arm. The explicit in_sample,
  out_of_fold, independent and synthetic exposure strata have zero support,
  with their rates unavailable, not zero. Historical train membership does
  not itself prove exposure to the exact deployed model artifact.
- Zero fitting, zero frozen payload reads, zero media copies, no dataset
  expansion, no automatic transcription, no actual human feedback.
- Total job wall time reported by the completed process: 276.161 s.
  No retry, candidate run, changed scorer or data expansion in this review.

Public evidence is aggregate only. Private paths, recording identifiers,
line-level labels, lyrics, predictions and installed artifact receipts are
intentionally absent. Registered asset/plan receipts remain local.

## Serving seam and attempt reconciliation

WL06 pins the stable align.run / supplied-lyrics path, stable worker
normalization in auto mode with uncertain-reading review marking, track 0
of an already-admitted local mono WAV, CPU and tag=off, and the installed
Romaji V2 checkpoint. Features use a locally cached pinned Whisper base
snapshot (CPU int8, 4 CPU threads, local files only), Whisper Small
safetensors at pinned revision, local FFmpeg and declared installed optional
fusion binding/config receipts. The runner rejects asset or source-revision drift
and offline-cache absence rather than substituting providers or fetching
weights. Inference receives plain unsegmented supplied text and the audio
only, never reference boundary times, ASS annotation units or target
segmentation. No production upload/UI playback or end-to-end parity
assertion is made.

The first 2 admitted families are the predeclared branch-parity subset.
The remaining 3 follow only on correct effective branch and completed pilot
execution. The aggregate shows all 15 planned attempts were attempted,
with no timeout, cancellation, missing or failed execution. The registered
limit was 600 seconds per process, 15 attempts, at least 15 GiB free at
start/before each attempt and 64 MiB retained-output guard. Branch parity
checks effective installed path, not the equality of its output to the
Studio UI or ground-truth annotation.

| Condition | Planned | Attempted | Runner ok | Effective branch | WL07 valid | WL07 invalid | Integrity pass |
|---|---:|---:|---:|---|---:|---:|---:|
| Installed default | 5 | 5 | 5 | applied 5 | 2 | 3 | 2 |
| Fusion off | 5 | 5 | 5 | off 5 | 2 | 3 | 2 |
| Controlled missing enhancement | 5 | 5 | 5 | unavailable 5 | 2 | 3 | 2 |

A controlled missing-enhancement diagnostic uses the ordinary fallback
path with a nonexistent duration-asset input; no installed weights were
removed. It is a measured arm, not a failure of all inference. The two
controls give identical scoring aggregates but different wall times. This
does not prove their per-event outputs are identical. Severity:
**9 of 15 attempts are invalid for WL07 evaluation despite 15 completed
runner executions**. All those reference denominators remain visible.
No arm is an unsupported control, but the resource and integrity gates
are not met. This is an integrity blocker, not a reason to exclude the
three invalid recordings or rerun until the result looks better.

## WL07 exact reference/prediction conservation

WL07 uses forced monotonic exact NFC normalized text LCS, then unique
canonical character span/text/rest matching within matched lines. It rejects
invalid timestamp/structure output and preserves invalid raw prediction
counts. Repeated/ambiguous matches abstain; no oracle timing, row-index
alignment, or interpolation. All eligible references count, even for an
invalid entire recording. A reference match is not evidence of acoustic
truth, confirmed human correction or word recognition.

| Arm | Level | Reference | Raw predicted | Invalid predicted | Valid predicted | Matched | Unmatched reference | Extra valid prediction |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Default | Lines | 159 | 159 | 85 | 74 | 74 | 85 | 0 |
| Default | All units | 2688 | 2651 | 1632 | 1019 | 938 | 1750 | 81 |
| Default | Spoken | 2551 | 2582 | 1581 | 1001 | 927 | 1624 | 74 |
| Default | Rests | 137 | 69 | 51 | 18 | 11 | 126 | 7 |
| Fusion off | Lines | 159 | 159 | 85 | 74 | 74 | 85 | 0 |
| Fusion off | All units | 2688 | 2650 | 1634 | 1016 | 937 | 1751 | 79 |
| Fusion off | Spoken | 2551 | 2582 | 1581 | 1001 | 927 | 1624 | 74 |
| Fusion off | Rests | 137 | 68 | 53 | 15 | 10 | 127 | 5 |
| Missing enhancement | Lines | 159 | 159 | 85 | 74 | 74 | 85 | 0 |
| Missing enhancement | All units | 2688 | 2650 | 1634 | 1016 | 937 | 1751 | 79 |
| Missing enhancement | Spoken | 2551 | 2582 | 1581 | 1001 | 927 | 1624 | 74 |
| Missing enhancement | Rests | 137 | 68 | 53 | 15 | 10 | 127 | 5 |

All 12 rows satisfy reference = matched + unmatched; valid prediction =
matched + extra; raw prediction = valid + invalid. All matched-ambiguity
counts are 0. No invalid prediction is a match. The rest category is
included in all units but also reported separately; a derived output gap
is not acoustic rest proof.

## Count-weighted hits: full eligible reference denominators

Exact hit counts (not percentages) are below. Each reference item has a
separate start, end and same-item joint outcome. Thresholds use integer
centiseconds: inclusive +/-5 cs (50 ms), +/-10 cs (100 ms). The denominator
in every hit column is the reference count, not the matched count.
Unmatched/invalid/failed/missing references miss all thresholds.

| Arm | Level | Denominator | Start50 | End50 | Joint50 | Start100 | End100 | Joint100 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Default | Lines | 159 | 18 | 29 | 6 | 55 | 44 | 31 |
| Default | All units | 2688 | 556 | 560 | 421 | 865 | 843 | 790 |
| Default | Spoken | 2551 | 550 | 560 | 421 | 858 | 833 | 784 |
| Default | Rests | 137 | 6 | 0 | 0 | 7 | 10 | 6 |
| Fusion off | Lines | 159 | 16 | 29 | 4 | 47 | 41 | 24 |
| Fusion off | All units | 2688 | 557 | 569 | 406 | 834 | 817 | 738 |
| Fusion off | Spoken | 2551 | 552 | 568 | 406 | 828 | 808 | 733 |
| Fusion off | Rests | 137 | 5 | 1 | 0 | 6 | 9 | 5 |
| Missing enhancement | Lines | 159 | 16 | 29 | 4 | 47 | 41 | 24 |
| Missing enhancement | All units | 2688 | 557 | 569 | 406 | 834 | 817 | 738 |
| Missing enhancement | Spoken | 2551 | 552 | 568 | 406 | 828 | 808 | 733 |
| Missing enhancement | Rests | 137 | 5 | 1 | 0 | 6 | 9 | 5 |

The apparent advantage of the installed default over either control is
diagnostic (7 extra line joint100 hits, 52 extra all-unit joint100 hits,
one extra matched unit). This is **not** a causal improvement result or
model promotion evidence. It is not CER, which would be a different
recognition task.

| Arm | Level | Annotation match coverage | Joint100 / all reference | Joint100 / matched only (conditional; derived) |
|---|---|---:|---:|---:|
| Default | Lines | 74/159 = 46.54% | 31/159 = 19.50% | 31/74 = 41.89% |
| Default | All units | 938/2688 = 34.90% | 790/2688 = 29.39% | 790/938 = 84.22% |
| Default | Spoken | 927/2551 = 36.34% | 784/2551 = 30.73% | 784/927 = 84.57% |
| Default | Rests | 11/137 = 8.03% | 6/137 = 4.38% | 6/11 = 54.55% |
| Either control | Lines | 74/159 = 46.54% | 24/159 = 15.09% | 24/74 = 32.43% |
| Either control | All units | 937/2688 = 34.86% | 738/2688 = 27.46% | 738/937 = 78.76% |
| Either control | Spoken | 927/2551 = 36.34% | 733/2551 = 28.73% | 733/927 = 79.07% |
| Either control | Rests | 10/137 = 7.30% | 5/137 = 3.65% | 5/10 = 50.00% |

The conditional column deliberately illustrates why quoting 84.22%
karaoke accuracy would be misleading: it ignores 1,750 unmatched
references. The registered full-reference rate is 29.39%, not 84.22%.
Similarly conditional MAE excludes every unmatched reference.

## Matched-only endpoint errors

Units are milliseconds. MAE pools absolute start and end errors over
2 x matched endpoint support. Quantiles are linearly interpolated separate
start/end error distributions, not error bars or per-song statistics.
The exact support remains explicit, and bad unmatched recordings do not
enter these metrics.

| Arm | Level | Matched items / endpoints | Start q50 | End q50 | Start q90 | End q90 | Endpoint MAE |
|---|---|---:|---:|---:|---:|---:|---:|
| Default | Lines | 74 / 148 | 80 | 70 | 147 | 218 | 420.3378 |
| Default | All units | 938 / 1876 | 50 | 45 | 100 | 110 | 271.6151 |
| Default | Spoken | 927 / 1854 | 50 | 40 | 100 | 110 | 273.6354 |
| Default | Rests | 11 / 22 | 40 | 80 | 170 | 80 | 101.3636 |
| Either control | Lines | 74 / 148 | 85 | 80 | 190 | 389 | 444.9324 |
| Either control | All units | 937 / 1874 | 40 | 40 | 110 | 124 | 278.8314 |
| Either control | Spoken | 927 / 1854 | 40 | 40 | 110 | 130 | 280.3776 |
| Either control | Rests | 10 / 20 | 65 | 80 | 641 | 92 | 135.5000 |

## Equal-family aggregate (only exposure=unknown)

Family means are not count-weighted overall rates. Equal-family support
is 5 for line/all-unit/spoken hits and 4 for rest hits (one family has
no eligible rest reference). For family mean MAE only 2 families have
matched support for lines/all/spoken and 1 for rests. Every unsupported
exposure stratum has null rates. No per-family identifiers or traces are
published.

| Arm | Level | Start50 % | End50 % | Joint50 % | Start100 % | End100 % | Joint100 % | Family MAE ms (support) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Default | Lines | 10.9006 | 14.5652 | 3.4472 | 29.7826 | 22.4845 | 15.7143 | 363.5675 (2) |
| Default | All units | 22.1561 | 22.2042 | 17.1283 | 33.1196 | 32.2121 | 30.3113 | 249.5687 (2) |
| Default | Spoken | 22.4938 | 22.8198 | 17.4093 | 34.2970 | 33.2664 | 31.3751 | 253.5211 (2) |
| Default | Rests | 3.1250 | 0.0000 | 0.0000 | 3.6458 | 5.2083 | 3.1250 | 101.3636 (1) |
| Either control | Lines | 10.0311 | 14.5652 | 2.2981 | 26.3043 | 20.9006 | 12.6708 | 385.5862 (2) |
| Either control | All units | 22.1606 | 22.5243 | 16.5848 | 31.9752 | 31.2791 | 28.3999 | 256.6054 (2) |
| Either control | Spoken | 22.5520 | 23.1272 | 16.8279 | 33.1210 | 32.3018 | 29.3816 | 259.9683 (2) |
| Either control | Rests | 2.6042 | 0.5208 | 0.0000 | 3.1250 | 4.6875 | 2.6042 | 135.5000 (1) |

## Resource, review and integrity limitations

| Condition | Process-cold wall median (ns) | Process-cold wall p90 (ns) | Support |
|---|---:|---:|---:|
| Default | 29699356300 | 37433619800 | 5 |
| Fusion off | 12435228000 | 16103847600 | 5 |
| Missing enhancement | 11829259600 | 13485151600 | 5 |

These are measured process-cold direct seam durations only. Full
end-to-end upload/queue/render/cleanup, warm repetitions, resource
sampling, RTF, family resource comparisons and WL10 gate remain
unavailable. The aggregate does not provide CHECK burden, flag precision,
recall, missed unchecked errors, owner correction operations or actual
review time; WL09 must derive only permitted workload metrics from the
saved results, independently of the consented local inbox. Never infer
CHECK improvement from alignment hits. WL08 attribution and WL09
measurement should use saved result evidence, not new inference.

Normalized content/text order, valid timing structure and explicit
source constraints are the separate integrity gate. Only 2/5 recordings
pass in each arm. The text-only contract has no explicit user timing
anchors or rest constraints supplied at inference; annotation-derived rests
remain a separate offline evaluation category, not an input constraint.
The aggregate does not identify underlying invalidity reasons or split
integrity components; no unsupported cause is asserted. Even if matched
timing improves, three invalid recordings prevent integrity acceptance.
No acoustic onset truth, generalization, blind validation, recognition CER,
actual user effort or candidate release evidence is established.

## Verification and disposition

Existing synthetic test commands, not inference:
```powershell
python -B -m unittest tests.test_wl06_baseline tests.test_wl07_scoring -v
```
Executed on the exact pinned source in a separate local workspace
checkout: **14/14 passed** (5 WL06, 9 WL07). The aggregate SHA-256 was
recomputed; all 12 level rows conserved references, predictions and
invalid counts, every hit denominator equaled the reference total, and
all arms had the same admitted cohort. The original runner command and
preflight-only form are documented in WL06_BASELINE_RUNNER; no command
that starts inference was executed by this receipt task. Private
registered command/asset/attempt details remain local. PR head and
required CI are integration artifacts to attach on GitHub, not claimed
here before the checks actually run.

- **#183:** measured registered attempts and aggregate emitted; baseline
  receipt complete for this permitted historical subset. Review workload
  and complete resource gate remain unavailable in this receipt; wider
  acceptance and Phase C progression blocked pending explicit diagnostic
  integrity and separate saved-output-only analysis. Do not mark those
  gates passed or silently run another attempt.
- **#186:** scorer implemented, locked and applied to all saved arms;
  counts and exposure-labelled aggregate reconciled. Synthetic gold tests
  pass. The measured result is a failed integrity diagnostic, not a
  scorer failure; unsupported or invalid arms cannot pass release gates.
- Keep the stable installed model and original data unchanged. No new
  optimizer, fitting, frozen payload, media expansion, user-label
  collection, baseline rerun or public weight release is authorized by
  this receipt.
