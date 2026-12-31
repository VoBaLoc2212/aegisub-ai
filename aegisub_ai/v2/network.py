"""Multi-task temporal network trained on exact karaoke unit spans."""

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

from .features import EXPANDED, MODEL, WIDTH, prepare
from .units import INITIALS, VOWELS, classes

NV = len(VOWELS)
NC = len(INITIALS)
VERSION = "base-mel-v1-tcn-1"


class Block(nn.Module):
    def __init__(self, width, dilation):
        super().__init__()
        self.transform = nn.Sequential(
            nn.BatchNorm1d(width),
            nn.GELU(),
            nn.Conv1d(width, width, 5, dilation=dilation, padding=2 * dilation),
            nn.BatchNorm1d(width),
            nn.GELU(),
            nn.Dropout1d(0.15),
            nn.Conv1d(width, width, 1),
        )

    def forward(self, x):
        return x + self.transform(x)


class Network(nn.Module):
    def __init__(self, width=80):
        super().__init__()
        self.register_buffer("mean", torch.zeros(WIDTH))
        self.register_buffer("scale", torch.ones(WIDTH))
        self.layers = nn.Sequential(
            nn.Dropout1d(0.12),
            nn.Conv1d(WIDTH, width, 1),
            *(Block(width, d) for d in [1, 2, 4, 8, 16, 1]),
            nn.BatchNorm1d(width),
            nn.GELU(),
            nn.Conv1d(width, NV + NC + 3, 1),
        )

    def forward(self, x):
        x = ((x - self.mean) / self.scale).clamp(-5, 5)
        return self.layers(x.transpose(1, 2)).transpose(1, 2)


def labels(row, expected_sha256=None):
    raw = row["path"].with_suffix(".labels.jsonl").read_bytes()
    if expected_sha256 is not None and hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Label file changed after dataset validation")
    lines = [
        json.loads(s)
        for s in raw.decode("utf-8-sig").splitlines()
        if s.strip()
    ]
    last = 0
    for line in lines:
        if (
            line["split"] != row["split"]
            or int(line["song_id"]) != int(row["id"])
            or str(line["group"]) != str(row["group"])
            or not last
            <= line["start_cs"]
            < line["end_cs"]
            <= math.ceil(row["audio_seconds"] * 100) + 1
        ):
            raise ValueError("Inconsistent line metadata or timing")
        last = line["start_cs"]
        for u in line["units"]:
            if (
                u["start_cs"] != last
                or u["end_cs"] < last
                or u["kind"] not in {"zero", "gap", "text"}
                or (
                    u["kind"] == "text"
                    and (not u["label"].strip() or u["end_cs"] == last)
                )
            ):
                raise ValueError("Invalid unit span")
            last = u["end_cs"]
        if last != line["end_cs"] or not any(
            u["kind"] == "text" for u in line["units"]
        ):
            raise ValueError("Missing timed units")
    if not lines:
        raise ValueError("Empty labels")
    return lines


def targets(lines, size):
    y = np.zeros((size, 5), np.float32)
    for line in lines:
        for u in line["units"]:
            if u["kind"] != "text":
                continue
            a, b = u["start_cs"] / 2, u["end_cs"] / 2
            y[int(a) : int(b), :3] = (*classes(u["label"]), 1)
            for k, edge in [(3, a), (4, b)]:
                s, t = max(0, int(edge) - 6), min(size, int(edge) + 7)
                y[s:t, k] = np.maximum(
                    y[s:t, k], np.exp(-0.5 * ((np.arange(s, t) - edge) / 1.6) ** 2)
                )
    return torch.from_numpy(y)


def loss(logits, y):
    z = logits.flatten(0, 1)
    y = y.flatten(0, 1)
    mask = y[:, 2]
    ph = F.cross_entropy(
        z[:, :NV], y[:, 0].long(), reduction="none"
    ) + 0.68 * F.cross_entropy(z[:, NV : NV + NC], y[:, 1].long(), reduction="none")
    edge = F.binary_cross_entropy_with_logits(
        z[:, -3:], y[:, 2:], pos_weight=z.new_tensor([1, 3, 3]), reduction="none"
    )
    return (ph * mask).sum() / mask.sum().clamp_min(1) + (
        edge * z.new_tensor([1.3, 1.6, 1.0])
    ).sum(1).mean()


def load_model(path=MODEL):
    if not path.is_file():
        raise ValueError("Chưa có mô hình Romaji. Hãy chạy train_v2.bat.")
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    if checkpoint["version"] != VERSION:
        raise ValueError("Incompatible v2 model")
    model = Network()
    model.load_state_dict(checkpoint["state"])
    return model.eval(), checkpoint


@torch.inference_mode()
def predict(model, x):
    z = model(torch.from_numpy(x.astype("f", copy=False))[None])[0]
    return torch.cat(
        (z[:, :NV].log_softmax(-1), z[:, NV : NV + NC].log_softmax(-1), z[:, -3:]), 1
    ).numpy()


def fit(rows, output, epochs, seed, device="cpu", progress=None, history_path=None, source=None, allow_legacy_source=False):
    from ..checkpoints import check_source, label_digest, legacy_lineage, provenance, save_candidate, validate_candidate

    output = validate_candidate(output)
    snapshot = provenance(rows)
    parent = None
    if source:
        net, parent = load_model(Path(source))
        check_source(parent, rows, snapshot, allow_legacy=allow_legacy_source)
    if device not in ("cpu", "cuda") or (device == "cuda" and not torch.cuda.is_available()):
        raise ValueError("Requested training device is unavailable")
    torch.set_num_threads(4)
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    sets = {"train": [], "validation": []}
    for row in rows:
        if row["split"] not in sets:
            continue
        x = torch.from_numpy(np.load(row["cache"]).astype("f"))
        if (
            x.shape[1] != WIDTH
            or not torch.isfinite(x).all()
            or abs(len(x) - row["audio_seconds"] * 50) > 2
        ):
            raise ValueError("Invalid feature cache")
        sets[row["split"]].append((x, targets(labels(row, label_digest(snapshot, row)), len(x))))
    train, valid = sets.values()
    if not train or not valid or epochs < 1:
        raise ValueError("Need training, validation and positive epochs")
    if parent is not None:
        net = net.to(device)
    else:
        net = Network().to(device)
        std, mean = torch.std_mean(torch.cat([x[::5] for x, y in train]), 0)
        net.mean.copy_(mean.to(device))
        net.scale.copy_(std.clamp_min(0.01).to(device))
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.0002 if parent else 0.002)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, epochs, eta_min=0.00015
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    best = math.inf
    history = []
    for epoch in range(1, epochs + 1):
        net.train()
        tiles = []
        for x, y in train:
            offset = int(rng.integers(0, 512))
            for a in range(-offset, len(x), 512):
                start = max(0, min(a, len(x) - 512))
                if len(x) < 512:
                    raise ValueError("Training clips must be at least 10.24 s")
                tiles.append((x[start : start + 512], y[start : start + 512]))
        rng.shuffle(tiles)
        losses = []
        for i in range(0, len(tiles), 12):
            xx, yy = map(torch.stack, zip(*tiles[i : i + 12]))
            optimizer.zero_grad(set_to_none=True)
            cost = loss(net(xx.to(device)), yy.to(device))
            cost.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 2)
            optimizer.step()
            losses.append(cost.item())
        scheduler.step()
        net.eval()
        with torch.no_grad():
            score = float(
                np.mean([loss(net(x[None].to(device)), y[None].to(device)).item() for x, y in valid])
            )
        history.append(
            {"epoch": epoch, "train": float(np.mean(losses)), "validation": score}
        )
        print(
            epoch,
            "train {:.4f} validation {:.4f}".format(history[-1]["train"], score),
            flush=True,
        )
        if score < best:
            first = not math.isfinite(best)
            best = score
            save_candidate(
                {
                    "version": VERSION,
                    "state": {k: v.detach().cpu() for k, v in net.state_dict().items()},
                    "epoch": epoch,
                    "parent_epoch": parent["epoch"] if parent else None,
                    "seed": seed,
                    "validation": score,
                    "used": [r["sha256"] for r in rows if r["split"] in sets],
                    "groups": [str(r["group"]) for r in rows if r["split"] in sets],
                    "manifest": snapshot["manifest_sha256"],
                    "provenance": snapshot,
                    "legacy_label_provenance_unverified": legacy_lineage(parent),
                },
                output, first=first,
            )
        if progress:
            progress("training", epoch, epochs)
    if not math.isfinite(best):
        raise ValueError("Training diverged")
    (history_path or output.with_suffix(".history.json")).write_text(
        json.dumps(history, indent=2), encoding="utf-8"
    )
    print(
        "Saved",
        output,
        "sha256",
        hashlib.sha256(output.read_bytes()).hexdigest(),
        flush=True,
    )


def train(root=EXPANDED, output=None, epochs=16, seed=73, *, source=None, allow_legacy_source=False):
    from ..checkpoints import candidate_path, validate_candidate

    output = validate_candidate(output or candidate_path())
    torch.set_num_threads(4)
    fit(prepare(root), output, epochs, seed, source=source, allow_legacy_source=allow_legacy_source)


if __name__ == "__main__":
    train()
