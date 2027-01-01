# V4 fixed-candidate ranking and safe abstention (#41)

## Scope

A development-only validation diagnostic using the existing Control100 and
Expanded108 checkpoints on the original 12 validation rows each. The
[#39 N-best](V4_NBEST_BENCHMARK_REPORT.md) and
[#40 filter protocol](V4_FILTER_BENCHMARK.md) establish a fixed candidate
universe: use only E2/F0 surviving hypotheses. #40 found that isolated length
upper-bound relaxation can recover exact candidates without actual gain;
it is deliberately excluded here. No changed generation filter, no new
hypothesis, no new training/learned rank weights, test access, threshold
tuning, release, deployment or serving change.

The original selected mode is none, so a surviving-oracle gap does not
establish a ranking failure. Evaluate the two existing active diagnostic
configurations independently: sparse (historical config 3) and aligned
(config 6), each with its own E2/F0 baseline. Preserve the selected-none
results as separate historical context only.

## Preregistered policy and features

Every candidate already survived F0. Record a local same-mode rewrite
feasibility result using the existing sparse/aligned implementation:
nonempty valid normalized Romaji units, positive non-overlapping word
intervals ordered within the original line, and original segment index.
Compute the confidence-eligible subset independently of utility using the
existing flag/recovered, mean and minimum view delta, Viterbi probability
and edit thresholds, except for the single explicit R2 ablation below.

| Variant | Policy | Eligibility |
|---|---|---|
| R0 | Existing first eligible candidate in historical rank order | Historical gates, unchanged |
| R1 | Deterministic composite score + explicit keep-original and abstention | All historical gates, unchanged |
| R2 | Same score and abstention; alternate downstream threshold policy | Replace **only** the historical mean-delta floor; still require original min-view, Viterbi probability, edit, review and legal-timing gates |

R2 is **not a pure ranking comparison**. It probes whether the historical
mean CTC improvement gate rather than ordering is the bottleneck.
Under the unchanged positive minimum-view gates, mean delta is already
positive, so the actual mean-delta threshold sent to the original design
for R2 is zero (not an infinite/invalid sentinel). Other thresholds and
all generator filters are untouched.

The fixed utility is a conservative inference-side improvement proxy:

```
utility(candidate) =
    0.60 * minimum independent-view CTC log-likelihood delta
  + 0.40 * mean independent-view CTC log-likelihood delta
  - 0.03 * normalized edit distance to incumbent
  - 0.02 * (1 - Viterbi probability)
utility(keep-original) = 0
```

The CTC deltas are relative to the incumbent on the same acoustic window,
normalized by frame count. The stated weights and margins are fixed
before evaluation, not learned, and the utility is **not** a calibrated
probability of a correct rewrite. Rank only confidence-eligible, timing-
legal candidates. A rewrite requires utility >= 0.02 and a margin >= 0.005
over the second-best eligible candidate or keep-original, whichever is
higher. Exact ties, too-small margin, low gain, missing/nonfinite/inconsistent
ranking evidence, and missing required timing evidence all fall back to
the incumbent; contradictory acoustic views cannot be overridden by a
large mean. No lexical/reference similarity to ground truth, annotation
timing or label-derived rank feature is used. The candidate selection is
made before offline oracle scoring. Rank ordering is deterministic;
source IDs and historical generation ranks remain frozen. A tie never
chooses a rewrite by candidate ID. Rejected and unselected candidates
remain in the private diagnostic trace.

## Input parity and isolated replay

Pin exact #39 and #40 protocol/aggregate/private receipts, the immutable
Phase 0 inputs, the original two model hashes, parent and feature lineage,
the historical source receipts, and the original validation identities.
Checkout LF/CRLF-only source normalization is accepted only if the original
SHA-256 can be reconstructed by pure newline conversion. Re-extract
the same acoustic evidence once, require exact E2 trace parity per song,
materialize the identical F0 evidence and verify F0 proposal contents,
ranks and outcomes. R0 must reproduce the complete actual #40 sparse and
aligned traces and private oracle reports, exact aggregate and whole-song
calibrated counts. A mismatch fails closed and is not interpreted.

R1 and R2 dispatch only the selected proposal (or empty list for explicit
keep) to the existing design; its rewrite, timing refinement, protected
reasons and feature calculations are unchanged. Verify that the original
design actually applied the chosen candidate, applied count agrees, text is
the selected candidate or original fallback, and full pipeline timing
verification passes. The diagnostic trace accounts for **every** frozen F0
survivor even when selection abstains. Verify its generation section
exactly matches E2, and all fixed oracle match identities agree:
131 matched phrases / 3,773 characters / 92 erroneous incumbents / 482
incumbent edits per arm. No new oracle match or reference feeds inference.

## Diagnostics and decision

For each arm, mode and variant, report:
- All 507 live windows: surviving, legal-timing and confidence-eligible
  candidate counts, corresponding phrase counts, multiple-eligible
  opportunities, applied count and fallback/rejection reasons.
- Fixed matched subset: oracle edit minimum including keep-original at
  surviving, timing-legal and confidence-eligible stages, actual applied
  edits, exact corrective hits, and per-stage gaps. Distinguish no better
  eligible option, better eligible alternative but abstained, chosen text
  worse than an eligible oracle alternative, and harmful actual changes.
  R1 must preserve R0 legal/eligibility oracle exactly; an R2 difference is
  attributable to the separate mean-delta policy ablation.
- Matched actual edit counts, precision (undefined when no edits), corrected,
  hurt and unchanged phrases, correct-incumbent harm, paired net/gross
  edit savings vs R0 and harm to an R0-exact phrase.
- Whole-song counts and the five established metrics: CER, CHECK fraction,
  joint hits, severe unchecked, unchecked miss rate. Compare unrounded
  non-regression against both corresponding active R0 and stable original
  baseline, including the existing meaningful-gain rule for the stable
  comparator. Report the historical selected-none result separately.

For CHECK diagnostics only, reconstruct the #40 F0 leave-one-song-out
calibration on the other eleven validation-song outcomes per mode, verify
the original F0 whole-song counts, then freeze those fold fits and the
.32 threshold across R1/R2. This is validation-label-dependent diagnostic
calibration, not ranking-weight training; neither the validation fold's
labels nor any calibration output enters utility, candidate selection or
rank fitting. These development comparisons are not a fresh test.

A development follow-up candidate requires positive net matched actual
savings, no paired gross lost edits, no newly damaged R0-exact line, no
increase in correct-incumbent harm, per-mode R0 non-regression of all five
whole-song metrics, plus complete stable eligibility including meaningful
gain. Report every alternative, negative effects, and the two arms
independently. Do not select an outcome-tuned ranker or lower thresholds
in response to the benchmark. If a mode has no better eligible candidates,
there is no evidence of a ranking bottleneck in that subset; if legal
options fail confidence gating, that is separate from ranking. No
advancement or production change follows even when diagnostic eligibility
is met; the roadmap decision remains #47.

## Reproduce

Run sequentially on CUDA in the existing workspace; requires >=4 GiB
free GPU memory, private fresh outputs and exclusive ComputeLock.

~~~powershell
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_ranking_benchmark --arm control
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_ranking_benchmark --arm expanded
~~~

Exclusive outputs `outputs/training-v4/phase1-ranking/{control,expanded}`:
protocol with immutable input receipts and preregistered settings, aggregate
JSON containing only publishable counts and private JSON containing IDs,
hypotheses, traces and per-song detail. Never publish private JSON or raw
audio, labels, features or checkpoints. Keep incomplete outputs if parity
fails; investigate without outcome-based reruns. Synthetic tests do not
load real validation or test artifacts; CLI has no test option.

## Measured outcome

Both arms passed R0 parity; no candidate qualified. See [final report](V4_RANKING_BENCHMARK_REPORT.md).
