"""Candidate-only training outputs and immutable dataset provenance."""

import hashlib
import os
import tempfile
import uuid
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SPLITS = ("train", "validation", "test")


def sha256(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def candidate_path(kind="timing-v2"):
    return PROJECT / "outputs" / "candidates" / f"{kind}-{uuid.uuid4().hex}" / "model.pt"


def validate_candidate(path):
    path = Path(path).resolve()
    if path.is_relative_to((PROJECT / "models").resolve()):
        raise ValueError("Training outputs must be candidates outside the deployed models directory")
    if path.exists():
        raise FileExistsError(f"Choose a new candidate path: {path}")
    return path


def save_candidate(payload, output, *, first):
    """Atomically publish the first candidate without clobbering another run."""
    import torch

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".part", delete=False) as f:
        temp = Path(f.name)
    try:
        torch.save(payload, temp)
        if first:
            os.link(temp, output)  # exclusive creation; never replaces a file
        else:
            temp.replace(output)   # only this run's earlier best candidate
    finally:
        temp.unlink(missing_ok=True)


def provenance(rows):
    """Freeze all three partitions, including exact label bytes and manifest bytes."""
    hashes = {r["manifest_sha256"] for r in rows}
    if len(hashes) != 1:
        raise ValueError("Expected one source manifest")
    splits = {name: [] for name in SPLITS}
    groups, audio = {}, set()
    for r in rows:
        split, group, digest = r["split"], str(r["group"]), r["sha256"]
        if split not in splits or groups.setdefault(group, split) != split or digest in audio:
            raise ValueError("Dataset split leakage")
        audio.add(digest)
        path = Path(r["path"]).with_suffix(".labels.jsonl")
        splits[split].append({"audio": digest, "group": group, "id": str(r["id"]),
                              "labels": sha256(path)})
    for entries in splits.values():
        entries.sort(key=lambda r: (r["audio"], r["id"]))
    return {"version": 1, "manifest_sha256": hashes.pop(), "splits": splits}


def label_digest(snapshot, row):
    return next(item["labels"] for item in snapshot["splits"][row["split"]]
                if item["audio"] == row["sha256"])


def legacy_lineage(meta):
    return bool(meta is not None and ("provenance" not in meta or meta.get("legacy_label_provenance_unverified")))


def check_source(meta, rows, current, *, allow_legacy=False):
    """Require exactly the same partitions and labels, not just the union of hashes."""
    if "provenance" in meta:
        if meta["provenance"] != current:
            raise ValueError("Source dataset provenance differs (split, labels or manifest); train a new checkpoint")
        return
    if not allow_legacy:
        raise ValueError("Legacy checkpoint lacks label provenance; explicitly allow legacy continuation after verifying its original dataset")
    # Older deployed checkpoints do have a manifest digest, but not label
    # digests. Never infer split membership from the combined audio list.
    if meta.get("manifest") != current["manifest_sha256"]:
        raise ValueError("Legacy checkpoint has no matching original manifest; train a new checkpoint")
    used = [r for r in rows if r["split"] in ("train", "validation")]
    if meta.get("used") != [r["sha256"] for r in used] or meta.get("groups") != [str(r["group"]) for r in used]:
        raise ValueError("Legacy checkpoint audio/group provenance differs")
    print("Warning: legacy source; historical label hashes are unavailable.", flush=True)


def evaluation_split(rows, split, *sources):
    """Verify every consumed checkpoint before scoring either held-out split."""
    selected = [r for r in rows if r["split"] == split]
    if not selected or split not in ("validation", "test") or not sources:
        raise ValueError("Expected a checkpoint and nonempty held-out split")
    snapshot = provenance(rows)
    for meta in sources:
        check_source(meta, rows, snapshot, allow_legacy=True)
        if split == "test" and any(
            r["sha256"] in meta["used"] or str(r["group"]) in meta["groups"]
            for r in selected
        ):
            raise ValueError("Holdout leakage")
    return selected, snapshot


def history_target(output, requested=None):
    output = Path(output).resolve()
    target = Path(requested or output.with_suffix(".history.json")).resolve()
    if target == output:
        raise ValueError("History and checkpoint must use distinct paths")
    return validate_candidate(target)


def save_json(data, path, *, first=True):
    """Publish a complete new JSON file, or update this run's own history."""
    import json

    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".part") as f:
        temp = Path(f.name)
    try:
        temp.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
        if first:
            os.link(temp, path)
        else:
            temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
