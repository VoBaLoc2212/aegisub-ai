"""Fresh offline audio comparison of the locked candidate and diagnostic control."""
from collections import Counter
from pathlib import Path
import time

import torch

from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..v2.features import inventory
from ..v2.network import labels
from .segment_eval import score, passed
from .segment_preview import preview
from .segment_train import DATA, DEST, verify


def run():
    output = DEST/"live-test"
    rows = inventory(DATA)
    checkpoints = [torch.load(DEST/n, weights_only=True, map_location="cpu")
                   for n in ("ctc.pt", "boundary.pt")]
    verify(rows, checkpoints[0])
    selected, snap = evaluation_split(rows, "test", *checkpoints)
    config = sha256(DEST/"evaluation/frozen.json")
    output.mkdir(exist_ok=False)
    total = {name: Counter() for name in ("baseline", "no_rewrite", "full")}
    songs = {}
    start = time.monotonic()
    for r in selected:
        sid = str(r["id"]).zfill(3)
        if sha256(DEST/"evaluation/frozen.json") != config:
            raise ValueError("Configuration changed")
        results = preview(Path(r["path"]), "cuda")
        groups = [[u for u in line["units"] if u["kind"] == "text"]
                  for line in labels(r, label_digest(snap, r))]
        refs = [u for g in groups for u in g]
        starts = sorted(g[0]["start_cs"] for g in groups if g)
        ends = sorted(g[-1]["end_cs"] for g in groups if g)
        songs[sid] = {}
        for name, result in results.items():
            counts = score(result, refs, starts, ends)
            total[name].update(counts)
            songs[sid][name] = counts
            folder = output/name
            folder.mkdir(exist_ok=True)
            with (folder/(sid+".ass")).open("x", encoding="utf-8-sig") as f:
                f.write(result["ass"])
            save_json(result, folder/(sid+".json"))
        print(sid, round(time.monotonic()-start, 1), "seconds", flush=True)
    report = dict(config_sha256=config, totals=total, songs=songs,
                  passed=passed(total["baseline"], total["full"]))
    save_json(report, output/"summary.json")
    for name, counts in total.items():
        print(name, dict(counts), flush=True)


if __name__ == "__main__":
    with ComputeLock():
        run()
