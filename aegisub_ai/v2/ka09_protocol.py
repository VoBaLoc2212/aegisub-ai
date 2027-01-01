"""KA09 preregistered supplied-lyrics timing scorer (synthetic protocol only).

Pure functions; no media, dataset, model, file or network access. Registration
is a reproducibility receipt, not authorization or proof of actual measurement.
"""
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
import json
import re


VERSION = "ka09-v1"
BASE_COMMIT = "01be1810951e774a4e21bc06721c6ce9edd9d231"
LEVELS = ("lines", "units")
HITS = ("start50", "end50", "joint50", "start100", "end100", "joint100")
OLD_SKILLS = ("legacy_reopen", "legacy_export", "legacy_api_cli_compatibility", "timing_v2_fallback", "input_contract")
ISSUES = (133, 134, 135, 136, 137, 138)
MAX_RECORDINGS = 200
MAX_LINES = 10000
MAX_UNITS = 200000
MAX_CS = 1800000
MAX_TEXT = 30000
ID_PATTERN = re.compile(r"[A-Za-z0-9_:-]{1,100}\Z")
HEX40 = re.compile("[0-9a-f]{40}\\Z")
HEX64 = re.compile("[0-9a-f]{64}\\Z")


def rules():
    """Fresh JSON representation of the locked decision constants."""
    return {
        "version": VERSION,
        "entry_commit": BASE_COMMIT,
        "matching": "recording + ordered source line/unit ID + exact normalized text/rest",
        "timing_tolerances_ms_inclusive": [50, 100],
        "quantiles": "linear interpolation on matched absolute endpoint error",
        "severe_unchecked": "unmatched line or line joint miss or >half unit joint100 misses",
        "max_timing_loss_pp": 0,
        "max_check_increase_pp": 0,
        "max_absolute_review_increase": 0,
        "max_severe_unchecked_increase": 0,
        "max_unchecked_miss_rate_increase_pp": 0,
        "max_paired_family_joint100_loss_pp": 0,
        "max_runtime_ratio": "11/10",
        "max_fallback_increase": 0,
        "meaningful_joint_gain_pp": "1/5",
        "meaningful_check_reduction_pp": "1",
        "meaningful_absolute_check_reduction": 1,
        "meaningful_review_unit_reduction_ratio": "1/20",
        "meaningful_severe_unchecked_reduction": 2,
        "minimum_synthetic_mechanics_families": 2,
        "comparison_budget": {"candidate_variants_per_issue": 1, "issues": list(ISSUES)},
        "input_audit": "all declared cases conserved; no unexpected ASR, invalid, missing or unexpected reject",
        "old_skill_suites": list(OLD_SKILLS),
        "structural_integrity": "no missing/extra ID, changed normalized text/rest, invalid span or anchor drift",
        "evidence_scope": "synthetic_only",
        "release": "always retain stable; separate owner-authorized measured gate required",
    }


def digest(value):
    """Canonical compact UTF-8 JSON digest; no filesystem reads."""
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _id(value):
    return isinstance(value, str) and ID_PATTERN.fullmatch(value) is not None


def _hex(value, pattern):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _integer(value, minimum=0, maximum=MAX_CS):
    return type(value) is int and minimum <= value <= maximum


def _text(value):
    return isinstance(value, str) and len(value) <= MAX_TEXT


def _span(row, duration):
    return (_integer(row.get("start_cs")) and _integer(row.get("end_cs"))
            and 0 <= row["start_cs"] < row["end_cs"] <= duration)


def _validate_record(record, *, reference=False):
    _require(isinstance(record, dict), "record_shape")
    _require(_id(record.get("recording_id")) and _id(record.get("family_id")), "record_identity")
    duration = record.get("duration_cs")
    _require(_integer(duration, 1), "record_duration")
    lines = record.get("lines")
    _require(isinstance(lines, list) and len(lines) <= MAX_LINES, "line_budget")
    _require(not reference or bool(lines), "empty_reference")
    line_ids, unit_ids = set(), set()
    last_end = 0
    for line in lines:
        _require(isinstance(line, dict) and _id(line.get("id")), "line_identity")
        _require(line["id"] not in line_ids, "duplicate_line_id")
        line_ids.add(line["id"])
        _require(_span(line, duration) and line["start_cs"] >= last_end,
                 "invalid_line_span")
        last_end = line["end_cs"]
        _require(_text(line.get("text")) and bool(line["text"].strip()), "line_text")
        if not reference:
            _require(type(line.get("review")) is bool, "review_missing")
        _locks(line, reference)
        units = line.get("units")
        _require(isinstance(units, list) and len(units) <= MAX_UNITS, "unit_budget")
        _require(not reference or bool(units), "unit_reference_missing")
        last_unit = line["start_cs"]
        for unit in units:
            _require(isinstance(unit, dict) and _id(unit.get("id")), "unit_identity")
            _require(unit["id"] not in unit_ids, "duplicate_unit_id")
            unit_ids.add(unit["id"])
            _require(len(unit_ids) <= MAX_UNITS, "record_unit_budget")
            _require(_span(unit, duration) and last_unit <= unit["start_cs"]
                     and unit["end_cs"] <= line["end_cs"], "invalid_unit_span")
            last_unit = unit["end_cs"]
            _require(_text(unit.get("text")) and type(unit.get("rest")) is bool,
                     "unit_text_or_rest")
            _require(bool(unit["text"].strip()) != unit["rest"], "unit_rest_semantics")
            _locks(unit, reference)


def _locks(row, reference):
    for side in ("start", "end"):
        key = "locked_" + side + "_cs"
        if key in row:
            _require(_integer(row[key]), "invalid_anchor")
            if reference:
                _require(row[key] == row[side + "_cs"], "reference_anchor_mismatch")


def _sorted_references(records):
    _require(isinstance(records, list) and 0 < len(records) <= MAX_RECORDINGS,
             "reference_recording_budget")
    for record in records:
        _validate_record(record, reference=True)
    ids = [r["recording_id"] for r in records]
    _require(len(ids) == len(set(ids)), "duplicate_reference_recording")
    _require(sum(len(l["units"]) for r in records for l in r["lines"]) <= MAX_UNITS,
             "cohort_unit_budget")
    return sorted(records, key=lambda r: r["recording_id"])


AUDIT_COUNTS = ("expected", "scored_reference_cases", "expected_rejected",
                "unscorable_invalid", "missing_input", "unexpected_rejection")


def _validate_input_audit(audit, refs, input_receipt):
    _require(isinstance(audit, dict) and set(audit) == set(AUDIT_COUNTS) |
             {"reference_receipt", "case_manifest_receipt", "asr_calls"}, "input_audit_missing")
    _require(all(_integer(audit[k], 0, MAX_RECORDINGS) for k in AUDIT_COUNTS) and
             _integer(audit["asr_calls"], 0, 100000000), "input_audit_invalid_count")
    _require(audit["expected"] == sum(audit[k] for k in AUDIT_COUNTS[1:]),
             "input_audit_nonconservation")
    _require(audit["scored_reference_cases"] == len(refs) and
             audit["reference_receipt"] == digest(refs), "input_audit_reference_mismatch")
    _require(audit["case_manifest_receipt"] == input_receipt, "input_audit_manifest_mismatch")


def register(references, *, model_receipt, normalization_id, input_receipt,
             family_splits, effective_fusion_by_recording, registered_variants, input_audit):
    """Lock references and comparator effective path before any candidate.

    Effective fusion statuses come from KA01 on the fixed default; they must
    match its supplied output receipts exactly when rescored.

    Only synthetic development split is supported. The synthetic registration
    accepts hash-shaped receipts, but does not open or attest their referents.
    Each comparison issue can register one named variant (one intervention).
    """
    refs = _sorted_references(references)
    _require(_hex(model_receipt, HEX64) and _hex(input_receipt, HEX64), "missing_input_receipt")
    _require(_id(normalization_id), "missing_normalization_id")
    _validate_input_audit(input_audit, refs, input_receipt)
    families = {r["family_id"] for r in refs}
    _require(isinstance(family_splits, dict) and set(family_splits) == families,
             "family_split_coverage")
    _require(all(split == "synthetic_development" for split in family_splits.values()),
             "non_synthetic_split_forbidden")
    _require(isinstance(effective_fusion_by_recording, dict) and
             set(effective_fusion_by_recording) == {r["recording_id"] for r in refs},
             "default_fusion_coverage")
    _require(all(x in ("applied", "off", "mixed", "fallback", "unavailable")
                 for x in effective_fusion_by_recording.values()), "default_fusion_invalid")
    _require(isinstance(registered_variants, dict) and
             all(type(k) is int and k in ISSUES and _id(v) for k, v in registered_variants.items()),
             "invalid_comparison_budget")
    _require(len(set(registered_variants.values())) == len(registered_variants),
             "duplicate_candidate_variant")
    protocol = {
        "rules": rules(),
        "source_commit": BASE_COMMIT,
        "model_receipt": model_receipt,
        "input_receipt": input_receipt,
        "input_audit": dict(input_audit),
        "normalization_id": normalization_id,
        "family_splits": dict(sorted(family_splits.items())),
        "references_receipt": digest(refs),
        "reference_recordings": len(refs),
        "reference_families": len(families),
        "comparator": "ka01_default",
        "comparator_path": "default",
        "comparator_effective_fusion_by_recording": dict(sorted(effective_fusion_by_recording.items())),
        "registered_variants": {str(k): v for k, v in sorted(registered_variants.items())},
    }
    return {"protocol": protocol, "protocol_receipt": digest(protocol)}


def _validate_registration(registration, refs):
    _require(isinstance(registration, dict), "missing_registration")
    protocol = registration.get("protocol")
    _require(isinstance(protocol, dict), "missing_protocol")
    _require(registration.get("protocol_receipt") == digest(protocol), "protocol_receipt_mismatch")
    # Recreate from locked constants, not caller-supplied decision thresholds.
    variants = protocol.get("registered_variants")
    _require(isinstance(variants, dict) and all(isinstance(k, str) and k.isdigit()
                                                for k in variants), "invalid_comparison_budget")
    expected = register(
        refs, model_receipt=protocol.get("model_receipt"),
        normalization_id=protocol.get("normalization_id"),
        input_receipt=protocol.get("input_receipt"),
        family_splits=protocol.get("family_splits"),
        effective_fusion_by_recording=protocol.get("comparator_effective_fusion_by_recording"),
        registered_variants={int(k): v for k, v in variants.items()},
        input_audit=protocol.get("input_audit"))
    _require(expected == registration, "registration_changed")
    return protocol


def _new_level():
    return Counter({"reference": 0, "predicted": 0, "matched": 0, **dict.fromkeys(HITS, 0)})


def _new_acc():
    return {
        "lines": _new_level(), "units": _new_level(),
        "errors": {l: {"start": [], "end": []} for l in LEVELS},
        "workload": Counter(dict.fromkeys(
            ("check", "predicted_lines", "review_units", "predicted_units",
             "flagged_cs", "unchecked_misses", "unchecked", "severe_unchecked"), 0)),
        "jobs": Counter(dict.fromkeys(
            ("expected", "valid", "missing", "invalid", "unexpected", "fallback",
             "runtime_ms", "runtime_support", "fallback_support"), 0)),
        "problems": Counter(),
    }


def _merge(into, part):
    for k in ("lines", "units", "workload", "jobs", "problems"):
        into[k].update(part[k])
    for level in LEVELS:
        for side in ("start", "end"):
            into["errors"][level][side].extend(part["errors"][level][side])


def _match(acc, level, ref, pred):
    a = abs(pred["start_cs"] - ref["start_cs"]) * 10
    b = abs(pred["end_cs"] - ref["end_cs"]) * 10
    acc["errors"][level]["start"].append(a)
    acc["errors"][level]["end"].append(b)
    counts = acc[level]
    counts["matched"] += 1
    for tolerance in (50, 100):
        counts[f"start{tolerance}"] += a <= tolerance
        counts[f"end{tolerance}"] += b <= tolerance
        counts[f"joint{tolerance}"] += max(a, b) <= tolerance
    for side in ("start", "end"):
        key = "locked_" + side + "_cs"
        if key in ref and pred[side + "_cs"] != ref[key]:
            acc["problems"]["anchor_violation"] += 1
    return max(a, b) <= 100


def _same_unit(a, b):
    return a["text"] == b["text"] and a["rest"] == b["rest"]


def _record(ref, pred, *, expected_path=None, expected_fusion=None):
    acc = _new_acc()
    acc["jobs"]["expected"] = 1
    acc["lines"]["reference"] = len(ref["lines"])
    acc["units"]["reference"] = sum(len(l["units"]) for l in ref["lines"])
    if pred is None:
        acc["jobs"]["missing"] = 1
        acc["problems"]["missing_output"] = 1
        return acc
    if isinstance(pred, dict) and pred.get("status") == "missing":
        acc["jobs"]["missing"] = 1
        acc["problems"]["missing_output"] = 1
        return acc
    try:
        _require(isinstance(pred, dict) and pred.get("status", "ok") == "ok",
                 "invalid_output_status")
        _validate_record(pred)
        _require(pred["recording_id"] == ref["recording_id"] and
                 pred["family_id"] == ref["family_id"] and
                 pred["duration_cs"] == ref["duration_cs"], "record_identity_mismatch")
    except ValueError as exc:
        acc["jobs"]["invalid"] = 1
        acc["problems"][str(exc)] += 1
        return acc
    acc["jobs"]["valid"] = 1
    runtime, fallback = pred.get("runtime_ms"), pred.get("fallback")
    path, fusion = pred.get("effective_path"), pred.get("effective_fusion")
    if _integer(runtime, 1, 86400000):
        acc["jobs"]["runtime_support"] = 1
        acc["jobs"]["runtime_ms"] = runtime
    else:
        acc["problems"]["runtime_unavailable"] += 1
    if type(fallback) is bool and fusion in ("applied", "off", "mixed", "fallback", "unavailable"):
        acc["jobs"]["fallback_support"] = 1
        acc["jobs"]["fallback"] = int(fallback)
        if fallback != (fusion in ("fallback", "unavailable", "mixed")):
            acc["problems"]["fallback_receipt_conflict"] += 1
    else:
        acc["problems"]["fallback_unavailable"] += 1
    if expected_fusion is not None and fusion != expected_fusion:
        acc["problems"]["default_fusion_mismatch"] += 1
    if path not in ("default", "fusion_disabled", "enhancement_unavailable"):
        acc["problems"]["path_unavailable"] += 1
    elif expected_path is not None and path != expected_path:
        acc["problems"]["effective_path_mismatch"] += 1
    elif ((path == "fusion_disabled" and fusion != "off") or
          (path == "enhancement_unavailable" and fusion not in ("mixed", "fallback", "unavailable"))):
        acc["problems"]["fusion_receipt_conflict"] += 1

    refs, preds = ref["lines"], pred["lines"]
    if [l["id"] for l in refs] != [l["id"] for l in preds]:
        acc["problems"]["line_sequence_changed"] += 1
    ref_by_id = {l["id"]: l for l in refs}
    acc["lines"]["predicted"] = len(preds)
    acc["units"]["predicted"] = sum(len(l["units"]) for l in preds)

    for line in preds:
        original = ref_by_id.get(line["id"])
        if original is None or original["text"] != line["text"]:
            original = None
            acc["problems"]["line_identity_or_text_changed"] += 1
        line_hit = original is not None and _match(acc, "lines", original, line)
        original_units = original["units"] if original is not None else []
        if [u["id"] for u in original_units] != [u["id"] for u in line["units"]]:
            acc["problems"]["unit_sequence_changed"] += 1
        ref_unit_by_id = {u["id"]: u for u in original_units}
        misses = 0
        for unit in line["units"]:
            ref_unit = ref_unit_by_id.get(unit["id"])
            if ref_unit is None or not _same_unit(ref_unit, unit):
                acc["problems"]["unit_identity_text_or_rest_changed"] += 1
                misses += 1
            else:
                misses += not _match(acc, "units", ref_unit, unit)
        count = len(line["units"])
        w = acc["workload"]
        w["predicted_lines"] += 1
        w["predicted_units"] += count
        if line["review"]:
            w["check"] += 1
            w["review_units"] += count
            # Ordered non-overlapping lines are required, so this is union.
            w["flagged_cs"] += line["end_cs"] - line["start_cs"]
        else:
            w["unchecked"] += count
            w["unchecked_misses"] += misses
            w["severe_unchecked"] += (
                not line_hit or 2 * misses > count or len(original_units) != count)
    for level in LEVELS:
        c = acc[level]
        if c["matched"] != c["reference"] or c["matched"] != c["predicted"]:
            acc["problems"][level + "_matching_incomplete"] += 1
    return acc


def _ratio(n, d):
    return Fraction(n, d) if d else None


def _display(value):
    if value is None:
        return None
    return {"exact": str(value), "value": float(value)}


def _rate(n, d):
    return {"numerator": n, "denominator": d, "percent": _display(_ratio(100*n, d))}


def _quantile(values, percentile):
    if not values:
        return None
    a = sorted(values)
    position = Fraction((len(a)-1)*percentile, 100)
    lo = int(position)
    return Fraction(a[lo]) + (position-lo)*(a[min(lo+1, len(a)-1)]-a[lo])


def _summary(acc):
    out = {}
    for level in LEVELS:
        c = acc[level]
        out[level] = dict(c, unmatched_reference=c["reference"]-c["matched"],
                          extra_predictions=c["predicted"]-c["matched"],
                          rates={k: _rate(c[k], c["reference"]) for k in HITS},
                          absolute_errors_ms={s: {
                              "support": len(acc["errors"][level][s]),
                              "q50": _display(_quantile(acc["errors"][level][s], 50)),
                              "q90": _display(_quantile(acc["errors"][level][s], 90)),
                          } for s in ("start", "end")})
    w, j = acc["workload"], acc["jobs"]
    out["workload"] = dict(w, check_rate=_rate(w["check"], w["predicted_lines"]),
                           unchecked_miss_rate=_rate(w["unchecked_misses"], w["unchecked"]),
                           review_unit_rate=_rate(w["review_units"], w["predicted_units"]))
    out["jobs"] = dict(j, output_counts_complete=(j["invalid"] == 0 and j["unexpected"] == 0),
                       fallback_rate=_rate(j["fallback"], j["fallback_support"]),
                       average_runtime_ms=_display(_ratio(j["runtime_ms"], j["runtime_support"])))
    out["problems"] = dict(sorted(acc["problems"].items()))
    return out


def score_recording(reference, prediction):
    """Diagnostic scoring on one synthetic record; never a promotion decision."""
    _validate_record(reference, reference=True)
    return _summary(_record(reference, prediction))


def score_ka01_receipt(receipt):
    """Score KA01's three-path synthetic receipt without hiding invalid input.

    Case facts are from the explicit in-memory receipt, not a discovered file.
    Output is aggregated; malformed, unexpected or unscorable inputs block
    comparator readiness. Expected pre-declared rejections stay separate.
    """
    _require(isinstance(receipt, dict) and receipt.get("schema") == "with-lyrics-baseline-v1"
             and receipt.get("evidence") == "synthetic_only", "ka01_receipt_invalid")
    _require(isinstance(receipt.get("comparator"), dict)
             and receipt["comparator"].get("source_revision") == BASE_COMMIT
             and receipt["comparator"].get("acoustic_measurement") is False,
             "ka01_comparator_mismatch")
    cases = receipt.get("cases")
    paths = ("default", "fusion_disabled", "enhancement_unavailable")
    _require(isinstance(cases, list) and 0 < len(cases) <= 3*MAX_RECORDINGS, "ka01_case_budget")
    by_path = {path: {} for path in paths}
    for case in cases:
        _require(isinstance(case, dict) and case.get("path") in paths
                 and _id(case.get("recording_id")), "ka01_case_identity")
        key = case["recording_id"]
        _require(key not in by_path[case["path"]], "ka01_duplicate_case")
        expected = case.get("expected_rejection")
        _require(case.get("requested_mode") == "align_romaji" and
                 case.get("fixture_only") is True and
                 (expected is None or isinstance(expected, str) and bool(expected.strip())) and
                 _integer(case.get("asr_calls"), 0, 100000),
                 "ka01_input_contract")
        by_path[case["path"]][key] = case
    keys = sorted(by_path["default"])
    _require(bool(keys) and all(set(row) == set(keys) for row in by_path.values()),
             "ka01_path_coverage")
    # Bind full declared input cases, including unsupported/expected rejects,
    # independently of output timing. The source descriptor is synthetic.
    manifest = []
    for key in keys:
        original = by_path["default"][key]
        _require(all(digest(by_path[p][key].get("source")) == digest(original.get("source"))
                     and by_path[p][key].get("expected_rejection") == original.get("expected_rejection")
                     for p in paths), "ka01_input_changed_between_paths")
        manifest.append({"recording_id": key, "source_receipt": digest(original.get("source")),
                         "expected_rejection": original.get("expected_rejection")})
    input_receipt = digest(manifest)
    reports = {}
    for path, rows in by_path.items():
        total = _new_acc()
        counts = Counter(dict.fromkeys(AUDIT_COUNTS, 0))
        counts["expected"] = len(keys)
        refs, asr_calls = [], 0
        fusion_counts = Counter()
        for key in keys:
            case = rows[key]
            asr_calls += case["asr_calls"]
            if case.get("score_eligible") is True:
                if case.get("expected_rejection") is not None:
                    counts["unscorable_invalid"] += 1
                    continue
                reference = case.get("reference")
                try:
                    _validate_record(reference, reference=True)
                    _require(reference["recording_id"] == key, "ka01_reference_mismatch")
                except ValueError:
                    counts["unscorable_invalid"] += 1
                    continue
                counts["scored_reference_cases"] += 1
                refs.append(reference)
                pred = case.get("prediction")
                if case.get("status") not in ("valid", "missing"):
                    pred = {"status": "invalid"}
                if isinstance(pred, dict) and pred.get("effective_fusion") in (
                        "applied", "off", "mixed", "fallback", "unavailable"):
                    fusion_counts[pred["effective_fusion"]] += 1
                _merge(total, _record(reference, pred, expected_path=path))
            elif case.get("status") == "rejected":
                disposition = ("expected_rejected" if case.get("expected_rejection") is not None
                               else "unexpected_rejection")
                counts[disposition] += 1
            elif case.get("status") == "missing":
                counts["missing_input"] += 1
            else:
                counts["unscorable_invalid"] += 1
        audit = dict(counts, asr_calls=asr_calls, reference_receipt=digest(sorted(refs, key=lambda r: r["recording_id"])),
                     case_manifest_receipt=input_receipt)
        ready = (bool(refs) and not total["problems"] and not asr_calls
                 and not any(counts[k] for k in ("unscorable_invalid", "missing_input",
                                                 "unexpected_rejection")))
        reports[path] = {"input_audit": audit, "scores": _summary(total),
                         "effective_fusion_counts": dict(sorted(fusion_counts.items())),
                         "asr_calls": asr_calls, "synthetic_comparator_ready": ready}
    reference_parity = len({r["input_audit"]["reference_receipt"] for r in reports.values()}) == 1
    return {"evidence": "synthetic", "input_receipt": input_receipt, "paths": reports,
            "comparator_model_receipt": digest(receipt["comparator"]),
            "reference_parity": reference_parity,
            "status": ("synthetic_comparator_mechanics_ready" if reference_parity and
                       all(r["synthetic_comparator_ready"] for r in reports.values()) else "blocked"),
            "eligible_for_owner_review": False, "release": "retain_stable"}


def _bundle(refs, bundle, protocol, *, baseline):
    _require(isinstance(bundle, dict), "missing_arm")
    _require(bundle.get("evidence") == "synthetic", "non_synthetic_evidence_forbidden")
    _require(bundle.get("protocol_receipt") == digest(protocol), "arm_protocol_mismatch")
    _require(bundle.get("input_receipt") == protocol["input_receipt"], "arm_input_mismatch")
    _require(_hex(bundle.get("source_commit"), HEX40) and
             _hex(bundle.get("model_receipt"), HEX64), "arm_receipt_missing")
    if baseline:
        _require(bundle.get("role") == "comparator" and bundle.get("variant") == "ka01_default",
                 "not_default_comparator")
        _require(bundle["source_commit"] == protocol["source_commit"] and
                 bundle["model_receipt"] == protocol["model_receipt"], "comparator_changed")
    else:
        issue = bundle.get("issue")
        _require(type(issue) is int and bundle.get("variant") ==
                 protocol["registered_variants"].get(str(issue)) and
                 str(issue) in protocol["registered_variants"], "candidate_not_registered")
        _require(bundle.get("role") == "candidate", "oracle_or_non_candidate")
    _require(bundle.get("uses_reference_timing") is False, "reference_timing_not_blind")
    _require(type(bundle.get("asr_calls")) is int and bundle["asr_calls"] == 0,
             "unexpected_asr_or_missing_receipt")
    outputs = bundle.get("outputs")
    _require(isinstance(outputs, list) and len(outputs) <= MAX_RECORDINGS, "output_budget")
    seen = {}
    for record in outputs:
        _require(isinstance(record, dict) and _id(record.get("recording_id")), "output_identity")
        identifier = record["recording_id"]
        _require(identifier not in seen, "duplicate_output_recording")
        seen[identifier] = record
    result, families = _new_acc(), defaultdict(_new_acc)
    expected_ids = {r["recording_id"] for r in refs}
    result["jobs"]["unexpected"] = len(set(seen)-expected_ids)
    if result["jobs"]["unexpected"]:
        result["problems"]["unexpected_output_recording"] += result["jobs"]["unexpected"]
    for ref in refs:
        expected = (protocol["comparator_effective_fusion_by_recording"][ref["recording_id"]]
                    if baseline else None)
        part = _record(ref, seen.get(ref["recording_id"]), expected_path="default",
                       expected_fusion=expected)
        _merge(result, part)
        _merge(families[ref["family_id"]], part)
    return result, families


def _paired_value(values, families):
    return {
        "support": len(values), "undefined": families-len(values),
        "macro_delta": _display(sum(values, Fraction())/len(values) if values else None),
        "higher": sum(v > 0 for v in values), "same": sum(v == 0 for v in values),
        "lower": sum(v < 0 for v in values),
        "min_delta": _display(min(values) if values else None),
        "max_delta": _display(max(values) if values else None),
    }


def _paired(before, after):
    """Deterministic family macro deltas and paired direction counts."""
    result = {}
    for level in LEVELS:
        for metric in HITS:
            values = []
            for family in sorted(before):
                x, y = before[family][level], after[family][level]
                a, b = _ratio(100*x[metric], x["reference"]), _ratio(100*y[metric], y["reference"])
                if a is not None and b is not None:
                    values.append(b-a)
            result[level + "_" + metric] = {
                "support": len(values), "undefined": len(before)-len(values),
                "macro_delta_pp": _display(sum(values, Fraction())/len(values) if values else None),
                "better": sum(v > 0 for v in values), "same": sum(v == 0 for v in values),
                "worse": sum(v < 0 for v in values),
                "worst_delta_pp": _display(min(values) if values else None),
            }
    # Absolute burden and own-denominator rates are separate: rate-only gains
    # can hide a worsening review effort or missed unchecked units.
    for name, numerator, denominator in (
        ("check_rate_pp", "check", "predicted_lines"),
        ("unchecked_miss_rate_pp", "unchecked_misses", "unchecked"),
        ("review_unit_rate_pp", "review_units", "predicted_units"),
        ("check_count", "check", None),
        ("review_units", "review_units", None),
        ("flagged_cs", "flagged_cs", None),
        ("severe_unchecked", "severe_unchecked", None),
    ):
        values = []
        for family in sorted(before):
            x, y = before[family]["workload"], after[family]["workload"]
            a = _ratio(100*x[numerator], x[denominator]) if denominator else Fraction(x[numerator])
            b = _ratio(100*y[numerator], y[denominator]) if denominator else Fraction(y[numerator])
            if a is not None and b is not None:
                values.append(b-a)
        result["workload_" + name] = _paired_value(values, len(before))
    return result


def _less_equal(a, b):
    return None if a is None or b is None else a <= b


def _old_skill_gates(base, new):
    gates = {}
    for skill in OLD_SKILLS:
        a, b = base.get(skill), new.get(skill)
        for record in (a, b):
            if not (isinstance(record, dict)
                    and _integer(record.get("passed"), 0, 100000)
                    and _integer(record.get("total"), 1, 100000)
                    and record["passed"] <= record["total"]
                    and _hex(record.get("suite_receipt"), HEX64)):
                gates[skill] = None
                break
        else:
            # Same explicit synthetic checks must all pass. Missing support
            # cannot masquerade as "unchanged". More tests are not parity.
            gates[skill] = (a["suite_receipt"] == b["suite_receipt"]
                            and a["total"] == b["total"]
                            and a["passed"] == b["passed"] == a["total"])
    return gates


def compare(references, registration, baseline, candidate):
    """Evaluate one registered synthetic comparison; always retain stable.

    Returns reasons for malformed/unsupported evidence instead of a false win.
    Metadata and canonical reference digest are checked before interpretation.
    """
    try:
        refs = _sorted_references(references)
        protocol = _validate_registration(registration, refs)
        b, bf = _bundle(refs, baseline, protocol, baseline=True)
        n, nf = _bundle(refs, candidate, protocol, baseline=False)
        base_output_receipt = digest(baseline["outputs"])
        candidate_output_receipt = digest(candidate["outputs"])
    except (ValueError, TypeError, OverflowError) as exc:
        # Avoid echoing content or paths even if JSON encoding raised an error.
        code = str(exc) if type(exc) is ValueError and re.fullmatch(r"[a-z0-9_]+", str(exc)) else "invalid_evidence"
        return {"status": "blocked", "reason": code, "protocol_pass": False,
                "eligible_for_owner_review": False, "release": "retain_stable"}

    paired = _paired(bf, nf)
    gates, gains = {}, {}
    gates["structural_integrity"] = not b["problems"] and not n["problems"]
    gates["input_audit_complete"] = not any(protocol["input_audit"][k] for k in
                                            ("unscorable_invalid", "missing_input", "unexpected_rejection", "asr_calls"))
    gates["minimum_family_support"] = len(bf) >= 2
    for level in LEVELS:
        x, y = b[level], n[level]
        for k in HITS:
            old, new = _ratio(100*x[k], x["reference"]), _ratio(100*y[k], y["reference"])
            gates[level + "_" + k] = _less_equal(old, new)
            if k.startswith("joint"):
                gains[level + "_" + k] = None if old is None or new is None else new-old >= Fraction(1, 5)
        for side in ("start", "end"):
            old, new = b["errors"][level][side], n["errors"][level][side]
            for q in (50, 90):
                gates[f"{level}_{side}_q{q}"] = _less_equal(_quantile(new, q), _quantile(old, q))
        p = paired[level + "_joint100"]
        gates[level + "_paired_family_joint100"] = (
            None if p["undefined"] or not p["support"] else p["worse"] == 0)
    x, y = b["workload"], n["workload"]
    old, new = _ratio(100*x["check"], x["predicted_lines"]), _ratio(100*y["check"], y["predicted_lines"])
    gates["check_rate"] = _less_equal(new, old)
    gains["check"] = None if old is None or new is None else old-new >= 1 and x["check"]-y["check"] >= 1
    for k in ("check", "review_units", "flagged_cs", "severe_unchecked"):
        gates[k] = y[k] <= x[k]
    gates["unchecked_miss_rate"] = _less_equal(_ratio(y["unchecked_misses"], y["unchecked"]),
                                                _ratio(x["unchecked_misses"], x["unchecked"]))
    gains["review_units"] = (x["review_units"] > 0 and
                             x["review_units"]-y["review_units"] >= 1 and
                             Fraction(x["review_units"]-y["review_units"], x["review_units"]) >= Fraction(1,20))
    gains["severe_unchecked"] = x["severe_unchecked"]-y["severe_unchecked"] >= 2
    j, k = b["jobs"], n["jobs"]
    gates["runtime"] = (None if j["runtime_support"] != j["expected"]
                        or k["runtime_support"] != k["expected"] or not j["runtime_ms"]
                        else 10*k["runtime_ms"] <= 11*j["runtime_ms"])
    gates["fallback"] = (None if j["fallback_support"] != j["expected"] or
                         k["fallback_support"] != k["expected"] else k["fallback"] <= j["fallback"])
    base_skill = baseline.get("old_skill", {})
    new_skill = candidate.get("old_skill", {})
    skill_gates = _old_skill_gates(base_skill if isinstance(base_skill, dict) else {},
                                   new_skill if isinstance(new_skill, dict) else {})
    protocol_pass = (all(v is True for v in gates.values())
                     and all(v is True for v in skill_gates.values())
                     and any(v is True for v in gains.values()))
    return {
        "status": "synthetic_mechanics_pass" if protocol_pass else "blocked",
        "protocol_receipt": registration["protocol_receipt"],
        "baseline": _summary(b), "candidate": _summary(n),
        "arms": {
            "comparator": {"variant": baseline["variant"], "source_commit": baseline["source_commit"],
                           "model_receipt": baseline["model_receipt"],
                           "output_receipt": base_output_receipt},
            "candidate": {"issue": candidate["issue"], "variant": candidate["variant"],
                          "source_commit": candidate["source_commit"],
                          "model_receipt": candidate["model_receipt"],
                          "output_receipt": candidate_output_receipt},
        },
        "paired_families": paired, "gates": gates, "meaningful": gains,
        "old_skill_gates": skill_gates, "protocol_pass": protocol_pass,
        "eligible_for_owner_review": False, "release": "retain_stable",
        "reason": ("synthetic_not_measured" if protocol_pass else "failed_or_unavailable_gate"),
    }
