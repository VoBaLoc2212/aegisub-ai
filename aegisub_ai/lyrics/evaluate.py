"""Compare refinement with cached baseline ASR on an isolated local split."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

from .encoder import ROOT, RUN, cache_path
from .refine import refine_result
from .sequence_train import edit, load_sequence
from ..checkpoints import candidate_path, evaluation_split, label_digest, legacy_lineage, save_json, sha256
from ..v2.automatic import automatic_project
from ..v2.features import MODEL, inventory
from ..v2.network import labels, load_model, predict
from ..v2.units import latin


def timed_matches(refs, words):
    """Maximum chronological same-unit matches within 100 ms, including repetitions."""
    prev = [0] * (len(words) + 1)
    canonical = [(latin(w["text"]), w["start"]) for w in words]
    for ref in refs:
        nxt = [0]
        a, t = latin(ref["label"]), ref["start_cs"]
        for j, (b, u) in enumerate(canonical, 1):
            hit = a == b and abs(t - u) <= 10
            nxt.append(max(prev[j], nxt[-1], prev[j - 1] + int(hit)))
        prev = nxt
    return prev[-1]


def metrics(result, refs):
    words = [w for l in result["lines"] for w in l["words"]]
    a = "".join(latin(u["label"]) for u in refs)
    b = "".join(latin(w["text"]) for w in words)
    return {
        "chars": len(a),
        "errors": edit(a, b),
        "ref_units": len(refs),
        "text_and_onset_100ms": timed_matches(refs, words),
        "lines": len(result["lines"]),
        "check": sum(l["review"] for l in result["lines"]),
        "skipped": result["skipped"],
    }


def cached_input(baseline, song):
    # Rebuild review reasons from raw ASR even when a legacy timeline exists.
    duration = json.loads((baseline / f"{song}.before.json").read_text(encoding="utf-8-sig"))["duration"]
    raw = json.loads((baseline / f"{song}.raw.json").read_text(encoding="utf-8"))
    segments = [
        SimpleNamespace(
            **{
                **p,
                "words": [
                    SimpleNamespace(**w) if isinstance(w, dict)
                    else SimpleNamespace(probability=w)
                    for w in p.get("words") or []
                ],
            }
        )
        for p in raw
    ]
    return duration, segments


def compare(split, checkpoint=RUN / "candidate-ctc.pt", baseline=RUN, output_dir=None, timing_checkpoint=MODEL):
    torch.set_num_threads(4)
    net, meta = load_sequence(checkpoint, "cuda" if torch.cuda.is_available() else "cpu")
    timing, tmeta = load_model(timing_checkpoint)
    rows, snapshot = evaluation_split(inventory(ROOT), split, meta, tmeta)
    path = (output_dir or candidate_path("evaluation").parent) / f"ctc-runtime-{split}.json"
    if path.exists():
        raise FileExistsError(path)
    report = {"schema": 2, "split": split, "epoch": meta["epoch"], "songs": {},
              "manifest": snapshot["manifest_sha256"], "lyrics_sha256": sha256(checkpoint),
              "timing_sha256": sha256(timing_checkpoint),
              "legacy_labels": legacy_lineage(meta) or legacy_lineage(tmeta)}
    for row in rows:
        song = str(row["id"]).zfill(3)
        duration, segments = cached_input(baseline, song)
        scores = predict(timing, np.load(row["cache"]))
        original = automatic_project(scores, segments, duration)
        hidden = torch.from_numpy(np.load(cache_path(row)))
        result = refine_result(original, scores, segments, hidden, net, meta["vocab"])
        reference = [
            u for line in labels(row, label_digest(snapshot, row)) for u in line["units"] if u["kind"] == "text"
        ]
        record = {
            "before": metrics(original, reference),
            "after": metrics(result, reference),
            "corrections": result["refinement"]["corrected_lines"],
        }
        report["songs"][song] = record
        print(song, record, flush=True)
    save_json(report, path)
    print("Saved", path)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["validation", "test"], default="validation")
    parser.add_argument("--checkpoint", type=Path, default=RUN / "candidate-ctc.pt")
    parser.add_argument("--baseline", type=Path, default=RUN)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--timing-checkpoint", type=Path, default=MODEL)
    args = parser.parse_args()
    compare(args.split, args.checkpoint, args.baseline, args.output_dir, args.timing_checkpoint)
