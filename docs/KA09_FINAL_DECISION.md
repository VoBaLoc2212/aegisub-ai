# KA09 — Final With Lyrics research disposition (#131)

**Decision: retain the existing stable With Lyrics path. No candidate promotion; no measured training or release.**

This report archives the protocol locked in PR #145 and the independent KA01–08 synthetic research receipts. It is not a new benchmark, an acoustic evaluation, or evidence that a real model has learned. The review base is `efc3b72124cfed206e0923f993cc2e2fb17adbae`. KA06 #136/PR #157 is **verified merged** at this base, exact head `d8be52f6f0e3edfb77fa9bf987f28b0670ade5de`: exact-head workflow 53159333180 has Windows, Ubuntu and ADR success; local integrated job 4f51a1aaf5f3495c86342216388a7943 succeeded. All KA01–08 integration receipts are complete, and #131 is ready to close after its own PR and required gates. Research dispositions remain unchanged.

## 1. Locked decision contract and comparative limits

The unchanged [KA09 regression protocol](KA09_REGRESSION_PROTOCOL.md) was registered before candidate work. Lock digest: `ac3cacbd94716b3dcc2af6571a0d3859668ea38c6175e98fbfc94ef80208932e`; entry point baseline commit `01be1810951e774a4e21bc06721c6ce9edd9d231`. Inclusive ±50/100 ms hit metrics are start/end/joint counts over immutable reference line or unit IDs. Unmatched references count as misses, extras are separate, and q50/q90 are matched absolute errors with support reported. CHECK uses valid predicted lines; review uses actual valid predicted units; unchecked misses use unflagged predicted units, not all units. Severe unchecked findings and invalid/fallback cases are retained. Positive duration, ordered locked boundaries, source text/rest identity, consent and family isolation, and source integrity are fail-closed.

A candidate must not regress any timing hit, quantile, paired recording-family joint100, CHECK count/rate, review, flagged duration, severe or unchecked measure; runtime <=110% of measured current, no additional fallback; independent old-skill receipts and actual current comparator required. A meaningful gain is joint hit +0.20 percentage points, CHECK minus 1 percentage point and at least one line, review minus 5% and at least one unit, or severe minus two lines. Missing evidence is not a pass. Synthetic/oracle cases cannot warrant production.

Each experiment uses its own frozen synthetic contract and one isolated intervention. Do not pool or rank them across different cohorts, use references to choose predictions, tune these cases, or combine candidates. The complete machine-readable archive is [ka09-final-synthetic-dispositions.json](../examples/feedback/ka09-final-synthetic-dispositions.json). Its validator checks archived receipt consistency, not independent GitHub attestation or new scoring. No source media, frozen test, private datasets, weights, or actual training were read or run for this final disposition.

## 2. Input and feedback foundation

KA01 #130 verified the real API/worker control wiring with mocked acoustic evidence, default fusion `[.75,1.6,4,0]`, disabled fusion, and unavailable enhancement. 36 jobs total (12/arm): per arm 7 valid jobs (9 lines/21 units), 1 invalid Japanese compound-pipe job (1 line/4 units; internal boundaries collapsed), 4 expected input rejects (empty pipe rest, mixed anchor, blank, too short), zero missing/ASR. All predictions including invalid: 10 lines/25 units per arm. Only the valid subset has perfect joint50/100 (9/9 lines and 21/21 units) and CHECK 1/9, review 2/21, severe 0, unchecked misses 0/19. Matched error quantiles and flagged duration not archived in the aggregate, not imputed. Three invalid cases across the three arms are a blocker: do not silently filter them into an actual comparator claim. Synthetic old-project reopen/export and fallback mocks do not substitute for measured old-skill parity. KA01 actual acoustic comparator remains unavailable.

KA02 #132 used the F5 gate on 34 synthetic submissions: 30 mapped lines, 58 units, 25 mapped families, 4 unattributed. Synthetic eligible examples/families: alignment 8/7, duration 6/5, sustain 3/2, pause 2/2, segmentation 2/2. Manifest digest `dbaa157f6a4a420a0f838a2461c079eb79aa3a247ebd1850c9ee7834b831d0e1`. No actual producer, real paired features, or fit admitted. Feedback cannot be turned into shared learning via history, draft, implicit activity, withdrawals, machine targets, or holdout.

## 3. Independent candidate ledger

Six research candidates: five **blocked**, one **deferred**, zero promoted.

| KA / issue | Primary synthetic result | Disposition and counterevidence |
|---|---|---|
| KA03 #134 | 4 supported recordings, 6 lines/12 units; no timing changes | Blocked: identical current/off/candidate; zero meaningful gain; weak fallback 1/4; real runtime and actual comparator absent. |
| KA04 #133 | 17 families, 18 lines/47 units; context improves joint50 29→41 | Blocked: held final error 150→210 ms; nasal/vowel tails worsen; pooled gain entirely patterned KA02, challenge joint50 unchanged; three abstentions. Keep current, not uniform. |
| KA05 #138 | 12 families, 12 lines/24 units; release improves joint100 18→22 | Blocked: one family worsens 50 pp; false-held mimic +100→+300 ms, nonheld error tail worsens; five abstentions. |
| KA06 #136 | 16 families/lines, 35 units; joint100 30→32, pause recall 11.1→44.4% | Blocked: CHECK 0→7, review 0→14, flagged 0→640 cs; one family −50 pp, new false positive; seven review advisories. Verified integration; research blocked. |
| KA07 #135 | 13 labeled segmentation lines; precision 69.23→100%, recall 100→88.89% | Deferred: changed unit IDs invalidate fixed-ID candidate comparison; 11 unmatched, 7 extras, 5 severely unchecked; one same-text wrong merge. A separate pre-outcome character-span contract and verified #126 pairing are prerequisite. |
| KA08 #137 | 4 disjoint eval families, 20 lines/44 units; residual 40→8→2 | Blocked: incremental personal candidate joint100 44→40 vs #106; unchecked misses 0→4, severe 0→2. Keep simpler #106; personal-only synthetic fit fixtures, no actual learning. |

### Timing hits and matched quantiles

Notation: `S/E/J` = start/end/joint hits; each triplet uses the stated immutable reference denominator. Quantiles are q50/q90 in ms, with matched support. All line/unit counts, unmatched/extras, subgroup harms, paired-family summaries and known supports are in the JSON archive. Perfect synthetic lines do not imply perfect timing on actual audio.

| KA / arm | line ref; hits50 /100 | unit ref; hits50 /100 | unit start q50/q90; end q50/q90 |
|---|---|---|---|
| 03 all three | 6; 4/4/3 / 6/6/6 | 12; 9/10/7 / 12/12/12 | 30/60; 20/56 (12) |
| 04 current | 18; 18/18/18 both | 47; 38/38/29 / 46/46/45 | 0/100; 0/100 (47) |
| 04 uniform | same | 47; 39/39/31 / 40/40/33 | 0/200; 0/200 (47) |
| 04 context | same | 47; 44/44/41 / 46/46/45 | 0/40; 0/40 (47) |
| 05 current | 12; 12/12/12 both | 24; 24/16/16 / 24/18/18 | 0/0; 0/160 (24) |
| 05 candidate | same | 24; 24/21/21 / 24/22/22 | 0/0; 0/54 (24) |
| 06 current and no-new-rest | 16; 16/16/16 both | 35; 35/29/29 / 35/30/30 | 0/0; 0/144 (35) |
| 06 candidate | same | 35; 35/31/31 / 35/32/32 | 0/0; 0/36 (35) |
| 07 current diagnostic | 15; 15/15/15 both | 31; 31/31/31 both | not archived (31) |
| 07 changed-ID diagnostic | same | 31; 20/20/20 both | not archived (20) |
| 08 none | 20; 4/4/4 / 20/20/20 | 44; 36/36/28 / 44/44/44 | 0/60; 0/60 (44) |
| 08 #106 control | 20; 20/20/20 both | 44; 36/36/28 / 44/44/44 | 0/60; 0/60 (44) |
| 08 personal table | same | 44; 42/42/40 / 42/42/40 | 0/0; 0/0 (44) |

KA07 reports 20/20 matched perfect, but locked denominator is 31 (20/31 hits). The diagnostic has 27 predicted units, 20 matched, 11 unmatched and 7 extras; other candidate cohorts have matched reference counts, no extras. Line q50/q90 where known: KA03 starts 30/70 and ends 20/60 (6), KA04–06 zero (18/12/16), KA07 not archived (15), KA08 none 100/100 and controls/table zero (20). No missing quantile is implicitly zero.

### Workload and unchecked safety

| KA / arm | CHECK / predicted lines | review / predicted units | flagged cs | severe | unchecked misses / unchecked predicted units |
|---|---:|---:|---:|---:|---:|
| 03 all | 1/6 | 2/12 | 68 | 0 | 0/10 |
| 04 current/context | 4/18 | 8/47 | 211 | 0 | 0/39 |
| 04 uniform | 4/18 | 8/47 | 211 | 6 | 12/39 |
| 05 current | 1/12 | 2/24 | 140 | 1 | 6/22 |
| 05 candidate | 1/12 | 2/24 | 140 | 0 | 2/22 |
| 06 current/no-new | 0/16 | 0/35 | 0 | 1 | 5/35 |
| 06 candidate | 7/16 | 14/35 | 640 | 0 | 1/21 |
| 07 current | 1/15 | 2/31 | unknown | 0 | 0/29 |
| 07 candidate | 1/15 | 1/27 | unknown | 5 | 6/26 |
| 08 none/#106 | 4/20 | 12/44 | 400 | 0 | 0/32 |
| 08 candidate | 4/20 | 12/44 | 400 | 2 | 4/32 |

The KA07 candidate has 31 reference units but 27 predicted units: joint100 remains 20/31, while review workload is 1/27 and unchecked misses are 6/26. This report-only correction preserves the locked protocol, archived counts and disposition.

KA06's unchecked numerator decreases with a changed denominator and increased workload, not evidence of safe improvement. Gap TP/FP/FN 1/1/8→4/2/5; absolute total duration error 140→112 cs. Existing explicit rests and adjacent onsets protected; adding novel lexical-rest IDs is not supported by the editor round trip. KA04 duration q50/q90 current 50/100, uniform 10/200, context 30/70 ms; context changed/unchanged/abstained 12/3/3; 108 k/kf checks. KA05 held q50/q90 160/188→20/28, nonheld 80/128→100/252 ms, 48 k/kf checks. KA08 personal-only synthetic examples 18 (12 unit/6 line), zero shared, 3 history/draft/AI excluded.

Paired-family joint100: KA04 17 same, KA05 5 better /6 same /1 worse, KA06 2/13/1, KA08 0/3/1. Worst family loss 50 pp KA05 and KA06; 400/11 pp KA08. KA07 has an invalid mapping, not a paired-family pass. Runtime: KA03 mock wall ranges 146–230/126–155/116–161 ms; KA08 fixture-declared 400/404/404 ms; neither is measured acoustic comparator runtime. No real runtime or independent old-skill pass is asserted for any candidate.

## 4. Traceable integration and test evidence

Required CI means the exact PR head's Windows, Ubuntu and ADR workflows, not a stale green result. The archive records full heads, merge commits and completion-comment IDs. All listed merged receipts had those three jobs successful when reviewed. PR #157's exact-head required CI, local integrated job, [issue completion](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/136#issuecomment-8284578652) and [PR completion](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/157#issuecomment-8284580067) are verified; local main/origin parity and /ready, /studio HTTP 200 were reported.

| Evidence | PR / merge | Exact CI run | Local receipt |
|---|---|---|---|
| KA09 protocol | [#145](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/145) / 99c4743 | [53146846063](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53146846063) | 43 focused; 101 Node, 617 Python (2 skips), 133 docs |
| KA01 | [#146](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/146) / 68a66e9 | [53147535917](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53147535917) | 11 Python/4 Node focused; 103 Node, 628 Python (2 skips), 135 docs |
| KA02 | [#149](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/149) / 0203f55 | [53150271887](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53150271887) | 12 focused; 119 Node, 688 Python (2 skips), 145 docs |
| KA03 | [#151](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/151) / 2c9cfcc | [53151768399](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53151768399) | 6 focused; 130 Node, 695 Python (2 skips), 149 docs |
| KA04 | [#152](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/152) / a4c8be6 | [53152516912](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53152516912) | 27 focused; 130 Node, 722 Python (2 skips), 151 docs |
| KA05 | [#153](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/153) / 4bc1e7e | [53153553105](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53153553105) | 9 focused, full integrated success; aggregate counts not archived in completion comment |
| KA06 | [#157](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/157) / efc3b72 | [53159333180](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53159333180) | 16 focused Python, 7 Chrome; retry: 3 successive 21/21 Chrome checks; integrated 149 Node, 769 Python (2 skips), 7 Chrome, 163 docs |
| KA07 | [#155](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/155) / 130fc51 | [53155357065](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53155357065) | 9 Python/18 Node/5 Chrome focused; 132 Node, 740 Python (2 skips), 155 docs |
| KA08 | [#158](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/158) / 1ac83f6 | [53158470146](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53158470146) | 9 Node/6 Python focused; existing 140 Node +9 separate, 753 Python (2 skips), 161 docs |

Source report files: [KA01](WITH_LYRICS_BASELINE.md), [KA02](KA02_UNIT_CORRECTIONS.md), [KA03](KA03_MONOTONIC_ALIGNMENT.md), [KA04](KA04_FIXED_DURATION.md), [KA05](KA05_SUSTAIN_RELEASE.md), [KA06](KA06_PAUSES_RESTS.md), [KA07](KA07_SEGMENTATION.md), [KA08](KA08_PERSONAL_UNIT_PROFILE.md). See exact tracked filenames and PRs for provenance. Final archive checks are lightweight; do not rerun experiments:
```text
python -m unittest discover -s tests -p test_ka09_final_disposition.py -v
python -m unittest discover -s tests -p test_ka09_protocol.py -v
```

## 5. Handoff and next decision

Retain Singing V3 + Timing V2 and the current stable With Lyrics fusion and fallback; no new serving, model fit, real acoustic evidence, release, or automatic promotion. #113 registry/rollback handoff may represent the negative research disposition and synthetic provenance only; #114 can proceed with separately approved product/local feedback safety, not learned quality claims. For any actual comparison, first fix the source contract failures with a separately approved task, independently verify eligible paired acoustic lineage and a fresh family-isolated comparison, secure owner permission, preflight workload/runtime and old-skill evidence, and keep the original 108 train pairs (104 groups), 12 validation and 12 frozen test untouched. Do not train or score the frozen test, extend the dataset without approved mappings, or reuse these synthetic examples to tune a candidate. This archive neither authorizes such a run nor claims a market-ready improvement.

The exact KA06 merge, CI, local integration and issue completion receipt are verified. The archive is complete; #131 may close after its own required checks and merge as **research disposition, retain stable**. Completing this roadmap is not permission to fit or deploy.
