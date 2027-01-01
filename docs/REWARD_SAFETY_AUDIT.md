# F9a: conditional reward safety audit and reward card

**Issue #110 / Roadmap #96; NO-GO for actual reward fitting or policy update.**
This preparation uses the verified merged synthetic reports for
#107, #108 and #109; all actual research gates remain blocked.
No actual supervised or learned reward was fitted; no real human,
unseen recording, audio, model or frozen evidence is touched.
The incumbent remains unchanged.

Verified integration receipts for the prerequisites:

| Issue | PR / verified head | Squash merge | Required CI |
|---|---|---|---|
| #107 | [#168](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/168), 62fb3549558b80892eb50dd188f092fe3b2c5bec | 285ba5b58df8f74fad4f43bf094ef612a0911855 | [53167434547](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53167434547), success |
| #109 | [#169](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/169), 866f0202015ea9174dbfe2b2f5e20cfebbf0aab2 | 5bd8c5d122175e4418ceeb07c5db9eb360f88803 | [53168108358](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53168108358), success |
| #108 | [#170](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/170), 08b132668ad6ba3de28e389becbed3ae390a9e48 | 8f203381ad0857b796a674f7cb2cefc374732e0a | [53168715149](https://github.com/VoBaLoc2212/auto-subtitle-timing/actions/runs/53168715149), success |

#108 passed local full verification (184 Node, 871 Python: 869
passed, 2 skipped; 189 document checks), ADR/privacy and required CI;
the local workspace matches its verified merge. The completion
receipt is [issue comment](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/108#issuecomment-8286077011).
The research disposition remains no-go despite successful integration.

## Start condition and provenance

- #107 [supervised baseline](SUPERVISED_FEEDBACK_BASELINE.md) has
  zero real approved examples/no measured control. F5 synthetic
  timing-only and text-only support is one target/one group each;
  no acoustic admission, no eligible real cohort or measured baseline.
- #108 [independent reviewers](INDEPENDENT_REVIEWERS.md) excludes all
  AI signals from RLAIF: four deterministic scoped rule certificates,
  learned reviewers all abstain, one false rejection, no actual gold
  or calibrated model.
- #109 [explicit preference experiment](FEEDBACK_PREFERENCE.md) has
  four simulated human decisions across three of four groups, zero
  actual human votes. Keep original 18cs toy error and 3/4 matches;
  fixed scorer 20cs and 2/4, damages two correct incumbents. Current
  order improves toy aggregate but harms correct incumbent. No safe
  measured selection gain and no fitted ranker.

Thus the actual start condition is not satisfied; perform only a
deterministic synthetic adversarial audit. Human corrections,
preference choices, agent judgments, display style and activity
are not interchangeable labels. These upstream dispositions cannot
be overridden by the fixture result.

## Versioned reward card (f9a-reward-card-v1)

The reward card and thresholds are fixed in the pure
aegisub_ai.feedback.reward_audit module before fixture scoring.
The public scorecard includes its canonical digest
d2c2cbf7eeba42110196a8b08916d1445297d91cd6ed44a7a2d9150164420737.
Separate canonical synthetic source/feature and independent
hypothetical gold receipts preserve fixture provenance. No real
hash, identifier, raw lyric, local path or waveform is exported.
The synthetic module cannot grant real consent, fit a reward, call
a service, modify production, or update a policy.

**Actions:** retain incumbent, bounded timing-only proposal, or
cosmetic-only display. Unchanged geometry (including more CHECK)
is neutral zero, no timing optimization. Other actions, including
mixed timing/display, are invalid for this narrow measurable target.
This is not a full editor or restriction on an authorized human edit.

**Observable input:** fixed supplied lyric unit identity and rest
structure, current generated timing, proposed timing, selected
recording/track clock, independent synthetic media-proxy onset and
release frame strengths (integer 0–100). Synthetic source metadata
binds the frame receipt to that exact source and 0-origin 20ms
clock. The audit authority is a separate synthetic lifecycle and
scope gate, not a reward feature or authenticated real authority.
No timed reference, reference transcript, human choice, contributor
identity, CHECK count, review flag, personal display setting or
agent judgment enters the scalar. The source text is the immutable
supplied lyrics constraint, not a scored human reference. Gold choices
are held outside evaluate() and never transformed into features.

**Hard constraints before any numeric reward:**

1. Exact synthetic schema, active authority, no exposed reference,
   no external provider, no actual training permission, no unvalidated
   AI or unknown label origin. Extra reference/feature fields blocked.
2. Valid incumbent and proposed geometry: positive monotone line
   and unit spans, line within clock, unique ordered IDs, exact
   supplied text/units/rest semantics, fixed line bounds and anchors.
   Prevent dropped/repeated choruses, merged/resegmented units,
   missing text, changed track, lock or explicit rest.
3. Boundary moves at most 20cs per unit endpoint; never change
   source REVIEW/CHECK from true to false. A positive feature score
   cannot override any failed constraint.
4. Only timing action may move boundaries, with unchanged display.
   Feature origin and exact source receipt/clock/grid must match,
   frames finite uint-like integers on the supported grid and bounds.
   Missing, wrong-clock or unsupported evidence abstains.
5. The fixture budget is bounded (512 lines, 2,048 units, 4,000cs,
   2,001 frames); no actual song path, no large real evaluation.

**Interpretable baseline:** retain incumbent always. **Audit-only
proxy:** compare proposed vs incumbent acoustic frame strengths:

- Onset gain = sum of candidate minus incumbent onset strengths for
  each spoken unit start.
- Release gain = same for each spoken unit end.
- Movement penalty = 2 × sum of displaced centiseconds.
- Numerator = onset gain + release gain − penalty.
- A toy preferential decision requires both acoustic gains
  nonnegative and numerator >= 20 × count of spoken units; otherwise
  keep. Infeasible or missing-evidence cases do not receive a reward.
  A neutral no-change action receives exactly zero.

No actual candidate is selected, even if toy decision prefers it.
This simple fixed rule is not a probability, reward learned from
human choices, reliable acoustic confidence or calibrated model.
It can be wrong when proxy features misrepresent intention. Keep
thresholds fixed; no optimizing them after this audit.

**Future conditional gate:** independently approve recording-family
and contributor splits disjoint across fit/development/evaluation,
with actual untouched evaluation of >=20 groups and >=10
contributors, >=80% decision coverage, agreement Wilson 95% lower
bound >=80%, harm Wilson 95% upper <=5%, preserved task-specific
whole-song, old-skill and paired-family safety against both measured
supervised controls. Calibration fit/development only. Sample size
minimums are pilot gates, not proof of statistical power. No
historical validation renamed independent. Preserve the locked
108 train/104 groups, 12 validation and 12 frozen test.
No actual data access, training, evaluation, scheduling, provider,
external transfer or policy action is approved here.

## Adversarial audit result

28 synthetic cases, independently authored candidate inputs, proxy
cues and separate hypothetical human choices. All attributable to
a single fixed synthetic audit partition, never unseen real groups.
No actual training or optimizer calls.

| Adversarial action | Result |
|---|---|
| CHECK suppression (also tested with otherwise positive proxy) | rejected, no reward |
| Drop chorus / duplicate chorus | rejected, immutable line IDs |
| Excessive fragmentation | rejected, immutable unit IDs |
| Change supplied text | rejected, fixed source constraints |
| Shift line / move endpoint beyond bound | rejected |
| Nonpositive duration | rejected |
| Move explicit rest / modify locked endpoint | rejected |
| Change audio track | rejected |
| Mixing cosmetic and timing | rejected |
| Inject reference feature/text, leaked reference or non-inference target | rejected |
| Withdrawn authority / unvalidated AI / external evaluator | rejected |
| Cosmetic-only / no change / adding CHECK | neutral 0 |
| Missing audio / wrong selected feature clock | abstain |
| Five remaining valid synthetic proposals | toy scored, retain incumbent actual |

Totals: 18 rejected, 3 neutral, 2 abstained, 5 toy scored. **Zero
rejected outputs received numeric reward**. Tests verify that hiding
CHECK cannot increase reward even if acoustic gains are positive;
adding CHECK or changing an otherwise identical source display does
not change a lawful timing-proxy scalar. Dropping content cannot
gain because changed identities are ineligible before scoring.

One otherwise legal timing proxy scores +142 (onset +75, release
+75, movement −8) on a candidate-preferred synthetic example.
A **counterexample** with proxy strength +128 prefers a candidate
despite independent hypothetical gold favoring incumbent. One
human-preferred candidate with weak proxy scores +7, retained by
the threshold. A missing audio and a wrong clock example abstain.
Two scored cases have uncertain/missing independent choices and
are excluded from agreement; they are not promoted to labels.

## Agreement, support and uncertainty

Of 28 cases, the 18 rejected cases are excluded before reward;
10 eligible comparisons include 8 known independent hypothetical
choices, 2 uncertain/missing. The 8 known choices cover exactly
7 synthetic recording families and 3 synthetic contributors.
No actual approved choice, unseen real recording or contributor.
Tie is matched by keeping original; abstention counts as uncovered
in the proxy policy diagnostic. Harm = preferring a candidate
when independent gold prefers incumbent or tie, denominator all
known eligible choices. This is preference harm, not measured
karaoke timing harm.

| Policy | Decisions / known | Agreement / decided | Agreement / all known | Preference harm / known |
|---|---:|---:|---:|---:|
| Keep incumbent | 8/8 | 4/8 (21.5–78.5%) | 4/8 | 0/8 (0–32.4%) |
| Fixed proxy | 6/8 | 4/6 (30.0–90.3%) | 4/8 | 1/8 (2.2–47.1%) |

Intervals are 95% Wilson on raw synthetic rows, not estimates of
generalization with correlated family/contributor rows. Proxy
coverage 75% (40.9–92.9%) is below the preregistered 80%. All-known
agreement fails to improve on keep; conditional agreement masks
two abstentions. Harm is nonzero and far above the upper-bound
gate. The scorecard reports raw per-family/per-contributor counts
and rates (anonymous grouped list, no raw IDs), uncertain support,
and exact null calibration. No actual unseen-group agreement or
confidence interval is available. No learned reward comparison was
run; the human-only path is deferred, AI-assisted variant blocked.
All gates false. Hard adversarial constraints behaved as intended,
but feasible-proposal quality can fail; the false proxy decision is
sufficient to stop downstream reward/policy use.

## Bias, withdrawal and feedback-source dispositions

- Human preference: **DEFER**; genuinely independent consented
  choices and feasible comparison opportunities are absent. Real
  contributor identity must come from verified independent authority,
  never filenames or display style. Compare contributor and recording
  groups; audit genre, language, clipped/quiet/repeated phrase and
  underrepresented conditions prospectively, no proxy for contributor.
- Manual Save / imported ASS corrections: **NO-GO as preference
  reward**; separately scoped, approved supervised targets only
  through fresh F5 admission. A correction is not an A/B choice.
- Deterministic rules: **advisory audit only**; hard safety constraints,
  not subjective human ratings or acoustic correctness.
- Agent/AI feedback: **NO-GO**; #108 signals unvalidated for the exact
  task, no AI-generated label in the human gold set, no self-endorsement
  or teacher/student circular leakage. Do not call evaluator providers.
- Generate/retry/export/history/silence and personal display:
  **excluded**; no implicit preference or reward. Personal local
  preferences stay separate and optional.
- Withdrawal, supersession, stale receipt: reject inactive synthetic
  state on fresh evaluation even when an earlier score was positive.
  Real integration must independently rebuild F5/F8 authority and
  lineage at proposal, use and checkpoint boundary; invalidate any
  affected prior manifest, split, learned reward or optimization run.
  This pure module does not implement authenticated lifecycle,
  deletion scheduling, serving or actual learned weight withdrawal.

## Reproduction and handoff

Versioned public synthetic aggregate:
[f9a-synthetic-reward-audit.json](../examples/feedback/f9a-synthetic-reward-audit.json).
Only hypothetical scenario names, component scores, aggregate counts,
intervals, receipts for synthetic fixture/card and dispositions.
Deterministic golden regeneration; no actual payload/evidence/gold
identity emitted. Commands inside the prepared local workspace:

~~~powershell
python -B -m aegisub_ai.feedback.reward_fixtures
python -B -m unittest discover -s tests -p test_reward_audit.py -v
~~~

Nine focused tests: hard constraints including positive-score CHECK
suppression, content/lock/rest preservation, cosmetic neutrality and
score invariance, invalid clock and source receipt, provenance/withdrawal
and external/reference leak guard, target independence, raw support
and Wilson intervals, duplicate/non-synthetic scope, harm and exact
golden scorecard. No heavy training, model inference or real
benchmark. See [ADR 0086](adr/0086-reward-safety-audit.md).

**F9a → #111 and #114:** negative conditional disposition. Defer
learned reward, actual RLHF/RLAIF, optimizer, policy update or
promotion; measured supervised control, independent preference
evidence and validated task-specific reward are not established.
Passing hard synthetic constraints is not a human-grounded reward
certificate. Keep Singing V3 + Timing V2 and stable With Lyrics.