# WL13 sustain / release disposition (#188)

**DEFER actual candidate comparison and retain stable.** No new sustain
variant, threshold change, inference, fitting, serving activation, or
frozen payload access. This is a decision receipt, not acoustic evaluation.

## Dependency and measured support

WL12 (#190) must provide a fixed duration control, including an unchanged
fallback if the duration candidate fails. No eligible controlled duration
candidate currently exists. The existing installed Singing V3 + Timing V2
is the retention decision, not a new approved WL12 comparison arm.
The WL08 receipt in PR #216 is historical annotation-only, exposure
unknown; independent acoustic verification and owner effort were not
available. Exact measured scope: five selected historical train families,
159 lines, 2,688 reference units, 2,551 spoken units, 137 rests and 102
excluded before inference. Only two of five families passed scoring
integrity in each arm; at most two valid paired families, below the
preregistered minimum of three. No retries or denominator changes.

| WL13 support | Count |
|---|---:|
| Reference duration strata, units | 2,688 |
| Long annotation units | 82 |
| Matched long units, installed default | 33 |
| Long annotation units without default match | 49 |
| Independent held labels | 0 |
| Independent non-held labels | 0 |
| Sustain-label unknown | 2,688 |
| Valid paired families / required floor | 2 / 3 |

An annotated long unit is not a held vowel. There is no independently
verified repeated attack, quiet decay, accompaniment-tail, held or ordinary
release stratum. Signed release error and p90 by real held/non-held class,
false sustain/miss rates, adjacent onset drift and worst-family effect are
unavailable for a new sustain intervention. Do not estimate a zero harm
rate from absent labels. The measured workload safety gate also failed.

## Existing synthetic safeguards (historical #138)

KA05 is pure, off by default and neither imported into production selection
nor combined with pause logic. It starts from the unchanged KA04 current
allocation, retains all original onsets, unit identity/text, explicit rests,
locks, line bounds and CHECK metadata. Bounded endpoint moves preserve at
least 8 cs; uncertain/invalid/clock-mismatched evidence abstains. It rejects
unsupported geometry and never adds a unit. These are mechanical controls,
not proof of acoustic classification.

Existing frozen synthetic challenge: 12 families/12 lines/24 units; 7 held,
4 non-held (1 repeated and 3 silence) and 1 uncertain. Focus candidate
classified held on 6/7 held and falsely on 1/4 non-held; 5/12 abstained.
Held median absolute release 160 to 20 ms, p90 188 to 28 ms; held mean
signed release -71.43 to -11.43 ms. However non-held median 80 to 100 ms,
p90 128 to 252 ms, mean signed release +75 to +125 ms; excessive non-held
extensions 1 to 2, worst-family joint100 delta -50 percentage points.
Aggregate joint100 18/24 to 22/24 did not clear non-held harm. No onset
drift (0 ms synthetic maximum); exact duration/lock/rest checks were
preserved. KA05 remains NO-GO. Do not tune a variant based on these outcomes.

## Validation and next prerequisites

At source 9819d0dd4147902dc61ffdbd9635a7fa55582131, re-ran the existing
nine KA05 and sixteen KA06 synthetic unit tests in the isolated workspace:
25/25 passed, no inference or real acoustic inputs. Command via workspace
Python guard from the isolated checkout:
python -B -m unittest tests.test_ka05_sustain tests.test_ka06_pauses
No new duplicate synthetic candidate was created because the prior
adverse controls already exercise the requested edge cases.

Before reconsideration: lock WL12 control and register one isolated
sustain switch with pause disabled; obtain separately authorized paired
selected-track acoustic evidence and independently annotated held/repeated
attack/quiet decay/non-held/uncertain strata. Require at least three
integrity-valid paired families and predeclared adequate held and ordinary
safety support; retain ambiguity and original allocation. Reconcile signed
release, false extensions/misses, next onset drift, per-stratum p90 and
worst-family effects with fixed denominators, zero rest/lock/lyric changes,
no absolute review burden regression and full WL10 resource gate. No
recommendation if non-held or family evidence is missing, even if pooled
hits rise. WL21 must record this deferred disposition and preserve stable.

Evidence pointers: PR #216, docs/WL08_WL09_BASELINE_RECEIPT.md and
docs/WL08_WL09_BASELINE_AGGREGATE.json; inference source
26d5d514f5424f49908262b603532301ca459085, aggregate SHA-256
9ba9ca0d17534253092a7459d69dba6048a4b4d7cca33df361bf6619d7864398.
Historical safeguards: docs/KA05_SUSTAIN_RELEASE.md and
docs/KA06_PAUSES_RESTS.md.
