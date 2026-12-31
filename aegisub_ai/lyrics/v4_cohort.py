"""Deterministic, train-only cohorts over an exactly verified V4 corpus.

A cohort never moves an example between splits, creates labels, or changes
source manifests. It is an immutable selection receipt, not another dataset.
All ranking statistics come from train labels only. Validation/test remain
bound to their original SHA-256 identities and are always preserved.
"""
import argparse
from collections import Counter, defaultdict, deque
import hashlib
import json
import math
from pathlib import Path

from ..checkpoints import label_digest, save_json
from ..v2.network import labels
from ..workspace_guard import PROJECT, inside
from .v4_data import CORPUS, load_corpus, timing_weight, transcript_clips

VERSION = "v4-cohort-1"
KINDS = ("full", "clean-timing", "recognition", "fast", "sustained", "balanced")
OUTPUT = Path("outputs/data-expansion-v1")
SPLITS = ("train", "validation", "test")
TIMED = "timing_and_recognition"
WEAK = "recognition_only"


def digest(value):
    body = json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def _sha(value):
    if (not isinstance(value, str) or len(value) != 64
            or any(c not in "0123456789abcdefABCDEF" for c in value)):
        raise ValueError("Expected SHA-256 identity")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ValueError("Expected SHA-256 identity") from exc
    return value.lower()


def _extra_list(extra):
    if extra is None:
        return []
    if isinstance(extra, dict):
        return [extra]
    if isinstance(extra, (list, tuple)) and all(isinstance(x, dict) for x in extra):
        return list(extra)
    raise ValueError("Invalid transcript-only source")


def _source_index(rows, snapshot, extra):
    """Bind the supplied verified rows to the exact source snapshot.

    This deliberately accepts any verified corpus size; the default CLI
    loader currently verifies the historical 99+1 training corpus.
    """
    manifest = _sha(snapshot["manifest_sha256"])
    if set(snapshot["splits"]) != set(SPLITS):
        raise ValueError("Unexpected source partitions")
    expected = {}
    groups, audio = {}, set()
    for split in SPLITS:
        for entry in snapshot["splits"][split]:
            sid, group, h = str(entry["id"]), str(entry["group"]), _sha(entry["audio"])
            if not sid or not group or sid in expected or h in audio or groups.setdefault(group, split) != split:
                raise ValueError("Source snapshot duplicate or holdout group leakage")
            audio.add(h)
            expected[sid] = dict(id=sid, split=split, group=group, audio=h,
                                 labels=_sha(entry["labels"]), scope=TIMED)
    # Match row metadata to the supplied full inventory, not just train.
    seen = set()
    for row in rows:
        sid = str(row["id"])
        if sid in seen or sid not in expected or row["split"] != expected[sid]["split"]:
            raise ValueError("Source rows differ from snapshot")
        e = expected[sid]
        if (str(row["group"]) != e["group"] or _sha(row["sha256"]) != e["audio"]
                or _sha(row["manifest_sha256"]) != manifest):
            raise ValueError("Source rows differ from snapshot")
        seen.add(sid)
    if seen != set(expected):
        raise ValueError("Source rows incomplete")
    weak = []
    for row in _extra_list(extra):
        sid, group, h = str(row["id"]), str(row["group"]), _sha(row["sha256"])
        if (not sid or not group or sid in expected or h in audio
                or row["split"] != "train" or row["scope"] != WEAK
                or groups.setdefault(group, "train") != "train"):
            raise ValueError("Transcript-only source or split leakage")
        audio.add(h)
        e = dict(id=sid, split="train", group=group, audio=h,
                 labels=_sha(row["transcript_sha256"]), scope=WEAK)
        expected[sid] = e
        weak.append(e)
    if not any(e["split"] == "train" and e["scope"] == TIMED for e in expected.values()):
        raise ValueError("No timed training sources")
    return manifest, expected, sorted(weak, key=lambda e: e["id"])


def _clip_coverage(clips, duration_cs):
    # Padded transcript windows may overlap; count their union, not sum.
    ranges = sorted((c["clip_start_cs"], c["clip_end_cs"]) for c in clips)
    total, last = 0, 0
    for a, b in ranges:
        total += max(0, b - max(a, last))
        last = max(last, b)
    return min(1., total / duration_cs)


def _stats(rows, snapshot, extra, expected):
    """Return only train numeric statistics; never persist lyric text."""
    result = {}
    for row in rows:
        if row["split"] != "train":
            continue
        sid = str(row["id"])
        ls = labels(row, label_digest(snapshot, row))
        us = [u["end_cs"] - u["start_cs"] for l in ls for u in l["units"] if u["kind"] == "text"]
        duration_cs = 100 * float(row["audio_seconds"])
        annotated = sum(l["end_cs"] - l["start_cs"] for l in ls)
        voice = sum(us)
        if not (math.isfinite(duration_cs) and duration_cs > 0 and us and voice > 0 and 0 < annotated <= duration_cs + 1):
            raise ValueError("Invalid verified train duration")
        result[sid] = dict(expected[sid], lines=len(ls), units=len(us),
                           audio_seconds=float(row["audio_seconds"]),
                           coverage=round(min(1., annotated / duration_cs), 9),
                           units_per_voiced_second=round(100 * len(us) / voice, 9),
                           long_fraction=round(sum(u >= 150 for u in us) / len(us), 9),
                           long_units=sum(u >= 150 for u in us),
                           timing_weight=timing_weight(row))
    for row in _extra_list(extra):
        sid = str(row["id"])
        clips = transcript_clips(row)
        secs = float(row["audio_seconds"])
        if not (math.isfinite(secs) and secs > 0 and clips):
            raise ValueError("Invalid transcript-only train duration")
        result[sid] = dict(expected[sid], lines=len(clips), units=sum(len(c["units"]) for c in clips),
                           audio_seconds=secs, coverage=round(_clip_coverage(clips, secs * 100), 9),
                           units_per_voiced_second=None, long_fraction=None,
                           long_units=None, timing_weight=None)
    if set(result) != {sid for sid, e in expected.items() if e["split"] == "train"}:
        raise ValueError("Train stats incomplete")
    return result


def _tie(seed, sid):
    return digest([seed, sid])


def _group_first(ordered):
    """Use distinct groups before alternate versions when a cap is applied."""
    seen, first, later = set(), [], []
    for e in ordered:
        (later if e["group"] in seen else first).append(e)
        seen.add(e["group"])
    return first + later


def _balanced(pool, seed):
    """One representative per train group, interleaved tempo/sustain classes."""
    groups = defaultdict(list)
    for e in pool:
        groups[e["group"]].append(e)
    best = [min(g, key=lambda e: (-(e["timing_weight"] or 0), -e["coverage"],
                                  -e["units"], _tie(seed, e["id"])))
            for g in groups.values()]
    timing = [e for e in best if e["scope"] == TIMED]
    rates = sorted(e["units_per_voiced_second"] for e in timing)
    long = sorted(e["long_fraction"] for e in timing)
    if not rates:
        return sorted(best, key=lambda e: _tie(seed, e["id"]))
    median_rate, median_long = rates[len(rates)//2], long[len(long)//2]
    bins = defaultdict(list)
    for e in best:
        bucket = ("transcript-only" if e["scope"] == WEAK else
                  ("fast" if e["units_per_voiced_second"] >= median_rate else "slow") +
                  ("-sustained" if e["long_fraction"] >= median_long else "-short"))
        bins[bucket].append(e)
    q = [deque(sorted(items, key=lambda e: _tie(seed, e["id"])))
         for _, items in sorted(bins.items())]
    out = []
    while any(q):
        for queue in q:
            if queue:
                out.append(queue.popleft())
    return out


def _rank(kind, stats, seed):
    pool = list(stats.values())
    timed = [e for e in pool if e["scope"] == TIMED]
    tie = lambda e: _tie(seed, e["id"])
    if kind == "full":
        return _group_first(sorted(pool, key=tie))
    if kind == "clean-timing":
        return _group_first(sorted((e for e in timed if e["timing_weight"] == 1.
                                    and e["coverage"] >= .25),
                                   key=lambda e: (-e["coverage"], -e["units"], tie(e))))
    if kind == "recognition":
        return _group_first(sorted(pool, key=lambda e: (-e["coverage"], -e["units"], tie(e))))
    if kind == "fast":
        order = _group_first(sorted(timed, key=lambda e: (-e["units_per_voiced_second"], tie(e))))
        return order[:math.ceil(len(timed)/3)]
    if kind == "sustained":
        order = _group_first(sorted((e for e in timed if e["long_units"] > 0),
                                   key=lambda e: (-e["long_fraction"], -e["long_units"], tie(e))))
        return order[:math.ceil(len(timed)/3)]
    if kind == "balanced":
        return _balanced(pool, seed)
    raise ValueError("Unknown cohort profile")


def build_profile(kind, rows, snapshot, extra=None, *, max_pairs=None, seed=73):
    """Build a deterministic receipt for a train-only cohort.

    full/recognition include both scopes (recognition prioritizes coverage
    when capped); clean-timing excludes questionable lag/low coverage;
    fast/sustained select the highest-ranking third of timed pairs; balanced
    retains one representative per group. No profile claims to add new data.
    """
    if kind not in KINDS or type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Invalid cohort profile or seed")
    if max_pairs is not None and (type(max_pairs) is not int or max_pairs < 1):
        raise ValueError("max_pairs must be a positive integer")
    manifest, expected, weak = _source_index(rows, snapshot, extra)
    stats = _stats(rows, snapshot, extra, expected)
    ranked = _rank(kind, stats, seed)
    selected = ranked if max_pairs is None else ranked[:max_pairs]
    if not selected or not any(e["scope"] == TIMED for e in selected):
        raise ValueError("Cohort has no timed training pair; choose a larger cap or profile")
    entries = [{k: x[k] for k in ("id", "group", "split", "audio", "labels", "scope")}
               for x in selected]
    scope_counts = Counter(x["scope"] for x in entries)
    holdout = {s: snapshot["splits"][s] for s in ("validation", "test")}
    result = dict(version=VERSION, profile=kind, seed=seed, max_pairs=max_pairs,
                  source_manifest_sha256=manifest,
                  source_snapshot_sha256=digest([snapshot, weak]),
                  holdout_sha256=digest(holdout),
                  holdout_pairs={s: len(holdout[s]) for s in holdout},
                  available_pair_count=len(stats), eligible_pair_count=len(ranked),
                  selected_pair_count=len(selected), selected_ids=[e["id"] for e in entries],
                  timing_ids=[e["id"] for e in entries if e["scope"] == TIMED],
                  recognition_only_ids=[e["id"] for e in entries if e["scope"] == WEAK],
                  groups=sorted({e["group"] for e in entries}),
                  entries=entries,
                  counts={"timing": scope_counts[TIMED], "recognition_only": scope_counts[WEAK],
                          "groups": len({e["group"] for e in entries}),
                          "lines": sum(e["lines"] for e in selected),
                          "units": sum(e["units"] for e in selected),
                          "audio_hours": round(sum(e["audio_seconds"] for e in selected)/3600, 6)},
                  selection_notes={
                      "full": "All verified train sources; group-first deterministic cap.",
                      "clean-timing": "Timed sources with lag below 80 ms and annotation coverage at least 25%; no weak timing claims.",
                      "recognition": "All verified recognition scopes ranked by annotation/clip coverage and unit count; cap optional.",
                      "fast": "Highest-rate third of train timed pairs by units per annotated voiced second, group-first.",
                      "sustained": "Highest-ranked third of train timed pairs by share of units at least 1.5 s, group-first.",
                      "balanced": "One representative per train group; interleave rate/sustain bins and transcript-only source.",
                  }[kind])
    result["selection_sha256"] = digest(result)
    return result


def verify_profile(profile, rows, snapshot, extra=None):
    """Reject tampering even if someone edits IDs and recomputes the receipt hash."""
    if not isinstance(profile, dict) or profile.get("version") != VERSION:
        raise ValueError("Unsupported cohort profile")
    if profile.get("selection_sha256") != digest({k: v for k, v in profile.items()
                                                  if k != "selection_sha256"}):
        raise ValueError("Cohort receipt digest changed")
    try:
        reconstructed = build_profile(profile["profile"], rows, snapshot, extra,
                                      seed=profile["seed"], max_pairs=profile["max_pairs"])
    except KeyError as exc:
        raise ValueError("Incomplete cohort receipt") from exc
    if reconstructed != profile:
        raise ValueError("Cohort differs from the verified deterministic train selection")
    return reconstructed


def read_cohort(path, rows, snapshot, extra=None):
    """Load a verified profile for the trainer: (set of train IDs, full metadata)."""
    p = inside(PROJECT, path)
    profile = verify_profile(json.loads(p.read_text(encoding="utf-8-sig")), rows, snapshot, extra)
    return set(profile["selected_ids"]), profile


def select_rows(rows, profile):
    """Filter train rows only; preserve original validation/test rows and order."""
    selected = set(profile["timing_ids"])
    train = {str(r["id"]) for r in rows if r["split"] == "train"}
    holdout = {str(r["id"]) for r in rows if r["split"] != "train"}
    if (not selected or not selected <= train or len(selected) != len(profile["timing_ids"])
            or holdout & set(profile.get("selected_ids", []))
            or holdout & set(profile.get("recognition_only_ids", []))):
        raise ValueError("Cohort includes non-train timing source")
    return [r for r in rows if r["split"] != "train" or str(r["id"]) in selected]


def write_profile(profile, output):
    output = inside(PROJECT, output)
    if not output.is_relative_to(inside(PROJECT, OUTPUT)) or output.suffix.lower() != ".json":
        raise ValueError("Cohort outputs must be JSON under outputs/data-expansion-v1")
    save_json(profile, output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=KINDS, required=True)
    parser.add_argument("--max-pairs", type=int)
    parser.add_argument("--seed", type=int, default=73)
    parser.add_argument("--root", type=Path, default=CORPUS)
    parser.add_argument("--parent", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows, snapshot, extra = load_corpus(parent=args.parent, root=args.root)
    profile = build_profile(args.profile, rows, snapshot, extra,
                            max_pairs=args.max_pairs, seed=args.seed)
    write_profile(profile, args.output)
    print(json.dumps({k: profile[k] for k in ("profile", "available_pair_count",
          "selected_pair_count", "counts", "holdout_pairs", "selection_sha256")},
          indent=2), flush=True)


if __name__ == "__main__":
    main()
