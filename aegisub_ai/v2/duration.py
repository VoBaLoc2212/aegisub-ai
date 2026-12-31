"""Train a short-duration prior from manual Romaji timing, with a flat long tail."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np

from ..checkpoints import candidate_path, label_digest, provenance, save_json, sha256, validate_candidate
from .features import EXPANDED
from .units import classes

VERSION = "duration-1"
MIN_FRAMES = 4
PLATEAU = 10  # No extra pressure to shorten sustained notes at or above 200 ms.


def context(text, final):
    vowel, initial = classes(text)
    return f"{int(final)}:{vowel}:{int(initial != 0)}"


def summary(cs):
    values = np.array(cs) * 10
    return {"count": len(cs), "short_80": int((values <= 80).sum()),
            "long_1500": int((values > 1500).sum()),
            "percentiles_ms": dict(zip(("p05", "p25", "p50", "p75", "p95"),
                                        np.percentile(values, [5, 25, 50, 75, 95]).tolist()))}


def estimate(samples):
    """Smoothed frame densities, shrunk to the parent position distribution."""
    bins = defaultdict(lambda: np.zeros(PLATEAU + 2))
    for text, final, cs in samples:
        # Distribute odd centiseconds between adjacent 20 ms bins.
        for key in (str(int(final)), context(text, final)):
            for k in (cs // 2, (cs + 1) // 2):
                if k < len(bins[key]):
                    bins[key][k] += 0.5

    def density(x):
        y = np.convolve(x, [0.2, 0.6, 0.2], mode="same")[MIN_FRAMES:PLATEAU+1]
        return y / y.sum()

    parent = {k: density(bins[k] + 1) for k in ("0", "1")}
    penalties = {}
    for key, counts in bins.items():
        p = parent[key[0]]
        if len(key) > 1:
            p = density(counts + 0.01) * counts.sum() + 100 * p
        # A longer duration never incurs a greater penalty. Clip sparse tails.
        p = np.maximum.accumulate(p)
        penalties[key] = np.maximum(-4, np.log(p[:-1] / p[-1])).tolist()
    return penalties


def train(root=EXPANDED, dest=None):
    from .features import inventory
    from .network import labels

    path = validate_candidate(dest or candidate_path("duration").with_suffix(".json"))
    rows = inventory(root)
    snapshot = provenance(rows)
    samples, songs = [], []
    for r in rows:
        if r["split"] != "train":
            continue
        start = len(samples)
        lines = labels(r, label_digest(snapshot, r))
        for line in lines:
            units = [u for u in line["units"] if u["kind"] == "text"]
            for i, u in enumerate(units):
                samples.append((u["label"], i == len(units)-1, u["end_cs"] - u["start_cs"]))
        songs.append({"id": str(r["id"]), "lines": len(lines),
                      **summary([s[2] for s in samples[start:]])})
    if not samples:
        raise ValueError("No training units")
    analysis = {"songs": len(songs), "lines": sum(s["lines"] for s in songs),
                "all": summary([s[2] for s in samples])}
    for final, name in [(True, "final"), (False, "internal")]:
        durations = [cs for _, end, cs in samples if end == final]
        if durations:
            analysis[name] = summary(durations)
    model = {"version": VERSION, "table": estimate(samples), "analysis": analysis,
             "provenance": snapshot, "songs": songs}
    save_json(model, path)
    print("Saved", path, analysis, flush=True)
    return model


class Prior:
    def __init__(self, model, weight):
        if model["version"] != VERSION or not np.isfinite(weight) or weight <= 0:
            raise ValueError("Invalid duration model or weight")
        self.table = {}
        for key, row in model["table"].items():
            values = np.asarray(row, dtype=float)
            if values.shape != (PLATEAU-MIN_FRAMES,) or not np.all((-4 <= values) & (values <= 0)):
                raise ValueError("Invalid duration penalties")
            self.table[key] = weight * values
        if not {"0", "1"} <= self.table.keys():
            raise ValueError("Missing position priors")

    def penalties(self, text, final):
        return self.table.get(context(text, final), self.table[str(int(final))])


def retime(result, scores, prior, tag="off", onset_scale=1.0):
    """Decode final text within its original ASR regions after all CTC decisions."""
    from ..ass import render
    from .align import project
    from .review import LOW_ONSET, UNIT_DURATION, TIMING_DRIFT, drift_reasons, mark, reasons

    blocks = defaultdict(list)
    for source in result["transcript"]:
        if source["rows"]:
            blocks[tuple(source["region_frames"])].extend(source["rows"])
    lines = list(result["lines"])
    for (left, stop), indices in blocks.items():
        rows = [[w["text"] for w in lines[i]["words"]] for i in indices]
        updated = project(scores[left:stop], rows, result["duration"], tag, 2*left, prior=prior, onset_scale=onset_scale)
        for i, new in zip(indices, updated["lines"], strict=True):
            old = lines[i]
            source = result["transcript"][old["source_index"]]
            retained = reasons(old) - {LOW_ONSET, UNIT_DURATION, TIMING_DRIFT}
            mark(new, reasons(new) | retained | drift_reasons(new, source["start"], source["end"]))
            new["source_index"] = old["source_index"]
            for w in new["words"]:
                w["segment"] = i
            lines[i] = new
    return {**result, "lines": lines, "ass": render(lines, tag)}


DEPLOYED = Path("models/romaji-duration.json")


def apply_installed(result, scores, tag, timing, lyrics, path=DEPLOYED, *,
                    base=None, hidden=None, use_onset=True):
    """Only use a duration model validated with this particular pair of checkpoints."""
    if not path.is_file():
        return result
    try:
        model = json.loads(path.read_text(encoding="utf-8"))
        if model["timing"] != sha256(timing) or model["ctc"] != sha256(lyrics):
            return {**result, "duration_model": {"status": "incompatible"}}
        prior = Prior(model, model["weight"])
        digest = sha256(path)
        onset = path.with_name("romaji-onset.pt")
        if use_onset and base is not None and hidden is not None and onset.is_file():
            from .onset import refined_timing
            updated = refined_timing(result, scores, tag, model, digest, base, hidden, onset)
        else:
            updated = retime(result, scores, prior, tag)
        weight = updated.get("onset_model", {}).get("duration_weight", model["weight"])
        updated["duration_model"] = {"status": "applied", "version": VERSION,
                                     "weight": weight, "sha256": digest}
        return updated
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        return {**result, "duration_model": {"status": "fallback", "reason": type(exc).__name__}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=EXPANDED)
    parser.add_argument("--dest", type=Path)
    args = parser.parse_args()
    train(args.root, args.dest)
