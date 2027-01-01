"""Offline, validation-only oracle over an already fixed phrase matching.

No model, feature, file, or network loading. Never feed these labels or scores
back into generation or ranking. Report private rows only within the workspace.
"""
import json
from collections import Counter

from ..v2.units import latin


def _validation_only(split):
    if split != "validation":
        raise ValueError("Decoder oracle accepts validation only")


def cer_distance(a, b):
    """Exact character Levenshtein, equivalent to cer_distance; no torch import."""
    if len(a) < len(b):
        a, b = b, a
    row = list(range(len(b) + 1))
    for i, c in enumerate(a, 1):
        next_row = [i]
        for j, d in enumerate(b, 1):
            next_row.append(min(row[j] + 1, next_row[-1] + 1, row[j - 1] + (c != d)))
        row = next_row
    return row[-1]


def _id(value):
    if not isinstance(value, str) or not value:
        raise ValueError("Nonempty string ID required")
    return value


def _index(rows, key):
    result = {}
    for row in rows:
        ident = _id(row[key])
        if ident in result:
            raise ValueError(f"Duplicate {key}")
        result[ident] = row
    return result


def _text(value):
    if not isinstance(value, str):
        raise ValueError("Text must be a string")
    return latin(value)


_COUNT_KEYS = (
    "trace_phrases", "reference_phrases", "matched_phrases", "unmatched_phrases",
    "unmatched_references", "zero_reference_char_phrases", "reference_chars",
    "incumbent_edits", "generated_min_edits", "surviving_min_edits", "applied_edits",
    "generation_filter_loss_edits", "design_selection_gap_edits",
    "incumbent_exact_hits", "generated_exact_hits", "surviving_exact_hits", "applied_exact_hits",
    "generated_candidate_exact_hits", "surviving_candidate_exact_hits",
    "incumbent_error_phrases", "generated_candidate_error_exact_hits",
    "surviving_candidate_error_exact_hits",
    "generated_candidates", "surviving_candidates", "generation_rejected_candidates",
    "generated_distinct_texts", "surviving_distinct_texts", "skipped_searches",
    "design_rejected_candidates", "design_not_evaluated_candidates", "design_applied_candidates",
    "fallback_phrases", "changed_phrases", "improved_phrases", "harmful_phrases",
    "neutral_changed_phrases", "harmful_edits", "improvement_edits",
    "correct_incumbent_harmed_phrases", "correct_incumbent_harm_edits",
    "exact_correction_phrases",
)
_REASON_KEYS = ("generation_rejection", "generation_skip", "design_rejection",
                "design_not_evaluated", "fallback")


def _rate(numerator, denominator):
    return dict(numerator=numerator, denominator=denominator,
                value=numerator / denominator if denominator else None)


def _summary(counts, reasons):
    # Conservation applies equally to a single report and reduced counts.
    equalities = (
        ("trace_phrases", "matched_phrases", "unmatched_phrases"),
        ("reference_phrases", "matched_phrases", "unmatched_references"),
        ("surviving_min_edits", "generated_min_edits", "generation_filter_loss_edits"),
        ("applied_edits", "surviving_min_edits", "design_selection_gap_edits"),
        ("generated_candidates", "surviving_candidates", "generation_rejected_candidates"),
        ("matched_phrases", "design_applied_candidates", "fallback_phrases"),
        ("surviving_candidates", "design_rejected_candidates", "design_applied_candidates",
         "design_not_evaluated_candidates"),
        ("changed_phrases", "improved_phrases", "harmful_phrases", "neutral_changed_phrases"),
    )
    if any(counts[k] != sum(counts[p] for p in rest) for k, *rest in equalities):
        raise ValueError("Inconsistent oracle aggregate counts")
    if counts["incumbent_edits"] + counts["harmful_edits"] != counts["applied_edits"] + counts["improvement_edits"]:
        raise ValueError("Inconsistent harm/improvement counts")
    # All rate values are fractions, not percentages. Counts are additive.
    rate_pairs = {
        "coverage": ("matched_phrases", "reference_phrases"),
        "trace_coverage": ("matched_phrases", "trace_phrases"),
        "incumbent_cer": ("incumbent_edits", "reference_chars"),
        "generated_oracle_cer": ("generated_min_edits", "reference_chars"),
        "surviving_oracle_cer": ("surviving_min_edits", "reference_chars"),
        "applied_cer": ("applied_edits", "reference_chars"),
        "generation_filter_loss": ("generation_filter_loss_edits", "reference_chars"),
        "design_selection_gap": ("design_selection_gap_edits", "reference_chars"),
        "incumbent_exact_rate": ("incumbent_exact_hits", "matched_phrases"),
        "generated_oracle_exact_rate": ("generated_exact_hits", "matched_phrases"),
        "surviving_oracle_exact_rate": ("surviving_exact_hits", "matched_phrases"),
        "applied_exact_rate": ("applied_exact_hits", "matched_phrases"),
        "generated_candidate_recall": ("generated_candidate_exact_hits", "matched_phrases"),
        "surviving_candidate_recall": ("surviving_candidate_exact_hits", "matched_phrases"),
        "generated_candidate_error_recall": ("generated_candidate_error_exact_hits", "incumbent_error_phrases"),
        "surviving_candidate_error_recall": ("surviving_candidate_error_exact_hits", "incumbent_error_phrases"),
        "correction_precision": ("improved_phrases", "changed_phrases"),
        "exact_correction_precision": ("exact_correction_phrases", "changed_phrases"),
        "harmful_change_rate": ("harmful_phrases", "changed_phrases"),
        "correct_incumbent_harm_rate": ("correct_incumbent_harmed_phrases", "incumbent_exact_hits"),
    }
    return dict(counts={k: counts[k] for k in _COUNT_KEYS},
                rates={k: _rate(counts[a], counts[b]) for k, (a, b) in rate_pairs.items()},
                reasons={k: dict(sorted(reasons[k].items())) for k in _REASON_KEYS})


def score_trace(trace, *, split, matches, references, run_index=0):
    """Score one saved trace/run on immutable external one-to-one matches.

    matches: iterable of {phrase_id, reference_id}; references: ID -> text.
    Matching must be independently frozen before inspecting candidates. The
    caller supplies only IDs, and no edit distance can change their pairing.
    Output aggregate is publishable only under the project's privacy policy;
    private rows/IDs never leave the workspace. No inputs are mutated.
    """
    _validation_only(split)
    if type(trace["schema_version"]) is not int or trace["schema_version"] != 1:
        raise ValueError("Unsupported trace schema")
    if type(run_index) is not int or run_index < 0:
        raise ValueError("Invalid run index")
    phrases = _index(trace["phrases"], "phrase_id")
    refs = {_id(key): value for key, value in references.items()}
    pairs = _index(matches, "phrase_id")
    used_refs = set()
    for pid, pair in pairs.items():
        rid = _id(pair["reference_id"])
        if pid not in phrases or rid not in refs:
            raise ValueError("Unknown matched phrase or reference ID")
        if rid in used_refs:
            raise ValueError("Ambiguous match: repeated reference ID")
        used_refs.add(rid)

    # Freeze all normalized references before touching candidate text.
    refs = {key: _text(value) for key, value in refs.items()}
    runs = {}
    for run in trace["design_runs"]:
        key = run["run_index"]
        if type(key) is not int or key < 0 or key in runs:
            raise ValueError("Invalid or duplicate design run index")
        runs[key] = run
    if run_index not in runs:
        raise ValueError("Unknown design run")
    config = json.loads(json.dumps(runs[run_index]['config'], allow_nan=False))
    if not isinstance(config, dict):
        raise ValueError('Design config must be an object')
    design = _index(runs[run_index]['phrases'], 'phrase_id')
    if design.keys() != phrases.keys():
        raise ValueError("Design and generation phrase IDs differ")

    counts = Counter(trace_phrases=len(phrases), reference_phrases=len(refs),
                     matched_phrases=len(pairs), unmatched_phrases=len(phrases)-len(pairs),
                     unmatched_references=len(refs)-len(used_refs))
    reasons = {k: Counter() for k in _REASON_KEYS}
    rows = []
    for pid, phrase in phrases.items():
        generated = _index(phrase["candidates"], "candidate_id")
        survivor_ids = {cid for cid, c in generated.items() if c["outcome"] == "survived"}
        if any(c["outcome"] not in ("survived", "rejected") for c in generated.values()):
            raise ValueError("Invalid generation outcome")
        decision = design[pid]
        policy = _index(decision["candidates"], "candidate_id")
        if policy.keys() != survivor_ids:
            raise ValueError("Design candidate IDs must equal generation survivors")
        if any(c["outcome"] not in ("rejected", "applied", "not_evaluated") for c in policy.values()):
            raise ValueError("Invalid design outcome")
        ranks = [c["rank"] for c in policy.values()]
        if any(type(rank) is not int or rank < 0 for rank in ranks) or len(set(ranks)) != len(ranks):
            raise ValueError("Invalid or duplicate design rank")
        for c in generated.values():
            if c["outcome"] == "rejected":
                _id(c["reason"])
            elif c["reason"] is not None:
                raise ValueError("Survivor has a rejection reason")
        for c in policy.values():
            if c["outcome"] == "applied":
                if c["reason"] is not None:
                    raise ValueError("Applied candidate has a rejection reason")
            else:
                _id(c["reason"])
        for skip in phrase["generation_skips"]:
            _id(skip["stage"])
            _id(skip["reason"])
        selected = decision["applied_candidate_id"]
        applied_ids = {cid for cid, c in policy.items() if c["outcome"] == "applied"}
        if selected is not None:
            _id(selected)
        if applied_ids != ({selected} if selected is not None else set()):
            raise ValueError("Inconsistent applied candidate ID")
        if selected is None and not isinstance(decision["fallback_reason"], str):
            raise ValueError("Missing fallback reason")
        if selected is not None and decision["fallback_reason"] is not None:
            raise ValueError("Applied candidate has a fallback reason")
        baseline = _text(phrase["baseline_text"])
        texts = {cid: _text(c["text"]) for cid, c in generated.items()}
        final = _text(decision["final_text"])
        if final != (baseline if selected is None else texts[selected]):
            raise ValueError("Final text inconsistent with recorded choice")
        if pid not in pairs:
            continue  # coverage only; no oracle metrics without a reference

        rid = pairs[pid]["reference_id"]
        ref = refs[rid]
        incumbent_edits = cer_distance(ref, baseline)
        edits = {cid: cer_distance(ref, value) for cid, value in texts.items()}
        generated_min = min([incumbent_edits, *edits.values()])
        surviving_min = min([incumbent_edits, *(edits[cid] for cid in survivor_ids)])
        final_edits = cer_distance(ref, final)
        filtering = surviving_min - generated_min
        selection = final_edits - surviving_min
        if filtering < 0 or selection < 0:
            raise ValueError("Invalid oracle stage ordering")
        generated_hit = any(e == 0 for e in edits.values())
        survivor_hit = any(edits[cid] == 0 for cid in survivor_ids)
        changed = final != baseline
        improved = final_edits < incumbent_edits
        harmed = final_edits > incumbent_edits
        counts.update(dict(
            zero_reference_char_phrases=int(not ref), reference_chars=len(ref),
            incumbent_edits=incumbent_edits, generated_min_edits=generated_min,
            surviving_min_edits=surviving_min, applied_edits=final_edits,
            generation_filter_loss_edits=filtering, design_selection_gap_edits=selection,
            incumbent_exact_hits=int(incumbent_edits == 0), generated_exact_hits=int(generated_min == 0),
            surviving_exact_hits=int(surviving_min == 0), applied_exact_hits=int(final_edits == 0),
            generated_candidate_exact_hits=int(generated_hit), surviving_candidate_exact_hits=int(survivor_hit),
            incumbent_error_phrases=int(incumbent_edits > 0),
            generated_candidate_error_exact_hits=int(incumbent_edits > 0 and generated_hit),
            surviving_candidate_error_exact_hits=int(incumbent_edits > 0 and survivor_hit),
            generated_candidates=len(generated), surviving_candidates=len(survivor_ids),
            generation_rejected_candidates=len(generated)-len(survivor_ids),
            generated_distinct_texts=len(set(texts.values())),
            surviving_distinct_texts=len({texts[cid] for cid in survivor_ids}),
            skipped_searches=len(phrase["generation_skips"]),
            design_rejected_candidates=sum(c["outcome"] == "rejected" for c in policy.values()),
            design_not_evaluated_candidates=sum(c["outcome"] == "not_evaluated" for c in policy.values()),
            design_applied_candidates=len(applied_ids), fallback_phrases=int(selected is None),
            changed_phrases=int(changed), improved_phrases=int(improved),
            harmful_phrases=int(harmed), neutral_changed_phrases=int(changed and not (improved or harmed)),
            harmful_edits=max(0, final_edits-incumbent_edits),
            improvement_edits=max(0, incumbent_edits-final_edits),
            correct_incumbent_harmed_phrases=int(incumbent_edits == 0 and harmed),
            correct_incumbent_harm_edits=final_edits if incumbent_edits == 0 else 0,
            exact_correction_phrases=int(incumbent_edits > 0 and final_edits == 0),
        ))
        for c in generated.values():
            if c["outcome"] == "rejected":
                reasons["generation_rejection"][_id(c["reason"])] += 1
        for skip in phrase["generation_skips"]:
            reasons["generation_skip"][_id(skip["stage"])+":"+_id(skip["reason"])] += 1
        for c in policy.values():
            if c["outcome"] in ("rejected", "not_evaluated"):
                reasons["design_not_evaluated" if c["outcome"] == "not_evaluated" else "design_rejection"][_id(c["reason"])] += 1
        if selected is None:
            reasons["fallback"][_id(decision["fallback_reason"])] += 1
        rows.append(dict(
            phrase_id=pid, reference_id=rid, reference_chars=len(ref),
            incumbent_edits=incumbent_edits, generated_min_edits=generated_min,
            surviving_min_edits=surviving_min, applied_edits=final_edits,
            generation_filter_loss_edits=filtering, design_selection_gap_edits=selection,
            generated_candidate_exact_hit=generated_hit, surviving_candidate_exact_hit=survivor_hit,
            applied_candidate_id=selected, fallback_reason=decision["fallback_reason"],
            changed=changed, improved=improved, harmed=harmed,
            candidates=[dict(candidate_id=cid, edits=edits[cid],
                             generation_outcome=c["outcome"], generation_reason=c["reason"],
                             rank=policy[cid]['rank'] if cid in policy else None,
                             design_outcome=policy[cid]['outcome'] if cid in policy else None,
                             design_reason=policy[cid]["reason"] if cid in policy else None)
                        for cid,c in generated.items()],
        ))
    return dict(schema_version=1, split=split, run_index=run_index, design_config=config,
                aggregate=_summary(counts, reasons),
                private=dict(phrases=rows, unmatched_phrase_ids=sorted(phrases.keys()-pairs.keys()),
                             unmatched_reference_ids=sorted(refs.keys()-used_refs)))


def aggregate_reports(reports, *, split, run_index=0):
    """Sum same-design report counts across songs before computing rates.

    Caller is responsible for unique song inputs; design configs must match.
    No private rows are returned, even when supplied in source reports.
    """
    _validation_only(split)
    if type(run_index) is not int or run_index < 0:
        raise ValueError("Invalid run index")
    counts = Counter()
    reasons = {k: Counter() for k in _REASON_KEYS}
    config = None
    for report in reports:
        if report["split"] != split or report["schema_version"] != 1 or report["run_index"] != run_index:
            raise ValueError("Incompatible oracle report")
        other = report['design_config']
        if not isinstance(other, dict):
            raise ValueError('Invalid design config')
        if config is None:
            config = json.loads(json.dumps(other, allow_nan=False))
        elif other != config:
            raise ValueError('Different design configs')
        aggregate = report['aggregate']
        values = aggregate["counts"]
        if set(values) != set(_COUNT_KEYS) or any(type(x) is not int or x < 0 for x in values.values()):
            raise ValueError("Invalid aggregate counts")
        counts.update(values)
        for key in _REASON_KEYS:
            values = aggregate["reasons"][key]
            if any(not isinstance(k, str) or type(v) is not int or v < 0 for k, v in values.items()):
                raise ValueError("Invalid aggregate reason counts")
            reasons[key].update(values)
    return dict(schema_version=1, split=split, run_index=run_index, design_config=config, aggregate=_summary(counts, reasons))
