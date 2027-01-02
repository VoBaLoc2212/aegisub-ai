# WL15 canonical segmentation protocol (#193)

**Status:** synthetic protocol only, candidate selection and real performance deferred.
The earlier KA07 changed-unit comparator failed the fixed-unit identity gate. Do
not reinterpret its synthetic improvement as a real training result. WL02's
five admitted historical annotation-only recordings are not independent acoustic
gold. Actual comparison remains gated on WL04 import accounting, WL06 baseline
and WL07 coverage.

## Frozen design

Use NFC code-point offsets within the exact canonical row; retain each original
source span, explicit pipe cuts, anchored times, rest boundaries and gaps. No
normalization that would change offsets; no inferred inverse Japanese reading.
Illegal cuts inside digraphs, around punctuation/whitespace, in uncertain
reading or in a timed lock are refused. Repeated phrases have separate fixed
registration IDs; never identify a row by repeated text alone. No changes to
audio, lyrics, anchors or timing from a cut-only preview. Reject returns an
isolated exact original snapshot; stale snapshots fail closed. The helper is
not wired into Studio and does not automatically suggest, apply or accept
changes. A future accepted-edit arm requires explicit owner authorization and
a separately verified transaction; no implicit Save consent.

Pre-register the comparison row roster and independently reviewed legal gold
cuts before evaluating a preview. Both arms use the same gold denominator.
Missing/abstaining proposals retain baseline cuts; unknown gold remains a
separate row count and never enters precision/recall. Report TP/FP/FN and
numerator/denominator separately; zero denominator means unavailable.
Coverage is preview rows over all registered rows. Timing support is the
count of unique equal canonical spans/text/rest within identical fixed rows;
split and merge span changes must count as unmatched or extras, never
interpolate timing for a newly proposed unit. Duplicate zero-width rest
intervals abstain; report explicit timing support, not acoustic accuracy.

Synthetic checks exercise changed spans, exact locked boundaries, invalid
grapheme/punctuation/reading cases, repeated text identities, unknown gold
and coverage, stale preview rejects. No measured cohort, owner acceptance,
operation counts or downstream timing claim exists before actual evaluation.
Do not treat proposed cuts as training labels; retain the existing segmenter.

## Reproduction

Run guarded tests from the isolated issue worktree:

    python -B -m unittest tests.test_wl15_segmentation -v

No media, private source, model, frozen payload, or live user project accessed.

## Post-baseline disposition — aggregation only (#216)

**DEFER actual WL15 candidate evaluation; retain installed segmentation.**
This update incorporates the measured Phase B aggregate receipt from #216,
source `26d5d514f5424f49908262b603532301ca459085`. It does not modify that
preregistered run or read its private predictions. The five-family historical
ASS-only cohort covers 159 registered lines and 2688 units. All 15 process
attempts completed, but 9/15 scored invalid and only 2/5 in each arm were
valid for analysis. Default matched 74/159 lines and 938/2688 units, 1750
unmatched reference units and 81 extra valid predicted units. Fusion-off
and enhancement unavailable individually match 937/2688 units, with 1751
unmatched and 79 extra. These unmatched units include invalid-attempt
references; they cannot establish a segmentation error count or identify a
recoverable split or merge. The two valid paired families are below the
three-family diagnostic support floor. WL08 ranked WL15 third among
descriptive hypothesis priorities, and explicitly deferred every Phase C
hypothesis. WL09 proxy workload safety failed; owner-confirmed boundaries,
correction counts, actual editing time, acceptance and independent acoustic
gold remain unavailable.

No real cut comparison ran under WL15: **0 actual accepted/rejected owner
trials, 0 fitted models, 0 actual candidate attempts or new labels**.
Actual cut precision, recall, owner acceptance, preservation rates,
downstream timing, and editing effort remain unavailable, not zero or
synthetic success. The fixed reference roster cannot be extended, changed
or relabeled to make this comparison pass. No additional inference,
acoustic inspection, frozen-data access, or real candidate evaluation is
authorized. Do not use the hypothetical preview as production Studio
behavior, an automatic timing adjustment or a training target.

### Protocol audit and limits of synthetic evidence

Rules digest: `80ee2235ff5df70bc91cc0dfde28906ffd57ec8c536b757f08df23f465b9f086`.
The private scoring helper's input contract is trusted synthetic proposals
returned by the preview helper; it is not a tamper-proof network receipt or
a production accepted-edit transaction. Before a real study, independently
validate exact source binding, legal canonical cuts, protected anchors,
explicit pipes/rests and current revision again at apply time. Replay or
unexpected proposal schema must not become an accepted label. Production
accept/undo/export behavior is not implemented by this module and requires
separate scoped verification. Rejection of an unchanged source returns an
exact copy; stale source is blocked.

The fixed-gold synthetic fixture has three registered rows, two known-gold
and one unknown, one preview and two missing outcomes. Before-cut TP=1,
FP=0, FN=1; after-preview TP=2, FP=0, FN=0, fixed gold denominator 2.
Preview coverage is 1/3. These toy inputs are not generated suggestions
and do not measure real segmentation, owner preference or downstream
timing. A changed two-to-one span example has 2 reference units, 1 predicted
unit, 0 comparable, 2 unmatched reference and 1 extra prediction; no fake
timing correspondence. Repeated text uses distinct IDs; unknown gold
remains visible. Tests cover pipe, confirmed anchor, gap and rest locks,
digraph/combining/whitespace/punctuation and Japanese reading uncertainty,
fixed gold/coverage, stale rejection and original preservation. Canonical
text and explicit boundary preservation are exercised in these guarded
synthetic fixtures only; no measured 100% accepted-edit preservation claim.

### Verification and handoff

Guarded focused suite, isolated base `290a46fa2c450af4fed6c3ecde63e8bef8695c54`:

```text
python -B -m unittest tests.test_wl15_segmentation tests.test_ka07_segmentation --verbose
```

14/14 passed (5 WL15 plus 9 KA07); NEXORA exit 0 on 2027-01-02 UTC.
No production source, serving model, active project, private media or
feedback changed. Attach final PR head and CI receipt after integration.

WL20/WL21/#198 handoff: retain stable; **DEFER** real WL15 candidate.
An authorized future study would require adequate valid paired support,
independently verified canonical cut gold from the same recording and
revision, complete legal cut/lock mapping, a separately approved accepted
edit design with exact undo, and matching timing and effort gates. The
historical run does not supply those obligations. No actual training,
promotion, release or owner enrollment.
