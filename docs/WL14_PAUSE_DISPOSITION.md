# WL14 pause / rest disposition (#189)

**DEFER actual pause-only intervention and retain stable.** No new pause
variant, threshold change, inference, training, serving activation or
frozen payload access. The installed baseline and authored rest behavior
are unchanged.

## Dependency and measured support

No eligible WL12 (#190) controlled duration candidate; the comparison
control must be fixed before any pause-only switch, including unchanged
fallback if WL12 candidate fails. WL08/#216 measured historical annotation-
only data with unknown exposure: five selected train families, 159 lines,
2,688 reference units (2,551 spoken, 137 rests). Of five per arm, only two
families passed integrity in each arm. At most two paired valid families
are below the registered three-family support floor.

| WL14 reference-rest annotation support | Count |
|---|---:|
| Explicit reference rests | 137 |
| Default matched | 11/137 |
| Default unmatched | 126/137 |
| Default joint50 hits across all reference rests | 0/137 |
| Alternative matched | 10/137 each |
| Valid paired families / required floor | 2 / 3 |

Even the 11 matched default rests missed joint50. This describes annotation
disagreement, not a true gap detector. No independent quiet vocal, breath,
quiet consonant or instrumental-break labels, matched acoustic evidence,
or owner correction effort exists. Acoustic gap precision/recall, detector
abstentions, duration MAE, adjacent boundaries and unflagged harm for a
new pause switch are unavailable, not zero. WL09 measured workload veto:
annotation-proxy CHECK 27/74 default versus 53/74 each alternative, while
severe unchecked 38 versus 20; absolute workload/all-reference guards
failed. These are only installed/diagnostic condition counts, not outcomes
of a new pause detector.

## Existing synthetic safeguards (historical #136)

KA06 is off by default and separate from sustain. It preserves exact
authored positive-duration rests, source units/text/IDs, old gaps, line
bounds, next onsets, locks and CHECK. A proposal only trims a flexible
left spoken end to preview an implicit gap; can neither insert a second
rest nor invent words. Existing gaps, micro-gaps and end-of-line unassigned
time do not become duplicate internal rests. It abstains on weak/incomplete
clock, breath/quiet vocal evidence, lock or minimum-duration violations.
Exact preview requires confirmation and fresh plan; no production save
occurs automatically. Unsupported empty-pipe syntax and editable empty-
text explicit-rest round-trip are warned/refused, not silently normalized.

Existing frozen 16-family/16-line/35-unit synthetic challenge: baseline
meaningful-gap TP/FP/FN 1/1/8; pause-only 4/2/5. Precision 1/2 to 4/6,
recall 1/9 to 4/9; nine independent synthetic labels, 7 additional review
advice, 2 exact authored rests and 3 existing implicit gaps preserved.
Absolute duration error sum 140 to 112 cs; matched-duration MAE 0 cs
(support 1 to 4), adjacent onset drift 0 cs. A confident quiet vocal
produced a new false positive. No source unit addition or negative span.

Joint100 rose 30/35 to 32/35, but CHECK 0/16 to 7/16 and reviewed units
0/35 to 14/35; severe unchecked 1 to 0 only with added review flags.
Two families improved, thirteen unchanged, one worsened by 50 percentage
points. Candidate failed paired-family, review-count and flagged-duration
gates. No threshold retune or combination with sustain. Historical #136
seven browser smoke checks exercised supported ASS k/kf preview/cancel,
Undo/Redo, Save/reopen and exact gap/rest round trips; these were prior
synthetic checks, not newly executed here.

## Validation and next prerequisites

At source 9819d0dd4147902dc61ffdbd9635a7fa55582131, re-ran existing
nine KA05 and sixteen KA06 synthetic unit tests in the isolated workspace:
25/25 passed. Command via workspace Python guard from the isolated checkout:
python -B -m unittest tests.test_ka05_sustain tests.test_ka06_pauses
No new synthetic candidate or browser experiment was needed; no actual
data or inference was processed.

Before reconsideration: register fixed WL12 control and one isolated
pause-only switch, sustain disabled, predeclared thresholds and abstention;
independently annotate acoustic gaps, quiet vocals, consonants, breaths and
instrumental breaks, with authorized matched clock/track evidence and at
least three integrity-valid paired families. Preserve explicit rests
and locks, supported round trips, unit counts and denominators. Record
gap TP/FP/FN, abstentions, precision and recall support, duration MAE,
adjacent boundaries, counts, CHECK volume, unflagged/worst-family harm,
and full WL10 resource and WL09 workload gates. Reject a gain caused solely
by added CHECK or changed denominators. If actual proof is unresolved,
preserve stable and record this deferred disposition under WL21.

Evidence pointers: PR #216, docs/WL08_WL09_BASELINE_RECEIPT.md and
docs/WL08_WL09_BASELINE_AGGREGATE.json; inference source
26d5d514f5424f49908262b603532301ca459085, aggregate SHA-256
9ba9ca0d17534253092a7459d69dba6048a4b4d7cca33df361bf6619d7864398.
Historical safeguards: docs/KA05_SUSTAIN_RELEASE.md and
docs/KA06_PAUSES_RESTS.md.
