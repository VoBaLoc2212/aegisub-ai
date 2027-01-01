# V4.1 boundary label and temporal sensitivity audit — Issue #42

Roadmap #33 · Phase 2.1 · 2027-01-01 · Audit only

## Executive summary

Both workstreams are complete. The verified training corpus supports a
boundary-label experiment: 3,147 of 3,161 staged lyric labels (99.56%)
are retained with 3,147 eligible starts/ends and 2,717 eligible gaps.
However, ASS display timing is not necessarily an acoustic vocal onset,
and the audit does not establish that every non-one-to-one live phrase
is a segmentation defect.

On the fixed Phase 0 validation windows, the conservative positive-overlap
graph reproduces 131/363 one-to-one references. A maximum-cardinality
one-to-one time-only assignment can pair 349/363 (96.14%), which demonstrates
substantial matching-method sensitivity. Yet split/merge relationships
persist at prespecified minimum-overlap thresholds and independently
matched end boundaries are weak at 50/100 ms. A separately authorized
small #43 controlled boundary-predictor experiment is justified, with
a clear annotation-proxy target and conservative baseline. #44 missing
vocal recovery remains deferred: only two references have strict zero
overlap and no independent evidence confirms missed vocals. No new
inference, acoustic fitting, test evaluation or production change occurred.

## 1. Scope and reproducibility

The audit uses only the authorized staged expanded corpus; no additional
media import or outside-directory scan. Workstream A verifies the approved
canonical lineage digest and original/expanded metadata identities and
holdout receipts, compares the V3 parent, and preflights actual **training**
ASS/WAV/label bytes. It does not reopen held-out source files or feature
caches. No test/validation event is used as a training label.

Workstream B uses only minimal private Phase 0 pre-refinement timing
windows, anonymous local IDs and available reference character counts.
Both arms' aggregate hashes and minimal window projections were verified
identical before sharing results. No reference/lyric text enters matching;
there is no new model inference. Original Phase 0 results remain immutable.

Commands (private fresh output directories):

```powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v4_boundary_labels --root outputs/data-expansion-v3/corpus --parent outputs/singing-v3/ctc.pt --out outputs/training-v4/phase2-boundary-audit/labels/run1
.\workspace.bat -- -m aegisub_ai.lyrics.v4_boundary_labels --root outputs/data-expansion-v3/corpus --parent outputs/singing-v3/ctc.pt --out outputs/training-v4/phase2-boundary-audit/labels/run1 --verify-repeat
.\workspace.bat -- -m aegisub_ai.lyrics.v4_boundary_sensitivity --split validation
```

The first actual A invocation stopped before output with a ValueError.
The cause was leading-zero numeric song IDs in 51 already hash-bound train
label rows (the existing parser treats equivalent integer IDs alike).
The narrow correction accepts only digit-only equivalent IDs within
these verified rows, without relaxing any pair/group/split or source-hash
guard. Actual rerun succeeded; streaming/recomputed canonical manifest
digest matched on repeat without writing a second persistent copy.
Workstream B completed independently, reproducing B0 exactly.

## 2. Workstream A — Training ASS label quality

| Corpus / event accounting | Count |
|---|---:|
| Verified train pairs / recording groups | 108 / 104 |
| Timing-supervised / recognition-only pairs | 107 / 1 |
| Pairs / groups with retained labels | 107 / 103 |
| Raw ASS events checked | 754,186 |
| Retained / excluded / quarantined events | 3,147 / 750,581 / 458 |
| Staged lyric labels | 3,161 |
| Retained / quarantined / unbound staged labels | 3,147 / 14 / 0 |
| Eligible start / end / gap labels | 3,147 / 3,147 / 2,717 |

All raw ASS events are accounted for once. Most are non-selected effect or
display tracks; exclusion is not evidence of corrupt data. Recognition-only
material contributes no timing supervision. All 107 timed pairs have retained
labels. Training label retention is 99.56% of staged lyric labels, not 99.56%
of all raw ASS events.

| Primary disposition reason | Events |
|---|---:|
| Verified lyric event | 3,147 |
| Non-selected event track | 740,396 |
| Recognition-only pair | 9,698 |
| Not in verified labels | 487 |
| Nonpositive event duration | 412 |
| Invalid text unit | 32 |
| Verified label differs from source | 11 |
| Missing karaoke tags | 3 |

The last four categories total 458 quarantined events. Verified staged
label binding is retained, quarantined or unbound separately from all raw
effect events. The 51 numeric-ID aliases are recorded, not silently changed
in the original source.

### Annotation conventions and usable timing

The retained labels preserve both event/display timing and first/last
timed text-unit timing, integer centiseconds (1 cs = 10 ms). Counts are
overlapping quality flags, not exclusive failure categories.

| Retained label flag | Count |
|---|---:|
| Clean karaoke tags | 3,146 |
| Display/tag duration exact / mismatch | 2,996 / 151 |
| Leading / trailing non-text duration | 501 / 240 |
| Internal non-text segment | 2,000 |
| Adjacent display overlap / touching | 5 / 678 |
| Rapid transition / sustained unit / rapid unit | 1,258 / 806 / 736 |
| Repeated lyric text | 972 |
| Long annotated pause | 503 |
| Intervening unretained lyric event blocking gap | 318 |

Five adjacent display overlaps do not imply overlapping lyric units;
the retained adjacent lyric overlap audit found no positive lyric overlap.
Gap eligibility excludes unsafe/intervening cases, retaining signed gaps
rather than silently clipping negative values.

| Timing distribution (cs) | Count | Median | P90 | P95 |
|---|---:|---:|---:|---:|
| Display event duration | 3,147 | 517 | 960 | 1,095 |
| Timed text duration | 3,147 | 510 | 950 | 1,085 |
| Display gap | 3,040 | 25 | 480 | 1,051 |
| Lyric gap | 3,040 | 27 | 497 | 1,065 |
| Positive lyric pause | 2,625 | 35 | 635 | 1,130 |
| Display-start to first text-unit offset | 3,147 | 0 | 12 | 19 |
| Leading non-text | 3,147 | 0 | 12 | 19 |
| Trailing non-text | 3,147 | 0 | 0 | 13 |

The offsets and non-text portions make explicit why a display event start
can differ from the intended sung phrase boundary, particularly for rapid
transitions or long pauses. **Acoustic onset accuracy is unavailable**
because no independent verified acoustic ground truth is available. Both
display and timed text-unit boundaries are annotation proxies.

### Determinism and private artifacts

The actual manifest contains all 754,186 event dispositions, approximately
611 MB, kept local. A repeat computation matched its canonical SHA-256
exactly without writing a second manifest. The hash and counts are
published; source rows, IDs, individual timings and text remain private.

Manifest SHA-256:
`965a94fbb3bd1a08247fefa9825a0bbe4c283665ec6f2849a58cbfc7a20da726`.
Training aggregate summary SHA-256:
`56d936ce933bd56083dbaa8757262cbbe72bb39e798a5dcc8f3484bd4f7d990a`.

## 3. Workstream B — Fixed validation timing sensitivity

Same original 12 validation songs, 363 reference phrases, 507 live
predictions. Both Phase 0 arms have identical minimal windows and known
character counts. Every graph variant preserves all qualifying edges and
uses identical connected-component categories; no candidate text or
oracle score affects matching.

| Variant | Matched | Uncovered | Split | Merged | Ambiguous | Qualifying edges | Predictions without qualifying edge |
|---|---:|---:|---:|---:|---:|---:|---:|
| B0 positive overlap | 131 | 2 | 92 | 21 | 117 | 573 | 10 |
| B1 min 20 ms | 134 | 2 | 98 | 21 | 108 | 568 | 10 |
| B2 min 50 ms | 141 | 2 | 105 | 21 | 94 | 560 | 10 |
| B3 min 100 ms | 150 | 2 | 107 | 21 | 83 | 554 | 10 |
| B4 IoU >=0.25 | 214 | 9 | 109 | 17 | 14 | 472 | 51 |
| B4 IoU >=0.50 | 260 | 103 | 0 | 0 | 0 | 260 | 247 |
| B4 IoU >=0.75 | 164 | 199 | 0 | 0 | 0 | 164 | 343 |

Every row reconciles to 363 references. All variants retain the original
two zero-overlap reference phrases and 10 zero-overlap predictions as
separate quantities. The stricter IoU thresholds drop seven/101/197
previously overlapping references respectively; these are **threshold
losses**, not new missed vocal phrases. Matched count can rise when edges
are discarded; this is not proof of improved segmentation.

B0 exactly reproduces the P0 values including 376 predictions outside
one-to-one matches and 3,773/11,786 matched reference characters (32.01%).
For other rules, the new matches include references without authorized
per-row character counts in the minimal Phase 0 input; complete character
coverage is N/A rather than inferred. Per-song anonymous aggregates,
category transitions, component sizes and duration sensitivity remain
in the local JSON/CSV artifacts.

### B5 temporal assignment (separate from graph categories)

Positive-overlap edges only; maximize matched cardinality, then total IoU,
then deterministic stable IDs, never lyric similarity.

| Assignment result | Count |
|---|---:|
| Matched reference/prediction pairs | 349/363 (96.14%) |
| Unmatched references / predictions | 14 / 158 |
| Unmatched with positive overlap refs / predictions | 12 / 148 |
| Zero-overlap refs / predictions | 2 / 10 |
| Median IoU / mean IoU | 0.7112 / 0.7074 |
| Minimum / P90 / P95 IoU | 0.1806 / 0.9820 / 0.9872 |

B5 assigns 116 of the 117 B0 ambiguous references, all 92 split references,
10 of 21 merged references, and all 131 already-matched references; this
does not mean that the original segmentation was correct. It shows that
the graph's conservative connected-component rule explains a large part
of the unmatched 1:1 diagnostic coverage. Reference duration bins are
strongly skewed: only three 201–500 ms references and 360 over 1,000 ms;
one of the three short references is assigned. Tiny short-phrase samples
are insufficient for generalization.

### Independently matched start/end boundaries

One-to-one per-song event matching over all 363 reference and 507
prediction endpoints, inclusive tolerance; maximize match count then
minimize absolute timing error. No lyric similarity, no new inference.

| Endpoint | Tolerance | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Start | 50 ms | 206 | 301 | 157 | 40.63% | 56.75% | 47.36% |
| Start | 100 ms | 271 | 236 | 92 | 53.45% | 74.66% | 62.30% |
| End | 50 ms | 87 | 420 | 276 | 17.16% | 23.97% | 20.00% |
| End | 100 ms | 152 | 355 | 211 | 29.98% | 41.87% | 34.94% |

Matched absolute errors (ms): start 50/100 ms tolerance median 20/30,
P90 50/70; end median 20/50, P90 50/90. These conditional matched errors
do not include missed endpoints, which remain in FP/FN denominators.
Endpoint quality is substantially weaker at ends even though B5 can pair
many intervals. Matching sensitivity and endpoint results support further
boundary research, not a production change or proof of acoustic error.

Sensitivity aggregate SHA-256:
`4da6708057a6efb1c9e9fc4694b21f9f46223e6e1de7fadcaa6867dabb4d56bb`.

## 4. Decision and limitations

**Recommend #43 under separate authorization.** The training-only labels
are sufficiently reconciled and reproducible for a small candidate
boundary-predictor benchmark, with explicit label proxies and
prespecified start/end/coverage metrics. Split/merge patterns persist at
minimum intersection rules and end-boundary F1 remains low even when
matching avoids graph ambiguity. Compare against fixed B0 and the
prespecified matching sensitivities; do not select a favorable overlap
rule after seeing candidate outcomes. Use the retained first/last
timed lyric-unit conventions and quantify display/tag discrepancies,
do not claim acoustic vocal onset accuracy or silently repair ASS.

**Defer #44** until distinct vocal omission evidence exists. Two strictly
uncovered reference windows and 14 B5 unassigned references are geometric
evidence only; most unassigned windows still have positive overlap.
Do not infer vocal omission from stricter thresholds.

Do not fit a model, change production timing, rerun model inference or open
the frozen test as part of this issue. Current V3 + Timing V2 remains
production. #39 is an independent search experiment; integration and any
subsequent training require owner decision. The audit preserves all prior
corpus receipts, locks and diagnostic artifacts.

## 5. Verification

- Workstream A actual train-only audit and deterministic repeat completed;
  15 focused synthetic unittest cases passed (including ID aliases and
  immutable repeat).
- Workstream B actual fixed-window audit and B0 parity completed; 10
  focused synthetic unittest cases passed (threshold equality, touching,
  1 cs bridges, ties, chain, matching and privacy/split guards).
- Combined full workspace tests and exact required CI are recorded in the
  implementation PR. No private manifest, raw event content, song IDs,
  media, or model weights committed. Only code, synthetic fixtures and
  aggregate English documentation.
- See [label dictionary](V4_BOUNDARY_LABELS.md),
  [sensitivity protocol](V4_BOUNDARY_SENSITIVITY.md), ADR 0024 and
  [Phase 0 report](V4_PHASE0_DIAGNOSTIC_REPORT.md).
