"""Compare duration priors on the same cached ASR, features and deployed weights."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
import torch

from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..v2.automatic import automatic_project
from ..v2.duration import DEPLOYED, Prior, retime
from ..v2.features import MODEL, inventory
from ..v2.network import labels, load_model, predict
from .encoder import ROOT, RUN, WEIGHTS, cache_path
from .evaluate import cached_input, metrics
from .refine import refine_result
from .sequence_train import load_sequence


def benchmark(path, split, weights, output):
    if split == "test" and len(weights) != 1:
        raise ValueError("Choose one frozen setting on validation first")
    if output.exists():
        raise FileExistsError(output)
    torch.set_num_threads(4)
    timing, tmeta = load_model()
    net, meta = load_sequence(WEIGHTS)
    rows, snapshot = evaluation_split(inventory(ROOT), split, meta, tmeta)
    model = json.loads(path.read_text(encoding="utf-8"))
    if model["provenance"] != snapshot:
        raise ValueError("Duration training dataset mismatch")
    report = {"split": split, "manifest": snapshot["manifest_sha256"],
              "duration": sha256(path), "timing": sha256(MODEL), "ctc": sha256(WEIGHTS),
              "runs": []}
    cache = []
    for row in rows:
        song = str(row["id"]).zfill(3)
        duration, segments = cached_input(RUN, song)
        scores = predict(timing, np.load(row["cache"]))
        hidden = torch.from_numpy(np.load(cache_path(row)))
        refs = [u for line in labels(row, label_digest(snapshot, row))
                for u in line["units"] if u["kind"] == "text"]
        base = automatic_project(scores, segments, duration)
        result = refine_result(base, scores, segments, hidden, net, meta["vocab"])
        cache.append((song, result, scores, refs))
    for weight in [0, *weights]:
        prior = Prior(model, weight) if weight else None
        songs, total = {}, Counter()
        for song, baseline, scores, refs in cache:
            result = retime(baseline, scores, prior) if prior else baseline
            m = metrics(result, refs)
            m["short"] = sum(w["end"]-w["start"] <= 8 for l in result["lines"] for w in l["words"])
            m["corrections"] = result["refinement"]["corrected_lines"]
            m["duration_flags"] = sum("UNIT_DURATION" in l["review_reasons"] for l in result["lines"])
            songs[song] = m
            total.update(m)
        report["runs"].append({"weight": weight, "total": dict(total), "songs": songs})
        print(weight, dict(total), flush=True)
    save_json(report, output)


def install(model_path, validation, test, dest=DEPLOYED):
    """Publish only a verified, explicitly requested model. Never replace a deployment."""
    model = json.loads(model_path.read_text(encoding="utf-8"))
    digests = {"timing": sha256(MODEL), "ctc": sha256(WEIGHTS), "duration": sha256(model_path)}
    weight = None
    for split, path in (("validation", validation), ("test", test)):
        report = json.loads(path.read_text(encoding="utf-8"))
        if report["split"] != split or any(report[k] != v for k, v in digests.items()):
            raise ValueError("Incompatible benchmark")
        baseline, *runs = report["runs"]
        if baseline["weight"] != 0:
            raise ValueError("Missing baseline")
        before = baseline["total"]
        eligible = [r for r in runs if r["total"]["errors"] == before["errors"]
                    and r["total"]["skipped"] == before["skipped"]
                    and r["total"]["check"] < before["check"]
                    and r["total"]["text_and_onset_100ms"] > before["text_and_onset_100ms"]]
        if not eligible:
            raise ValueError("No improvement on " + split)
        if split == "validation":
            best = max(eligible, key=lambda r: (r["total"]["text_and_onset_100ms"], -r["total"]["check"]))
            weight = best["weight"]
        elif len(runs) != 1 or runs[0]["weight"] != weight:
            raise ValueError("Test must use only the frozen validation winner")
    Prior(model, weight)
    save_json({"version": model["version"], "table": model["table"], "weight": weight,
               **digests, "validation_report": sha256(validation), "test_report": sha256(test)}, dest)
    print("Installed", dest, "weight", weight)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("model", type=Path)
    p.add_argument("--split", choices=["validation", "test"], default="validation")
    p.add_argument("--weights", nargs="+", type=float)
    p.add_argument("--output", type=Path)
    p.add_argument("--install", nargs=2, type=Path, metavar=("VALIDATION", "TEST"))
    args = p.parse_args()
    if args.install:
        install(args.model, *args.install)
    elif args.weights and args.output:
        benchmark(args.model, args.split, args.weights, args.output)
    else:
        p.error("Specify --weights and --output, or --install VALIDATION TEST")
