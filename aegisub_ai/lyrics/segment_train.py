"""Train independent recognition and phrase-boundary candidates on the verified corpus."""
import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from ..backend.manager import ComputeLock
from ..checkpoints import (check_source, label_digest, provenance, save_candidate,
                           save_json, sha256)
from ..v2.features import inventory
from ..v2.network import labels
from ..v2.units import latin
from .encoder import DIM, REVISION, cache_path
from .recognition_v2_train import train

CORPUS = Path("outputs/train100-v1")
DATA = CORPUS / "dataset-timing"
PARENT = CORPUS / "candidates/ctc.pt"
DEST = Path("outputs/recognition-segments-v1")


def verify(rows, meta):
    snap = provenance(rows)
    check_source(meta, rows, snap)
    if [len(snap["splits"][s]) for s in ("train", "validation", "test")] != [99, 12, 12]:
        raise ValueError("Unexpected timing partitions")
    if any(sha256(Path(r["path"])) != r["sha256"] for r in rows):
        raise ValueError("Audio changed")
    return snap


def extra_batches(meta, vocab, cache_dir=None):
    r = json.loads((CORPUS / "recognition-only/manifest.json").read_text())
    identity = dict(audio=sha256(Path(r["wav"])), group=str(r["group"]),
                    transcript=sha256(Path(r["transcripts"])))
    if (r["split"] != "train" or identity != meta["recognition_only"]
            or identity["audio"] != r["sha256"] or identity["transcript"] != r["transcript_sha256"]):
        raise ValueError("Transcript-only identity changed")
    for entries in meta["provenance"]["splits"].values():
        if any(i["audio"] == identity["audio"] or i["group"] == identity["group"] for i in entries):
            raise ValueError("Duplicate transcript-only record")
    lookup = {u: i for i, u in enumerate(vocab)}
    x = torch.from_numpy(np.load(cache_path(r) if cache_dir is None else cache_path(r, cache_dir)))
    clips = []
    for raw in Path(r["transcripts"]).read_text(encoding="utf8").splitlines():
        line = json.loads(raw)
        a = max(0, line["clip_start_cs"] // 2)
        b = min(len(x), (line["clip_end_cs"] + 1) // 2)
        t = [lookup.get(latin(u), 0) for u in line["units"]]
        if t and b - a >= 2 * len(t):
            clips.append((x[a:b], None, t))
    if not clips:
        raise ValueError("No usable transcripts")
    print("Transcript-only clips", len(clips), flush=True)
    clips.sort(key=lambda s: len(s[0]))
    return [clips[i:i+12] for i in range(0, len(clips), 12)]


def boundary_net():
    layers = [nn.Conv1d(DIM, 64, 1), nn.GELU(), nn.Dropout(.15)]
    for dilation in (1, 3, 9, 18):
        layers.extend([nn.Conv1d(64, 64, 5, padding=2*dilation, dilation=dilation),
                       nn.GELU(), nn.Dropout(.1)])
    return nn.Sequential(*layers, nn.Conv1d(64, 2, 1))


def targets(lines, frames):
    # Soft centers on the first and last sung units. Ignore decorative spans.
    y = torch.zeros(2, frames)
    for line in lines:
        units = [u for u in line["units"] if u["kind"] == "text"]
        if not units:
            continue
        for k, cs in enumerate((units[0]["start_cs"], units[-1]["end_cs"])):
            center = round(cs / 2)
            a, b = max(0, center-12), min(frames, center+13)
            if a < b:
                peak = torch.exp(-.5 * ((torch.arange(a, b)-center) / 5)**2)
                y[k, a:b] = torch.maximum(y[k, a:b], peak)
    return y


def fit_boundaries(rows, snap, dest):
    torch.manual_seed(317)
    torch.set_num_threads(4)
    net = boundary_net().cuda()
    opt = torch.optim.AdamW(net.parameters(), lr=.0015)
    data = {"train": [], "validation": []}
    for r in rows:
        if r["split"] in data:
            x = torch.from_numpy(np.load(cache_path(r) if cache_dir is None else cache_path(r, cache_dir)))
            y = targets(labels(r, label_digest(snap, r)), len(x))
            data[r["split"]].append((x, y))
    criterion = nn.BCEWithLogitsLoss(pos_weight=torch.full((2, 1), 9., device="cuda"))
    best, history = float("inf"), []
    for ep in range(1, 11):
        record = {"epoch": ep}
        for split, samples in data.items():
            training = split == "train"
            net.train(training)
            costs = []
            with torch.set_grad_enabled(training):
                for i in torch.randperm(len(samples)).tolist():
                    x, y = samples[i]
                    z = net(x.T[None].to("cuda", dtype=torch.float32))
                    loss = criterion(z[0], y.cuda())
                    if not torch.isfinite(loss):
                        raise ValueError("Invalid boundary loss")
                    if training:
                        opt.zero_grad(set_to_none=True)
                        loss.backward()
                        nn.utils.clip_grad_norm_(net.parameters(), 1.)
                        opt.step()
                    costs.append(loss.detach())
            record[split] = float(torch.stack(costs).mean())
        history.append(record)
        print("Boundary", record, flush=True)
        if record["validation"] < best:
            used = [r for r in rows if r["split"] != "test"]
            save_candidate(dict(version="line-boundary-1", base=REVISION,
                                state={k: v.cpu() for k, v in net.state_dict().items()},
                                used=[r["sha256"] for r in used], groups=[str(r["group"]) for r in used],
                                provenance=snap, epoch=ep), dest / "boundary.pt", first=ep == 1)
            best = record["validation"]
        save_json(history, dest / "boundary.history.json", first=ep == 1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task", choices=["both", "ctc", "boundary"])
    p.add_argument("--dest", type=Path, default=DEST)
    args = p.parse_args()
    with ComputeLock():
        rows = inventory(DATA)
        snap = verify(rows, torch.load(PARENT, map_location="cpu", weights_only=True))
        if args.task in ("both", "ctc"):
            train(DATA, PARENT, args.dest / "ctc.pt", epochs=5, seed=317, device="cuda",
                  transcript_batches=extra_batches)
        if args.task in ("both", "boundary"):
            fit_boundaries(rows, snap, args.dest)


if __name__ == "__main__":
    main()
