"""Lock one validation winner before evaluating any test audio."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split, save_json, sha256
from ..v2.confidence import matched_predictions
from ..v2.features import inventory
from ..v2.onset_eval import read_segments
from ..workspace_guard import inside, PROJECT
from .encoder import cache_path
from .foreground import CACHE, PREVIOUS, RUN
from .segment import regroup
from .segment_eval import cases, score
from .segment_train import DATA
from .sequence_train import load_sequence
from .singing import combine, prepare


def measure(result, reference):
    got = score(result, *reference)
    words = [w for l in result["lines"] for w in l["words"]]
    matched = matched_predictions(reference[0], words)
    index = missed = auto = 0
    for line in result["lines"]:
        n = len(line["words"])
        if not line["review"]:
            auto += n
            missed += sum(k not in matched for k in range(index,index+n))
        index += n
    got.update(unchecked=auto, unchecked_misses=missed)
    got.update(result.get("singing", {}).get("stats", {}))
    return got


def acceptable(old, new):
    return (new["errors"] < old["errors"] and new["hit100"] >= old["hit100"]
            and new["check"] < old["check"] and new["review_units"] < old["review_units"]
            and new["unchecked_misses"]/max(1,new["unchecked"]) <=
            old["unchecked_misses"]/max(1,old["unchecked"])+.005)


def sources():
    paths = [RUN/"ctc.pt", RUN/"readings.json", PREVIOUS/"evaluation/frozen.json",
             DATA/"manifest.json", Path(__file__), Path(__file__).with_name("foreground.py"),
             Path(__file__).with_name("singing.py")]
    return {p.name:sha256(p) for p in paths}


def run(split, out):
    inside(PROJECT, out)
    net, meta = load_sequence(RUN/"ctc.pt", "cuda")
    if meta["parent_sha256"] != sha256(PREVIOUS/"ctc.pt"):
        raise ValueError("Wrong CTC lineage")
    lex = json.loads((RUN/"readings.json").read_text())
    rows, snap = evaluation_split(inventory(DATA), split, meta)
    if lex["manifest"] != snap["manifest_sha256"] or lex["transcript"] != meta["recognition_only"]["transcript"]:
        raise ValueError("Reading source mismatch")
    lookup = {str(r["id"]).zfill(3):r for r in rows}
    hashes = sources()
    if split == "validation":
        configs = [dict(mode=m, radius=r, agreement=a) for m in range(4)
                   for r in (0, 2, 3) for a in (.6,.8)]
    else:
        frozen = json.loads((RUN/"locked.json").read_text())
        if frozen["hashes"] != hashes:
            raise ValueError("Frozen dependency mismatch")
        configs = [frozen["config"]]
    old_cfg = json.loads((PREVIOUS/"evaluation/frozen.json").read_text())["config"]
    runs = [dict(config=c, songs={}, total=Counter()) for c in configs]
    original, base, old_songs = Counter(), Counter(), {}
    for sid, raw, ref, scores, prior, edges, support, _, original_counts in cases(split, PREVIOUS):
        r = lookup[sid]
        original.update(original_counts)
        prev = regroup(raw, edges, support, old_cfg, "kf")
        old_songs[sid] = measure(prev, ref)
        base.update(old_songs[sid])
        x = torch.from_numpy(np.load(cache_path(r)))
        y = torch.from_numpy(np.load(cache_path(r,CACHE)))
        duration, segments = read_segments(RUN/split/(sid+".json"), r)
        if abs(duration-raw["duration"]) > 1 or x.shape != y.shape:
            raise ValueError("Wrong audio length")
        evidence = prepare(prev, x, y, net, meta["vocab"], segments, scores, prior)
        for item in runs:
            got = combine(prev, evidence, scores, lex, item["config"], prior)
            m = measure(got, ref)
            item["songs"][sid] = m
            item["total"].update(m)
            if split == "test":
                target = out/"preview"
                target.mkdir(exist_ok=True, parents=True)
                with (target/(sid+".ass")).open("x", encoding="utf-8-sig") as f:
                    f.write(got["ass"])
                save_json(got, target/(sid+".json"))
        print(split, sid, flush=True)
    for item in runs:
        item["accepted"] = acceptable(base,item["total"])
    record = dict(split=split, hashes=hashes, runs=runs, original=original, base=base, old_songs=old_songs)
    save_json(record,out/(split+".json"))
    print("Previous filtered baseline",dict(base),flush=True)
    ranked = sorted(runs, key=lambda item: (not item["accepted"],
                     item["total"]["errors"] + 2*item["total"]["check"] - .5*item["total"]["hit100"]))
    best = ranked[0]
    print(best["config"], best["accepted"], dict(best["total"]), flush=True)
    if split=="validation" and best["accepted"]:
        save_json(dict(hashes=hashes, config=best["config"], selected_on="validation",
                       validation=sha256(out/"validation.json")), RUN/"locked.json")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("split", choices=["validation","test"])
    p.add_argument("--out", type=Path, default=RUN/"paired")
    args = p.parse_args()
    with ComputeLock():
        run(args.split, args.out)
