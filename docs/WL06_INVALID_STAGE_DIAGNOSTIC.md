# WL06/WL07 invalid-stage diagnostic (post hoc)

**Observed discriminator: duration clock contract mismatch, not a failed
generation or demonstrated acoustic model error. RETAIN STABLE.**
This read-only diagnostic supplements PR #216; it does not reopen or
alter its registered measurement, scoring protocol or Phase C hold.

## Scope and method

Reviewed the one completed saved run at pinned execution source
`26d5d514f5424f49908262b603532301ca459085`,
aggregate SHA-256
`9ba9ca0d17534253092a7459d69dba6048a4b4d7cca33df361bf6619d7864398`,
and WL07 rules digest
`320e98363b2e4f3cb4549f1aef3e865326d94b1e7cf4749084675566a3389db7`.
The original cohort is 5 historical train recordings / 5 families,
15 registered attempts. Historical train membership is not proof of prior
exposure to the exact deployed artifact; its exposure remains **unknown**.
This is not independent acoustic or generalization evidence.

Under the explicitly authorized existing receipt scope, the verifier
read the 15 saved result JSON objects, their private plan/attempt
registration, and the same registered reference rows. It revalidated
the source commit, exact scorer source byte receipt and reference
registration, then followed the original serving adapter and scorer's
failure precedence without relaxing a check:

1. Original runner completion and branch parity.
2. Saved-result adapter, including shape, word chronology, line/unit
   geometry, normalized text consistency and valid duration.
3. Exact recording ID and duration identity/clock guard of
   `match_recording`.
4. Prediction validation against the registered reference duration.
5. Forced monotonic matching (the original matching budget and exact
   text/unit matching).
6. Original `score_registered` aggregation.

No new inference, decoder, audio read, sample inspection, weight access,
owner feedback, new media, optimizer, frozen/test payload, fit, network,
modification of saved results or source scorer change. No per-record
identities, text, absolute timestamps, private paths or raw outputs are
included in the report. The verifier prints only aggregate counts and
fixed allowlisted reason codes; unknown failures never expose arbitrary
exception messages.

## Exact first-failure counts

| First failing stage or completed valid score | Default (5) | Fusion off (5) | Missing enhancement (5) | Total (15) | Distinct families (5) |
|---|---:|---:|---:|---:|---:|
| Runner non-ok outcome | 0 | 0 | 0 | 0 | 0 |
| Adapter shape/plain/text type | 0 | 0 | 0 | 0 | 0 |
| Adapter chronology/geometry/normalized unit text validation | 0 | 0 | 0 | 0 | 0 |
| Recording ID mismatch | 0 | 0 | 0 | 0 | 0 |
| Duration identity/clock mismatch | 3 | 3 | 3 | 9 | 3 |
| Validated prediction chronology/text failure after clock guard | 0 | 0 | 0 | 0 | 0 |
| Monotonic matching matrix budget exceeded | 0 | 0 | 0 | 0 | 0 |
| Other matching-stage failure (detail unavailable) | 0 | 0 | 0 | 0 | 0 |
| Valid score completed | 2 | 2 | 2 | 6 | 2 |
| **Attempts / families** | **5** | **5** | **5** | **15** | **5** |

All 15 runner completions adapted successfully. Exactly 9 attempts
(3 in each arm) reject at the duration equality check, affecting the
same 3 distinct families. All 9 affected attempts show a saved
prediction duration **1 centisecond (10 ms) greater** than the registered
reference duration. There are no other observed first-rejection
reasons. The 9 clock-rejected attempts do not reach later validation
or matching; zero observed first failures at later stages is not proof
those branches would pass if invoked. No additional matching is
performed after a rejected guard. Recording ID equality comes from
the registered binding, not an independent acoustic identity judgment.

The original WL07 contract treats any non-equal duration as
`recording_mismatch`, independent of whether the emitted times would
fit both nominal durations. The diagnostic differentiates duration vs
ID by checking the same equality condition without modifying either
value. Every affected reference still counts as a miss; the original
9/15 invalid count, 2/5 integrity pass per condition, line Joint100
31/159 default vs 24/159 each control, unit Joint100 790/2688 vs
738/2688, all extra/unmatched counts and workload dispositions
remain unchanged. All three `score_registered` aggregate objects were
reproduced exactly and the original aggregate SHA-256 reconfirmed.

The observed invalid-stage diagnosis therefore materially narrows the
first issue to investigate: clock interoperability at the evaluation
boundary. It does **not** demonstrate that the 9 attempts would be
accurate, satisfy later hard constraints, lower CHECK or pass any
acoustic, effort, family-harm or resource gate.

## Static-source explanation, not a measured decoder root cause

The pinned code contains two different integer duration conventions:

- WL02's historical reference builder checks staged mono PCM16 16 kHz
  and sets `duration_cs = getnframes() // 160` (floor).
- The stable `align.run` obtains the audio through `recognize.decode`
  (non-vocal path 16 kHz mono, FFmpeg resample/PTS handling) and sets
  `duration = (len(audio) + 159) // 160` (ceiling).
- At 16 kHz, 160 samples equal one centisecond. If the exact sample
  count N is shared by both clocks, these two expressions agree when
  N is a multiple of 160 and differ by +1 cs otherwise.

A synthetic arithmetic check on every remainder 0..159 establishes
the conditional math. A separate invented prediction with identical
line/unit times proves that exactly equal duration yields a valid
matched score while a +1 cs duration produces all-reference misses
and a preserved raw invalid prediction under the original pinned
scorer. Neither test changes the scorer or uses owner recordings.

The source inconsistency is consistent with the observed +1 cs
histogram. The actual staged frame counts, decoded sample counts and
PTS behavior were **not** inspected in this diagnosis. It would be
incorrect to claim that floor/ceiling is the proven measured cause on
these recordings or that the decoder preserved the exact sample
clock. A source-static explanation is not a license to accept a
tolerance, substitute the reference duration, truncate the audio,
round the result post hoc or retroactively rescore rejected rows.

## Next prospectively qualified clock contract (not implemented)

Before another acoustic, duration, sustain, segmentation or CHECK
experiment, obtain explicit authorization for a separate sample-clock
qualification. Fix the exact verified recording/track identity,
sample rate, original sample-count convention, decoder/PTS behavior,
clock-origin and valid-boundary policy in advance. Use first a synthetic
test matrix with exact multiples, every remainder, short and long
durations, negative/unknown clock and true track/cut mismatches.
Check that compatible clocks bind exact intended samples and genuine
identity mismatches still fail closed. Do not infer equivalence from
nearby nominal durations alone.

Any separately approved real check must compare the same verified
staged recording clock and decoded receipt with explicit metadata and
document precision/convention before outcomes, never use frozen data.
Register a versioned, target-blind clock contract, exact independent
development cohort, code/weights/resource receipts and scoring policy
before a newly authorized evaluation. Keep this historical baseline and
its failed rows immutable and separate. A new clock-qualified
measurement is not a retry selected from unfavorable results.
Establish scoring-valid paired family support, independent acoustic
labels where needed, workload/effort and resource gates before any
future candidate selection or fit. Existing 108 train / 104 groups,
12 validation and 12 frozen membership is unchanged.

## Reproduction and test receipt

Source review base: `9819d0dd4147902dc61ffdbd9635a7fa55582131`.
The diagnostic script is
`scripts/verify_wl06_invalid_diagnostic.py`. Execute only in the original
authorized local workspace with immutable saved receipts and pinned
execution checkout present, using guarded Python:

```powershell
python -I -B scripts/verify_wl06_invalid_diagnostic.py --owner-approved
```

The flag is a recorded scope check, not independent authorization.
The script uses fixed registered locations, no arbitrary external
source, verifies original aggregate and exact pinned scorer bytes,
returns fixed messages on failure, and emits no private payload.
Actual local replay of the saved scorer completed with all aggregate
objects intact and the exact first-failure counts above.

Synthetic tests (no saved receipts needed):
```powershell
python -B -m unittest tests.test_wl06_invalid_diagnostic -v
```
**3/3 passed**, covering equal vs +1 cs duration, the 160 possible
remainders and geometry-before-clock precedence. No production or
scoring source changed. No CI or release pass is claimed ahead of
integration. Phase C still DEFER / RETAIN STABLE.
