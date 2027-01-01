# F7: independent reviewer interface and synthetic eligibility scorecard

**Issue #108 / Roadmap #96; decision: all AI signals unvalidated,
excluded from RLAIF.** Prerequisite #105 final synthetic producer
matrix at 7f7e68bbb359f482542d05521e19cf885973b233 has 15 inputs,
3 admitted synthetic task targets, zero real examples, zero acoustic
admissions and zero final producer preference votes. The three
targets are not independent acoustic gold or authority to train.

## Scope-specific interfaces

The pure module aegisub_ai.feedback.reviewers defines four separate
task versions, explicit input schema, a deterministic implementation
and an unavailable learned-reviewer implementation per task. No
provider, file access, model inference, fitting, serving connection or
feedback queue write. Inputs are bounded synthetic projections with
task and payload, synthetic SHA-256 receipt verified over canonical
payload, and a separate lineage descriptor; no gold or reference
timing field. Available input names, version, task, decision
(accept/reject/abstain), reason and confidence are recorded. The
synthetic hash is an integrity receipt, not real data authorization.
All learned reviewers abstain even when deterministic inputs exist.

| Task | Deterministic proof scope | Abstention and non-claim |
|---|---|---|
| ASS validity | Narrow generated single-track v4+ Dialogue with timestamp, positive span, field and karaoke tag syntax | Unsupported overrides/effects/format or missing dialogue; not complete ASS dialect compliance, lyric/timing quality or stylistic preference |
| Timing consistency | Verified cs track clock, legal positive monotone unit spans, explicit anchors unchanged | Valid geometry is not evidence of correct singing alignment. Valid lead-ins and explicit rests are not damage. Missing audio or synthetic audio-presence flag without calibrated evidence leads to abstention |
| Lyric agreement | Exact supplied text or explicitly accepted alternate spelling against stable source identity | Missing supplied text or repeated phrase with ambiguous identity. The rule cannot infer an unlisted equivalent spelling or judge transcription |
| Segmentation | Exact explicitly supplied ordered units and rests against stable identity | Unspecified/uncertain division, unavailable source or ambiguous repeated identity. Does not infer acoustic syllable boundaries |

Each determinate rule certificate has confidence=1 only for the
specified rule, not a probability of human correctness. Learned
confidence is unavailable. The scorecard records empirical
agreement on the certificate bin with support and intervals;
probability calibration (ECE, Brier, learned reliability curve)
is unavailable and explicitly null, never filled in using rule
certainty.

## Independence and routing

Exact schema checks reject unexpected reference/gold payload fields;
synthetic lineage checks block same producer/reviewer, shared
teacher ancestry, self ancestry, circular teacher/student, exposed
reference and any external provider. Invalid/missing input, clock,
identity, receipt, authority descriptor or unsupported scope abstain.
Lineage here is a synthetic test assertion, not independently
authenticated model provenance. Actual use would need independent
source/lineage attestation, human review evidence and separate
authorization.

The separate adjudication scorer takes two independently authored
hypothetical assessor decisions per case and never feeds them to a
reviewer. Disputed/unknown gold remains unscored; duplicate case IDs
rejected; clustered support grouped by recording family. Matching
review subject receipts required for conflict routing. A discrepant
pair, abstention, invalid confidence or previously verified human
correction routes to human review without changing human work.
Rule-only agreement is advisory; no review result can grant consent,
enter the human gold set, modify verified human labels, authorize
fitting or become RLAIF evidence. No external evaluator is enabled.
Deterministic checks can report structural defects, not endorse
model-generated corrections as correct.

## Preregistered scorecard and thresholds

The rules fix >=20 distinct recording families per task,
>=10 damaged and >=10 valid families, >=80% known-gold coverage,
95% Wilson lower bound for damage precision >=0.90, 95% Wilson upper
bounds for false acceptance and false rejection <=0.05.
Independent actual human gold and independently calibrated reviewer
are required in addition. None can be met by invented supervision.
Wilson intervals use the raw row denominators for descriptive
diagnostics; rows of one family are not independent. Family support
and family any-harm rates are reported separately; no inference of
population uncertainty from clustered toy cases. The raw denominator
includes abstentions in damage/valid harm exposure, while precision
conditions on predicted rejection; coverage is reported separately,
so abstaining cannot masquerade as correctness.

Positive means a genuinely damaged row; reject is a predicted
damage. Two agreed known synthetic assessor labels define the
diagnostic gold. The 36 independent fixture cases cover 29 known,
3 disputed, 4 unknown. All counts are synthetic:

| Task | All / known / disputed / unknown | Independent known families |
|---|---:|---:|
| ASS validity | 9 / 7 / 1 / 1 | 6 |
| Timing consistency | 8 / 6 / 1 / 1 | 6 |
| Lyric agreement | 9 / 8 / 0 / 1 | 8 |
| Segmentation | 10 / 8 / 1 / 1 | 8 |

| Rule task | True reject | False reject | True accept | False accept | Abstain damaged | Abstain valid |
|---|---:|---:|---:|---:|---:|---:|
| ASS validity | 4 | 0 | 2 | 0 | 0 | 1 |
| Timing consistency | 2 | 0 | 0 | 0 | 1 | 3 |
| Lyric agreement | 2 | 1 | 2 | 0 | 1 | 2 |
| Segmentation | 2 | 0 | 2 | 0 | 1 | 3 |

| Rule task | Known coverage (95% Wilson) | Reject precision (95% Wilson) | False accept / damaged | False reject / valid |
|---|---|---|---:|---:|
| ASS validity | 6/7 (48.7–97.4%) | 4/4 (51.0–100%) | 0/4 | 0/3 |
| Timing consistency | 2/6 (9.7–70.0%) | 2/2 (34.2–100%) | 0/3 | 0/3 |
| Lyric agreement | 5/8 (30.6–86.3%) | 2/3 (20.8–93.9%) | 0/3 | 1/5 |
| Segmentation | 4/8 (21.5–78.5%) | 2/2 (34.2–100%) | 0/3 | 0/5 |

ASS 0/4 false acceptance still has a 49.0% upper bound; denominator
3 has 56.1%, not evidence of a safe harm rate. Lyric agreement
falsely rejects a human-acceptable but unlisted alternate spelling
(1/5 false reject, Wilson 3.6–62.4%). Exact-source preservation
cannot establish linguistic equivalence. Retain this failure, not
a post-hoc change to the rule. Missing audio matters: a valid
intentional lead-in and wrong vocal onset have indistinguishable
geometry; both correctly abstain. Repeated phrase identity and
uncertain splits abstain. Explicit accepted spelling is accepted;
explicit rest removal and unit recut are rejected.

Assessor disagreement among two known independent hypothetical
labels is 1/8 ASS, 1/7 timing, 0/8 lyrics, 1/9 segmentation.
No reviewer-pair comparison is possible: learned abstains on
all 36, pair coverage 0 for every task and disagreement undefined
rather than zero. Learned confusion: all known damaged and valid
are abstained (ASS 4/3, timing 3/3, lyrics 3/5, segmentation 3/5),
zero determinate. All 36 route human review. Explicit synthetic
conflict and low-confidence routing tests verify behavior even
without a calibrated second reviewer.

## Reproduction and handoff

Public versioned scorecard:
[examples/feedback/f7-synthetic-scorecard.json](../examples/feedback/f7-synthetic-scorecard.json).
It contains only aggregate synthetic counts, task rules, rates,
denominators, confidence intervals, reasons, gates and decisions;
no source payload, lyric, audio, path, raw content receipt or identity.
Repeat runs and a fresh-process golden test reproduce it exactly.

~~~powershell
python -B -m aegisub_ai.feedback.reviewer_fixtures
python -B -m unittest discover -s tests -p test_feedback_reviewers.py -v
~~~

Ten focused tests cover task scope and all acceptance cases,
invalid clock, missing audio, explicit lead-in/rest, alternate
spellings, repeated ambiguity, uncertain split, lineage/reference
and external guards, payload receipt, conflict and correction lock,
no consent/AI-gold elevation, duplicate case rejection, raw counts,
Wilson denominators, golden scorecard and no-go status.

**F7 → #110/#111:** all four deterministic rule certificates and
all unavailable learned reviewer signals remain unvalidated for AI
feedback; no RLAIF target, reward, preference or consent is inferred.
Deterministic structural diagnostics are not evaluation of human
preference. Need independently verified human-reviewed recording
families, independently bound task evidence, real calibration,
recording-family analysis, conflict adjudication, complete regression
evidence and separately authorized scope for any actual learning.
No real data, model, external call, frozen test, serving or release
change. Carry forward to #114 final report and keep stable.