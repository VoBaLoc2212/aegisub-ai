# KA07: Conservative synthetic split/merge suggestions (#135)

Status: **synthetic reversible prototype; defer production suggestions and
fitting**. No production tokenizer, editor serving asset, model, history,
feedback pipeline or installed weights are changed. No actual user data or
frozen evaluation is used. #126 independent imported-reference pairing is
not available to this experiment; the only patterns are from the checked-in
KA02 synthetic universe.

## Source and proposal contract

The pure module aegisub_ai/v2/ka07_segmentation.py reconstructs the actual
KA02 synthetic manifest and fresh segmentation task view via
build_unit_manifest/read_task. It requires synthetic evidence, text scope,
suggestion_only=true, training_authorized=false and exact source cut layout.
Two eligible synthetic examples from two different invented families
supply one split and one merge pattern. The manifest receipt is the already
locked KA02 value:

SHA-256: dbaa157f6a4a420a0f838a2461c079eb79aa3a247ebd1850c9ee7834b831d0e1

There is no external input path, real producer lookup or fit. Pattern keys
are the exact normalized text and ordered current cut positions; the only
observed target cut set is returned. Competing target sets across families
abstain, repeated inputs do not add extra votes, unseen text is unmatched.
One supporting family per pattern demonstrates mechanics, not confidence,
generalization, or a threshold suitable for release.

Use a source-character map over Python Unicode code-point intervals. In
Romaji the mapped normalized text must exactly reproduce the source body
after removing explicit pipe delimiters; the caller retains the whole
original surface and an explicit half-open body span (e.g. anchor prefix
or outer whitespace). Each normalized character maps to one source
character; the map never changes either string. Any explicit pipe locks
the entire line's segmentation, in accord with KA01's tokenizer contract.
For Japanese KA01 exposes only a row-level reading relation, not per-
character invertible reading evidence; even a certain one-to-many reading
abstains. Uncertain readings and spelling/source mismatches abstain and
remain for separate review. No pronunciation or lexical replacement.

Only adjacent Latin/macron letters at legal code-point boundaries are
eligible for changed cuts. Punctuation, whitespace, combining sequences
and internal Romaji digraph-mora cuts are not proposed. Confirmed cuts,
explicit rest endpoints, acoustic gaps, and anchored unit endpoints are
locked. Retain exact existing unit intervals and identities wherever
unchanged. For changed units, interpolate new internal cuts in the existing
unit duration by character count, or merge contiguous unlocked units;
keep positive ordered centiseconds, line bounds, rest units and gaps.
Collapsed units or changes crossing a protected rest/anchor abstain.
New structures receive proposal IDs, not recycled source IDs. These
mechanical allocations are not acoustic timing predictions.

## Explicit local preview (not production)

The checked-in examples/ka07/proposal.json is generated from the synthetic
edge-rest case and exact approved patterns. examples/ka07/preview.js is an
isolated editor-preview prototype, not referenced by the served Studio,
backend routes or production asset allowlists. The synthetic smoke mounts
this panel into the Manual Editor only in an isolated browser fixture.
It independently checks source mapping, legal and locked cuts, line text,
bounds, existing boundary clocks, explicit rests and gaps. Before/proposed
units display exact centisecond ranges. Accept changes only the prototype
copy, Reject retains the exact before copy, Undo restores the exact
original units and durations. No click, including accept, creates a
feedback label or changes any actual Studio timeline, storage or job.
The VI/EN panel states these constraints. A future real opt-in feature
would require verified producer evidence and separate authorization.

## Synthetic results (fixed invented cases)

14 tokenizer-control lines across 13 synthetic cases and one separately
reported manual-editor whole-unit control. Repeat text has distinct
source positions/IDs. Targets are independently specified cut sets,
not used by proposal generation. No acoustic stimuli/fitting. An
intentionally alternate target for the same text and existing cuts exposes
the exact-pattern heuristic's real limitation rather than hiding it.

| Segmentation metric | Current tokenizer | Candidate if accepted |
|---|---:|---:|
| Reference cut TP/FP/FN (13 labeled lines) | 9 / 4 / 0 | 8 / 0 / 1 |
| Cut precision | 9/13 = 69.23% | 8/8 = 100% |
| Cut recall | 9/9 = 100% | 8/9 = 88.89% |
| Offered suggestions / all 14 lines | 0 | 5/14 = 35.71% |
| Correct boundary edits / proposed | not applicable | 4/5 = 80% |
| Correct / required boundary edits | 0/4 | 4/4 |
| Unmatched/uncertain target lines | 1 | 1 |

The separate whole-unit editor control (not a tokenizer output) has one
required split; before TP/FP/FN 0/0/1, after 1/0/0; 1/1 suggestion correct.
All 15 lines reconcile to six suggestions and nine abstentions: explicitly
piped 1, locked confirmed/gap/rest 3, ambiguous Japanese row mapping 1,
uncertain reading 1, unmatched pattern 3. One tokenizer suggestion wrongly
removes a desired cut on the alternate same-text case. This is a
segmentation-only synthetic comparison, not actual speech evidence.

## KA09 timing/workload diagnostic and decision

Run the unchanged KA09 score_recording against the same fixed-ID source
reference for both synthetic mechanics arms. This is a controlled clock
identity check, **not** a registered KA01 effective-default acoustic
comparison: baseline fixture timing is constructed, not inferred, and new
segmentation IDs cannot satisfy the fixed-ID gate. Do not rematch by time
or report reduced unit count as workload improvement. One unscored
segmentation target remains in the fixed-ID structural diagnostic.

| Fixed-ID diagnostic | Before | If every suggestion accepted |
|---|---:|---:|
| Matched line joint 50 / 100 ms (15 reference lines) | 15 / 15 | 15 / 15 |
| Matched unit joint 50 / 100 ms (31 reference units) | 31 / 31 | 20 / 20 |
| Predicted units | 31 | 27 |
| Unmatched reference units | 0 | 11 |
| Extra prediction units | 0 | 7 |
| CHECK lines | 1 | 1 |
| Review units | 2 | 1 |
| Unchecked misses / unchecked predicted units | 0/29 | 6/26 |
| Severe unchecked | 0 | 5 |
| Recordings with structural problems | 0 | 5 |

No fixed-ID structural eligibility, no timing non-regression or workload
claim; candidate is deferred. A new deterministic source-character
projection with independently approved pre-outcome KA09 protocol and
verified #126 pairing would be needed before changed segmentation can
be evaluated for actual timing/workload. The owner must separately
approve any real data access, fitting or rollout. Keep the existing
align_romaji tokenizer, Timing V2 and model artifacts unchanged.

## Reproduce

From the workspace checkout using its local Python environment:

    python -m unittest discover -s tests -p test_ka07_segmentation.py -v
    python -m aegisub_ai.v2.ka07_segmentation
    python -m aegisub_ai.v2.ka07_segmentation --preview-fixture

Node synthetic session tests are appended to
tests/studio_manual_interactions.test.js. The isolated Windows interactive
test is tests/studio_ka07_preview_smoke.cjs. Run it with Node from an
isolated workspace worktree. It injects only the checked-in prototype and
synthetic proposal into the synthetic Manual Editor, verifies explicit
preview, accept/reject/undo, exact rest restoration, unchanged editor
rows/storage, no feedback traffic and no runtime exceptions.
