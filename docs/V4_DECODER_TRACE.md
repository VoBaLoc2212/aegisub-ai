# V4 decoder trace schema (version 1)

This diagnostic API is **opt-in and private**. No trace is collected during
normal evaluation or serving; no automatic persistence, logging, artifact
upload, or reference lookup is added. Records contain actual candidate text,
so keep private runs and traces within the authorized local workspace and
publish only aggregate counts. The examples below are synthetic.

## Usage

Create one collector per baseline/song. Generate all phrases in baseline
order (using the same pre-calibration and paired-view inputs as the normal
decoder), then evaluate one or multiple designs:

    from aegisub_ai.lyrics.v4_decode import (
        DecoderTrace, proposals, design, pre_calibration,
    )

    trace = DecoderTrace()
    items = [
        proposals(pre_calibration(line), raw, foreground, lexicon,
                  local=local_views[i], trace=trace, phrase_index=i)
        for i, line in enumerate(baseline["lines"])
    ]
    result, matrix = design(baseline, raw, foreground, items, cfg,
                            lexicon, trace=trace)
    record = trace.to_dict()

If no separate phrase-window logits are available, omit the local argument
exactly as in the ordinary decoder. The optional argument is not a license
to use different data for traced generation. Output result/matrix and
calibration behavior do not depend on trace collection. To rerun the same
proposal set with another config, call design again using the same collector.
A design using a mismatched phrase/proposal set fails rather than silently
misattributing results. No reference is used during this process. Offline
scoring must be separate, joining its own reference to the frozen trace.

## Structure

Top-level:

- schema_version: integer 1.
- generation_counts: unique, rejected, survived, skipped_searches;
  aggregate rejection_reasons and skip_reasons histograms.
- phrases: ordered generation records (one per baseline line).
- design_runs: ordered decision records (zero or more); each has run_index,
  config, phrases and counts.

Generation phrase:

- phrase_index is the zero-based position in the unchanged baseline line
  list, phrase_id is p{phrase_index}. IDs are local to a collector, not
  globally unique song IDs. start/end are baseline centiseconds;
  baseline_text is the normalized Latin string actually compared by
  decoder proposals, not a reference.
- window (when available) is the half-open acoustic frame interval [a,b);
  baseline_scores (when available) contains raw/foreground scores.
- generation_skips contains stage/reason pairs, separate from the candidate
  denominator. An early protected/no-text/invalid-window exit uses stage
  all; greedy agreement skips beam and candidate_scoring; mixed agreement
  on an unflagged line skips beam only; a nonfinite baseline skips scoring.
- candidates includes *all unique strings observed from searches that
  executed*, including an empty string or the unchanged baseline. A
  duplicate source does not create another candidate. candidate_id is
  p{phrase_index}:c{first-seen-index}; sources preserves all matching labels
  in order raw_greedy, foreground_greedy, mixed_greedy, mixed_beam. This
  identity order is not proposal rank. Existing set iteration and stable
  sort precedence are preserved.
- Each candidate has text, outcome (rejected or survived), and reason
  (first rejection, null on survival). Scoring fields are present only
  when calculated: ratio, edit, view_deltas [raw,foreground], prob. A
  surviving candidate also includes units, delta, min_delta, clip,
  spans (half-open frame intervals relative to clip, or null), and
  one-based rank in actual decoder sort order. An unavailable/nonfinite
  scalar is null, not a fabricated zero. Null spans do not imply
  generation rejection: sparse corrections need not use the CTC spans.

Generation first-failure reason codes, following actual evaluation:

- same_as_baseline, empty_text, length_ratio, edit_distance;
- paired_view_delta, nonfinite_view_delta, segmentation;
- nonfinite_baseline (scoring skipped for every observed candidate).
  Greedy agreement's unchanged hypothesis is counted once as
  same_as_baseline; the unexecuted search is recorded only in skips.

Design run:

- config is the actual decoder configuration, run_index is zero-based.
- Each phrase links its survivors by candidate_id and rank.
  applied_candidate_id is null if no correction applied;
  fallback_reason explains this outcome. The original text may remain
  while timing refinement still changes boundaries.
- Candidate outcome is applied, rejected or not_evaluated. The last
  category means a candidate was not visited, never that it failed.
  A rejected candidate has its first failed design rule: delta_threshold,
  min_delta_threshold, prob_threshold, edit_threshold, sparse_mapping,
  aligned_missing_spans, aligned_short_unit, or aligned_span_count.
  The not_evaluated reason is mode_none, recovered, flag_only or
  earlier_candidate_applied. Fallback is mode_none, recovered, flag_only,
  all_candidates_rejected or no_generated_survivors.
- final_text, final_start, final_end, final_review and final_review_reasons
  describe the actual post-design line, prior to any separate calibration.
  The decoder result remains the canonical timing/word representation.
- counts: considered, rejected, applied, not_evaluated, fallback_phrases;
  histograms rejection_reasons, not_evaluated_reasons, fallback_reasons.

## Conservation and synthetic example

"Considered" counts all generation survivors presented to a design, even
ones gated/not visited. It must equal generation survived. For generation:

    unique == rejected + survived

For each completed design:

    considered == rejected + applied + not_evaluated
    considered == generation_counts.survived

to_dict checks conservation and returns an independent copy. Exceptions in
the original decoder are still exceptions; a failed design is not recorded
as a completed run. Only successfully completed traces should be scored.

A synthetic phrase starts with kana. The raw, foreground, mixed and beam
sources all generate kama, which passes both views and segmentation. The
single generation survivor has p0:c0, all four sources and rank 1. If an
aligned mode cannot construct valid spans, the corresponding design
candidate is rejected (aligned_missing_spans) and the phrase reports
all_candidates_rejected. If sparse mode can apply the same candidate, a
separate run records applied_candidate_id p0:c0. Both runs account for
exactly one generation survivor. In both, normal traced and untraced
result/matrix/timing/CHECK output must be identical.

See tests/test_v4_decoder_trace.py for real synthetic CTC evidence, source
deduplication, shortcut/invalid/recovered paths, paired-view rejection,
tie order, first-rule attribution, application, fallback, and exact result,
matrix and post-calibration parity. These are diagnostic mechanics tests,
not evidence of improved recognition, lower CER/CHECK, actual coverage or
a deployable model.
