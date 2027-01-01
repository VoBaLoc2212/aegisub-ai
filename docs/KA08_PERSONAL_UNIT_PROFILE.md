# KA08 synthetic personal unit context-table comparison (#137)

**Disposition: retain the simpler #106 profile.** The one preregistered
synthetic unit variant reduces aggregate residual edit counts but violates
the locked timing safety margins. No real data capture, learned model
weights, optimizer, training, acoustic measurement, frozen-test access,
cloud or production activation was performed.

## Prerequisites and lock

KA01 (#130) froze the With Lyrics path; KA09 (#131) fixes the scoring,
identity, family and non-regression margins. KA02 (#132) routes personal
style away from shared acoustic/text tasks. #106 provides the actual
browser-only median line-offset profile. The existing Studio and all
installed checkpoints remain unchanged.

The synthetic context and fixture/evaluation plan was committed at
5b85b8a0468e5e37dd64fc26f7abf9d876739d5c before the first comparison run.
The only later algorithm-code changes, at
ba340266fb1941c3b80dfbf35659c54f827fd1b5, enforce deterministic source
boundary keys and mark applied copies so they cannot be reapplied or
confirmed as examples. They do not change offsets, context, thresholds,
cohort or timings. A repeated verification asserted identical arm
summaries, residual counts and incremental gates to the first run.

Lock receipt: `72daafae1703fb02f46dbfc25eec33f8a103970bd2d8f57f6847440918e8fabf`.
Toy KA09 registration receipt: `553fd295ba429e244a062e708af7f90037b4499c14079b1f1e056fa7b09dbf63`.

## Synthetic-only local profile

The standalone Node 22 module aegisub_ai/v2/ka08_personal.cjs is not
served by Studio or called by the worker. It uses a caller-owned in-memory
profile, serialized when explicitly requested. The initial switch is off.
Only explicitly confirmed, personal-style synthetic records enter. The
Python fixture calls actual F5 admission and KA02 classification, rather
than treating history or Save as evidence. Every accepted example is
personal_style only, and has profile_only exclusion from every shared KA02
task. No F0 feedback queue, live account or real producer is accessed.

A confirmation is exactly one unambiguous existing contiguous spoken
unit-pair boundary change. Require conserved text, IDs, sequence, rest
flags, line bounds and every other field; no CHECK, split/merge, changed
rest, gap, lock or acoustic label. Context is computed from the **original**
adjacent unit durations, never from the target timing. The key is a
canonical digest of family and source line/adjacent unit identities. A
confirmed newer revision supersedes the old record; a confirmed changed
source drops incompatible family records. Duplicate exact confirmation
does not renew expiry. Withdrawal and expiration recompute from active
records, not accumulated gradients.

| Locked property | Rule |
|---|---|
| Context | short-long / long-short if right-minus-left duration is at least +5 / at most -5 cs, otherwise balanced |
| Accepted observed boundary delta | Nonzero, within +/-15 cs |
| Minimum support | 5 unique source boundaries, at least 3 synthetic families |
| Estimator | Median per family, then median of family medians; integer ties truncated toward zero |
| Abstention | Require nonzero median, at least 75% directional agreement, family MAD <=4 cs; otherwise neutral |
| Applied delta | Clamp median to +/-8 cs (80 ms) |
| Retention | 30 synthetic days; explicit monotonic day, exact replay never extends expiry |
| Store | Version 1, at most 128 examples and 64 KiB; eight fields: key/family/source revision/revision/context/delta/confirmed day/admission receipt; no text or audio |
| Incremental decision | At least 10% residual edge-edit reduction vs #106, no per-family residual harm, and every locked KA09 safety gate + one meaningful KA09 improvement |

Unknown Save/history/Generate/import/export/retry/shared events add no
example. Invalid version, oversized storage and source-key substitution
fail closed. Disable produces neutral result; reset clears the profile.
Expired records are ignored in summary and removed on explicit expiry or
next profile update, not a background timer. A later explicitly confirmed
new record may enter again; no automatic reactivation.

## Copy and controls

The actual #106 JavaScript candidate extraction, reduce, summarize and
propose functions are called unchanged for the line comparator. A shared
synthetic wrapper rejects line-edge shifts that would cross explicit
locked line anchors and skips unsupported zero-character-rest rows.
The unit arm adds only the fixed unit context table **on the same #106
copy**. No other KA candidate is combined.

The proposal operates on copy of the baseline; it never changes global
model, source, supplied IDs/text, sequence, explicit cut locks, rests,
line bounds or locked endpoints. Only a shared contiguous boundary between
two existing unlocked spoken units can change. Clamp to original pair
bounds with positive durations. All simultaneous proposals derive from
the same original clocks; any collapsed/overlapping unit line reverts
entirely. Existing overlapping lines are left untouched. Skip CHECK,
unsupported context, locked cut, anchored endpoint and rest adjacency.
No lossless ASS or acoustic improvement claim.

begin/preview/apply require a current immutable source and current profile.
Apply requires explicit confirmation and an exact digest-bound proposal.
Repeated Apply to the same session is idempotent; a different proposal
requires Undo first. Applied copy and its lines carry ka08_personal_copy
markers and are refused as new input or examples. updateProfile combines
an explicit profile change with undo so disabling/reset/withdrawal cannot
leave a stale applied copy. The marker is not cryptographic provenance if
stripped externally. A future real integration would require independently
verified producer consent and provenance; no such integration is enabled.

## Experiment and results

Six invented fit families contain 18 separately F5-confirmed personal
examples: 12 unit changes, 6 line-edge examples; all 18 excluded from
KA02 shared tasks. Three observations (history, draft, original AI) give
zero votes. The Node subprocess receives only fit confirmations and the
four separate evaluation baseline recordings, never their target rows.
There is no family overlap, ASR or actual model inference. Targets are
stipulated personal preferences, not acoustic truth. Three eval families
agree with the fit context; one has opposing preferences. Includes a timed
rest/CHECK with line anchors, locked cut and unsupported balanced context.

The fit yields #106 line offsets -100/+100 ms (6 examples, 6 families).
Unit offsets: short-long +60 ms, long-short -60 ms, each supported by
6 examples/6 families, 5/6 directional agreement, MAD 0; balanced has
no support. No additional variant or parameter tuning was performed.

| Metric | None | Actual #106 | #106 + unit table |
|---|---:|---:|---:|
| Residual line-edge edits | 32 | 0 | 0 |
| Residual shared unit-edge edits | 8 | 8 | 2 |
| Total residual edits | 40 | 8 | 2 |
| Exact all requested edits by family | 0/4 | 0/4 | 3/4 |
| Profile serialized bytes | 0 | 2,027 | 7,590 (5,563 additional) |

Residual count treats each shared contiguous cut once, not both touching
unit endpoints. Incremental 75% reduction clears the declared 10% threshold.
It does **not** pass timing safety.

### Locked timing metrics

All 20 lines / 44 units remain identifiable in all arms. Each cell shows
start / end / joint hit counts with the original level denominator.

| Hit metric | None | #106 | Unit table |
|---|---:|---:|---:|
| Line +/-50 ms (20) | 4/4/4 | 20/20/20 | 20/20/20 |
| Line +/-100 ms (20) | 20/20/20 | 20/20/20 | 20/20/20 |
| Unit +/-50 ms (44) | 36/36/28 | 36/36/28 | 42/42/40 |
| Unit +/-100 ms (44) | 44/44/44 | 44/44/44 | 42/42/40 |

For both line start and end, q50/q90 absolute errors (ms) are 100/100
without profile and 0/0 for each personalized arm. For both unit start
and end, q50/q90 are 0/60 for none and #106, 0/0 for the unit arm.
There are 0 unmatched references, 0 extra predictions, 0 structural
failures, 4 CHECK / 20 (20%), 12 review units / 44, and 400 cs flagged
duration in each arm. Unchecked joint100 misses are 0/32, 0/32, 4/32
(12.5%); severe unchecked lines 0, 0, 2. Fallback 0/4 in fixture metadata.
Declared fixture runtime totals are 400/404/404 ms; these are **not
measured model runtimes**. Observed local host execution of copy preview,
apply and validation for the four invented records was 5.189, 2.598,
2.456 and 3.533 ms on the final safety-verification run.

Unit joint50 paired equal-family macro delta vs #106 is +300/11 pp
(+27.27 pp; 3 better, 1 same). Unit joint100 is -100/11 pp (-9.09 pp;
0 better, 3 same, 1 worse), worst family -400/11 pp (-36.36 pp). Residual
edits per family #106 = 2,2,2,2; unit = 0,0,0,2. Eight boundaries changed,
4 CHECK lines skipped, 4 locked/rest boundary skips, 4 unsupported
contexts, 0 clamp/unsafe/overlap in this valid scoring cohort. Separate
safety tests exercise clamp, collapse, overlapping and expiry cases.

The registered toy default comparison calls actual KA09 compare once with
the one #137 variant. It is a synthetic protocol replay, not the actual
KA01 worker receipt, not a replacement production comparator. The
separate #106-vs-unit diagnostic reuses locked count, quantile and paired
family logic, and identical gate margins, without falsely relabeling #106
as the default. Both fail start/end/joint unit100, per-family joint100,
unchecked miss and severe unchecked gates. Meaningful joint50 gains do
not waive these failures; arm-specific old-skill receipts and actual
model runtime are unavailable, never invented as passing evidence.

## Verification and next decision

Reproduce in the checkout using Node 22 and existing workspace Python:

    node --check aegisub_ai/v2/ka08_personal.cjs
    node --test tests/ka08_personal.test.cjs
    python -m unittest discover -s tests -p test_ka08_personal.py
    python -m aegisub_ai.v2.ka08_evaluate

Local focused Node 9/9 and Python 6/6; KA02 12/12 and KA09 43/43.
CI runs Node and Python tests with existing requirements, no additional
runtime dependency. Outputs are synthetic aggregate reports; no actual
source/media/model files read. Retain #106 and existing stable With Lyrics
serving. Do not activate KA08, train a shared or personal model, or consume
real user corrections. If reconsidered after separate owner authorization,
first require verified personal examples and independent families, measure
evidence-backed workload and safety against #106, and use a newly locked
evaluation. No automatic fitting, promotion or release is warranted.
