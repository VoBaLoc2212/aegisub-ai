"""Roadmap #60/#65: offline fixed-component recognition-quality diagnostic."""
import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

from ..v2.units import latin
from ..workspace_guard import PROJECT, inside
from .v4_coverage import PhraseWindow, classify_coverage, CATEGORIES
from .v4_boundary_sensitivity import overlap_edges
from .v4_oracle import cer_distance

OUT = Path("outputs/training-v4/phase4-v43-coverage/run1")
PROTOCOL_OUT = Path("outputs/training-v4/phase4-v43-protocol/run1")
STAGE = "65-coverage"
ROWS = ("fixed-component-baseline", "Control100-R0", "Expanded108-R0", "Expanded108-R2-if-available")
COHORTS = (*CATEGORIES, "isolated_prediction")
HISTORICAL = {
    "control": dict(p0_aggregate="d72b36d242d6a12e2ee5c5c076c0d9dda6fa11474f8dbf7c8bc86d165bc66f67",
                    p0_private="f712f57e1c53b9bf63393cfb7cBCD8EC49311668959D68F43723E8BC4FEBF0F6".lower(),
                    ranking_aggregate="b9d9b39f9d6edd35116cf09d3670a4ff09d09d8890e2cbf1b9f6274e8fd92c19"),
    "expanded": dict(p0_aggregate="598c27b89b19259f307d0524b62f54465f36c96b0707b404dd81b7e320e8f1bc",
                     p0_private="20d3c2abb2b0ae0b9801f526f5d3c0409b27f1862f7edcda9978c97b2d917683",
                     ranking_aggregate="dc11ef9a238900b5d121e8c68837756b7d021132a8a0c759fd3eee9a9d74264e")
}
EXPECTED_COVERAGE = dict(matched=131, uncovered=2, split=92, merged=21, ambiguous=117,
                         reference_total=363, prediction_total=507,
                         unmatched_predictions=10, overlapping_predictions=497)
EXPECTED_MEASURE = {"fixed-component-baseline": (482, 1978), "Control100-R0": (482, 1971),
                    "Expanded108-R0": (482, 1975), "Expanded108-R2-if-available": (480, 1986)}


@dataclass(frozen=True)
class Component:
    category: str
    references: tuple[PhraseWindow, ...]
    predictions: tuple[PhraseWindow, ...]


@dataclass(frozen=True)
class FixedComponents:
    """Private fixed temporal disposition; no reference text or score in matching."""
    components: tuple[Component, ...]
    references: tuple[PhraseWindow, ...]
    predictions: tuple[PhraseWindow, ...]


def _order(w):
    return (w.start_cs, w.end_cs, w.phrase_id)


def freeze_components(refs, preds, *, split):
    if split != "validation":
        raise ValueError("Fixed component diagnostics accept validation only")
    refs, preds = tuple(refs), tuple(preds)
    original = classify_coverage(refs, preds)
    ref_by_id = {w.phrase_id: w for w in refs}
    pred_by_id = {w.phrase_id: w for w in preds}
    # Reuse the exact B0 positive-intersection implementation from #42.
    edges = overlap_edges(refs, preds)
    if {p for _, p in edges} != set(pred_by_id)-set(original.unmatched_prediction_ids):
        raise ValueError("B0 overlap/coverage disagreement")
    seen_ref = set()
    seen_pred = set()
    groups = []
    for row in original.references:
        if row.reference.phrase_id in seen_ref:
            continue
        rr, pp = set(row.reference_ids), set(row.prediction_ids)
        if rr & seen_ref or pp & seen_pred:
            raise ValueError("Overlapping component dispositions")
        groups.append(Component(row.category, tuple(sorted((ref_by_id[r] for r in rr), key=_order)),
                                tuple(sorted((pred_by_id[p] for p in pp), key=_order))))
        seen_ref.update(rr)
        seen_pred.update(pp)
    for pid in original.unmatched_prediction_ids:
        groups.append(Component("isolated_prediction", (), (pred_by_id[pid],)))
        seen_pred.add(pid)
    if seen_ref != set(ref_by_id) or seen_pred != set(pred_by_id):
        raise ValueError("Incomplete component disposition")
    groups.sort(key=lambda c: (min(_order(w) for w in (*c.references, *c.predictions)),
                               c.category, tuple(w.phrase_id for w in c.references),
                               tuple(w.phrase_id for w in c.predictions)))
    return FixedComponents(tuple(groups), tuple(sorted(refs, key=_order)),
                           tuple(sorted(preds, key=_order)))


def _index(windows):
    return {w.phrase_id: w for w in windows}


def _ratio(n, d):
    return n / d if n is not None and d else None


def _summary(rows):
    n = len(rows)
    ref_chars = [r["reference_chars"] for r in rows]
    pred_chars = [r["prediction_chars"] for r in rows]
    edits = [r["edits"] for r in rows]
    complete_refs = all(v is not None for v in ref_chars)
    complete_preds = all(v is not None for v in pred_chars)
    complete_edits = all(v is not None for v in edits)
    total_r = sum(ref_chars) if complete_refs else None
    total_p = sum(pred_chars) if complete_preds else None
    total_e = sum(edits) if complete_edits else None
    return dict(components=n, references=sum(r["reference_count"] for r in rows),
                predictions=sum(r["prediction_count"] for r in rows),
                reference_chars=total_r, prediction_chars=total_p, edits=total_e,
                cer=_ratio(total_e, total_r), scored_components=sum(e is not None for e in edits),
                known_reference_chars=sum(v for v in ref_chars if v is not None),
                known_prediction_chars=sum(v for v in pred_chars if v is not None),
                known_edits=sum(v for v in edits if v is not None),
                known_exact_components=sum(v == 0 for v in edits if v is not None),
                unavailable_reference_length_components=sum(v is None for v in ref_chars),
                unavailable_prediction_length_components=sum(v is None for v in pred_chars),
                unavailable_edit_components=sum(v is None for v in edits))


def _normalized(text, keys):
    if set(text)-set(keys) or any(not isinstance(v, str) for v in text.values()):
        raise ValueError("Invalid text identity")
    return {key: latin(v) for key, v in text.items()}


def _concat(windows, values):
    if any(w.phrase_id not in values for w in windows):
        return None
    return "".join(values[w.phrase_id] for w in windows)


def score_components(frozen, *, split, prediction_windows, references, predictions,
                     historical_matched=None, reference_sequence=None, prediction_sequence=None):
    """Offline scorer; historical 1:1 rows may supply only missing matched evidence.

    No group is chosen by text similarity. If windows moved, fail closed.
    Whole-song concat uses independent historical sequence order (explicit IDs).
    Missing data stays unavailable; unmatched sides are genuine empty strings.
    """
    if split != "validation":
        raise ValueError("Fixed component scoring accepts validation only")
    if freeze_components(frozen.references, prediction_windows, split=split) != frozen:
        raise ValueError("Prediction windows changed: fixed component comparison blocked")
    rids, pids = _index(frozen.references), _index(frozen.predictions)
    reference_text = _normalized(references, rids)
    prediction_text = _normalized(predictions, pids)
    history = {} if historical_matched is None else historical_matched
    expected_pairs = {(c.references[0].phrase_id, c.predictions[0].phrase_id)
                      for c in frozen.components if c.category == "matched"}
    if not set(history) <= expected_pairs:
        raise ValueError("Historical matched evidence outside original 1:1 cohort")
    rows = []
    for component in frozen.components:
        rr, pp = component.references, component.predictions
        a, b = _concat(rr, reference_text), _concat(pp, prediction_text)
        chars = None if a is None else len(a)
        pred_chars = None if b is None else len(b)
        edits = cer_distance(a, b) if a is not None and b is not None else None
        if component.category == "matched":
            key = (rr[0].phrase_id, pp[0].phrase_id)
            if key in history:
                hchars, hedits = history[key]
                if any(type(v) is not int or v < 0 for v in (hchars, hedits)):
                    raise ValueError("Invalid matched oracle counts")
                if (chars is not None and chars != hchars) or (edits is not None and edits != hedits):
                    raise ValueError("Component matched score differs from historical oracle")
                chars, edits = hchars, hedits
        rows.append(dict(category=component.category,
                         reference_ids=[w.phrase_id for w in rr],
                         prediction_ids=[w.phrase_id for w in pp],
                         reference_count=len(rr), prediction_count=len(pp),
                         reference_chars=chars, prediction_chars=pred_chars, edits=edits))
    whole = None
    whole_r = whole_p = None
    a = b = None
    if reference_sequence is not None:
        if len(reference_sequence) != len(rids) or set(reference_sequence) != set(rids):
            raise ValueError("Independent reference sequence identity mismatch")
        a = _concat([rids[k] for k in reference_sequence], reference_text)
    if prediction_sequence is not None:
        if len(prediction_sequence) != len(pids) or set(prediction_sequence) != set(pids):
            raise ValueError("Independent prediction sequence identity mismatch")
        b = _concat([pids[k] for k in prediction_sequence], prediction_text)
    whole_r = None if a is None else len(a)
    whole_p = None if b is None else len(b)
    whole = cer_distance(a, b) if a is not None and b is not None else None
    fixed_digest = hashlib.sha256(json.dumps([[(w.phrase_id,w.start_cs,w.end_cs) for w in side]
        for side in (frozen.references,frozen.predictions)],separators=(",",":")).encode()).hexdigest()
    return dict(rows=rows, fixed_window_sha256=fixed_digest, whole_song=dict(edits=whole, reference_chars=whole_r,
                prediction_chars=whole_p, cer=_ratio(whole, whole_r)))


def aggregate_songs(songs):
    """Summaries only: do not export private reference/prediction identifiers."""
    rows = [r for song in songs for r in song["rows"]]
    total = _summary(rows)
    cohorts = {c: _summary([r for r in rows if r["category"] == c]) for c in COHORTS}
    parts = [s["whole_song"] for s in songs]
    whole = {k: sum(p[k] for p in parts) if all(p[k] is not None for p in parts) else None
             for k in ("edits", "reference_chars", "prediction_chars")}
    whole["cer"] = _ratio(whole["edits"], whole["reference_chars"])
    whole["songs_with_complete_edits"] = sum(p["edits"] is not None for p in parts)
    diff = None if total["edits"] is None or whole["edits"] is None else total["edits"]-whole["edits"]
    return dict(cohorts=cohorts, component_total=total, whole_song=whole,
                component_minus_whole_edits=diff, songs=len(songs))


def compare_components(baseline, candidate):
    """Paired fixed-component harm check; unavailable pairs cannot pass safety."""
    def keyed(rows):
        out = {}
        for r in rows:
            key = (r["category"], tuple(r["reference_ids"]), tuple(r["prediction_ids"]))
            if key in out:
                raise ValueError("Duplicate component disposition")
            out[key] = r
        return out
    if baseline["fixed_window_sha256"] != candidate["fixed_window_sha256"]:
        raise ValueError("Component timing identity changed")
    old, new = keyed(baseline["rows"]), keyed(candidate["rows"])
    if old.keys() != new.keys():
        raise ValueError("Component disposition changed")
    by_cat = {c: Counter() for c in COHORTS}
    for key in old:
        a, b = old[key], new[key]
        if a["reference_chars"] != b["reference_chars"]:
            raise ValueError("Paired reference denominator changed")
        cnt = by_cat[key[0]]
        if a["edits"] is None or b["edits"] is None:
            cnt["unavailable"] += 1
            continue
        delta = b["edits"]-a["edits"]
        cnt["worse" if delta > 0 else "better" if delta < 0 else "same"] += 1
        cnt["gross_added_edits"] += max(delta, 0)
        cnt["gross_saved_edits"] += max(-delta, 0)
        cnt["new_damage_to_exact_components"] += int(a["edits"] == 0 and b["edits"] > 0)
    return {category: {key: count[key] for key in ("better", "worse", "same", "unavailable",
             "gross_added_edits", "gross_saved_edits", "new_damage_to_exact_components")}
            for category, count in by_cat.items()}


def aggregate_harm(pairs):
    result = {c: Counter() for c in COHORTS}
    for old, new in pairs:
        for c, values in compare_components(old, new).items():
            result[c].update(values)
    total = Counter()
    for values in result.values():
        total.update(values)
    return dict(cohorts={c: dict(v) for c, v in result.items()}, total=dict(total),
                complete=total["unavailable"] == 0,
                no_new_component_harm=total["unavailable"] == total["worse"] == 0)


def _sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _file(path):
    return inside(PROJECT, path)


def _relative(path):
    return _file(path).relative_to(PROJECT).as_posix()


def _json(path):
    return json.loads(_file(path).read_text(encoding="utf-8-sig"))


def _receipt_paths():
    base = Path("outputs/training-v4")
    result = {}
    for arm in HISTORICAL:
        result[arm] = {
            "p0_aggregate": base/"phase0-diagnostic"/arm/"aggregate.json",
            "p0_private": base/"phase0-diagnostic"/arm/"private.json",
            "ranking_aggregate": base/"phase1-ranking"/arm/"aggregate.json",
            "ranking_private": base/"phase1-ranking"/arm/"private.json",
        }
    return result


def _label_metadata(protocol_sha):
    # Only metadata receipts: avoid inventory()/provenance() because those
    # helpers open audio and label files from every partition.
    from . import v43_protocol as protocol
    from . import v4_boundary_labels as audit
    protocol.verify_registration(PROTOCOL_OUT, protocol_sha)
    identities, expanded_snapshot, _, _ = protocol.metadata_only()
    lineage = audit._read_json_receipt(_file(audit.CORPUS/"lineage.json"))
    snapshot = lineage["legacy_snapshot"]
    legacy, _, _, legacy_ids = audit._metadata_rows(_file(audit.LEGACY_CORPUS), snapshot, legacy=True)
    if snapshot["splits"]["validation"] != expanded_snapshot["splits"]["validation"]:
        raise ValueError("Original validation metadata changed across cohorts")
    root = _file(audit.LEGACY_CORPUS/"dataset-timing")
    selected = {}
    for row in legacy:
        if row["split"] != "validation":
            continue
        key = str(row["id"])
        sid = key.zfill(3)
        identity = identities[key]
        if (identity != legacy_ids[key] or identity["split"] != "validation"
                or sid in selected or identity["scope"] != "timing_and_recognition"):
            raise ValueError("Invalid validation source metadata")
        raw_wav = row["wav"].replace(chr(92), "/")
        raw = Path(raw_wav)
        if raw.is_absolute() or raw.drive or raw.suffix.lower() != ".wav":
            raise ValueError("Invalid staged label path metadata")
        wav = root/raw
        label = _file(wav.with_suffix(".labels.jsonl"))
        if not label.is_relative_to(root):
            raise ValueError("Validation label outside approved staged dataset")
        selected[sid] = (dict(row, path=wav), label, identity["labels"], identity["group"])
    if len(selected) != 12 or len({v[1] for v in selected.values()}) != 12:
        raise ValueError("Expected twelve exact validation label identities")
    return selected, snapshot


def _source_pins():
    paths = [
        Path(__file__),
        PROJECT/"aegisub_ai/lyrics/v43_protocol.py",
        PROJECT/"aegisub_ai/lyrics/v43_scoring.py",
        PROJECT/"aegisub_ai/lyrics/v4_coverage.py",
        PROJECT/"aegisub_ai/lyrics/v4_boundary_sensitivity.py",
        PROJECT/"aegisub_ai/lyrics/v4_oracle.py",
        PROJECT/"aegisub_ai/lyrics/v4_diagnostics_replay.py",
        PROJECT/"aegisub_ai/lyrics/v4_boundary_labels.py",
        PROJECT/"aegisub_ai/v2/network.py",
        PROJECT/"aegisub_ai/v2/units.py",
        PROJECT/"aegisub_ai/checkpoints.py",
        PROJECT/"aegisub_ai/workspace_guard.py",
    ]
    return {_relative(p): _sha(_file(p)) for p in paths}


def _input_manifest(protocol_sha):
    selected, snapshot = _label_metadata(protocol_sha)
    artifacts = {}
    for arm, paths in _receipt_paths().items():
        artifacts[arm] = {}
        for key, path in paths.items():
            p = _file(path)
            if not p.is_file():
                if key != "ranking_private":
                    raise ValueError("Mandatory historical evidence missing")
                digest = None
            else:
                digest = _sha(p)
                if key in HISTORICAL[arm] and digest != HISTORICAL[arm][key]:
                    raise ValueError("Historical evidence receipt changed")
            artifacts[arm][key] = dict(path=_relative(p), sha256=digest)
    labels = {}
    for sid, (_, path, expected, _) in selected.items():
        actual = _sha(path) if path.is_file() else None
        if actual is not None and actual != expected:
            raise ValueError("Staged validation label hash changed")
        labels[sid] = dict(path=_relative(path), sha256=actual, expected_sha256=expected)
    from . import v43_protocol as protocol
    return dict(schema_version=1, split="validation", protocol_sha256=protocol_sha,
                historical=artifacts, labels=labels,
                validation_identity_sha256=protocol.digest(snapshot["splits"]["validation"]))


def prepare(protocol_sha):
    """Hash approved source and input files, without parsing outcome records."""
    from . import v43_protocol as protocol
    dest = _file(OUT)
    if dest.exists():
        raise FileExistsError("Use fresh component diagnostic location")
    inputs = _input_manifest(protocol_sha)
    sources = dict(schema_version=1, stage=STAGE, source_pins=_source_pins())
    dest.mkdir(parents=True, exist_ok=False)
    protocol.write_json(dest/"input-receipt.json", inputs)
    protocol.write_json(dest/"source-receipt.json", sources)
    return dict(stage=STAGE, source_receipt_sha256=protocol.digest(sources),
                input_receipt_sha256=protocol.digest(inputs), metadata_and_hashes_only=True,
                validation_labels_available=sum(v["sha256"] is not None for v in inputs["labels"].values()),
                validation_label_count=12)


def _check_ledger(protocol_sha, source_sha, input_sha):
    from . import v43_protocol as protocol
    ledger = _file(PROTOCOL_OUT/"attempts"/STAGE)
    start, _ = protocol.load_canonical(ledger/"01-start.json")
    if (start["stage"] != STAGE or start["attempt"] != 1
            or start["protocol_sha256"] != protocol_sha or start["planned_rows"] != list(ROWS)
            or start["source_receipt_sha256"] != source_sha or start["input_receipt_sha256"] != input_sha
            or (ledger/"01-result.json").exists() or (ledger/"02-start.json").exists()):
        raise ValueError("No matching active preregistered component attempt")


def _receipt_payload(inputs, arm, key):
    item = inputs["historical"][arm][key]
    return _json(item["path"]) if item["sha256"] is not None else None


def _trace_windows(trace):
    if type(trace["schema_version"]) is not int or trace["schema_version"] != 1:
        raise ValueError("Unsupported historical trace schema")
    ordered = sorted(trace["phrases"], key=lambda p: p["phrase_index"])
    if [p["phrase_index"] for p in ordered] != list(range(len(ordered))):
        raise ValueError("Incomplete trace phrase sequence")
    windows = tuple(PhraseWindow(p["phrase_id"], p["start"], p["end"]) for p in ordered)
    if any(w.phrase_id != f"p{i}" for i, w in enumerate(windows)):
        raise ValueError("Unstable trace phrase identity")
    return windows


def _trace_baseline(trace, windows):
    texts = {p["phrase_id"]: p["baseline_text"] for p in trace["phrases"]}
    if set(texts) != set(_index(windows)) or any(not isinstance(v, str) for v in texts.values()):
        raise ValueError("Missing or invalid baseline phrase text")
    return texts


def _trace_final(trace, windows, *, run_index):
    runs = [r for r in trace["design_runs"] if r["run_index"] == run_index]
    if len(runs) != 1:
        raise ValueError("Ambiguous historical design run")
    final, final_windows = {}, {}
    original = _index(windows)
    for row in runs[0]["phrases"]:
        pid = row["phrase_id"]
        if pid not in original or pid in final or not isinstance(row["final_text"], str):
            raise ValueError("Invalid design text identity")
        w = PhraseWindow(pid, row["final_start"], row["final_end"])
        if not original[pid].start_cs <= w.start_cs < w.end_cs <= original[pid].end_cs:
            raise ValueError("Historical design changed outer generation interval")
        final[pid] = row["final_text"]
        final_windows[pid] = w
    if set(final) != set(original):
        raise ValueError("Incomplete final text identity")
    return final, final_windows


def _matched_history(score, frozen, *, edit_key, run_index):
    if score["split"] != "validation" or score["run_index"] != run_index:
        raise ValueError("Unverified oracle score provenance")
    expected = {(c.references[0].phrase_id, c.predictions[0].phrase_id)
                for c in frozen.components if c.category == "matched"}
    result = {}
    for row in score["private"]["phrases"]:
        pair = (row["reference_id"], row["phrase_id"])
        if pair not in expected or pair in result:
            raise ValueError("Matched oracle pairing changed")
        values = (row["reference_chars"], row[edit_key])
        if any(type(v) is not int or v < 0 for v in values):
            raise ValueError("Invalid matched oracle evidence")
        result[pair] = values
    if set(result) != expected:
        raise ValueError("Incomplete historical matched oracle evidence")
    return result


def _metadata_gold(selected, snapshot, inputs):
    # This is the only staged label read. Do not call p0.verify_history,
    # which loads model weights and hashes train/test audio through inventory.
    from .v4_diagnostics_replay import reference_windows
    result = {}
    for sid, (row, path, expected, group) in selected.items():
        receipt = inputs["labels"][sid]
        if receipt != dict(path=_relative(path), sha256=expected if path.is_file() else None,
                           expected_sha256=expected):
            raise ValueError("Validation label receipt differs")
        if receipt["sha256"] is None:
            result[sid] = (None, {}, None, group)
        else:
            windows, texts = reference_windows(row, snapshot)
            result[sid] = (tuple(windows), texts, tuple(w.phrase_id for w in windows), group)
    return result


def _sum_coverage(components):
    total = Counter()
    for c in components.values():
        total.update(classify_coverage(c.references,c.predictions).aggregate())
    return dict(total)


def _load_fixed(inputs, gold):
    """Freeze both arms' temporal components before scoring any text."""
    p0 = {}
    fixed = {}
    for arm in HISTORICAL:
        aggregate = _receipt_payload(inputs,arm,"p0_aggregate")
        private = _receipt_payload(inputs,arm,"p0_private")
        if (aggregate["split"] != "validation" or aggregate["arm"] != arm
                or aggregate["test_scored"] is not False or aggregate["production_changed"] is not False
                or aggregate["coverage"] != EXPECTED_COVERAGE
                or aggregate["baseline_counts"]["chars"] != 11786
                or aggregate["baseline_counts"]["errors"] != 1978):
            raise ValueError("Unexpected historical Phase 0 baseline")
        index = {}
        by_song = {}
        for item in private:
            sid = item["song_id"]
            if sid in index or sid not in gold:
                raise ValueError("Unexpected historical validation song")
            cov = item["coverage"]
            refs = tuple(PhraseWindow(**r["reference"]) for r in cov["references"])
            preds = tuple(PhraseWindow(**p) for p in cov["predictions"])
            by_song[sid] = freeze_components(refs,preds,split="validation")
            if (tuple(sorted(_trace_windows(item["trace"]),key=_order)) != by_song[sid].predictions
                    or (gold[sid][0] is not None and tuple(sorted(gold[sid][0],key=_order)) != by_song[sid].references)):
                raise ValueError("Frozen reference or prediction windows incompatible")
            index[sid] = item
        if set(index) != set(gold) or _sum_coverage(by_song) != EXPECTED_COVERAGE:
            raise ValueError("Baseline temporal disposition reconciliation failed")
        p0[arm] = (aggregate,index)
        fixed[arm] = by_song
    if fixed["control"] != fixed["expanded"]:
        raise ValueError("Historical arms have different baseline intervals")
    return p0, fixed["control"]


def _rank_receipt(inputs, arm, run):
    agg = _receipt_payload(inputs,arm,"ranking_aggregate")
    if (agg["split"] != "validation" or agg["arm"] != arm
            or agg["test_scored"] is not False or agg["production_changed"] is not False
            or agg["R0_candidate_and_calibrated_F0_parity"] is not True):
        raise ValueError("Unexpected historical ranking report")
    # #41 persisted mode keys are diagnostic names, not decoder mode names.
    mode = "sparse_diagnostic"
    historical = agg["variants"][run][mode]
    counts = historical["oracle"]["aggregate"]["counts"]
    if (counts["matched_phrases"] != 131 or counts["reference_chars"] != 3773
            or counts["incumbent_edits"] != 482 or historical["counts"]["chars"] != 11786):
        raise ValueError("Ranking matched denominator differs")
    raw = _receipt_payload(inputs,arm,"ranking_private")
    private = None if raw is None else raw.get(run,{}).get(mode)
    return historical, private


def _verify_total(row, report):
    matched, whole = EXPECTED_MEASURE[row]
    h = report["cohorts"]["matched"]
    if h["reference_chars"] != 3773 or h["edits"] != matched:
        raise ValueError("Historical matched score failed reproduction")
    if report["component_total"]["reference_chars"] not in (None,11786):
        raise ValueError("Full reference character count mismatch")
    if report["whole_song"]["edits"] not in (None,whole) or report["whole_song"]["reference_chars"] not in (None,11786):
        raise ValueError("Independent whole-song score failed reproduction")
    report["historical_whole_song"] = dict(edits=whole, reference_chars=11786,
                                           source="pinned prior aggregate receipt")
    report["historical_whole_song_reproduced"] = report["whole_song"]["edits"] == whole


def _paired_uncertainty(old, new, gold, field):
    from .v43_scoring import paired_ratio_uncertainty
    def rows(source):
        out = []
        for sid in sorted(gold):
            song = source[sid]
            if field == "whole_song":
                total = song["whole_song"]
            else:
                values = song["rows"]
                if field == "matched":
                    values = [r for r in values if r["category"] == "matched"]
                total = _summary(values)
            out.append(dict(song_id=sid, group_id=gold[sid][3],
                            numerator=total["edits"],denominator=total["reference_chars"]))
        return out
    return paired_ratio_uncertainty(rows(old),rows(new),lower_is_better=True)


def analyze_receipts(inputs, gold):
    p0, frozen = _load_fixed(inputs,gold)
    baseline = {}
    baseline_meta = {}
    for arm in HISTORICAL:
        agg, index = p0[arm]
        idx = agg["parity"]["selected_config_index"]
        baseline[arm] = {}
        baseline_meta[arm] = {}
        for sid,item in sorted(index.items()):
            trace = item["trace"]
            windows = _trace_windows(trace)
            base_text = _trace_baseline(trace,windows)
            final, _ = _trace_final(trace,windows,run_index=idx)
            if _normalized(base_text,_index(windows)) != _normalized(final,_index(windows)):
                raise ValueError("Historical selected-none altered baseline text")
            history = _matched_history(item["score_reports"][idx],frozen[sid],
                                       edit_key="incumbent_edits",run_index=idx)
            base = score_components(frozen[sid],split="validation",prediction_windows=windows,
                references=gold[sid][1],predictions=base_text,historical_matched=history,
                reference_sequence=gold[sid][2],prediction_sequence=tuple(w.phrase_id for w in windows))
            baseline[arm][sid] = base
            baseline_meta[arm][sid] = (windows,base_text)
        report = aggregate_songs(list(baseline[arm].values()))
        _verify_total("fixed-component-baseline",report)
    if baseline["control"] != baseline["expanded"] or baseline_meta["control"] != baseline_meta["expanded"]:
        raise ValueError("Baseline texts or component evidence differ across arms")
    rows = {"fixed-component-baseline": baseline["control"]}
    results = {"fixed-component-baseline": aggregate_songs(list(rows["fixed-component-baseline"].values()))}
    _verify_total("fixed-component-baseline",results["fixed-component-baseline"])
    results["fixed-component-baseline"]["status"] = "complete" if results["fixed-component-baseline"]["historical_whole_song_reproduced"] else "partial"
    final_bounds = {}
    for name,arm,run in (("Control100-R0","control","R0"),
                         ("Expanded108-R0","expanded","R0"),
                         ("Expanded108-R2-if-available","expanded","R2")):
        historical, private = _rank_receipt(inputs,arm,run)
        ref_edits, whole_edits = EXPECTED_MEASURE[name]
        if (historical["oracle"]["aggregate"]["counts"]["applied_edits"] != ref_edits
                or historical["counts"]["errors"] != whole_edits):
            raise ValueError("Registered historical R0/R2 receipt differs")
        if private is None:
            results[name] = dict(status="blocked",reason="ranking private text evidence unavailable",
                historical_matched=dict(edits=ref_edits,reference_chars=3773),
                historical_whole_song=dict(edits=whole_edits,reference_chars=11786))
            continue
        if set(private) != set(frozen):
            raise ValueError("Historical ranking song set differs")
        rows[name] = {}
        final_bounds[name] = {}
        for sid,item in sorted(private.items()):
            trace = item["trace"]
            windows = _trace_windows(trace)
            old_windows, old_text = baseline_meta[arm][sid]
            if windows != old_windows or _trace_baseline(trace,windows) != old_text:
                raise ValueError("Historical ranking changed fixed generation input")
            texts,bounds = _trace_final(trace,windows,run_index=0)
            hist = _matched_history(item["score"],frozen[sid],edit_key="applied_edits",run_index=0)
            rows[name][sid] = score_components(frozen[sid],split="validation",prediction_windows=windows,
                references=gold[sid][1],predictions=texts,historical_matched=hist,
                reference_sequence=gold[sid][2],prediction_sequence=tuple(w.phrase_id for w in windows))
            final_bounds[name][sid] = bounds
        result = aggregate_songs(list(rows[name].values()))
        _verify_total(name,result)
        result["status"] = "complete" if result["historical_whole_song_reproduced"] else "partial"
        result["post_design_outer_intervals_moved_from_generation"] = sum(
            w != _index(frozen[sid].predictions)[pid]
            for sid,bounds in final_bounds[name].items() for pid,w in bounds.items())
        results[name] = result
    comparisons = {}
    for a,b in (("fixed-component-baseline","Control100-R0"),
                ("fixed-component-baseline","Expanded108-R0"),
                ("Expanded108-R0","Expanded108-R2-if-available")):
        key = f"{b} vs {a}"
        if a not in rows or b not in rows:
            comparisons[key] = dict(status="blocked",reason="paired text evidence unavailable")
            continue
        harm = aggregate_harm([(rows[a][sid],rows[b][sid]) for sid in sorted(gold)])
        result = dict(status="complete" if harm["complete"] else "partial",harm=harm,
                      uncertainty={field:_paired_uncertainty(rows[a],rows[b],gold,field)
                                   for field in ("whole_song","component_total","matched")})
        old,new = results[a],results[b]
        result["matched_edit_delta"] = new["cohorts"]["matched"]["edits"]-old["cohorts"]["matched"]["edits"]
        result["historical_whole_song_edit_delta"] = (
            new["historical_whole_song"]["edits"]-old["historical_whole_song"]["edits"])
        if old["historical_whole_song_reproduced"] and new["historical_whole_song_reproduced"]:
            result["independent_whole_song_edit_delta"] = new["whole_song"]["edits"]-old["whole_song"]["edits"]
        else:
            result["independent_whole_song_edit_delta"] = None
        if old["component_total"]["edits"] is not None and new["component_total"]["edits"] is not None:
            result["component_edit_delta"] = new["component_total"]["edits"]-old["component_total"]["edits"]
        else:
            result["component_edit_delta"] = None
        if a in final_bounds and b in final_bounds:
            result["post_design_outer_interval_differences"] = sum(
                w != final_bounds[a][sid][pid]
                for sid,bounds in final_bounds[b].items() for pid,w in bounds.items())
        comparisons[key] = result
    reversal = comparisons["Expanded108-R2-if-available vs Expanded108-R0"]
    if reversal["status"] != "blocked" and (
            reversal["matched_edit_delta"] != -2 or reversal["historical_whole_song_edit_delta"] != 11):
        raise ValueError("Historical matched versus whole-song reversal differs")
    complete = all(r["status"] == "complete" for r in results.values())
    return dict(schema_version=1, split="validation", fixed_window_stage="pre-refinement generation",
                coverage=EXPECTED_COVERAGE, matched_reference_chars=3773,
                references_outside_one_to_one=232,
                predictions_outside_one_to_one=376, rows=results, comparisons=comparisons,
                complete_component_evidence=complete,
                blocked_for_later_mapper_if_incomplete=not complete,
                new_inference=False, test_scored=False, production_changed=False), rows


def run(protocol_sha):
    from . import v43_protocol as protocol
    dest = _file(OUT)
    if (dest/"aggregate.json").exists() or (dest/"private-components.json").exists():
        raise FileExistsError("Component audit result already exists")
    inputs,input_sha = protocol.load_canonical(dest/"input-receipt.json")
    sources,source_sha = protocol.load_canonical(dest/"source-receipt.json")
    _check_ledger(protocol_sha,source_sha,input_sha)
    if sources != dict(schema_version=1,stage=STAGE,source_pins=_source_pins()) or inputs != _input_manifest(protocol_sha):
        raise ValueError("Registered component inputs or sources changed")
    selected,snapshot = _label_metadata(protocol_sha)
    gold = _metadata_gold(selected,snapshot,inputs)
    report,private = analyze_receipts(inputs,gold)
    if inputs != _input_manifest(protocol_sha) or sources["source_pins"] != _source_pins():
        raise ValueError("Component evidence changed during audit")
    _check_ledger(protocol_sha,source_sha,input_sha)
    report.update(source_receipt_sha256=source_sha,input_receipt_sha256=input_sha,
                  protocol_sha256=protocol_sha,validation_labels_available=sum(g[0] is not None for g in gold.values()))
    protocol.write_json(dest/"private-components.json",private)
    protocol.write_json(dest/"aggregate.json",report)
    return dict(stage=STAGE, aggregate_sha256=protocol.digest(report),
                complete_component_evidence=report["complete_component_evidence"],
                validation_labels_available=report["validation_labels_available"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("prepare","run"))
    parser.add_argument("--protocol-sha256",required=True)
    args=parser.parse_args(argv)
    try:
        result = prepare(args.protocol_sha256) if args.action=="prepare" else run(args.protocol_sha256)
    except Exception as exc:
        raise SystemExit("Fixed component audit failed: "+type(exc).__name__) from None
    print(json.dumps(result,sort_keys=True))


if __name__ == "__main__":
    main()
