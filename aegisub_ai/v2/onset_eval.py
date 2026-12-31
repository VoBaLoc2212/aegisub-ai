"""Paired automatic onset benchmarks. Keep lyrics, ASR and CTC decisions fixed."""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..lyrics.encoder import cache_path, WEIGHTS, RUN
from ..lyrics.evaluate import cached_input
from ..lyrics.refine import refine_result
from ..lyrics.sequence_train import load_sequence
from .automatic import automatic_project
from .duration import Prior, retime
from .features import inventory, MODEL, EXPANDED
from .network import load_model, predict, labels
from .onset import load_detector, evidence, fuse
from .onset_train import base_cache
from .units import latin


def matches(refs, words, tolerance):
    """Sparse chronological same-text matching, one use per reference and prediction."""
    by_unit = defaultdict(list)
    for j, word in enumerate(words):
        by_unit[latin(word["text"])].append((j, word["start"]))
    ends = []
    for ref in refs:
        for j, t in reversed(by_unit[latin(ref["label"])]):
            if abs(t-ref["start_cs"]) > tolerance:
                continue
            i = bisect_left(ends, j)
            if i == len(ends):
                ends.append(j)
            else:
                ends[i] = j
    return len(ends)


def measure(result, refs):
    lines = result["lines"]
    words = [w for line in lines for w in line["words"]]
    return dict(units=len(refs), hit50=matches(refs, words, 5),
                hit100=matches(refs, words, 10), lines=len(lines),
                check=sum(l["review"] for l in lines),
                weak=sum("LOW_ONSET_STRENGTH" in l["review_reasons"] for l in lines),
                short=sum(w["end"]-w["start"] <= 8 for w in words),
                drift=sum("TIMING_DRIFT" in l["review_reasons"] for l in lines),
                skipped=result["skipped"])


def read_segments(path, row):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["sha256"] != row["sha256"]:
        raise ValueError("Wrong ASR cache")
    return data["duration"], [
        SimpleNamespace(**{**s, "words": [SimpleNamespace(probability=p) for p in s["words"]]})
        for s in data["segments"]]


def best_config(runs):
    base = runs[0]["total"]
    allowed = [r for r in runs[1:] if r["total"]["hit100"] > base["hit100"]
               and r["total"]["check"] < base["check"] and r["total"]["weak"] < base["weak"]
               and r["total"]["short"] <= base["short"]]
    if not allowed:
        raise ValueError("No validation winner")
    return max(allowed, key=lambda r: (r["total"]["hit100"] + 0.5*r["total"]["hit50"]
                                      - 0.5*r["total"]["check"]))["config"]


def benchmark(root, split, extra, legacy=False):
    torch.set_num_threads(3)
    tag = "legacy-" if legacy else ""
    output = root / (tag + split + ".json")
    if output.exists():
        raise FileExistsError(output)
    paths = {"timing": MODEL if legacy else root/"control.pt",
             "duration": RUN.parent/"duration-v1/model.json" if legacy else root/"duration.json",
             "lyrics": WEIGHTS if legacy else root/"ctc.pt", "onset": root/"onset.pt"}
    hashes = {k: sha256(p) for k, p in paths.items()}
    configs = [[0., 1., 4.]]
    if split == "validation" and not legacy:
        configs.extend([[mix, scale, w] for mix in (0.5, 0.75)
                        for scale in (1.3, 1.6, 1.9) for w in (5., 6., 7.)])
    else:
        val = json.loads((root/"validation.json").read_text())
        if not legacy and hashes != val["hashes"]:
            raise ValueError("Model changed after selection")
        configs.append(best_config(val["runs"]))
    timing, tm = load_model(paths["timing"])
    ctc, cm = load_sequence(paths["lyrics"])
    detector, dm = load_detector(paths["onset"])
    rows, snap = evaluation_split(inventory(root), split, dm)
    if legacy:
        rows, snap = evaluation_split(inventory(EXPANDED), split, tm, cm)
        expanded = dm["provenance"]["splits"][split]
        if not all(any(i["audio"] == r["sha256"] for i in expanded) for r in rows):
            raise ValueError("Onset set mismatch")
    else:
        evaluation_split(inventory(root), split, tm, cm)
    duration_model = json.loads(paths["duration"].read_text())
    if duration_model["provenance"] != snap:
        raise ValueError("Wrong duration model")
    runs = [{"config": c, "total": Counter(), "songs": {}} for c in configs]
    for row in rows:
        song = str(row["id"]).zfill(3)
        duration, segments = (cached_input(RUN, song) if legacy else
                              read_segments(root/"raw"/(song+".json"), row))
        x = np.load(base_cache(row, extra))
        hidden = torch.from_numpy(np.load(cache_path(row)))
        scores = predict(timing, x)
        initial = automatic_project(scores, segments, duration)
        refined = refine_result(initial, scores, segments, hidden, ctc, cm["vocab"])
        new = evidence(detector, x, hidden)
        refs = [u for l in labels(row, label_digest(snap, row))
                for u in l["units"] if u["kind"] == "text"]
        for run in runs:
            mix, scale, weight = run["config"]
            prior = Prior(duration_model, weight)
            result = retime(refined, fuse(scores, new, mix), prior, onset_scale=scale)
            if [l["text"] for l in result["lines"]] != [l["text"] for l in refined["lines"]]:
                raise ValueError("Changed lyrics")
            m = measure(result, refs)
            run["songs"][song] = m
            run["total"].update(m)
        print(song, flush=True)
    save_json(dict(split=split, hashes=hashes, legacy=legacy, runs=runs), output)
    for run in runs:
        print(run["config"], dict(run["total"]), flush=True)


def install(root):
    """Add the detector only if both the expanded and deployed comparisons passed."""
    from ..checkpoints import save_candidate
    from .duration import DEPLOYED

    validation = json.loads((root/"validation.json").read_text())
    config = best_config(validation["runs"])
    hashes = {"onset": sha256(root/"onset.pt"), "timing": sha256(root/"control.pt"),
              "lyrics": sha256(root/"ctc.pt"), "duration": sha256(root/"duration.json")}
    if validation["hashes"] != hashes or validation["split"] != "validation":
        raise ValueError("Validation checkpoints changed")
    deployed = json.loads(DEPLOYED.read_text())
    legacy_hashes = dict(onset=hashes["onset"], timing=sha256(MODEL),
                         lyrics=sha256(WEIGHTS), duration=deployed["duration"])
    if deployed["weight"] != 4 or (deployed["timing"], deployed["ctc"]) != (
            legacy_hashes["timing"], legacy_hashes["lyrics"]):
        raise ValueError("Incompatible deployed duration checkpoint")
    reports = {"validation": sha256(root/"validation.json")}
    for name in ("test", "legacy-validation", "legacy-test"):
        path = root / (name + ".json")
        report = json.loads(path.read_text())
        legacy = name.startswith("legacy-")
        if (report["legacy"] != legacy or report["split"] != name.split("-")[-1]
                or report["hashes"] != (legacy_hashes if legacy else hashes)):
            raise ValueError("Incompatible comparison")
        base, candidate = report["runs"]
        if base["config"] != [0., 1., 4.] or candidate["config"] != config:
            raise ValueError("Configuration changed after validation")
        a, b = base["total"], candidate["total"]
        if not (a["lines"] == b["lines"] and a["units"] == b["units"]
                and b["check"] < a["check"] and b["hit50"] >= a["hit50"]
                and b["hit100"] >= a["hit100"] and b["weak"] <= a["weak"]):
            raise ValueError("Quality gate failed on " + name)
        reports[name] = sha256(path)
    _, meta = load_detector(root/"onset.pt")
    save_candidate(dict(meta, config=config, duration_sha256=sha256(DEPLOYED),
                        reports=reports), DEPLOYED.with_name("romaji-onset.pt"), first=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--split", choices=["validation", "test"], default="validation")
    parser.add_argument("--extra-cache", type=Path)
    parser.add_argument("--legacy", action="store_true")
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    if args.install:
        install(args.root)
    else:
        benchmark(args.root, args.split, args.extra_cache, args.legacy)
