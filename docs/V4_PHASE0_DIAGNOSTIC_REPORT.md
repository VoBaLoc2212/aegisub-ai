# Phase 0 diagnostic report — V4 decoder error budget

Roadmap #33 · Parent diagnostic #31 · Replay #38 · 2027-01-01

## Executive summary and recommendation

The two frozen #30 candidates were replayed successfully on the same
original 12 **validation** songs. Both reproduced all 104 historical
config/threshold results, including their original ineligible selections.
On the conservatively matched 131 reference phrases, 377 of the incumbent's
482 errors remain even with the best generated hypothesis and incumbent
fallback (78.22%). The current generator produces an exact alternative for
only 3 of 92 erroneous matched phrases with Control100 and 5 of 92 with
Expanded108. This supports a bounded N-best search/early-agreement ablation
(#39), not another arbitrary training run or relaxed CHECK threshold.
The large non-one-to-one coverage fraction also justifies a boundary-label
audit (#42), without claiming that every split/overlap is a segmentation
defect. No new model is eligible or deployed. P1–P3 require a separate owner
decision.

## 1. Scope, provenance and execution

Software work completed in four prerequisite PRs: #48 (accurate V4
operation counters/ADR 0017), #49 (opt-in private trace/ADR 0018),
#50 (fixed matched-reference oracle/ADR 0019), #51 (temporal coverage and
paired window diagnostics/ADR 0020). All passed required Windows, Ubuntu
and ADR/privacy CI. Local main through #37 was fast-forwarded to
`160b8b919484556c568816b9db24613e2088ed9c`.

The dedicated #38 harness (ADR 0021) verified the original candidate model,
V3 parent, lock and validation artifact hashes, legacy/expanded feature
receipts and exact 12 validation identities both before and after each run.
The prior validation locks retain their historical decoder/evaluator
fingerprints; only the approved instrumentation differs, with current source
hashes separately recorded. No historical artifacts were rewritten.

On local RTX 3070, after confirming idle Studio, 5,252 MiB free device
memory and 42.4 GB free disk, ran sequentially:

```powershell
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_diagnostics_replay --arm control
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_diagnostics_replay --arm expanded
```

| Outcome | Control100 | Expanded108 |
|---|---:|---:|
| Actual validation songs | 12 | 12 |
| Historical configs/thresholds exactly reconciled | 104/104 | 104/104 |
| Selected config / threshold | 2 / 0.32 | 1 / 0.32 |
| Replay wall seconds (harness) | 80.70 | 83.84 |
| Historical lock eligible | no | no |
| Test scored / production changed | no / no | no / no |

The complete sequential Workboard job took 174 seconds. The historical
baseline matched exactly: **1,978/11,786 character errors**, 158/507 CHECK,
4,361/5,920 joint hits, 18 severe unchecked, 877/4,431 unchecked misses.
All original candidates' counts, metrics, gates, eligibility, aspirations
and out-of-fold threshold scoring matched the frozen reports.
No held-out test evaluation or training was performed.

## 2. Whole-song validation parity

| Measure | Original V3 baseline | Control100 selected | Expanded108 selected |
|---|---:|---:|---:|
| CER (errors / chars) | 16.7826% (1978/11786) | 16.7826% | 16.7826% |
| CHECK | 31.1637% (158/507) | 31.1637% (158/507) | 30.7692% (156/507) |
| Joint text+onset <=100 ms | 73.6655% (4361/5920) | 73.7162% (4364/5920) | 73.6824% (4362/5920) |
| Severe unchecked lines | 18 | 17 | 17 |
| Unchecked miss rate | 19.7924% (877/4431) | 19.6368% (865/4405) | 19.6881% (871/4424) |
| Selected correction mode | baseline | none | none |
| V4 rewrites / timing moves | not applicable | 0 / 405 | 0 / 399 |

The original non-regression measures pass but meaningful-gain gate fails
for both. These are validation figures, not historical regression-test
results. They do not establish release eligibility.

## 3. P0.1: measured V4 operation counts

Separate V4 rewrite and movement counters measure operations per song/config,
before CHECK threshold variants; the legacy counter is preserved. A rewrite
can be neutral, beneficial or harmful and is not a correctness metric.

| Config | Mode / radius | Control corrected / moved | Expanded corrected / moved |
|---:|---|---:|---:|
| 0 | none / 0 | 0 / 0 | 0 / 0 |
| 1 | none / 2 | 0 / 405 | 0 / 399 |
| 2 | none / 3 | 0 / 405 | 0 / 403 |
| 3 | sparse / 2 | 16 / 403 | 12 / 399 |
| 4 | sparse / 2 | 8 / 404 | 5 / 399 |
| 5 | sparse / 0 | 19 / 0 | 19 / 0 |
| 6 | aligned / 2 | 0 / 405 | 0 / 399 |
| 7 | aligned / 0 | 0 / 0 | 0 / 0 |

For example, config 4 changed whole-song errors to 1,965 (Control) and
1,977 (Expanded) with eight and five actual rewrite operations,
respectively, while the original legacy corrected counter stayed zero.
This is the previously observed reporting bug, not a change in CER.
No configuration became eligible. Selected configurations perform zero
rewrites.

## 4. P0.3: identical matched-phrase error budget

Temporal matching is fixed before reading any candidate text. Exactly 131
of 363 reference phrases are conservatively one-to-one matched, comprising
3,773 of 11,786 whole-song reference characters (32.01%). These are not the
whole-song denominators and cannot be extrapolated. The same 131 matches
and 3,773 characters are used throughout both arms.

| Metric, selected design | Control | Expanded |
|---|---:|---:|
| Incumbent edits / chars | 482/3773 (12.775%) | 482/3773 (12.775%) |
| Generated oracle (incumbent fallback) | 377/3773 (9.992%) | 377/3773 (9.992%) |
| Surviving oracle (incumbent fallback) | 400/3773 (10.602%) | 397/3773 (10.522%) |
| Applied edits | 482/3773 (12.775%) | 482/3773 (12.775%) |
| Generation-filter loss | 23 (0.610 pp) | 20 (0.530 pp) |
| Design selection gap | 82 (2.173 pp) | 85 (2.253 pp) |
| Incumbent / generated-oracle / surviving-oracle / applied exactly correct | 39/42/42/39 | 39/44/44/39 |
| Erroneous incumbent phrases | 92 | 92 |
| Exact generated alternative on erroneous incumbent | 3/92 (3.261%) | 5/92 (5.435%) |
| Exact surviving alternative on erroneous incumbent | 3/92 | 5/92 |
| Unique generated / surviving candidates | 338 / 257 | 346 / 262 |
| Rejected by generation filters | 81 | 84 |
| Skipped-search events | 23 | 25 |
| Selected design applied / skipped surviving candidates | 0 / 257 | 0 / 262 |
| Actual changed / harmful matched phrases | 0 / 0 | 0 / 0 |
| Correction precision (selected) | unavailable (0/0) | unavailable (0/0) |
| Correct incumbent harm (selected) | 0/39 | 0/39 |

The error budget reconciles exactly: Control 377 + 23 + 82 = 482;
Expanded 377 + 20 + 85 = 482. Generation oracle leaves 78.22% of incumbent
edits unresolved; the best observable generated alternatives could remove
105 edits, not all 482. Expansion preserves the same best edit total but
generates two additional exact erroneous-phrase alternatives and loses
three fewer edits to proposal filters. The exact alternatives on erroneous
incumbents all survive generation filtering. These are **oracle** gains,
not demonstrated applied improvements.

First generation rejection event counts in the matched subset:

| Reason | Control | Expanded |
|---|---:|---:|
| Length ratio | 28 | 29 |
| Edit distance | 17 | 18 |
| Paired-view delta | 16 | 15 |
| Same as incumbent (dedup/rejection) | 20 | 22 |
| Total | 81 | 84 |

The agreement shortcut produces 10 and 11 beam-skip events respectively;
three events per arm skip beam because mixed matches the unflagged
incumbent, and 10/11 candidate-scoring agreement skips. These are events,
not unique phrases. Some “exact candidate” hits are the already-correct
incumbent; the erroneous-incumbent recall above is the relevant corrective
coverage measure.

The selected mode=none deliberately does not evaluate surviving alternatives
for correction, so the 82/85 gap is a **design/action gap**, not proof of
pure ranking failure. Across original sparse and aligned configurations,
Control applied no corrections on the matched subset; Expanded applied one
matched correction in config 5 with unchanged per-phrase edit distance
(neutral). Many counted whole-song rewrites occur outside the one-to-one
subset. Therefore zero harm in the selected matched subset does not prove
whole-song rewrite safety. All historical full-pipeline gates still reject
the candidates.

Across songs, generated residual edits are positive in 12/12 songs
for both arms (median 21.5 and 20; ranges 7–93 and 7–91). Filter losses
occur in 4/12 and 3/12 songs; design gaps in 11/12 for both. These are
descriptive counts, not a significance test.

## 5. P0.4: coverage and paired boundary diagnostic

Both arms have the same 507 predicted live phrases and 363 reference
phrases (generation starts from the same stable baseline). Half-open
positive temporal overlaps classify connected bipartite components
conservatively:

| Reference category | Count | Share |
|---|---:|---:|
| One-to-one | 131 | 36.09% |
| Uncovered | 2 | 0.55% |
| Split (one ref, multiple predictions) | 92 | 25.34% |
| Merged (multiple refs, one prediction) | 21 | 5.79% |
| Ambiguous many-to-many | 117 | 32.23% |
| Total | 363 | 100% |

There are 10 zero-overlap predictions and 497 predictions with overlap.
The 232 non-one-to-one references are excluded from matched oracle CER,
not automatically counted as recognition errors or definitively erroneous
segmentation. Strict positive-overlap edges may connect merely slight
cross-boundary overlaps; this motivates audit of temporal matching and
annotation conventions, not aggressive boundary changes.

For unresolved matched generation misses only, replayed identical
candidate search twice with unchanged incumbent: live bounds vs annotated
reference bounds offline. Live oracle edits exactly reconciled with #36.

| Paired window diagnostic | Control | Expanded |
|---|---:|---:|
| Unresolved pairs / reference chars | 89 / 2670 | 87 / 2633 |
| Live generated oracle edits | 377 (14.120%) | 377 (14.318%) |
| Reference-window oracle edits | 364 (13.633%) | 364 (13.825%) |
| Net edit gain | 13 | 13 |
| Improved / unchanged / worsened pairs | 6 / 81 / 2 | 7 / 79 / 1 |
| Exact recovered / lost | 1 / 0 | 1 / 0 |
| Songs with positive / negative net gain | 5 / 0 | 4 / 0 |

The extra 13 recoverable edits are a modest window-sensitivity signal on
the restricted unresolved one-to-one subset. The paired sets differ
slightly in size, and none of these uses reference information in normal
inference. They are not equivalent to a production segmentation gain.

## 6. Prioritized decision for the next separately authorized phase

| Issue | Recommendation | Evidence / dependency |
|---|---|---|
| #39 N-best search | **Proceed first, bounded diagnostic** | Exact corrective coverage only 3/92 and 5/92; 377/482 remain before filters; agreement skips. Isolate search vs acoustic limits at fixed features/decoder. |
| #42 Boundary label audit | **Proceed as independent audit** | 232/363 not matched one-to-one; conservative overlap ambiguity and only two uncovered refs; audit true label/segmentation conventions before a predictor. |
| #40 Filter ablation | **Defer pending #39** | 23/20 partial edit loss and no exact erroneous-incumbent alternatives lost; reassess one-variable filter changes after richer candidates. |
| #41 Ranking/safe abstention | **Defer pending #39/#40** | 82/85 action gap under mode=none, but forced matched corrections yield no improvement; not causal proof of rank error. Require useful survivors and safety evidence. |
| #43 Boundary predictor | **Conditional after #42** | Ref-window gain 13 edits in each arm; need audited label/boundary baseline and robust matching before fitting. |
| #44 Missing phrase recovery | **Defer unless #42 confirms omissions** | Only two strictly uncovered refs; 10 unmatched predictions, avoid false insertions/duplicates. |
| #45–#46 Larger corpus/train | **Defer** | Acoustic versus search capacity unresolved; 100/108 matched-budget run had no whole-song gain. No evidence yet justifies extra sources or a new training budget. |
| #47 Final validation decision | **Not started** | Later consolidate completed/explicitly deferred evidence; separate owner decision, no frozen test inference/deployment in P0. |

No recommendation changes legacy release quality gates, production serving,
or existing weights. The data support a search coverage experiment and
boundary audit, not a guaranteed improvement. Do not tune or open the original
12-song frozen regression set. After P0 the AgentLoop stops awaiting owner.

## 7. Verification and artifacts

- Combined full local suite: 327 Python (325 passed, 2 expected Windows
  symlink-permission skips), 29/29 Node. A missing pytest dependency was
  detected in initial integration; all 21 oracle cases were converted to
  repository-standard unittest and verified on the actual workspace runner.
- Focused synthetic suites: #34 4, #35 10 new plus 11 existing, #36 21,
  #37 10, #38 6. Required CI and ADR recorded in respective PRs.
- Actual private outputs per arm: aggregate JSON, private JSON trace and
  private phrase CSV (12 songs, eight designs). No raw audio, lyric text,
  song identifiers, or checkpoint bytes in Git.
- No test artifacts were generated for either original candidate and both
  aggregate reports record `test_scored=false`, `production_changed=false`.
- Aggregate JSON SHA-256 (private file; only hash published):
  - Control: `d72b36d242d6a12e2ee5c5c076c0d9dda6fa11474f8dbf7c8bc86d165bc66f67`
  - Expanded: `598c27b89b19259f307d0524b62f54465f36c96b0707b404dd81b7e320e8f1bc`
- Sources and protocol: [controlled comparison](V4_CONTROLLED_COMPARISON.md),
  [replay harness](V4_DEVELOPMENT_REPLAY.md), [trace](V4_DECODER_TRACE.md),
  [oracle](V4_DECODER_ORACLE.md), [coverage](V4_PHRASE_COVERAGE.md).
