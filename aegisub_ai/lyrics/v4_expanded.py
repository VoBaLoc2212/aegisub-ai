"""Opt-in expanded V4 corpus verification; never trains or imports sources."""
import argparse
import csv
import hashlib
import json
import wave
from pathlib import Path

from ..checkpoints import label_digest, provenance, sha256
from ..v2.features import inventory
from ..v2.network import labels
from ..workspace_guard import PROJECT, inside
from .v4_data import CORPUS, _close_duration, _pair_check, _wav_duration, load_corpus, transcript_clips
from .v4_cohort import _source_index, build_profile, digest

VERSION = "v4-expanded-1"
PARENT = Path("outputs/singing-v3/ctc.pt")
MIN_PAIRS, MAX_PAIRS = 100, 199


def _root(path):
    root = inside(PROJECT, path)
    if not root.is_relative_to(inside(PROJECT, "outputs")):
        raise ValueError("Expanded corpus must be staged under outputs")
    return root


def _file(path):
    p = inside(PROJECT, path)
    if not p.is_file():
        raise ValueError("Missing staged file")
    return p


def _pairs(root):
    with _file(root / "pairs-verified.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    result = {r["id"]: r for r in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate pair index ID")
    return result


def _identity(row, pair):
    # The source name/path, AMV basename and duration are also bound; an
    # import may relocate bytes into staging, but may not reassign identity.
    return dict(id=str(row["id"]), group=str(row["group"]), split=row["split"],
                scope=pair["scope"], audio=row["sha256"], labels=pair["label_sha256"],
                ass=pair["ass_sha256"], media=row["media"],
                seconds=float(row["audio_seconds"]))


def _pcm_digest(path):
    # Reject header-only WAV variants (same PCM in a different container).
    # Other edits/encodings require upstream recording/group audit.
    h = hashlib.sha256()
    with wave.open(str(path), "rb") as wav:
        while block := wav.readframes(65536):
            h.update(block)
    return h.hexdigest()



def _guard_layout(root, *, legacy=False):
    """Resolve all input paths before any legacy/candidate byte validation."""
    timing_root = inside(PROJECT, root / "dataset-timing")
    manifest = _file(timing_root / "manifest.json")
    rows = json.loads(manifest.read_text(encoding="utf-8-sig"))
    for row in rows:
        wav = _file(timing_root / row["wav"].replace(chr(92), "/"))
        if not wav.is_relative_to(timing_root):
            raise ValueError("WAV path escapes staged timing corpus")
        _file(wav.with_suffix(".labels.jsonl"))
    weak_manifest = _file(root / "recognition-only/manifest.json")
    weak = json.loads(weak_manifest.read_text(encoding="utf-8-sig"))
    if legacy:
        weak = [weak]
    if not isinstance(weak, list):
        raise ValueError("Expanded recognition-only manifest must be a list")
    for row in weak:
        _file(row["wav"])
        _file(row["transcripts"])
    for pair in _pairs(root).values():
        for key in ("wav", "label_file", "ass_source"):
            _file(pair[key])
    return timing_root, weak

def verify_expanded(root, parent=None, *, legacy_root=CORPUS):
    """Return rows, snapshot, weak list and immutable private lineage.

    Legacy is independently verified against the original V3 parent. The
    candidate must preserve every old row (including original holdouts).
    All additional rows must be training only. No raw media or external
    source path is consumed: only explicitly staged workspace files.
    """
    root = _root(root)
    legacy_root = _root(legacy_root)
    if parent is not None:
        if not isinstance(parent, (str, Path)):
            raise ValueError("Expanded verification requires explicit V3 checkpoint path")
        parent = _file(parent)
    _guard_layout(legacy_root, legacy=True)
    timing_root, weak = _guard_layout(root)
    old_rows, old_snapshot, old_weak = load_corpus(parent=parent, root=legacy_root)
    old_pairs = _pairs(legacy_root)
    old = {str(r["id"]): _identity(r, old_pairs[str(r["id"])])
           for r in [*old_rows, old_weak]}
    rows = inventory(timing_root)
    snapshot = provenance(rows)
    _, expected, _ = _source_index(rows, snapshot, weak)
    pairs = _pairs(root)
    if set(expected) != set(pairs):
        raise ValueError("Expanded pair index incomplete")
    train_count = sum(e["split"] == "train" for e in expected.values())
    if not MIN_PAIRS <= train_count <= MAX_PAIRS:
        raise ValueError("Expanded training pool must contain 100–199 verified pairs")
    if any(snapshot["splits"][s] != old_snapshot["splits"][s] for s in ("validation", "test")):
        raise ValueError("Frozen holdout identity changed")
    pcm = set()
    current = {}
    weak_ids = {str(r["id"]) for r in weak}
    for row in [*rows, *weak]:
        sid = str(row["id"])
        pair = pairs[sid]
        if row["split"] != "train" and sid not in old:
            raise ValueError("New held-out row")
        if sid not in old and pair["scope"] not in (
                "timing_and_recognition", "recognition_only"):
            raise ValueError("Unknown supervision scope")
        is_weak = sid in weak_ids
        if is_weak:
            wav = _file(row["wav"])
            lp = _file(row["transcripts"])
            actual = sha256(lp)
            if sha256(wav) != row["sha256"] or actual != row["transcript_sha256"]:
                raise ValueError("Recognition-only source digest changed")
            clips = transcript_clips(row)
            counts = len(clips), sum(len(c["units"]) for c in clips)
            scope = "recognition_only"
        else:
            wav = _file(row["path"])
            lp = _file(wav.with_suffix(".labels.jsonl"))
            actual = label_digest(snapshot, row)
            lines = labels(row, actual)
            counts = len(lines), sum(u["kind"] == "text" for l in lines for u in l["units"])
            scope = "timing_and_recognition"
        if not _close_duration(_wav_duration(wav), row["audio_seconds"]):
            raise ValueError("Manifest duration mismatch")
        d = _pcm_digest(wav)
        if d in pcm:
            raise ValueError("Duplicate PCM recording")
        pcm.add(d)
        _pair_check(pair, row, wav, lp, actual, scope, counts)
        current[sid] = _identity(row, pair)
    if any(current.get(sid) != item for sid, item in old.items()):
        raise ValueError("Legacy or held-out source identity changed")
    lineage = dict(version=VERSION, legacy_snapshot=old_snapshot,
                   legacy_sources_sha256=digest(old),
                   expanded_snapshot=snapshot, expanded_sources_sha256=digest(current),
                   weak_manifest_sha256=sha256(_file(root / "recognition-only/manifest.json")),
                   pair_index_sha256=sha256(_file(root / "pairs-verified.csv")),
                   parent_sha256=sha256(_file(parent)) if parent is not None else None)
    lineage["lineage_sha256"] = digest(lineage)
    return rows, snapshot, weak, lineage


def verify_feature_index(rows, weak, path):
    """Validate optional staged paired feature receipts without producing caches.

    The index has one row per non-test source with exact audio digest and
    mixed/foreground feature SHA-256 values. Cache names are derived from
    source audio, not accepted from index input. Test features are not read.
    """
    import numpy as np
    from .encoder import CACHE, DIM, cache_path
    from .foreground import CACHE as FOREGROUND
    path = _file(path)
    entries = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(entries, list):
        raise ValueError("Feature index must be a list")
    indexed = {str(r["id"]): r for r in entries}
    expected = {str(r["id"]): r for r in [*rows, *weak] if r["split"] != "test"}
    if len(indexed) != len(entries) or set(indexed) != set(expected):
        raise ValueError("Feature index incomplete or includes test")
    for sid, row in expected.items():
        entry = indexed[sid]
        if entry.get("audio") != row["sha256"]:
            raise ValueError("Feature audio identity mismatch")
        lengths = []
        for key, cache in (("mixed", CACHE), ("foreground", FOREGROUND)):
            feature = _file(cache_path(row, cache))
            if sha256(feature) != entry.get(key):
                raise ValueError("Feature file digest mismatch")
            arr = np.load(feature, mmap_mode="r", allow_pickle=False)
            if arr.ndim != 2 or arr.shape[1] != DIM or not np.isfinite(arr).all():
                raise ValueError("Invalid cached feature shape or value")
            lengths.append(len(arr))
        if lengths[0] != lengths[1] or abs(lengths[0]-float(row["audio_seconds"])*50) > 2:
            raise ValueError("Feature clock mismatch")
    return sha256(path)


def preflight(root, parent, features=None, profile="full", max_pairs=None, cohort=None):
    if parent is None:
        raise ValueError("Preflight requires V3 parent checkpoint path")
    collection = None
    if features is not None:
        if profile != "full" or max_pairs is not None:
            raise ValueError("Use a verified cohort receipt for clip preflight")
        from .v4_train import collect_expanded
        collection, lineage = collect_expanded(parent, root, features, cohort)
        parts, rows, snapshot, _, _, omitted, n_extra = collection[:7]
        info = collection[7] if cohort is not None else None
        weak_count = len(collection[3])
        actual = {p.row for p in parts["train"] if p.ids or p.y is not None}
        selected_count = len(actual)
        group_count = len({str(r["group"]) for r in rows if r["split"]=="train"} |
                          {e["group"] for e in collection[3].values()})
        selection_sha = info["selection_sha256"] if info else None
        clip_counts = {k: len(v) for k, v in parts.items()}
        feature_sha = sha256(_file(features))
    else:
        if cohort is not None:
            raise ValueError("Cohort receipt requires feature/clip preflight")
        rows, snapshot, weak, lineage = verify_expanded(root, parent)
        selected = build_profile(profile, rows, snapshot, weak, max_pairs=max_pairs)
        weak_count = len(weak)
        group_count = len({str(r["group"]) for r in [*rows, *weak] if r["split"]=="train"})
        selected_count = selected["selected_pair_count"]
        selection_sha = selected["selection_sha256"]
        clip_counts = omitted = n_extra = feature_sha = None
    timed = sum(r["split"] == "train" for r in rows)
    return dict(version=VERSION, train_pairs=timed+weak_count,
                timing_pairs=timed, recognition_only_pairs=weak_count,
                train_groups=group_count,
                validation_pairs=len(snapshot["splits"]["validation"]),
                test_pairs=len(snapshot["splits"]["test"]),
                selected_pairs=selected_count,
                target_met=151 <= timed+weak_count <= MAX_PAIRS,
                lineage_sha256=lineage["lineage_sha256"],
                feature_index_sha256=feature_sha, selection_sha256=selection_sha,
                clip_counts=clip_counts, ctc_omitted=omitted, transcript_only_clips=n_extra,
                training_started=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--parent", type=Path, default=PARENT)
    p.add_argument("--features", type=Path)
    p.add_argument("--cohort", type=Path,
                   help="Pre-created deterministic cohort receipt for feature/clip preflight")
    p.add_argument("--profile", default="full",
                   choices=("full", "clean-timing", "recognition", "fast", "sustained", "balanced"))
    p.add_argument("--max-pairs", type=int)
    a = p.parse_args()
    # No stack trace/private path or actual source text in CLI output.
    try:
        result = preflight(a.root, a.parent, a.features, a.profile, a.max_pairs, a.cohort)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        print(json.dumps(dict(status="rejected", error_type=type(exc).__name__,
                              training_started=False)))
        raise SystemExit(1)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
