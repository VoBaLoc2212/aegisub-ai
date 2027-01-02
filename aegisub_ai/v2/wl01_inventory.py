"""WL01: bounded metadata-only historical With Lyrics eligibility audit."""
import argparse
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path, PureWindowsPath
import re

from ..lyrics.v4_boundary_labels import digest, verify_partition

SCHEMA = "wl01-inventory-v1"
LINEAGE = "9d66ec061bf839ced46d89398677bf6f1f2b44966749718837b54a74044e441a"
CORPUS = Path("outputs/data-expansion-v3/corpus")
SUMMARY = Path("outputs/data-expansion-v3/corpus_summary.json")
TASKS = ("metadata_inventory", "historical_timing_preflight",
         "reference_extraction", "baseline_measurement", "ass_import_measurement", "media_reselection",
         "timing_supervision", "acoustic_supervision", "new_owner_feedback")
STATES = ("eligible", "restricted", "missing", "duplicate", "quarantined")
HEX = re.compile(r"[0-9a-f]{64}\Z")


def _need(condition, code):
    if not condition:
        raise ValueError(code)


def _sha(value):
    return isinstance(value, str) and bool(HEX.fullmatch(value))


def _read(workspace, relative, expected=None):
    """Read only named metadata files; never follow any paths from the receipts."""
    path = (workspace / relative).resolve()
    _need(path.is_relative_to(workspace.resolve()) and path.is_file(),
          "missing_or_external_metadata")
    raw = path.read_bytes()
    if expected is not None:
        _need(hashlib.sha256(raw).hexdigest() == expected, "metadata_digest_mismatch")
    return raw


def _json(workspace, relative, expected=None):
    return json.loads(_read(workspace, relative, expected).decode("utf-8-sig"))


def load_historical(workspace, *, record_owner_scope=False):
    """Reconcile 132 identities, project train slots only; no payload IO."""
    root = Path(workspace).resolve()
    lineage = _json(root, CORPUS / "lineage.json")
    _need(lineage.get("lineage_sha256") == LINEAGE and
          digest({k: v for k, v in lineage.items() if k != "lineage_sha256"}) == LINEAGE,
          "lineage_mismatch")
    snapshot = lineage["expanded_snapshot"]
    timed = _json(root, CORPUS / "dataset-timing/manifest.json", snapshot["manifest_sha256"])
    weak = _json(root, CORPUS / "recognition-only/manifest.json", lineage["weak_manifest_sha256"])
    raw = _read(root, CORPUS / "pairs-verified.csv", lineage["pair_index_sha256"])
    pair_rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    pairs = {r["id"]: r for r in pair_rows}
    _need(len(pairs) == len(pair_rows) == len(timed) + len(weak), "pair_count_mismatch")
    partition = verify_partition(timed, weak, snapshot, lineage, lineage)
    identities, train = {}, []
    snapshots = {(str(r["id"]), s): r for s, rs in snapshot["splits"].items() for r in rs}
    for row, is_weak in [(r, False) for r in timed] + [(r, True) for r in weak]:
        sid, scope = str(row["id"]), "recognition_only" if is_weak else "timing_and_recognition"
        pair = pairs.get(sid)
        _need(pair is not None and sid not in identities, "unknown_or_duplicate_identity")
        source = dict(id=sid, group=str(row["group"]), split=row["split"], scope=scope,
                      audio=row["sha256"], labels=pair["label_sha256"], ass=pair["ass_sha256"],
                      media=row["media"], seconds=float(row["audio_seconds"]))
        _need(all(str(pair[k]) == str(row[k]) for k in ("id", "group", "split")) and
              pair["scope"] == scope and pair["wav_sha256"] == source["audio"] and
              pair["amv_basename"] == source["media"] and
              (not row.get("ass_sha256") or row["ass_sha256"] == source["ass"]),
              "pair_identity_mismatch")
        if is_weak:
            _need(row["scope"] == scope and row["transcript_sha256"] == source["labels"],
                  "weak_identity_mismatch")
        else:
            _need(snapshots.get((sid, source["split"])) ==
                  {k: source[k] for k in ("id", "group", "audio", "labels")},
                  "snapshot_identity_mismatch")
        identities[sid] = source
        if source["split"] != "train":
            continue
        train.append(dict(id=sid, family=source["group"], scope=scope,
                          receipts=[source[k] for k in ("audio", "labels", "ass")],
                          paths=[pair[k] for k in ("wav", "label_file", "ass_source")],
                          identity_verified=True, artifact_refs=all(pair[k] for k in
                              ("wav", "label_file", "ass_source")),
                          # A historical lag/duration receipt is not proof of the
                          # selected stream, current clock or rights for a new task.
                          track_clock_verified=False, permissions=(
                              {"reference_extraction": "allowed", "baseline_measurement": "allowed"}
                              if record_owner_scope and not is_weak else {}),
                          new_feedback_verified=False))
    _need(digest(identities) == lineage["expanded_sources_sha256"], "source_receipt_mismatch")
    summary = _json(root, SUMMARY)
    for key in ("train_pairs", "train_groups", "timing_pairs", "recognition_only_pairs",
                "validation_pairs", "test_pairs", "lineage_sha256"):
        _need(summary.get(key) == partition[key], "summary_mismatch")
    _need(summary.get("holdouts_unchanged") is True, "holdout_summary_mismatch")
    return train, partition


def inventory(rows, *, expected_slots, expected_families):
    """Pure disposition classifier. Positive permissions in tests are synthetic."""
    _need(len(rows) == expected_slots and len({r["family"] for r in rows}) == expected_families,
          "expected_slot_or_family_drift")
    _need(all(r.get("split", "train") == "train" for r in rows), "protected_split_input")
    ids = Counter(r["id"] for r in rows)
    paths = Counter(str(PureWindowsPath(p)).casefold() for r in rows for p in r.get("paths", []) if p)
    receipt_counts = Counter(h for r in rows for h in r.get("receipts", []) if _sha(h))
    details = []
    for r in sorted(rows, key=lambda r: (r["id"], r["family"])):
        result = {}
        duplicate = (ids[r["id"]] > 1 or any(paths[str(PureWindowsPath(p)).casefold()] > 1
                     for p in r.get("paths", []) if p) or any(receipt_counts[h] > 1
                     for h in r.get("receipts", []) if _sha(h)))
        per = r.get("permissions", {})
        for task in TASKS:
            if duplicate:
                state, reason = "duplicate", "duplicate_identity_or_artifact_receipt"
            elif r.get("identity_verified") is not True or per.get(task) == "conflict":
                state, reason = "quarantined", "identity_or_permission_conflict"
            elif not r.get("artifact_refs") or len(r.get("receipts", [])) != 3 or not all(map(_sha, r["receipts"])):
                state, reason = "missing", "missing_artifact_reference_or_receipt"
            elif r["scope"] not in ("timing_and_recognition", "recognition_only"):
                state, reason = "quarantined", "unknown_supervision_scope"
            elif task == "metadata_inventory":
                state, reason = "eligible", "metadata_only"
            elif r["scope"] == "recognition_only" and task != "new_owner_feedback":
                state, reason = "restricted", "weak_only_no_timing"
            elif task == "historical_timing_preflight":
                state, reason = "eligible", "historical_timing_metadata_only"
            elif task == "new_owner_feedback" and not r.get("new_feedback_verified"):
                state, reason = "restricted", "historical_not_new_feedback"
            elif per.get(task) != "allowed":
                state, reason = "restricted", "task_rights_unconfirmed_or_denied"
            elif not r.get("track_clock_verified"):
                state, reason = "missing", "selected_track_and_clock_unverified"
            else:
                state, reason = "eligible", "verified_task_receipts"
            result[task] = {"state": state, "reason": reason}
        details.append({"id": r["id"], "family": r["family"], "scope": r["scope"],
                        "tasks": result})
    aggregate = {"schema": SCHEMA, "slots": expected_slots, "families": expected_families,
                 "tasks": {}, "media_copies": 0, "payload_reads": 0, "fits": 0}
    for task in TASKS:
        values = {}
        for state in STATES:
            subset = [r for r in details if r["tasks"][task]["state"] == state]
            values[state] = {"recordings": len(subset),
                             "families": len({r["family"] for r in subset}),
                             "reasons": dict(sorted(Counter(r["tasks"][task]["reason"]
                                                            for r in subset).items()))}
        _need(sum(v["recordings"] for v in values.values()) == expected_slots,
              "disposition_count_mismatch")
        aggregate["tasks"][task] = values
    return details, aggregate


def audit(workspace, *, record_owner_scope=False):
    rows, partition = load_historical(workspace, record_owner_scope=record_owner_scope)
    details, aggregate = inventory(rows, expected_slots=108, expected_families=104)
    aggregate.update(evidence="historical_metadata_only",
                     timing_pairs=partition["timing_pairs"],
                     recognition_only_pairs=partition["recognition_only_pairs"],
                     validation_pairs=partition["validation_pairs"], test_pairs=partition["test_pairs"],
                     holdout_identity_receipt_verified=True, new_feedback_admitted=0,
                     owner_scope={"receipt": "wl01-owner-approved-2027-01-02",
                                  "allowed": ["reference_extraction", "baseline_measurement"],
                                  "timed_train_only": True, "local_only": True,
                                  "fit": False, "copy_media": False, "frozen_access": False} if record_owner_scope else None,
                     observed_selected_track_clock_receipts=0,
                     authorized_verification_candidates={
                         "recordings": 107 if record_owner_scope else 0,
                         "families": 103 if record_owner_scope else 0,
                         "purpose": "read_only_reference_and_baseline_preflight"})
    return {"schema": SCHEMA, "evidence": "historical_metadata_only",
            "details": details, "aggregate": aggregate}, aggregate


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", type=Path, default=Path.cwd())
    p.add_argument("--record-owner-baseline-scope", action="store_true",
                   help="Record the dated WL01 owner scope in the audit snapshot; "
                        "does not authorize or execute operations")
    args = p.parse_args()
    root = args.workspace.resolve()
    private, aggregate = audit(root, record_owner_scope=args.record_owner_baseline_scope)
    output = (root / "outputs/roadmap177/wl01/inventory-v1").resolve()
    _need(output.is_relative_to(root), "external_output")
    output.mkdir(parents=True, exist_ok=True)
    for name, value in (("private-inventory.json", private), ("aggregate.json", aggregate)):
        path = output / name
        _need(path.resolve().is_relative_to(root), "external_output_file")
        path.write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                        encoding="utf-8")
    print(json.dumps(aggregate, sort_keys=True))


if __name__ == "__main__":
    main()
