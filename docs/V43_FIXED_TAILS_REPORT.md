# Issue #69 — Fixed-pair endpoint tails and rematching sensitivity

Original B5 fixed cohort: 349/363 assignments, 14 unmatched references, two zero-overlap references. All historical B0/B3 rematched quantiles and event tolerance summaries and all #68 rematched outputs reconciled independently. A fixed pair is preserved through its baseline prediction identity; no text matching.

## Fixed and rematched error distributions (milliseconds)

| Variant / endpoint | Fixed measured / expected | Fixed signed mean / median / p90 / p95 | Fixed abs mean / median / p90 / p95 | Rematched abs mean / median / p90 / p95 | Worsened fixed |
|---|---:|---:|---:|---:|---:|
| B0 start | 349/349 | 619.23 / 30.00 / 2750.00 / 3570.00 | 880.77 / 60.00 / 3030.00 / 3590.00 | 880.77 / 60.00 / 3030.00 / 3590.00 | 0 |
| B0 end | 349/349 | -730.49 / -100.00 / 200.00 / 1590.00 | 1094.61 / 220.00 / 3200.00 / 4690.00 | 1094.61 / 220.00 / 3200.00 / 4690.00 | 0 |
| B1 start | 349/349 | 618.42 / 30.00 / 2750.00 / 3570.00 | 881.69 / 60.00 / 3030.00 / 3610.00 | 881.69 / 60.00 / 3030.00 / 3610.00 | 14 |
| B1 end | 349/349 | -730.49 / -100.00 / 200.00 / 1590.00 | 1094.61 / 220.00 / 3200.00 / 4690.00 | 1094.61 / 220.00 / 3200.00 / 4690.00 | 0 |
| B2 start | 349/349 | 619.23 / 30.00 / 2750.00 / 3570.00 | 880.77 / 60.00 / 3030.00 / 3590.00 | 871.98 / 60.00 / 2930.00 / 3590.00 | 0 |
| B2 end | 349/349 | -722.58 / -90.00 / 160.00 / 1590.00 | 1078.28 / 170.00 / 3200.00 / 4670.00 | 1081.35 / 170.00 / 3360.00 / 4670.00 | 44 |
| B3 start | 349/349 | 616.59 / 30.00 / 2750.00 / 3570.00 | 880.60 / 60.00 / 3030.00 / 3610.00 | 871.81 / 60.00 / 2870.00 / 3610.00 | 15 |
| B3 end | 349/349 | -722.58 / -90.00 / 160.00 / 1590.00 | 1078.28 / 170.00 / 3200.00 / 4670.00 | 1081.35 / 170.00 / 3360.00 / 4670.00 | 44 |

Signed error = prediction minus annotation. Positive absolute delta means worse. Fixed baseline distributions are also computed on each measured subset; no untrackable pair is imputed. P90/P95 use historical nearest rank. Rematched rows may compare different pairs.

| Variant / endpoint | Fixed abs >500 / >1000 / >2000 ms | Rematched abs >500 / >1000 / >2000 ms | Improved / same / worsened | Net absolute delta ms | Matched annotation crossings | Foreign annotation crossings |
|---|---:|---:|---:|---:|---:|---:|
| B0 start | 109 / 103 / 75 | 109 / 103 / 75 | 0 / 349 / 0 | 0 | 0 | 0 |
| B0 end | 147 / 122 / 76 | 147 / 122 / 76 | 0 / 349 / 0 | 0 | 0 | 0 |
| B1 start | 109 / 103 / 75 | 109 / 103 / 75 | 8 / 327 / 14 | 320 | 3 | 1 |
| B1 end | 147 / 122 / 76 | 147 / 122 / 76 | 0 / 349 / 0 | 0 | 0 | 0 |
| B2 start | 109 / 103 / 75 | 108 / 102 / 74 | 0 / 349 / 0 | 0 | 0 | 0 |
| B2 end | 141 / 121 / 76 | 141 / 121 / 76 | 70 / 235 / 44 | -5700 | 23 | 6 |
| B3 start | 109 / 103 / 75 | 108 / 102 / 74 | 13 / 321 / 15 | -60 | 4 | 2 |
| B3 end | 141 / 121 / 76 | 141 / 121 / 76 | 70 / 235 / 44 | -5700 | 23 | 6 |

## Independent event tolerance and assignment churn

| Variant | Start ±50 ms TP/FP/FN; P/R/F1 | Start ±100 ms TP/FP/FN; P/R/F1 | End ±50 ms TP/FP/FN; P/R/F1 | End ±100 ms TP/FP/FN; P/R/F1 | B5 assigned | Same pair / switched / lost / gained / untrackable rematched |
|---|---:|---:|---:|---:|---:|---:|
| B0 | 206/301/157; 0.4063/0.5675/0.4736 | 271/236/92; 0.5345/0.7466/0.6230 | 87/420/276; 0.1716/0.2397/0.2000 | 152/355/211; 0.2998/0.4187/0.3494 | 349 | 349 / 0 / 0 / 0 / 0 |
| B1 | 209/298/154; 0.4122/0.5758/0.4805 | 271/236/92; 0.5345/0.7466/0.6230 | 87/420/276; 0.1716/0.2397/0.2000 | 152/355/211; 0.2998/0.4187/0.3494 | 349 | 349 / 0 / 0 / 0 / 0 |
| B2 | 206/301/157; 0.4063/0.5675/0.4736 | 271/236/92; 0.5345/0.7466/0.6230 | 102/405/261; 0.2012/0.2810/0.2345 | 172/335/191; 0.3393/0.4738/0.3954 | 349 | 346 / 2 / 1 / 1 / 0 |
| B3 | 211/296/152; 0.4162/0.5813/0.4851 | 273/234/90; 0.5385/0.7521/0.6276 | 102/405/261; 0.2012/0.2810/0.2345 | 172/335/191; 0.3393/0.4738/0.3954 | 349 | 346 / 2 / 1 / 1 / 0 |

Tolerance matches are independent maximum-cardinality, minimum absolute endpoint-distance assignments within each song; threshold equality included. Full precision, recall, exact ratios, FP/FN, and signed/absolute event errors are in aggregate JSON.

## Prespecified baseline strata — measured B1/B2/B3

| Variant / endpoint | Stratum | Bin | Measured / expected | Sparse | Abs median / p90 / p95 ms | Worsened | Net absolute delta ms |
|---|---|---|---:|---|---:|---:|---:|
| B1 start | baseline_iou | le_025 | 4/4 | yes | 3415.00 / 7120.00 / 7120.00 | 0 | 0 |
| B1 start | baseline_iou | gt_025_le_050 | 85/85 | no | 1780.00 / 4240.00 / 6250.00 | 3 | -140 |
| B1 start | baseline_iou | gt_050_le_075 | 97/97 | no | 310.00 / 3190.00 / 3570.00 | 5 | 680 |
| B1 start | baseline_iou | gt_075 | 163/163 | no | 40.00 / 100.00 / 310.00 | 6 | -220 |
| B1 start | reference_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 start | reference_duration | 201_500ms | 1/1 | yes | 20.00 / 20.00 / 20.00 | 0 | 0 |
| B1 start | reference_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 start | reference_duration | gt1000ms | 348/348 | no | 60.00 / 3030.00 / 3610.00 | 14 | 320 |
| B1 start | prediction_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 start | prediction_duration | 201_500ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 start | prediction_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 start | prediction_duration | gt1000ms | 349/349 | no | 60.00 / 3030.00 / 3610.00 | 14 | 320 |
| B1 start | overlap_component | matched | 131/131 | no | 30.00 / 70.00 / 90.00 | 6 | 60 |
| B1 start | overlap_component | split | 92/92 | no | 165.00 / 4140.00 / 4610.00 | 3 | 260 |
| B1 start | overlap_component | merged | 10/10 | no | 515.00 / 3530.00 / 6510.00 | 0 | 0 |
| B1 start | overlap_component | ambiguous | 116/116 | no | 575.00 / 3360.00 / 3690.00 | 5 | 0 |
| B1 start | reference_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 start | reference_nearest_gap | touching | 64/64 | no | 70.00 / 3300.00 / 3690.00 | 1 | -140 |
| B1 start | reference_nearest_gap | positive_le_200ms | 136/136 | no | 70.00 / 2810.00 / 3430.00 | 7 | 380 |
| B1 start | reference_nearest_gap | positive_201_500ms | 103/103 | no | 50.00 / 2400.00 / 3190.00 | 4 | -60 |
| B1 start | reference_nearest_gap | gt_500ms | 46/46 | no | 75.00 / 4540.00 / 5750.00 | 2 | 140 |
| B1 start | reference_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 start | prediction_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 start | prediction_nearest_gap | touching | 73/73 | no | 90.00 / 2400.00 / 2670.00 | 5 | 280 |
| B1 start | prediction_nearest_gap | positive_le_200ms | 119/119 | no | 70.00 / 3380.00 / 4140.00 | 4 | 200 |
| B1 start | prediction_nearest_gap | positive_201_500ms | 102/102 | no | 50.00 / 2340.00 / 3100.00 | 2 | -180 |
| B1 start | prediction_nearest_gap | gt_500ms | 55/55 | no | 80.00 / 4610.00 / 6480.00 | 3 | 20 |
| B1 start | prediction_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 end | baseline_iou | le_025 | 4/4 | yes | 1640.00 / 2570.00 / 2570.00 | 0 | 0 |
| B1 end | baseline_iou | gt_025_le_050 | 85/85 | no | 1980.00 / 5150.00 / 5570.00 | 0 | 0 |
| B1 end | baseline_iou | gt_050_le_075 | 97/97 | no | 1080.00 / 3640.00 / 5120.00 | 0 | 0 |
| B1 end | baseline_iou | gt_075 | 163/163 | no | 120.00 / 860.00 / 1240.00 | 0 | 0 |
| B1 end | reference_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 end | reference_duration | 201_500ms | 1/1 | yes | 1620.00 / 1620.00 / 1620.00 | 0 | 0 |
| B1 end | reference_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 end | reference_duration | gt1000ms | 348/348 | no | 215.00 / 3200.00 / 4690.00 | 0 | 0 |
| B1 end | prediction_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 end | prediction_duration | 201_500ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 end | prediction_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 end | prediction_duration | gt1000ms | 349/349 | no | 220.00 / 3200.00 / 4690.00 | 0 | 0 |
| B1 end | overlap_component | matched | 131/131 | no | 120.00 / 710.00 / 970.00 | 0 | 0 |
| B1 end | overlap_component | split | 92/92 | no | 1865.00 / 5150.00 / 5840.00 | 0 | 0 |
| B1 end | overlap_component | merged | 10/10 | no | 1865.00 / 3320.00 / 3500.00 | 0 | 0 |
| B1 end | overlap_component | ambiguous | 116/116 | no | 890.00 / 3020.00 / 3640.00 | 0 | 0 |
| B1 end | reference_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 end | reference_nearest_gap | touching | 64/64 | no | 420.00 / 3520.00 / 3640.00 | 0 | 0 |
| B1 end | reference_nearest_gap | positive_le_200ms | 136/136 | no | 205.00 / 2820.00 / 3530.00 | 0 | 0 |
| B1 end | reference_nearest_gap | positive_201_500ms | 103/103 | no | 200.00 / 3320.00 / 5070.00 | 0 | 0 |
| B1 end | reference_nearest_gap | gt_500ms | 46/46 | no | 240.00 / 5090.00 / 5540.00 | 0 | 0 |
| B1 end | reference_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 end | prediction_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B1 end | prediction_nearest_gap | touching | 73/73 | no | 180.00 / 2180.00 / 3010.00 | 0 | 0 |
| B1 end | prediction_nearest_gap | positive_le_200ms | 119/119 | no | 160.00 / 2910.00 / 3530.00 | 0 | 0 |
| B1 end | prediction_nearest_gap | positive_201_500ms | 102/102 | no | 325.00 / 3560.00 / 4850.00 | 0 | 0 |
| B1 end | prediction_nearest_gap | gt_500ms | 55/55 | no | 280.00 / 5150.00 / 5640.00 | 0 | 0 |
| B1 end | prediction_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 start | baseline_iou | le_025 | 4/4 | yes | 3415.00 / 7120.00 / 7120.00 | 0 | 0 |
| B2 start | baseline_iou | gt_025_le_050 | 85/85 | no | 1780.00 / 4240.00 / 6250.00 | 0 | 0 |
| B2 start | baseline_iou | gt_050_le_075 | 97/97 | no | 310.00 / 3190.00 / 3570.00 | 0 | 0 |
| B2 start | baseline_iou | gt_075 | 163/163 | no | 40.00 / 100.00 / 210.00 | 0 | 0 |
| B2 start | reference_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 start | reference_duration | 201_500ms | 1/1 | yes | 20.00 / 20.00 / 20.00 | 0 | 0 |
| B2 start | reference_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 start | reference_duration | gt1000ms | 348/348 | no | 60.00 / 3030.00 / 3590.00 | 0 | 0 |
| B2 start | prediction_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 start | prediction_duration | 201_500ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 start | prediction_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 start | prediction_duration | gt1000ms | 349/349 | no | 60.00 / 3030.00 / 3590.00 | 0 | 0 |
| B2 start | overlap_component | matched | 131/131 | no | 30.00 / 80.00 / 100.00 | 0 | 0 |
| B2 start | overlap_component | split | 92/92 | no | 165.00 / 4140.00 / 4610.00 | 0 | 0 |
| B2 start | overlap_component | merged | 10/10 | no | 515.00 / 3530.00 / 6510.00 | 0 | 0 |
| B2 start | overlap_component | ambiguous | 116/116 | no | 575.00 / 3360.00 / 3690.00 | 0 | 0 |
| B2 start | reference_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 start | reference_nearest_gap | touching | 64/64 | no | 70.00 / 3300.00 / 3690.00 | 0 | 0 |
| B2 start | reference_nearest_gap | positive_le_200ms | 136/136 | no | 70.00 / 2790.00 / 3430.00 | 0 | 0 |
| B2 start | reference_nearest_gap | positive_201_500ms | 103/103 | no | 50.00 / 2370.00 / 3190.00 | 0 | 0 |
| B2 start | reference_nearest_gap | gt_500ms | 46/46 | no | 75.00 / 4540.00 / 5750.00 | 0 | 0 |
| B2 start | reference_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 start | prediction_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 start | prediction_nearest_gap | touching | 73/73 | no | 90.00 / 2370.00 / 2670.00 | 0 | 0 |
| B2 start | prediction_nearest_gap | positive_le_200ms | 119/119 | no | 60.00 / 3380.00 / 4140.00 | 0 | 0 |
| B2 start | prediction_nearest_gap | positive_201_500ms | 102/102 | no | 50.00 / 2340.00 / 3100.00 | 0 | 0 |
| B2 start | prediction_nearest_gap | gt_500ms | 55/55 | no | 70.00 / 4610.00 / 6480.00 | 0 | 0 |
| B2 start | prediction_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 end | baseline_iou | le_025 | 4/4 | yes | 1640.00 / 2570.00 / 2570.00 | 0 | 0 |
| B2 end | baseline_iou | gt_025_le_050 | 85/85 | no | 1940.00 / 5160.00 / 5410.00 | 12 | -540 |
| B2 end | baseline_iou | gt_050_le_075 | 97/97 | no | 1060.00 / 3640.00 / 5120.00 | 22 | 40 |
| B2 end | baseline_iou | gt_075 | 163/163 | no | 80.00 / 840.00 / 1240.00 | 10 | -5200 |
| B2 end | reference_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 end | reference_duration | 201_500ms | 1/1 | yes | 1620.00 / 1620.00 / 1620.00 | 0 | 0 |
| B2 end | reference_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 end | reference_duration | gt1000ms | 348/348 | no | 170.00 / 3200.00 / 4670.00 | 44 | -5700 |
| B2 end | prediction_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 end | prediction_duration | 201_500ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 end | prediction_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 end | prediction_duration | gt1000ms | 349/349 | no | 170.00 / 3200.00 / 4670.00 | 44 | -5700 |
| B2 end | overlap_component | matched | 131/131 | no | 90.00 / 640.00 / 970.00 | 9 | -4380 |
| B2 end | overlap_component | split | 92/92 | no | 1835.00 / 5280.00 / 5840.00 | 15 | -660 |
| B2 end | overlap_component | merged | 10/10 | no | 2005.00 / 3380.00 / 3500.00 | 4 | 520 |
| B2 end | overlap_component | ambiguous | 116/116 | no | 890.00 / 3020.00 / 3640.00 | 16 | -1180 |
| B2 end | reference_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 end | reference_nearest_gap | touching | 64/64 | no | 170.00 / 3520.00 / 3640.00 | 4 | -1960 |
| B2 end | reference_nearest_gap | positive_le_200ms | 136/136 | no | 155.00 / 2940.00 / 3500.00 | 15 | -2300 |
| B2 end | reference_nearest_gap | positive_201_500ms | 103/103 | no | 180.00 / 3360.00 / 5070.00 | 19 | -1140 |
| B2 end | reference_nearest_gap | gt_500ms | 46/46 | no | 200.00 / 5090.00 / 5600.00 | 6 | -300 |
| B2 end | reference_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 end | prediction_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B2 end | prediction_nearest_gap | touching | 73/73 | no | 170.00 / 2180.00 / 3010.00 | 11 | -240 |
| B2 end | prediction_nearest_gap | positive_le_200ms | 119/119 | no | 140.00 / 2910.00 / 3530.00 | 11 | -2220 |
| B2 end | prediction_nearest_gap | positive_201_500ms | 102/102 | no | 220.00 / 3560.00 / 4670.00 | 13 | -1500 |
| B2 end | prediction_nearest_gap | gt_500ms | 55/55 | no | 180.00 / 5330.00 / 5600.00 | 9 | -1740 |
| B2 end | prediction_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 start | baseline_iou | le_025 | 4/4 | yes | 3415.00 / 7120.00 / 7120.00 | 0 | 0 |
| B3 start | baseline_iou | gt_025_le_050 | 85/85 | no | 1780.00 / 4240.00 / 6250.00 | 4 | -80 |
| B3 start | baseline_iou | gt_050_le_075 | 97/97 | no | 310.00 / 3190.00 / 3570.00 | 6 | 680 |
| B3 start | baseline_iou | gt_075 | 163/163 | no | 40.00 / 90.00 / 170.00 | 5 | -660 |
| B3 start | reference_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 start | reference_duration | 201_500ms | 1/1 | yes | 20.00 / 20.00 / 20.00 | 0 | 0 |
| B3 start | reference_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 start | reference_duration | gt1000ms | 348/348 | no | 60.00 / 3030.00 / 3610.00 | 15 | -60 |
| B3 start | prediction_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 start | prediction_duration | 201_500ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 start | prediction_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 start | prediction_duration | gt1000ms | 349/349 | no | 60.00 / 3030.00 / 3610.00 | 15 | -60 |
| B3 start | overlap_component | matched | 131/131 | no | 30.00 / 70.00 / 90.00 | 6 | 60 |
| B3 start | overlap_component | split | 92/92 | no | 165.00 / 4140.00 / 4610.00 | 3 | 220 |
| B3 start | overlap_component | merged | 10/10 | no | 515.00 / 3530.00 / 6510.00 | 0 | 0 |
| B3 start | overlap_component | ambiguous | 116/116 | no | 575.00 / 3360.00 / 3690.00 | 6 | -340 |
| B3 start | reference_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 start | reference_nearest_gap | touching | 64/64 | no | 65.00 / 3300.00 / 3690.00 | 1 | -460 |
| B3 start | reference_nearest_gap | positive_le_200ms | 136/136 | no | 70.00 / 2810.00 / 3430.00 | 8 | 320 |
| B3 start | reference_nearest_gap | positive_201_500ms | 103/103 | no | 50.00 / 2400.00 / 3190.00 | 4 | -60 |
| B3 start | reference_nearest_gap | gt_500ms | 46/46 | no | 75.00 / 4540.00 / 5750.00 | 2 | 140 |
| B3 start | reference_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 start | prediction_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 start | prediction_nearest_gap | touching | 73/73 | no | 80.00 / 2400.00 / 2670.00 | 6 | -60 |
| B3 start | prediction_nearest_gap | positive_le_200ms | 119/119 | no | 70.00 / 3380.00 / 4140.00 | 4 | 160 |
| B3 start | prediction_nearest_gap | positive_201_500ms | 102/102 | no | 50.00 / 2340.00 / 3100.00 | 2 | -180 |
| B3 start | prediction_nearest_gap | gt_500ms | 55/55 | no | 80.00 / 4610.00 / 6480.00 | 3 | 20 |
| B3 start | prediction_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 end | baseline_iou | le_025 | 4/4 | yes | 1640.00 / 2570.00 / 2570.00 | 0 | 0 |
| B3 end | baseline_iou | gt_025_le_050 | 85/85 | no | 1940.00 / 5160.00 / 5410.00 | 12 | -540 |
| B3 end | baseline_iou | gt_050_le_075 | 97/97 | no | 1060.00 / 3640.00 / 5120.00 | 22 | 40 |
| B3 end | baseline_iou | gt_075 | 163/163 | no | 80.00 / 840.00 / 1240.00 | 10 | -5200 |
| B3 end | reference_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 end | reference_duration | 201_500ms | 1/1 | yes | 1620.00 / 1620.00 / 1620.00 | 0 | 0 |
| B3 end | reference_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 end | reference_duration | gt1000ms | 348/348 | no | 170.00 / 3200.00 / 4670.00 | 44 | -5700 |
| B3 end | prediction_duration | le200ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 end | prediction_duration | 201_500ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 end | prediction_duration | 501_1000ms | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 end | prediction_duration | gt1000ms | 349/349 | no | 170.00 / 3200.00 / 4670.00 | 44 | -5700 |
| B3 end | overlap_component | matched | 131/131 | no | 90.00 / 640.00 / 970.00 | 9 | -4380 |
| B3 end | overlap_component | split | 92/92 | no | 1835.00 / 5280.00 / 5840.00 | 15 | -660 |
| B3 end | overlap_component | merged | 10/10 | no | 2005.00 / 3380.00 / 3500.00 | 4 | 520 |
| B3 end | overlap_component | ambiguous | 116/116 | no | 890.00 / 3020.00 / 3640.00 | 16 | -1180 |
| B3 end | reference_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 end | reference_nearest_gap | touching | 64/64 | no | 170.00 / 3520.00 / 3640.00 | 4 | -1960 |
| B3 end | reference_nearest_gap | positive_le_200ms | 136/136 | no | 155.00 / 2940.00 / 3500.00 | 15 | -2300 |
| B3 end | reference_nearest_gap | positive_201_500ms | 103/103 | no | 180.00 / 3360.00 / 5070.00 | 19 | -1140 |
| B3 end | reference_nearest_gap | gt_500ms | 46/46 | no | 200.00 / 5090.00 / 5600.00 | 6 | -300 |
| B3 end | reference_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 end | prediction_nearest_gap | overlap | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |
| B3 end | prediction_nearest_gap | touching | 73/73 | no | 170.00 / 2180.00 / 3010.00 | 11 | -240 |
| B3 end | prediction_nearest_gap | positive_le_200ms | 119/119 | no | 140.00 / 2910.00 / 3530.00 | 11 | -2220 |
| B3 end | prediction_nearest_gap | positive_201_500ms | 102/102 | no | 220.00 / 3560.00 / 4670.00 | 13 | -1500 |
| B3 end | prediction_nearest_gap | gt_500ms | 55/55 | no | 180.00 / 5330.00 / 5600.00 | 9 | -1740 |
| B3 end | prediction_nearest_gap | no_neighbor | 0/0 | yes | N/A / N/A / N/A | 0 | N/A |

## End-only observed guard-risk strata (B2)

| Risk | Bin | Measured / expected | Improved / worsened | Worsened >500 ms | Net absolute delta ms |
|---|---|---:|---:|---:|---:|
| margin | below_005 | 93/93 | 55 / 36 | 18 | -4080 |
| margin | at_least_005 | 24/24 | 15 / 8 | 7 | -1620 |
| margin | missing_margin | 0/0 | 0 / 0 | 0 | N/A |
| margin | no_accepted_move | 232/232 | 0 / 0 | 0 | 0 |
| displacement | above_16cs | 43/43 | 35 / 7 | 4 | -5860 |
| displacement | at_most_16cs | 74/74 | 35 / 37 | 21 | 160 |
| displacement | no_accepted_move | 232/232 | 0 / 0 | 0 | 0 |

Descriptive prospective risk-support checks (not guard counterfactuals):
- EP-B4: defer — risk bin does not show net absolute harm.
- EP-B5: defer — risk bin does not show net absolute harm.

Input-stage accepted movements and margins are separated from final recognition-window displacements. Guard rejection could affect downstream recognition and is not simulated here. Only the independently authorized subsequent branch may test a supported guard.

All evidence concerns ASS annotation agreement; it does not establish acoustic onset/offset truth or omitted vocals. #44 stays deferred. No new model, feature access, inference, frozen test, release or production change. Private timing IDs remain within the workspace.

See [fixed-tail protocol](V43_FIXED_TAILS.md) and [ADR 0038](adr/0038-v43-fixed-pair-tails.md).
