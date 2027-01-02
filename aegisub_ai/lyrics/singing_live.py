"""Generate three comparable karaoke previews with the validation-locked singing model."""
import argparse
from collections import Counter
import json
from pathlib import Path
from types import SimpleNamespace

import torch

from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..recognize import MAX_AUDIO_TRACK
from ..v2.features import inventory
from ..v2.network import labels
from ..workspace_guard import inside, PROJECT
from .encoder import features, frontend
from .foreground import PREVIOUS, RUN, raw_segments, separate
from .segment_preview import preview
from .segment_train import DATA, verify
from .sequence_train import load_sequence
from .singing import combine, prepare
from .singing_eval import acceptable, measure, sources


def locked_inputs(device):
    inside(PROJECT, RUN)
    lock = json.loads((RUN/"locked.json").read_text())
    # An inference-only installation has no private corpus. Its pinned
    # dictionary records the original manifest digest.
    lexicon = json.loads((RUN/"readings.json").read_text())
    if (DATA/"manifest.json").exists():
        actual = sources()
    else:
        files = [RUN/"ctc.pt", RUN/"readings.json", PREVIOUS/"evaluation/frozen.json"]
        files.extend(Path(__file__).with_name(n) for n in ("singing_eval.py", "foreground.py", "singing.py"))
        actual = {p.name: sha256(p) for p in files}
        actual["manifest.json"] = lexicon["manifest"]
    if (lock["hashes"] != actual or lock["selected_on"] != "validation"
            or sha256(RUN/"paired/validation.json") != lock["validation"]):
        raise ValueError("Locked dependencies changed")
    net, meta = load_sequence(RUN/"ctc.pt", device)
    return net, meta, lexicon, lock["config"]


def recognize(path, track, bundle, device="cuda"):
    net, meta, lexicon, cfg = bundle
    variants, audio, hidden, scores, prior, whisper = preview(
        path, device, track, return_inputs=True)
    original = variants["no_rewrite"]
    isolated = separate(audio, device)
    separated = features(isolated, frontend(device))
    segments = [SimpleNamespace(**{**s, "words": [SimpleNamespace(probability=p) for p in s["words"]]})
                for s in raw_segments(isolated, whisper)]
    evidence = prepare(original, hidden, separated, net, meta["vocab"], segments, scores, prior)
    result = combine(original, evidence, scores, lexicon, cfg, prior)
    return dict(baseline=variants["baseline"], previous=original, singing=result)


def export(results, dest, stem):
    for name, result in results.items():
        folder = dest/name
        folder.mkdir(exist_ok=True, parents=True)
        with (folder/(stem+".ass")).open("x", encoding="utf-8-sig") as f:
            f.write(result["ass"])
        save_json(result, folder/(stem+".json"))


def live_test(out, bundle):
    rows = inventory(DATA)
    verify(rows, bundle[1])
    selected, snap = evaluation_split(rows, "test", bundle[1])
    totals = {name:Counter() for name in ("baseline","previous","singing")}
    songs = {}
    for row in selected:
        sid = str(row["id"]).zfill(3)
        results = recognize(inside(PROJECT, row["path"]), 0, bundle)
        export(results, out, sid)
        groups = [[u for u in l["units"] if u["kind"] == "text"]
                  for l in labels(row, label_digest(snap, row))]
        ref = ([u for g in groups for u in g], sorted(g[0]["start_cs"] for g in groups if g),
               sorted(g[-1]["end_cs"] for g in groups if g))
        songs[sid] = {name:measure(result, ref) for name,result in results.items()}
        for name, counts in songs[sid].items():
            totals[name].update(counts)
        print("Completed", sid, flush=True)
    new = totals["singing"]
    goal = new["errors"]/new["chars"] < .20 and new["check"]/new["lines"] < .35
    save_json(dict(totals=totals, songs=songs, target_met=goal, config=bundle[3],
                   improved=acceptable(totals["previous"], new)), out/"summary.json")
    print(dict(new), "Both goals met", goal, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--media", type=Path)
    group.add_argument("--test", action="store_true")
    parser.add_argument("--track", type=int, choices=range(MAX_AUDIO_TRACK + 1), default=0, metavar="0..100")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    destination = inside(PROJECT, args.output)
    if not destination.is_relative_to(PROJECT/"outputs") or destination.exists():
        raise ValueError("Choose a fresh output directory under outputs/")
    with ComputeLock():
        bundle = locked_inputs("cuda")
        destination.mkdir(parents=True, exist_ok=False)
        if args.test:
            live_test(destination, bundle)
        else:
            variants = recognize(inside(PROJECT, args.media), args.track, bundle)
            export(variants, destination, "preview")
            print("Saved previews to", destination)
