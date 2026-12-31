"""Compare unanchored and line-constrained timings on held-out songs."""

import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import torch

from .align import project, within_lines
from .features import MODEL, PILOT, prepare
from .network import labels, load_model, predict


def stats(errors):
    a = np.abs(np.asarray(errors, dtype=float)) * 10
    if not len(a):
        return {"n": 0}
    return {
        "n": len(a),
        "median_ms": round(float(np.median(a)), 1),
        "p90_ms": round(float(np.percentile(a, 90)), 1),
        "within_50_pct": round(float((a <= 50).mean() * 100), 2),
        "within_100_pct": round(float((a <= 100).mean() * 100), 2),
    }


def compare(scores, lines):
    refs = [[u for u in line["units"] if u["kind"] == "text"] for line in lines]
    rows = [[u["label"] for u in row] for row in refs]
    # No line times or gap labels are passed to the full-song decoder.
    full = project(scores, rows, len(scores) * 2)
    windows = [(l["start_cs"], l["end_cs"]) for l in lines]
    fixed = within_lines(scores, rows, len(scores) * 2, windows)
    errors = {
        k: []
        for k in [
            "song_onset",
            "song_offset",
            "line_start",
            "line_end",
            "song_internal",
            "fixed_internal",
            "uniform_internal",
        ]
    }
    hits = 0
    for row, (a, b), free, anchored in zip(
        refs, windows, full["lines"], fixed["lines"], strict=True
    ):
        errors["line_start"].append(free["start"] - a)
        errors["line_end"].append(free["end"] - b)
        hits += int(max(abs(free["start"] - a), abs(free["end"] - b)) <= 25)
        for j, (u, w, z) in enumerate(
            zip(row, free["words"], anchored["words"], strict=True)
        ):
            t = u["start_cs"]
            errors["song_onset"].append(w["start"] - t)
            errors["song_offset"].append(w["end"] - u["end_cs"])
            if j:
                errors["song_internal"].append(w["start"] - t)
                errors["fixed_internal"].append(z["start"] - t)
                errors["uniform_internal"].append(a + round(j * (b - a) / len(row)) - t)
    return errors, hits, full, fixed


def evaluate(root=PILOT, checkpoint=MODEL, split="validation", dest=Path("outputs/v2")):
    torch.set_num_threads(4)
    model, meta = load_model(checkpoint)
    selected = [r for r in prepare(root) if r["split"] == split]
    if not selected or split not in ("validation", "test"):
        raise ValueError("Expected nonempty validation or test split")
    if split == "test" and any(
        r["sha256"] in meta["used"] or str(r["group"]) in meta["groups"]
        for r in selected
    ):
        raise ValueError("Holdout leakage")
    out = dest / split
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "checkpoint": hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
        "epoch": meta["epoch"],
        "split": split,
        "songs": {},
    }
    total = {}
    matched = 0
    reviews = []
    for r in selected:
        song = str(int(r["id"])).zfill(3)
        scores = predict(model, np.load(r["cache"]))
        truth = labels(r)
        err, hits, full, fixed = compare(scores, truth)
        for i, (ref, line) in enumerate(zip(truth, full["lines"], strict=True), 1):
            units = [u for u in ref["units"] if u["kind"] == "text"]
            worst = max(
                abs(w["start"] - u["start_cs"])
                for w, u in zip(line["words"], units, strict=True)
            )
            reviews.append(
                {
                    "song_id": song,
                    "line": i,
                    "reference_start_cs": ref["start_cs"],
                    "reference_end_cs": ref["end_cs"],
                    "estimated_start_cs": line["start"],
                    "estimated_end_cs": line["end"],
                    "start_error_ms": 10 * (line["start"] - ref["start_cs"]),
                    "end_error_ms": 10 * (line["end"] - ref["end_cs"]),
                    "worst_onset_ms": 10 * worst,
                    "flagged": line["review"],
                }
            )
        matched += hits
        for key, values in err.items():
            total.setdefault(key, []).extend(values)
        for mode, res in [("song", full), ("fixed", fixed)]:
            (out / f"{song}.{mode}.ass").write_text(res["ass"], encoding="utf-8-sig")
        report["songs"][song] = {k: stats(v) for k, v in err.items()}
        print(song, report["songs"][song]["song_onset"], flush=True)
    report["metrics"] = {k: stats(v) for k, v in total.items()}
    report["lines_both_within_250ms"] = matched
    with (out / "review.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(reviews[0]))
        writer.writeheader()
        writer.writerows(
            sorted(reviews, key=lambda r: r["worst_onset_ms"], reverse=True)
        )
    (out / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["metrics"]), matched, "lines matched", flush=True)
    return report
