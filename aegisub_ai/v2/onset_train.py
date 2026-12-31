"""Fit a clean timing control or a complementary onset detector from scratch."""
import argparse
import math
import time
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from ..checkpoints import (history_target, label_digest, provenance, save_candidate,
                           save_json, validate_candidate)
from ..lyrics.encoder import cache_path
from .features import inventory
from .network import NC, NV, Network, VERSION, labels, targets
from .onset import Detector, ONSET_VERSION, combine_features


def base_cache(row, extra):
    path = row["cache"]
    if path.exists() or extra is None:
        return path
    return extra / path.name


def criterion(z, y, onset):
    z, y = z.flatten(0, 1), y.flatten(0, 1)
    w = y[:, 5]
    voiced = y[:, 2] * w
    ph = F.cross_entropy(z[:, :NV], y[:, 0].long(), reduction="none")
    ph += 0.68 * F.cross_entropy(z[:, NV:NV+NC], y[:, 1].long(), reduction="none")
    edge = F.binary_cross_entropy_with_logits(
        z[:, -3:], y[:, 2:5], pos_weight=z.new_tensor([1, 3, 3]), reduction="none")
    if onset:
        # Same positive weight and target width as V2. Focus the second head on boundaries.
        weights = [0.8, 3.4, 1.2]
    else:
        weights = [1.3, 1.6, 1.0]
    return ((ph * voiced).sum() / voiced.sum().clamp_min(1)
            + ((edge * z.new_tensor(weights)).sum(1) * w).sum() / w.sum().clamp_min(1))


def fit(root, output, extra=None, onset=True, epochs=14, seed=73):
    output = validate_candidate(output)
    history = history_target(output)
    torch.set_num_threads(3)
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    torch.backends.cudnn.allow_tf32 = True
    device = "cuda" if torch.cuda.is_available() else "cpu"
    rows = inventory(root)
    frozen = provenance(rows)
    train, valid = [], []
    for r in rows:
        if r["split"] == "test":
            continue
        ls = labels(r, label_digest(frozen, r))
        x = torch.from_numpy(np.load(base_cache(r, extra)))
        if onset:
            x = combine_features(x, torch.from_numpy(np.load(cache_path(r))))
        if not torch.isfinite(x).all() or abs(len(x)-r["audio_seconds"]*50) > 2 or len(x) < 512:
            raise ValueError("Invalid feature data")
        y = targets(ls, len(x))
        mask = torch.full((len(x), 1), 1.0 if r.get("pilot") else 0.0)
        for line in ls:
            mask[max(0, line["start_cs"]//2-14):line["end_cs"]//2+14] = 1
        if mask.mean() > 0.68:
            mask.clamp_min_(0.15)
        if abs(r.get("lag_ms", 0)) >= 80:
            mask.mul_(0.35)
        item = (x.half(), torch.cat([y, mask], 1))
        (train if r["split"] == "train" else valid).append(item)
    if not train or not valid or epochs < 1:
        raise ValueError("Missing train/validation samples or invalid epochs")
    print(output, device, len(train), len(valid), flush=True)
    net = Detector() if onset else Network()
    std, mean = torch.std_mean(torch.cat([x[::24] for x, _ in train]).float(), 0)
    net.mean.copy_(mean)
    net.scale.copy_(std.clamp_min(0.01))
    net.to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=0.002)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs, eta_min=0.00018)
    best, records, start = math.inf, [], time.monotonic()
    # Keep host memory bounded and transfer packed half-precision tiles.
    for epoch in range(1, epochs+1):
        tiles = []
        for x, y in train:
            for a in range(-int(rng.integers(512)), len(x), 512):
                i = max(0, min(a, len(x)-512))
                if y[i:i+512, 5].sum() >= 14:
                    tiles.append((x[i:i+512], y[i:i+512]))
        rng.shuffle(tiles)
        net.train()
        costs = []
        for i in range(0, len(tiles), 32):
            x, y = map(torch.stack, zip(*tiles[i:i+32]))
            opt.zero_grad(set_to_none=True)
            z = net(x.to(device).float())
            cost = criterion(z, y.to(device), onset)
            cost.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 2)
            opt.step()
            costs.append(cost.detach())
        scheduler.step()
        net.eval()
        with torch.inference_mode():
            losses = []
            for x, y in valid:
                z = net(x[None].to(device).float())
                y = y[None].to(device)
                if onset:
                    loss = F.binary_cross_entropy_with_logits(
                        z[..., -2], y[..., 3], pos_weight=z.new_tensor(3.), reduction="none")
                    losses.append((loss*y[..., 5]).sum()/y[..., 5].sum().clamp_min(1))
                else:
                    losses.append(criterion(z, y, False))
            score = torch.stack(losses).mean().item()
        if not math.isfinite(score):
            raise ValueError("Nonfinite validation")
        records.append(dict(epoch=epoch, train=torch.stack(costs).mean().item(),
                            validation=score, elapsed=round(time.monotonic()-start, 1)))
        print(epoch, round(score, 5), records[-1]["elapsed"], flush=True)
        if score < best:
            save_candidate(dict(version=ONSET_VERSION if onset else VERSION,
                                state={k:v.cpu() for k,v in net.state_dict().items()},
                                epoch=epoch, validation=score, seed=seed,
                                used=[r["sha256"] for r in rows if r["split"]!="test"],
                                groups=[str(r["group"]) for r in rows if r["split"]!="test"],
                                manifest=frozen["manifest_sha256"], provenance=frozen),
                           output, first=not math.isfinite(best))
            best = score
        save_json(records, history, first=epoch == 1)


if __name__ == "__main__":
    from ..backend.manager import ComputeLock
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--extra-cache", type=Path)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("--epochs", type=int, default=14)
    args = parser.parse_args()
    with ComputeLock():
        fit(args.root, args.output, args.extra_cache, not args.control, args.epochs)
