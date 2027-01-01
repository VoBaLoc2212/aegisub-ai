# Issue #73 — Final registered validation decision (Roadmap #60)

**Retain Singing V3 + Timing V2. No fully eligible actual intervention warrants separate regression review.**

No fully eligible registered actual intervention; do not combine rejected or deferred policies.

Verified 52 prior actual validation rows plus 4 endpoint attribution rows (including shared B0) = 56 actual rows, 14 distinct exact five-metric outcomes; 12 historic matched oracle rows excluded. Equal quality vectors do not imply identical predictions or independent evidence. No pooling between Control100 and Expanded108.

## Common stable validation comparator

| CER edits / chars | CHECK / predictions | Joint hits / units | Severe unchecked | Unchecked misses / predicted unchecked units | Review units |
|---:|---:|---:|---:|---:|---:|
| 1978/11786 | 158/507 | 4361/5920 | 18 | 877/4431 | 1635 |

Fixed reference denominators: 11,786 characters, 5,920 timing units, 363 reference phrases; 507 predicted lines for fixed-window trials. Variable predicted line/unchecked denominators remain actual. All five unrounded exact non-regression gates and one meaningful gain are required, plus original branch and absolute workload protections. The exact gate recomputation matches the unchanged production evaluator. Unknown evidence cannot qualify. The tie rule is errors, absolute CHECK, descending joint hits, severe unchecked, exact unchecked miss ratio, then row ID, among qualifying actual interventions only. It was not used.

## Complete actual-row decision table

Each rate cell is raw numerator/denominator (percent; signed numerator delta; signed percentage-point delta). Severe is count (signed change). P/F/N/A indicate pass/fail/unavailable. Q order: CER, CHECK, joint, severe unchecked, unchecked miss, meaningful gain. W order: absolute CHECK, review units, flagged interval union. All deltas are candidate minus stable; joint increase is favorable, other decreases favorable.

| Row | CER | CHECK | Joint | Severe | Unchecked | Q | W | Disposition |
|---|---:|---:|---:|---:|---:|---|---|---|
| phase0:control:selected | 1978/11786 (16.7826%; +0; +0.0000 pp) | 158/507 (31.1637%; +0; +0.0000 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 17 (-1) | 865/4405 (19.6368%; -12; -0.1556 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:control:F0:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 158/507 (31.1637%; +0; +0.0000 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 17 (-1) | 865/4405 (19.6368%; -12; -0.1556 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:control:F0:sparse_diagnostic | 1971/11786 (16.7232%; -7; -0.0594 pp) | 172/507 (33.9250%; +14; +2.7613 pp) | 4350/5920 (73.4797%; -11; -0.1858 pp) | 15 (-3) | 829/4258 (19.4692%; -48; -0.3231 pp) | P/F/F/P/P/P | F/F/N/A | excluded: historical_actual |
| filter:control:F0:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 159/507 (31.3609%; +1; +0.1972 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 16 (-2) | 857/4390 (19.5216%; -20; -0.2707 pp) | P/F/P/P/P/P | F/F/N/A | excluded: historical_actual |
| filter:control:F1a:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 158/507 (31.1637%; +0; +0.0000 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 17 (-1) | 865/4405 (19.6368%; -12; -0.1556 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:control:F1a:sparse_diagnostic | 1971/11786 (16.7232%; -7; -0.0594 pp) | 172/507 (33.9250%; +14; +2.7613 pp) | 4350/5920 (73.4797%; -11; -0.1858 pp) | 15 (-3) | 829/4258 (19.4692%; -48; -0.3231 pp) | P/F/F/P/P/P | F/F/N/A | excluded: historical_actual |
| filter:control:F1a:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 159/507 (31.3609%; +1; +0.1972 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 16 (-2) | 857/4390 (19.5216%; -20; -0.2707 pp) | P/F/P/P/P/P | F/F/N/A | excluded: historical_actual |
| filter:control:F1b:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 158/507 (31.1637%; +0; +0.0000 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 17 (-1) | 865/4405 (19.6368%; -12; -0.1556 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:control:F1b:sparse_diagnostic | 1971/11786 (16.7232%; -7; -0.0594 pp) | 172/507 (33.9250%; +14; +2.7613 pp) | 4350/5920 (73.4797%; -11; -0.1858 pp) | 15 (-3) | 829/4258 (19.4692%; -48; -0.3231 pp) | P/F/F/P/P/P | F/F/N/A | excluded: historical_actual |
| filter:control:F1b:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 159/507 (31.3609%; +1; +0.1972 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 16 (-2) | 857/4390 (19.5216%; -20; -0.2707 pp) | P/F/P/P/P/P | F/F/N/A | excluded: historical_actual |
| filter:control:F2:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 158/507 (31.1637%; +0; +0.0000 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 17 (-1) | 865/4405 (19.6368%; -12; -0.1556 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:control:F2:sparse_diagnostic | 1971/11786 (16.7232%; -7; -0.0594 pp) | 172/507 (33.9250%; +14; +2.7613 pp) | 4350/5920 (73.4797%; -11; -0.1858 pp) | 15 (-3) | 829/4258 (19.4692%; -48; -0.3231 pp) | P/F/F/P/P/P | F/F/N/A | excluded: historical_actual |
| filter:control:F2:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 159/507 (31.3609%; +1; +0.1972 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 16 (-2) | 857/4390 (19.5216%; -20; -0.2707 pp) | P/F/P/P/P/P | F/F/N/A | excluded: historical_actual |
| filter:control:F3:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 158/507 (31.1637%; +0; +0.0000 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 17 (-1) | 865/4405 (19.6368%; -12; -0.1556 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:control:F3:sparse_diagnostic | 1971/11786 (16.7232%; -7; -0.0594 pp) | 172/507 (33.9250%; +14; +2.7613 pp) | 4350/5920 (73.4797%; -11; -0.1858 pp) | 15 (-3) | 829/4258 (19.4692%; -48; -0.3231 pp) | P/F/F/P/P/P | F/F/N/A | excluded: historical_actual |
| filter:control:F3:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 159/507 (31.3609%; +1; +0.1972 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 16 (-2) | 857/4390 (19.5216%; -20; -0.2707 pp) | P/F/P/P/P/P | F/F/N/A | excluded: historical_actual |
| filter:control:F4:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 158/507 (31.1637%; +0; +0.0000 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 17 (-1) | 865/4405 (19.6368%; -12; -0.1556 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:control:F4:sparse_diagnostic | 1971/11786 (16.7232%; -7; -0.0594 pp) | 172/507 (33.9250%; +14; +2.7613 pp) | 4350/5920 (73.4797%; -11; -0.1858 pp) | 15 (-3) | 829/4258 (19.4692%; -48; -0.3231 pp) | P/F/F/P/P/P | F/F/N/A | excluded: historical_actual |
| filter:control:F4:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 159/507 (31.3609%; +1; +0.1972 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 16 (-2) | 857/4390 (19.5216%; -20; -0.2707 pp) | P/F/P/P/P/P | F/F/N/A | excluded: historical_actual |
| ranking:control:R0:sparse_diagnostic | 1971/11786 (16.7232%; -7; -0.0594 pp) | 172/507 (33.9250%; +14; +2.7613 pp) | 4350/5920 (73.4797%; -11; -0.1858 pp) | 15 (-3) | 829/4258 (19.4692%; -48; -0.3231 pp) | P/F/F/P/P/P | F/F/N/A | excluded: historical_actual |
| ranking:control:R0:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 159/507 (31.3609%; +1; +0.1972 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 16 (-2) | 857/4390 (19.5216%; -20; -0.2707 pp) | P/F/P/P/P/P | F/F/N/A | excluded: historical_actual |
| ranking:control:R1:sparse_diagnostic | 1972/11786 (16.7317%; -6; -0.0509 pp) | 170/507 (33.5306%; +12; +2.3669 pp) | 4351/5920 (73.4966%; -10; -0.1689 pp) | 15 (-3) | 833/4284 (19.4444%; -44; -0.3479 pp) | P/F/F/P/P/P | F/F/N/A | excluded: historical_actual |
| ranking:control:R1:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 159/507 (31.3609%; +1; +0.1972 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 16 (-2) | 857/4390 (19.5216%; -20; -0.2707 pp) | P/F/P/P/P/P | F/F/N/A | excluded: historical_actual |
| ranking:control:R2:sparse_diagnostic | 1979/11786 (16.7911%; +1; +0.0085 pp) | 175/507 (34.5168%; +17; +3.3531 pp) | 4345/5920 (73.3953%; -16; -0.2703 pp) | 15 (-3) | 823/4227 (19.4701%; -54; -0.3223 pp) | F/F/F/P/P/P | F/F/N/A | excluded: historical_actual |
| ranking:control:R2:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 159/507 (31.3609%; +1; +0.1972 pp) | 4364/5920 (73.7162%; +3; +0.0507 pp) | 16 (-2) | 857/4390 (19.5216%; -20; -0.2707 pp) | P/F/P/P/P/P | F/F/N/A | excluded: historical_actual |
| phase0:expanded:selected | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F0:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F0:sparse_diagnostic | 1975/11786 (16.7572%; -3; -0.0255 pp) | 170/507 (33.5306%; +12; +2.3669 pp) | 4348/5920 (73.4459%; -13; -0.2196 pp) | 17 (-1) | 848/4271 (19.8548%; -29; +0.0625 pp) | P/F/F/P/F/F | F/F/N/A | excluded: historical_actual |
| filter:expanded:F0:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F1a:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F1a:sparse_diagnostic | 1975/11786 (16.7572%; -3; -0.0255 pp) | 170/507 (33.5306%; +12; +2.3669 pp) | 4348/5920 (73.4459%; -13; -0.2196 pp) | 17 (-1) | 848/4271 (19.8548%; -29; +0.0625 pp) | P/F/F/P/F/F | F/F/N/A | excluded: historical_actual |
| filter:expanded:F1a:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F1b:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F1b:sparse_diagnostic | 1975/11786 (16.7572%; -3; -0.0255 pp) | 170/507 (33.5306%; +12; +2.3669 pp) | 4348/5920 (73.4459%; -13; -0.2196 pp) | 17 (-1) | 848/4271 (19.8548%; -29; +0.0625 pp) | P/F/F/P/F/F | F/F/N/A | excluded: historical_actual |
| filter:expanded:F1b:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F2:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F2:sparse_diagnostic | 1975/11786 (16.7572%; -3; -0.0255 pp) | 170/507 (33.5306%; +12; +2.3669 pp) | 4348/5920 (73.4459%; -13; -0.2196 pp) | 17 (-1) | 848/4271 (19.8548%; -29; +0.0625 pp) | P/F/F/P/F/F | F/F/N/A | excluded: historical_actual |
| filter:expanded:F2:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F3:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F3:sparse_diagnostic | 1975/11786 (16.7572%; -3; -0.0255 pp) | 170/507 (33.5306%; +12; +2.3669 pp) | 4348/5920 (73.4459%; -13; -0.2196 pp) | 17 (-1) | 848/4271 (19.8548%; -29; +0.0625 pp) | P/F/F/P/F/F | F/F/N/A | excluded: historical_actual |
| filter:expanded:F3:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F4:selected_none | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| filter:expanded:F4:sparse_diagnostic | 1975/11786 (16.7572%; -3; -0.0255 pp) | 170/507 (33.5306%; +12; +2.3669 pp) | 4348/5920 (73.4459%; -13; -0.2196 pp) | 17 (-1) | 848/4271 (19.8548%; -29; +0.0625 pp) | P/F/F/P/F/F | F/F/N/A | excluded: historical_actual |
| filter:expanded:F4:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| ranking:expanded:R0:sparse_diagnostic | 1975/11786 (16.7572%; -3; -0.0255 pp) | 170/507 (33.5306%; +12; +2.3669 pp) | 4348/5920 (73.4459%; -13; -0.2196 pp) | 17 (-1) | 848/4271 (19.8548%; -29; +0.0625 pp) | P/F/F/P/F/F | F/F/N/A | excluded: historical_actual |
| ranking:expanded:R0:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| ranking:expanded:R1:sparse_diagnostic | 1979/11786 (16.7911%; +1; +0.0085 pp) | 168/507 (33.1361%; +10; +1.9724 pp) | 4349/5920 (73.4628%; -12; -0.2027 pp) | 17 (-1) | 852/4297 (19.8278%; -25; +0.0354 pp) | F/F/F/P/F/F | F/F/N/A | excluded: historical_actual |
| ranking:expanded:R1:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| ranking:expanded:R2:sparse_diagnostic | 1986/11786 (16.8505%; +8; +0.0679 pp) | 175/507 (34.5168%; +17; +3.3531 pp) | 4340/5920 (73.3108%; -21; -0.3547 pp) | 17 (-1) | 840/4208 (19.9620%; -37; +0.1696 pp) | F/F/F/P/F/F | F/F/N/A | excluded: historical_actual |
| ranking:expanded:R2:aligned_diagnostic | 1978/11786 (16.7826%; +0; +0.0000 pp) | 156/507 (30.7692%; -2; -0.3945 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 17 (-1) | 871/4424 (19.6881%; -6; -0.1043 pp) | P/P/P/P/P/F | P/F/N/A | excluded: historical_actual |
| boundary:endpoint | 1934/11786 (16.4093%; -44; -0.3733 pp) | 161/507 (31.7554%; +3; +0.5917 pp) | 4355/5920 (73.5642%; -6; -0.1014 pp) | 17 (-1) | 865/4393 (19.6904%; -12; -0.1020 pp) | P/F/F/P/P/P | F/F/N/A | excluded: historical_actual |
| boundary:split_merge | 1944/11786 (16.4941%; -34; -0.2885 pp) | 184/588 (31.2925%; +26; +0.1288 pp) | 4354/5920 (73.5473%; -7; -0.1182 pp) | 19 (+1) | 841/4350 (19.3333%; -36; -0.4590 pp) | P/F/F/F/P/P | F/F/N/A | excluded: historical_actual |
| 68:B0 | 1978/11786 (16.7826%; +0; +0.0000 pp) | 158/507 (31.1637%; +0; +0.0000 pp) | 4361/5920 (73.6655%; +0; +0.0000 pp) | 18 (+0) | 877/4431 (19.7924%; +0; +0.0000 pp) | P/P/P/P/P/F | P/P/P | excluded: shared_comparator |
| 68:B1 | 1934/11786 (16.4093%; -44; -0.3733 pp) | 159/507 (31.3609%; +1; +0.1972 pp) | 4356/5920 (73.5811%; -5; -0.0845 pp) | 18 (+0) | 876/4423 (19.8056%; -1; +0.0132 pp) | P/F/F/P/F/P | F/P/F | excluded: actual_attribution |
| 68:B2 | 1978/11786 (16.7826%; +0; +0.0000 pp) | 159/507 (31.3609%; +1; +0.1972 pp) | 4362/5920 (73.6824%; +1; +0.0169 pp) | 18 (+0) | 874/4414 (19.8006%; -3; +0.0083 pp) | P/F/P/P/F/F | F/F/F | excluded: actual_attribution |
| 68:B3 | 1934/11786 (16.4093%; -44; -0.3733 pp) | 161/507 (31.7554%; +3; +0.5917 pp) | 4355/5920 (73.5642%; -6; -0.1014 pp) | 17 (-1) | 865/4393 (19.6904%; -12; -0.1020 pp) | P/F/F/P/P/P | F/F/F | excluded: actual_attribution |

Historical rows are preserved as evidence, not newly eligible candidates; historical flagged interval union and paired uncertainty remain N/A. Newly measured #68 rows are attribution, not the conditionally registered guarded candidate stage. Per-row exact rates, raw counts and individual blocked reasons are in the aggregate JSON. No oracle is counted as an actual result.

## Endpoint attribution — actual burden and branch diagnostics

| Variant | CHECK delta | Review-unit delta | Flagged interval union cs (delta) | End ±100 ms F1 | Stage ratio | Failed/unknown #71 diagnostic branches |
|---|---:|---:|---:|---:|---:|---|
| B0 | +0 | +0 | 49534 (+0) | 0.3494 | 1.0000 | shared comparator |
| B1 | +1 | -9 | 49626 (+92) | 0.3494 | 0.3848 | absolute_check_target, joint_target, unchecked_target, end100_target, b0_fragmentation_nonregression, meaningful_boundary_gain, guard_supported, guarded_same_mode_comparison_available, registered_guard_candidate_measured |
| B2 | +1 | +17 | 50312 (+778) | 0.3954 | 0.4005 | errors_target, absolute_check_target, unchecked_target, guard_supported, guarded_same_mode_comparison_available, registered_guard_candidate_measured |
| B3 | +3 | +21 | 50870 (+1336) | 0.3954 | 0.3968 | absolute_check_target, joint_target, guard_supported, guarded_same_mode_comparison_available, registered_guard_candidate_measured |

The target diagnostics do not make B1/B2/B3 into #71 candidates. B0 is the shared comparator. No guard has been supported or measured with its applicable same-mode control.

### Carried paired uncertainty — approved #68 aggregate

Positive paired improvement is favorable. Whole-group bootstrap and leave-one-group-out are carried from the prior aggregate; pooled counts and summary conservation independently verified. They are not recomputed from private song rows, and these repeatedly used development songs are not independent test evidence.

| Variant / metric | Pooled improvement | Macro song improvement | Better / same / worse / undefined | Group bootstrap 95% | LOO min / max |
|---|---:|---:|---:|---:|---:|
| B1 / cer | 0.3733 | 0.4612 | 2 / 9 / 1 / 0 | -0.0168 / 1.1845 | 0.0091 / 0.4209 |
| B1 / check_count | -1.0000 | -0.0833 | 0 / 11 / 1 / 0 | -3.0000 / 0.0000 | -1.0000 / 0.0000 |
| B1 / check_lines_per_recording_minute | -0.0180 | -0.0200 | 0 / 11 / 1 / 0 | -0.0563 / 0.0000 | -0.0199 / 0.0000 |
| B1 / check_lines_per_song | -0.0833 | -0.0833 | 0 / 11 / 1 / 0 | -0.2500 / 0.0000 | -0.0909 / 0.0000 |
| B1 / check_pct | -0.1972 | -0.2252 | 0 / 11 / 1 / 0 | -0.6356 / 0.0000 | -0.2278 / 0.0000 |
| B1 / joint100_pct | -0.0845 | -0.0992 | 1 / 6 / 5 / 0 | -0.1808 / 0.0000 | -0.1132 / -0.0543 |
| B1 / output_units | 17.0000 | 1.4167 | 1 / 10 / 1 / 0 | -3.0000 / 54.0000 | -1.0000 / 18.0000 |
| B1 / review_units | 9.0000 | 0.7500 | 1 / 9 / 2 / 0 | -25.0000 / 53.0000 | -9.0000 / 17.0000 |
| B1 / severe_unchecked | 0.0000 | 0.0000 | 0 / 12 / 0 / 0 | 0.0000 / 0.0000 | 0.0000 / 0.0000 |
| B1 / unchecked_miss_pct | -0.0132 | -0.0104 | 2 / 6 / 4 / 0 | -0.1398 / 0.1515 | -0.0707 / 0.0127 |
| B1 / unique_flagged_duration_cs | -92.0000 | -7.6667 | 6 / 3 / 3 / 0 | -904.0000 / 562.0000 | -274.0000 / 220.0000 |
| B2 / cer | 0.0000 | -0.0015 | 1 / 10 / 1 / 0 | -0.0259 / 0.0249 | -0.0093 / 0.0092 |
| B2 / check_count | -1.0000 | -0.0833 | 0 / 11 / 1 / 0 | -3.0000 / 0.0000 | -1.0000 / 0.0000 |
| B2 / check_lines_per_recording_minute | -0.0180 | -0.0151 | 0 / 11 / 1 / 0 | -0.0530 / 0.0000 | -0.0198 / 0.0000 |
| B2 / check_lines_per_song | -0.0833 | -0.0833 | 0 / 11 / 1 / 0 | -0.2500 / 0.0000 | -0.0909 / 0.0000 |
| B2 / check_pct | -0.1972 | -0.1984 | 0 / 11 / 1 / 0 | -0.6135 / 0.0000 | -0.2278 / 0.0000 |
| B2 / joint100_pct | 0.0169 | 0.0160 | 1 / 11 / 0 / 0 | 0.0000 / 0.0519 | 0.0000 / 0.0189 |
| B2 / output_units | 0.0000 | 0.0000 | 0 / 12 / 0 / 0 | 0.0000 / 0.0000 | 0.0000 / 0.0000 |
| B2 / review_units | -17.0000 | -1.4167 | 0 / 11 / 1 / 0 | -51.0000 / 0.0000 | -17.0000 / 0.0000 |
| B2 / severe_unchecked | 0.0000 | 0.0000 | 0 / 12 / 0 / 0 | 0.0000 / 0.0000 | 0.0000 / 0.0000 |
| B2 / unchecked_miss_pct | -0.0083 | 0.0159 | 1 / 10 / 1 / 0 | -0.0736 / 0.0630 | -0.0297 / 0.0249 |
| B2 / unique_flagged_duration_cs | -778.0000 | -64.8333 | 7 / 3 / 2 / 0 | -2568.0500 / 210.0000 | -836.0000 / 94.0000 |
| B3 / cer | 0.3733 | 0.4597 | 3 / 7 / 2 / 0 | -0.0249 / 1.1761 | 0.0091 / 0.4209 |
| B3 / check_count | -3.0000 | -0.2500 | 0 / 9 / 3 / 0 | -6.0000 / 0.0000 | -3.0000 / -2.0000 |
| B3 / check_lines_per_recording_minute | -0.0539 | -0.0530 | 0 / 9 / 3 / 0 | -0.1083 / 0.0000 | -0.0595 / -0.0388 |
| B3 / check_lines_per_song | -0.2500 | -0.2500 | 0 / 9 / 3 / 0 | -0.5000 / 0.0000 | -0.2727 / -0.1818 |
| B3 / check_pct | -0.5917 | -0.5462 | 0 / 9 / 3 / 0 | -1.1674 / 0.0000 | -0.6637 / -0.4255 |
| B3 / joint100_pct | -0.1014 | -0.1101 | 0 / 7 / 5 / 0 | -0.1808 / -0.0330 | -0.1136 / -0.0723 |
| B3 / output_units | 17.0000 | 1.4167 | 1 / 10 / 1 / 0 | -3.0000 / 54.0000 | -1.0000 / 18.0000 |
| B3 / review_units | -21.0000 | -1.7500 | 1 / 8 / 3 / 0 | -75.0000 / 36.0000 | -39.0000 / -3.0000 |
| B3 / severe_unchecked | 1.0000 | 0.0833 | 1 / 11 / 0 / 0 | 0.0000 / 3.0000 | 0.0000 / 1.0000 |
| B3 / unchecked_miss_pct | 0.1020 | 0.1192 | 2 / 5 / 5 / 0 | -0.1579 / 0.4806 | -0.0679 / 0.1423 |
| B3 / unique_flagged_duration_cs | -1336.0000 | -111.3333 | 6 / 1 / 5 / 0 | -3508.3000 / 270.1500 | -1520.0000 / -444.0000 |

## Rewrite feasibility and coverage disposition

| Arm | Surviving matched oracle edits | Sparse legal edits | Optimistic legal minimum | Target max | Eligible actual candidate |
|---|---:|---:|---:|---:|---|
| control | 393 | 475 | 474 | 454 | no |
| expanded | 390 | 475 | 474 | 453 | no |

Conditional matched oracle improvements are not actual applied corrections. #65 was blocked by a historical writer schema mismatch; no usable aggregate was persisted, and in-memory outcome exposure cannot be ruled out. The corrected source has synthetic verification only, no retry. The mapper and both actual comparison arms remain deferred.

## Fixed-pair endpoint-tail and guard disposition

B2 preserves 349/349 fixed pairs. Fixed end median 220→170 ms, fixed p90 3200→3200 ms; rematched p90 3360 ms. Fixed better/same/worse 70/235/44, net absolute error delta -5700 ms (negative improvement). The rematch difference is not independent acoustic truth.

| Guard risk bin | Measured/expected | Net absolute delta ms | Support |
|---|---:|---:|---|
| EP-B4 / below_005 | 93/93 | -4080 | no |
| EP-B5 / above_16cs | 43/43 | -5860 | no |

Both guards stay deferred. #72 documented auxiliary #69 stratum-boundary differences from the original registration (IoU boundaries, durations and neighboring gaps): those auxiliary stratified results are exploratory only, not preregistered confirmation. Overall fixed/rematched results and guard thresholds (.05 and 16 cs) are unchanged. Annotation agreement does not establish missed vocals or independent acoustic onset/offset truth; #44 remains deferred.

## Task dispositions and evidence links

| Issue | Status | Evidence / rationale | PR |
|---|---|---|---|
| [#61](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/61) | completed | Corrected the public report receipt byte; original report hash unchanged. | [#74](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/74) |
| [#62](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/62) | completed | Registered prospective budgets, splits, gates and append-only protocol. | [#75](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/75) |
| [#63](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/63) | completed | Historical 52 actual / 12 oracle / 11 distinct / zero winner parity; workload scorer. | [#76](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/76) |
| [#64](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/64) | completed — diagnostic only | Both arms' optimistic legal minima 474/474 miss registered targets; no demonstrated actual rewrite. | [#77](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/77) |
| [#65](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/65) | blocked | Historical writer schema KeyError; no persisted usable aggregate, in-memory outcome access cannot be ruled out; no retry. Corrected source synthetic only. | [#78](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/78) |
| [#66](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/66) | deferred | Optimistic mapper ceiling misses both targets and paired component prerequisite blocked; no attempt. | [#79](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/79) |
| [#67](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/67) | deferred | Both arm comparisons never attempted; insufficient bounded mapper and component evidence. | [#79](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/79) |
| [#68](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/68) | completed — attribution only | B0–B3 actual validation; B0/B3 parity, no eligible attribution, no guarded candidate. | [#81](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/81) |
| [#69](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/69) | completed — exploratory strata | 349/349 persistent fixed pairs; rematch churn separated. Auxiliary bin deviation disclosed; both frozen guard-risk checks unsupported. | [#80](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/80) |
| [#70](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/70) | deferred | Neither prespecified guard supported by measured end-only risk evidence; no implementation attempt. | [#82](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/82) |
| [#71](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/71) | deferred | Both EP-B4/EP-B5 no-attempt dispositions; no guarded candidate benchmark. | [#82](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/82) |
| [#72](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/72) | completed | Registered aggregate audit: 121 exact source entries, zero unresolved; opaque recorded inputs not rehashed. | [#83](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/83) |
| [#73](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/73) | completed — retain stable | No fully eligible actual intervention; no regression evaluation or serving change. | N/A |
| [#44](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/44) | remains deferred | Annotation zero overlap is not independent evidence of omitted vocals. | N/A |
| [#46](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/46) | remains deferred | No new verified pairs; 43 short of 151. Protected 108-pair pool unchanged. | N/A |

## Immutable evidence and limits

#72 measured source audit: 121 exact source entries, 0 normalized-reconstruction entries, 0 unresolved. Its own source, input and aggregate receipt hashes were verified against the completed registered ledger and its source manifest matched current code bytes. Recorded opaque raw/cache/model/feature receipts were not independently rehashed or opened. The protocol/split metadata bind 108 verified training pairs / 104 groups, 12 validation songs and 12 frozen-test songs; no training-pool expansion or held-out access.

12 repeated development songs, not independent generalization; ASR checkpoints fit training folds already, #43 fit 107 timed pairs, historical LOSO calibration not independent selection.

Original generated #47 report SHA-256: `bc36628200eeb2c496f4578647fea8622d0814b4c39316b2ebcbcae80184d3e6`.
Corrected public #47 report SHA-256: `d618e39e199142f442966807f6efaee516f3154d4d730c4fb42843e66a2d0627`.
The original was hash-verified only; the public copy's corrected declaration was independently confirmed. Every final-decision allowlisted receipt was rehashed; historical underlying declared aggregate digests were reconciled to the registered protocol and the completed #72 audit. No raw/private traces or model bytes were opened.

Approved aggregate, report and ledger receipts (SHA-256):

- `outputs/training-v4/phase3-validation-decision/run1/aggregate.json`: `2d16f9763f866445065bcc42cbbc68d27a6acc784101c0066d32aa1706e6f80f`
- `outputs/training-v4/phase3-validation-decision/run1/REPORT.md`: `bc36628200eeb2c496f4578647fea8622d0814b4c39316b2ebcbcae80184d3e6`
- `docs/V4_VALIDATION_DECISION_REPORT.md`: `d618e39e199142f442966807f6efaee516f3154d4d730c4fb42843e66a2d0627`
- `outputs/training-v4/phase2-boundary-predictor/run1/aggregate.json`: `716cbb96d3f682c67c17d3c68742c7817b2b8c0ee5a4c433b0da81dee7b6fdea`
- `outputs/training-v4/phase4-v43-scoring/run1/aggregate.json`: `43ee0f7ff56ae24a273ec7997e923163d95abbd2258f99c11634b4353a4e0623`
- `outputs/training-v4/phase4-v43-rewrite/control/attempt-01/aggregate.json`: `d083d5fc430a4fc752180b4f69a8611441dff09ef85f4ba50051dfd3a6caca75`
- `outputs/training-v4/phase4-v43-rewrite/expanded/attempt-01/aggregate.json`: `2517d3057efbffd5a636dad2af2f989ad97a031bc83759ad161b11a0448dfd5a`
- `outputs/training-v4/phase4-v43-endpoint/attempt-01/aggregate.json`: `d59bb65bae77967bdbcfe3e75ce25050994da1aefa7030687e3e3710abf8618a`
- `outputs/training-v4/phase4-v43-fixed-tails/attempt-01/aggregate.json`: `207add876c3e1c72db48a3dbec1c7f677e4330891012b9985779bd2c9db71af1`
- `outputs/training-v4/phase4-v43-evidence-audit/attempt-01/aggregate.json`: `af3cc20e916800bd12c6f864563af2b3a8fed8e848738419046fb174befd6622`
- `outputs/training-v4/phase4-v43-evidence-audit/attempt-01/source-receipt.json`: `1de1724bb65d07c09dab66cd8069821b3f197c6b1c6a26cc8e50a920804931ce`
- `outputs/training-v4/phase4-v43-evidence-audit/attempt-01/input-receipt.json`: `c4a73bbc7fd380d2eb1c92b5e7eacbab56691a210a27ab621f8df5c0a1c8beee`
- `outputs/training-v4/phase4-v43-protocol/run1/protocol.json`: `e16c469044c11ecf54edbf5671038209185fe2aa739eabeed73eba617923eec6`
- `outputs/training-v4/phase4-v43-protocol/run1/registration-receipt.json`: `98b1dbe835ee86f51eb973925562c5be010f86a472199890d0bc49d92fe5dc6d`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/61-evidence/01-start.json`: `de366852e673f5f53d186dd06f37a7d65c03450eaedff05cf72f0f61543ceef8`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/61-evidence/01-result.json`: `d97e81c88e9d73e38ce37e992c9c554d0b6951c758dd9baa5df4ac10d07d281b`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/63-scorer/01-start.json`: `07b51e45e6ded8935ffdf376baae5a13c5b92b95d4341a023210cecf10f13f3f`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/63-scorer/01-result.json`: `a99e5f131efcc6f2457b34e6f375d462210d988d0f2c5b0449e4c73f79695cf1`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/64-control/01-start.json`: `f648e2bdae9d0416fc71e333cecf925848862dc77d4279d7e90edfd1c4c5f43b`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/64-control/01-result.json`: `491562c4e65db59070d3a6867bab652be7e29fba89f4621d53184db3ce794d55`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/64-expanded/01-start.json`: `09cecdc8be3bbcf67d57a53217e035e80d8cfdaf2d27fa8ceacba520883facec`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/64-expanded/01-result.json`: `9d0351fb165afc4599393ad439bc56aa39fb619222a323b8f9e4892c8b7cdf47`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/65-coverage/01-start.json`: `0b6aab65c8cdabfbb5b9ebfe217bc78c996ee38067290418473eb3788c15fe53`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/65-coverage/01-result.json`: `ef41c9fcc25b6e897694d1f40dce08ac7f1675e86d78b389cafca1a131bdde28`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/66-mapper/00-disposition.json`: `9649b08b4a7231161e8d49fe568f2f753f7b2eb29c4d9cdbc6324c05c6bdf493`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/67-control/00-disposition.json`: `ed65254474cbfdbb6c685e618b6bc095345ee772410b8dae5059120de5aac637`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/67-expanded/00-disposition.json`: `809e75b2a0bd8c87bf7117502a05c48e672f9d61c2db894e76deafe4df6e7b35`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/68-endpoint/01-start.json`: `f578cf5e690ca95f793df4189bb0165b73164d3c3aa3e570f062bf0eea107519`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/68-endpoint/01-result.json`: `3ae207918f497793a2058df8ac2760d13b41418b5a65a84a15f3032e4a6bc8a3`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/69-fixed-tails/01-start.json`: `3fedd3456e79ebd25c2a0a722b5f5be2289f4ccd19ebcad637524ba10273e582`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/69-fixed-tails/01-result.json`: `494b9aa88a5c48ca77972c25e1331fb1b48191247f557ed37f77571abad314a7`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/70-guards/00-disposition.json`: `8934e6af9e6d774b75dbe3ebfe4e2ab95f82f92ada0d4fd59d3bbbf04699776e`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/71-EP-B4/00-disposition.json`: `ff7c01968b29ae899135faac7566dec2574f088a59ea6492648cc7398256ddd2`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/71-EP-B5/00-disposition.json`: `1f49d1db69b745a39a9d0df7480eed26d4b9ba9ed2599e806a177bf1756c7d8c`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/72-audit/01-start.json`: `4446e325bf0d14a301f227734981bd52a7642b9dbd67a23c0ead26d1108dc78c`
- `outputs/training-v4/phase4-v43-protocol/run1/attempts/72-audit/01-result.json`: `fa6e158f0f79b2eee6543c47c7c9bc819c342137785556e4248b1ff8b5110ad4`

Evidence reports: [historical decision](V4_VALIDATION_DECISION_REPORT.md), [shared scorer](V43_SCORING_REPORT.md), [rewrite diagnostic](V43_REWRITE_FAILURE_REPORT.md), [endpoint attribution](V43_ENDPOINT_ATTRIBUTION.md), [fixed tails](V43_FIXED_TAILS_REPORT.md), [evidence audit](V43_EVIDENCE_AUDIT_REPORT.md). See [final decision protocol](V43_FINAL_DECISION.md) and [ADR 0042](adr/0042-v43-final-retain-stable.md).

**No frozen regression execution, production change, promotion, release or deployment.** No combined failed intervention and no new training. Future work needs separately authorized independent evidence or a genuinely new verified corpus mapping, not further tuning on these reused validation songs.
