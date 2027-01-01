# V4 decoder oracle: metric glossary

Issue #36 (P0.3), offline validation diagnostics only. This document describes
the scorer's contract and a synthetic example, not measured model performance.

## Inputs and scope

`aegisub_ai.lyrics.v4_oracle.score_trace(trace, *, split, matches, references,
run_index=0)` consumes an in-memory schema-1 decoder trace and one selected
design run. The caller must pass the explicit string `validation`. All other
splits fail before the trace, matches, or references are accessed. The scorer
does not read files, load features/models, perform candidate generation, change
ranking, fit thresholds or call Studio.

The caller must freeze the match mapping independently of candidate text
(e.g. a previously fixed timing-based match). Pass `matches` as an iterable
of objects with `phrase_id` and `reference_id`; pass `references` as an
ID-to-Romaji-text mapping. Both identifiers must be nonempty strings. A
phrase or reference cannot appear in more than one match; unknown IDs or
ambiguous pairings fail rather than being repaired with the candidate text.
Unmatched trace phrases and references remain distinct coverage counts and
private ID lists. This API assumes that the caller has verified split
provenance and frozen the independent match; it cannot infer these properties
from the strings supplied by a caller.

Every text is normalized by the existing `latin` function (lowercase, NFKD,
retain a-z only), then scored with exact character Levenshtein distance.
The pure `cer_distance(a,b)` helper expects already normalized strings and
is equivalent to the existing V4 edit-distance algorithm. Output text must be
identical to its recorded selected candidate, or the baseline fallback, after
normalization; otherwise the inconsistent trace is rejected. Stage outcomes
and stable IDs, not list positions or text equality, identify surviving and
applied candidates.

## Stage metrics

Let **N** be the sum of normalized reference lengths for the fixed matched
phrases. For each phrase, **B** is the incumbent's edit distance, **G** the
minimum distance of the incumbent and all generated proposals (including
generation-stage rejected proposals), **S** the minimum distance of the
incumbent and generation-stage surviving proposals, and **A** the recorded
applied text's edit distance. A set with no proposals still contains the
incumbent fallback for its minimum. The scorer sums integer values across
phrases before dividing by N:

| Metric | Counts / rate |
| --- | --- |
| Incumbent CER | sum(B) / N |
| Generated oracle CER | sum(G) / N |
| Surviving oracle CER | sum(S) / N |
| Applied CER | sum(A) / N |
| Generation filter loss | sum(S - G) / N |
| Design selection gap | sum(A - S) / N |

Both losses are nonnegative on every matched phrase. The identity
sum(G) + sum(S - G) + sum(A - S) = sum(A) must hold. An oracle is a
retrospective upper bound on candidate quality, not a realizable decoder
performance claim. In particular, the surviving set is after **proposal
generation filters**, not after design policy. Selection gap can contain
design thresholds, safety gates, mapping/validation failures, skipped
evaluation and ordering effects. It is not a causal ranking-loss estimate.
The private candidate rows carry each candidate's edit count, generation and
design outcomes/reasons and design rank when present; reason histograms
separately count generation rejections/skips, design rejections/not-evaluated
and fallback reasons.

Exact-hit counts measure phrases at each stage for which B, G, S or A equals
zero, including the incumbent fallback as appropriate. Candidate-only recall
instead counts whether at least one actual generated/surviving candidate has
zero edits, divided by matched phrases. An incumbent served as fallback is not
a candidate hit; a genuinely recorded proposal matching it still counts as
a proposal. Error-only candidate recall uses only phrases with B > 0 as the
denominator. Duplicate normalized texts at separate candidate IDs do not
multiply exact-hit counts; the report includes separate record and distinct
normalized-text counts (summed per matched phrase). Rejected and surviving
generation records are counted separately from design rejected, applied, and
not-evaluated records.

## Changes and harm

- Changed phrase: normalized final text differs from normalized incumbent.
  Improved: A < B; harmful: A > B; neutral changed: different normalized text
  with A = B. Timing-only changes and formatting-only changes are not rewrites.
- Correction precision: improved phrases / changed phrases.
- Exact correction precision: phrases with B > 0 and A = 0 / changed phrases.
- Harmful change rate: harmful phrases / changed phrases.
- Correct-incumbent harm rate: phrases with B = 0 and A > 0 / phrases with B = 0.
- Harmful edits: sum(max(0, A - B)); improvement edits:
  sum(max(0, B - A)); correct-incumbent harm edits: sum(A on B = 0).
- Coverage: matched phrases / reference phrases; trace coverage: matched
  phrases / trace phrases. Unmatched cases are not silently assigned zero
  errors; boundary/split/merge diagnosis belongs to #37.

All rates are explicit objects with integer `numerator`, integer
`denominator`, and fractional `value` (not percent). If the denominator is
zero, `value` is JSON null; integer counts remain visible. A matched empty
normalized reference contributes zero reference characters but can contribute
insertion edits. Exact hit counts remain phrase-based and
`zero_reference_char_phrases` exposes that exceptional denominator case.

## Synthetic comparison

Five hypothetical four-character phrases yield the following additive counts.
These are deliberately fabricated test fixtures, not validation corpus scores.

| Stage | Edits | Ref characters | CER | Exact hits |
| --- | ---: | ---: | ---: | ---: |
| Incumbent | 3 | 20 | 15% | 2 |
| Generated oracle | 0 | 20 | 0% | 5 |
| Surviving oracle | 1 | 20 | 5% | 4 |
| Applied | 4 | 20 | 20% | 2 |

Generation filtering leaves one edit (5 percentage points). The design
selection gap leaves three edits (15 percentage points). Three normalized
texts changed, with one improved and two harmed, so correction precision is
1/3; one of the two initially correct phrases was harmed (1/2). Candidate-only
exact recall is 3/5 generated and 2/5 surviving even though oracle exact rates
include correct incumbent fallbacks.

## Reporting, aggregation and limits

A score returns schema_version, split, run_index, design_config, aggregate
(counts, rates, reason histograms) and private (matched per-phrase IDs and edit
rows, unmatched ID lists). Keep private output, raw trace text, timing rows,
and references local. `aggregate_reports(reports, *, split, run_index=0)`
sums integer counts and reason histograms and recalculates ratios, rejecting
incompatible split/schema/run/config. It returns no private rows. The caller
must provide unique song reports; duplicate songs would double count.
Publish only aggregate results permitted by the project privacy rules, not
individual reference/candidate text or matched identifiers. The scorer has
no writer or replay entrypoint.

Phrase-aligned edit totals differ in general from concatenated whole-song CER:
each phrase boundary constrains the alignment, so a character assigned to the
next phrase cannot be matched across that boundary. The paired subset may also
exclude unmatched phrases, and its denominator is only matched reference
characters. These figures must not replace the existing whole-song CER,
CHECK, timing, regression gate, or frozen test split. No actual validation
replay, training, test measurement or serving change was executed for #36.
