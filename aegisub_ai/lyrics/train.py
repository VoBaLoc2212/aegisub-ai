"""Fine-tune Whisper Small on aligned Romaji. Keep the Japanese decoder unchanged."""

import argparse
import json
import math
import time
from collections import Counter

import numpy as np
import torch
from torch.nn import functional as F

from ..checkpoints import candidate_path, label_digest, provenance, save_candidate, validate_candidate
from ..v2.features import inventory
from ..v2.network import NC, NV, labels, targets
from ..v2.units import latin
from .encoder import REVISION, ROOT, RUN, CACHE, cache_path
from .model import VERSION, WINDOW, Recognizer, sequence


def units(lines):
    for line in lines:
        for u in line["units"]:
            if u["kind"] == "text":
                yield u


def vocabulary(groups):
    counts = Counter(latin(u["label"]) for lines in groups for u in units(lines))
    return ["<other>"] + sorted(s for s, n in counts.items() if s and n >= 10)


def supervision(lines, size, lookup):
    y = F.pad(targets(lines, size), (0, 3)).numpy()
    for line in lines:
        y[max(0, line["start_cs"] // 2 - 12) : line["end_cs"] // 2 + 12, 7] = 1
    for u in units(lines):
        a, b = u["start_cs"] // 2, u["end_cs"] // 2
        y[a:b, 5] = lookup.get(latin(u["label"]), 0)
        # Reduce the contribution of transitions, label jitter and very long holds.
        length = b - a
        if length:
            y[a:b, 6] = np.minimum(
                1, np.minimum(np.arange(length) + 1, np.arange(length, 0, -1)) / 3
            ) * min(1, 18 / length)
    return torch.from_numpy(y)


def objective(z, y):
    z = z.flatten(0, 1).float()
    y = y.flatten(0, 1)
    w = y[:, 6]
    unit = F.cross_entropy(z[:, NV + NC : -3], y[:, 5].long(), reduction="none")
    v = F.cross_entropy(z[:, :NV], y[:, 0].long(), reduction="none")
    c = F.cross_entropy(z[:, NV : NV + NC], y[:, 1].long(), reduction="none")
    edge = F.binary_cross_entropy_with_logits(
        z[:, -3:], y[:, 2:5], pos_weight=z.new_tensor([1.0, 3.0, 3.0]), reduction="none"
    )
    recog = (w * (unit + 0.3 * v + 0.2 * c)).sum() / w.sum().clamp_min(1)
    timing = (y[:, 7] * (edge * z.new_tensor([0.6, 1.3, 0.8])).sum(1)).sum() / y[
        :, 7
    ].sum().clamp_min(1)
    return recog + timing


def train(epochs=9, seed=73, *, root=ROOT, dest=None, cache_dir=CACHE, device=None, progress=None, history_path=None):
    dest = validate_candidate(dest or candidate_path("lyrics-acoustic"))
    if epochs < 1:
        raise ValueError("Epochs must be positive")
    dest.parent.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    torch.set_num_threads(3)
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    if device not in ("cpu", "cuda") or (device == "cuda" and not torch.cuda.is_available()):
        raise ValueError("Requested training device is unavailable")
    all_rows = inventory(root)
    snapshot = provenance(all_rows)
    rows = [r for r in all_rows if r["split"] in ("train", "validation")]
    cases = [(r, labels(r, label_digest(snapshot, r))) for r in rows]
    vocab = vocabulary(ls for r, ls in cases if r["split"] == "train")
    lookup = {s: i for i, s in enumerate(vocab)}
    train_set = []
    valid = []
    for r, ls in cases:
        x = torch.from_numpy(np.load(cache_path(r, cache_dir)))
        assert x.shape[1] == 768 and abs(len(x) - r["audio_seconds"] * 50) < 2
        y = supervision(ls, len(x), lookup)
        if r["split"] == "train":
            assert y[:, 6].sum() > 0
            train_set.append((x, y))
        else:
            valid.append((x, y.to(device)))
    if not train_set or not valid:
        raise ValueError("Training and validation songs are required")
    print(
        len(train_set),
        "train",
        len(valid),
        "validation",
        len(vocab),
        "classes",
        device,
        flush=True,
    )
    net = Recognizer(len(vocab)).initialize().to(device)
    slow = list(net.block.parameters()) + list(net.norm.parameters())
    fast = (
        list(net.reduce.parameters())
        + list(net.local.parameters())
        + list(net.out.parameters())
    )
    opt = torch.optim.AdamW(
        [{"params": slow, "lr": 0.000045}, {"params": fast, "lr": 0.0008}],
        weight_decay=0.01,
    )
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs, eta_min=0.000004)
    history = []
    best = math.inf
    t = time.monotonic()
    for epoch in range(1, epochs + 1):
        tiles = []
        for x, y in train_set:
            start_len = len(tiles)
            for j in range(-int(rng.integers(WINDOW)), len(x), WINDOW):
                i = max(0, min(j, len(x) - WINDOW))
                if y[i : i + WINDOW, 6].sum() > 10:
                    tiles.append((x[i : i + WINDOW], y[i : i + WINDOW]))
            assert len(tiles) > start_len
        rng.shuffle(tiles)
        net.train()
        costs = []
        for i in range(0, len(tiles), 16):
            x, y = map(torch.stack, zip(*tiles[i : i + 16]))
            opt.zero_grad(set_to_none=True)
            with torch.autocast(
                device_type=device, dtype=torch.bfloat16, enabled=device == "cuda"
            ):
                z = net(x.to(device, dtype=torch.float32))
            cost = objective(z, y.to(device))
            cost.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            costs.append(cost.detach())
        schedule.step()
        net.eval()
        with torch.no_grad():
            val = (
                torch.stack(
                    [objective(sequence(net, x)[None], y[None]) for x, y in valid]
                )
                .mean()
                .item()
            )
        cost = torch.stack(costs).mean().item()
        if not math.isfinite(val):
            raise ValueError("Non-finite validation loss")
        history.append(
            {
                "epoch": epoch,
                "train": cost,
                "validation": val,
                "seconds": round(time.monotonic() - t, 1),
            }
        )
        print(epoch, round(cost, 4), round(val, 4), history[-1]["seconds"], flush=True)
        if val < best:
            first = not math.isfinite(best)
            best = val
            save_candidate(
                {
                    "version": VERSION,
                    "base": REVISION,
                    "vocab": vocab,
                    "epoch": epoch,
                    "validation": val,
                    "seed": seed,
                    "state": {k: v.detach().cpu() for k, v in net.state_dict().items()},
                    "manifest": snapshot["manifest_sha256"],
                    "provenance": snapshot,
                    "used": [r["sha256"] for r in rows],
                    "groups": [str(r["group"]) for r in rows],
                },
                dest, first=first,
            )
        (history_path or dest.with_suffix(".history.json")).write_text(
            json.dumps(history, indent=2), encoding="utf-8"
        )
        if progress:
            progress("training", epoch, epochs)
    print("Saved", dest, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epochs", type=int, default=9)
    from pathlib import Path
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--dest", type=Path)
    args = parser.parse_args()
    train(args.epochs, root=args.root, dest=args.dest)
