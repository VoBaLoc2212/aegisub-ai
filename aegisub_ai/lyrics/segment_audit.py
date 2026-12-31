"""Report fixed component effects. This diagnostic cannot select settings or install models."""
import argparse
from collections import Counter
import json

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..v2.features import inventory
from ..v2.network import labels
from ..v2.units import latin
from .encoder import cache_path
from .recognition_v2 import apply_proposals
from .recognition_v2_train import spans
from .segment import regroup
from .segment_eval import cases, score
from .segment_train import PARENT, DATA, DEST
from .sequence_train import load_sequence, greedy, edit


@torch.inference_mode()
def phrase_errors(path, split):
    net, meta = load_sequence(path, "cuda")
    rows, snap = evaluation_split(inventory(DATA), split, meta)
    vocab = meta["vocab"]
    lookup = {v:i for i,v in enumerate(vocab)}
    totals = Counter()
    for row in rows:
        x = torch.from_numpy(np.load(cache_path(row)))
        clips = []
        for g in spans(labels(row, label_digest(snap, row))):
            a = max(0, g[0]["start_cs"]//2 - 6)
            b = min(len(x), (g[-1]["end_cs"]+1)//2 + 6)
            if b-a >= 2*len(g):
                clips.append((x[a:b], [lookup.get(latin(u["label"]), 0) for u in g]))
        for clip, target in clips:
            lp = net.ctc(net(clip[None].float().cuda()))[0]
            ids = greedy(lp, len(vocab))
            totals.update(errors=edit(ids, target), units=len(target))
    return dict(totals)


def audit(split, dest, reports):
    frozen = json.loads((reports/"frozen.json").read_text())
    previous = json.loads((reports/(split+".json")).read_text())
    cfg = frozen["config"]
    if not frozen["passed"] or frozen["hashes"] != previous["hashes"]:
        raise ValueError("No locked comparison")
    for name in ("ctc.pt", "boundary.pt"):
        if sha256(dest/name) != frozen["hashes"][name]:
            raise ValueError("Checkpoint changed")
    recorded = next(r for r in previous["runs"] if r["config"] == cfg)
    output = reports/("audit-"+split)
    output.mkdir(exist_ok=False)
    totals = {k: Counter() for k in ("ctc_only", "filter_only", "no_rewrite", "full")}
    songs = {}
    for sid, result, reference, scores, prior, edges, support, items, base in cases(split, dest):
        rewritten = apply_proposals(result, scores, items, cfg["ctc"], tag="kf", prior=prior) if cfg["ctc"] else result
        variants = dict(ctc_only=rewritten,
                        filter_only=regroup(result, edges, support, dict(cfg, join=0., split=2.)),
                        no_rewrite=regroup(result, edges, support, cfg, tag="kf"),
                        full=regroup(rewritten, edges, support, cfg, tag="kf"))
        songs[sid] = {k: score(r, *reference) for k,r in variants.items()}
        if songs[sid]["full"] != recorded["songs"][sid]:
            raise ValueError("Replay drift")
        for k,m in songs[sid].items():
            totals[k].update(m)
        for k in ("full", "no_rewrite"):
            got = variants[k]
            folder = output/k
            folder.mkdir(exist_ok=True)
            with (folder/(sid+".ass")).open("x", encoding="utf-8-sig") as f:
                f.write(got["ass"])
            save_json(got.get("excluded_fragments", []), folder/(sid+".excluded.json"))
    known = {name:phrase_errors(path,split) for name,path in (("parent",PARENT),("new",dest/"ctc.pt"))}
    save_json(dict(config=cfg, totals=totals, songs=songs, known_windows=known), output/"summary.json")
    print("Known phrase windows", known, flush=True)
    for k, m in totals.items():
        print(k, dict(m), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("validation","test"))
    args = parser.parse_args()
    with ComputeLock():
        audit(args.split, DEST, DEST/"evaluation")
