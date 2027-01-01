# Issue #72 — Independent aggregate evidence audit

Scope: approved aggregate evidence, no replay, training, test access or production change.
Historical 52 actual rows / 12 oracle rows / 11 distinct five-metric vectors; four new endpoint attribution rows including shared B0; equal vectors do not imply identical predictions.
Combined actual row count 56; distinct exact vectors 14. No candidate eligible.

## Ledger and reproducibility

| Stage | Registered rows | Disposition | Attempts | Source files exact / normalized / unresolved | Input metadata directly rehashed / receipt-only |
|---|---:|---|---:|---|---|
| 61-evidence | 1 | complete | 1 | 5 / 0 / 0 | 1 / 1 |
| 63-scorer | 1 | complete | 1 | 7 / 0 / 0 | 2 / 0 |
| 64-control | 3 | complete | 1 | 28 / 0 / 0 | 6 / 115 |
| 64-expanded | 3 | complete | 1 | 28 / 0 / 0 | 6 / 115 |
| 65-coverage | 4 | blocked | 1 | 12 / 0 / 0 | 4 / 16 |
| 66-mapper | 1 | deferred | 0 | N/A | N/A |
| 67-control | 6 | deferred | 0 | N/A | N/A |
| 67-expanded | 6 | deferred | 0 | N/A | N/A |
| 68-endpoint | 4 | complete | 1 | 37 / 0 / 0 | 9 / 101 |
| 69-fixed-tails | 4 | complete | 1 | 4 / 0 / 0 | 2 / 1 |
| 70-guards | 2 | deferred | 0 | N/A | N/A |
| 71-EP-B4 | 3 | deferred | 0 | N/A | N/A |
| 71-EP-B5 | 3 | deferred | 0 | N/A | N/A |

Receipt-only is not independent verification of raw bytes; no private/raw/model/feature/test inputs were opened. Normalized reconstruction matches the recorded digest after line-ending conversion, not proof of archived exact bytes.
Historical #61 is retrospective, not a prospectively measured stage. #65 blocked after a schema KeyError; no usable aggregate persisted, in-memory access cannot be ruled out; no retry. #66/#67 and #70/#71 deferred without attempts; #73 pending.

## Actual endpoint comparison (not candidate selection)

| Policy | Edits/chars | CHECK/lines | Joint hits/units | Severe unchecked | Unchecked misses/units | Review units | Flagged interval union cs |
|---|---:|---:|---:|---:|---:|---:|---:|
| B0 | 1978/11786 | 158/507 | 4361/5920 | 18 | 877/4431 | 1635 | 49534 |
| B1 | 1934/11786 | 159/507 | 4356/5920 | 18 | 876/4423 | 1626 | 49626 |
| B2 | 1978/11786 | 159/507 | 4362/5920 | 18 | 874/4414 | 1652 | 50312 |
| B3 | 1934/11786 | 161/507 | 4355/5920 | 17 | 865/4393 | 1656 | 50870 |

Positive paired improvement means a favorable change. Pooled exact metrics were independently recalculated. Macro/group bootstrap/leave-one-group-out summaries are carried from approved #68 aggregate and checked against pooled metrics, not rerun on private song rows. Historical paired uncertainty unavailable.

| Policy / metric | Pooled improvement | Macro | Better/same/worse | Group-bootstrap 95% | LOO min/max |
|---|---:|---:|---|---|---|
| B1 / cer | 0.37332428304768367 | 0.4611807188344065 | 2/9/1 | [-0.01679021507864395, 1.184511383445306] | 0.00909587047480444 / 0.42089152477520564 |
| B1 / check_pct | -0.19723865877712032 | -0.22522522522522523 | 0/11/1 | [-0.6356269567094893, 0.0] | -0.22779043280182232 / 0.0 |
| B1 / joint100_pct | -0.08445945945945946 | -0.09924259288747295 | 1/6/5 | [-0.18077135654523716, 0.0] | -0.11320754716981132 / -0.05425935973955507 |
| B1 / unchecked_miss_pct | -0.013189910784668048 | -0.010403257541393323 | 2/6/4 | [-0.13979112446370526, 0.15148275703720063] | -0.0706547338671691 / 0.012676460368637527 |
| B1 / unique_flagged_duration_cs | -92.0 | -7.666666666666667 | 6/3/3 | [-904.0, 562.0] | -274.0 / 220.0 |
| B2 / cer | 0.0 | -0.0014800665750700937 | 1/10/1 | [-0.025895674685161997, 0.024915702949088882] | -0.009296272194849865 / 0.009160864785635764 |
| B2 / check_pct | -0.19723865877712032 | -0.1984126984126984 | 0/11/1 | [-0.6134969325153374, 0.0] | -0.22779043280182232 / 0.0 |
| B2 / joint100_pct | 0.016891891891891893 | 0.01599488163787588 | 1/11/0 | [0.0, 0.05185825410544512] | 0.0 / 0.01892863903085368 |
| B2 / unchecked_miss_pct | -0.008262420191718826 | 0.01591833817569921 | 1/10/1 | [-0.07364810429224251, 0.06298932798022085] | -0.029719331067653523 / 0.0249003984063745 |
| B2 / unique_flagged_duration_cs | -778.0 | -64.83333333333333 | 7/3/2 | [-2568.05, 210.0] | -836.0 / 94.0 |
| B3 / cer | 0.37332428304768367 | 0.4597006522593364 | 3/7/2 | [-0.024889026004985017, 1.1760853864366605] | 0.00909587047480444 / 0.42089152477520564 |
| B3 / check_pct | -0.591715976331361 | -0.5461869432457668 | 0/9/3 | [-1.1673720618017156, 0.0] | -0.6637168141592921 / -0.425531914893617 |
| B3 / joint100_pct | -0.10135135135135136 | -0.1101294316797046 | 0/7/5 | [-0.18076726680735794, -0.03298697014679202] | -0.1135718341851221 / -0.07234581298607343 |
| B3 / unchecked_miss_pct | 0.10195535325454423 | 0.1191734759120865 | 2/5/5 | [-0.15793320070553904, 0.480562705514946] | -0.06786340424620525 / 0.14232805947673635 |
| B3 / unique_flagged_duration_cs | -1336.0 | -111.33333333333333 | 6/1/5 | [-3508.3, 270.15] | -1520.0 / -444.0 |

## Oracle diagnostics and adverse timing tails

- control: generated/surviving context not actual outcome; surviving edits 393, sparse legal 475, eligible 482; even optimistic 474 misses target 454.
- expanded: generated/surviving context not actual outcome; surviving edits 390, sparse legal 475, eligible 482; even optimistic 474 misses target 453.
- B2 isolated end CER change: +0 edits; both guard-risk checks unsupported. Do not combine failed interventions.

| Fixed-pair policy / edge | Improved / unchanged / worsened | Gross gain / harm ms | Worsened while >500 / >1000 / >2000ms |
|---|---|---|---|
| B0 / end | 0/349/0 | 0/0 | 0/0/0 |
| B0 / start | 0/349/0 | 0/0 | 0/0/0 |
| B1 / end | 0/349/0 | 0/0 | 0/0/0 |
| B1 / start | 8/327/14 | 780/1100 | 5/4/3 |
| B2 / end | 70/235/44 | 9980/4280 | 25/24/13 |
| B2 / start | 0/349/0 | 0/0 | 0/0/0 |
| B3 / end | 70/235/44 | 9980/4280 | 25/24/13 |
| B3 / start | 13/321/15 | 1240/1180 | 7/6/3 |

Fixed B0 pair tails are not rematched results; each edge uses 349 fixed pairs. #69 auxiliary stratum bins differ from preregistration: IoU inclusivity, duration cuts (200/500/1000 ms instead of 500/1000/3000 ms), neighboring gap cuts (0/200/500 ms instead of overlap/touching/1–8/9–45/>45 cs). These strata are exploratory, not preregistered confirmation. No guard passed its observed support check.
- EP-B4: risk bin does not show net absolute harm.
- EP-B5: risk bin does not show net absolute harm.

## Decision limitations

12 repeated development songs, not independent generalization; ASR checkpoints fit training folds already, #43 fit 107 timed pairs, historical LOSO calibration not independent selection. Repeated development exposure invalidates independent generalization claims. Fixed matched oracle denominators cannot be extrapolated to whole songs. Missing #65 paired evidence blocks rewrite recovery conclusion. No eligible intervention to advance; #73 remains separate.
