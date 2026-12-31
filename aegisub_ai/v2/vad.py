"""Singing-activity estimates from frozen Whisper Base and Mel features.

The target is annotated sung units, not generic speech or source separation.
"""
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .features import WIDTH

VERSION = "romaji-vad-base-1"
DEPLOYED = Path("models/romaji-vad.pt")


class VocalActivity(nn.Module):
    def __init__(self):
        super().__init__()
        self.register_buffer("mean", torch.zeros(WIDTH))
        self.register_buffer("scale", torch.ones(WIDTH))
        self.layers = nn.Sequential(nn.Linear(WIDTH, 96), nn.LayerNorm(96), nn.GELU(),
                                    nn.Dropout(.15), nn.Linear(96, 48), nn.GELU(),
                                    nn.Linear(48, 1))

    def forward(self, x):
        return self.layers(((x-self.mean)/self.scale).clamp(-5, 5)).squeeze(-1)


def load_vad(path=DEPLOYED):
    meta = torch.load(path, map_location="cpu", weights_only=True)
    if meta["version"] != VERSION:
        raise ValueError("Incompatible vocal activity model")
    net = VocalActivity()
    net.load_state_dict(meta["state"])
    return net.eval(), meta


@torch.inference_mode()
def probabilities(net, base):
    x = torch.as_tensor(base)
    if x.ndim != 2 or x.shape[1] != WIDTH or not len(x):
        raise ValueError("Invalid VAD features")
    device = next(net.parameters()).device
    p = torch.cat([net(v.to(device, dtype=torch.float32)).sigmoid().cpu()
                   for v in x.split(4096)]).numpy()
    if not np.isfinite(p).all():
        raise ValueError("Non-finite VAD output")
    return p


def targets(lines, frames):
    result = np.zeros(frames, np.float32)
    for line in lines:
        for unit in line["units"]:
            if unit["kind"] == "text":
                a = max(0, unit["start_cs"]//2)
                b = min(frames, (unit["end_cs"]+1)//2)
                result[a:b] = 1
    return result


def smooth(p, frames=11):
    if len(p) < frames:
        return p.copy()
    return np.convolve(np.pad(p, (frames//2, frames//2), mode="edge"),
                       np.ones(frames)/frames, mode="valid")


def runs(mask):
    padded = np.r_[False, mask, False].astype(np.int8)
    return list(zip(np.flatnonzero(np.diff(padded)==1),
                    np.flatnonzero(np.diff(padded)==-1)))


def activity_regions(p, threshold=.7, minimum=25, bridge=10):
    """Return 20 ms frame ranges; fill only short interruptions."""
    mask = smooth(p) >= threshold
    for a, b in runs(~mask):
        if a > 0 and b < len(mask) and b-a <= bridge:
            mask[a:b] = True
    return [(int(a),int(b)) for a,b in runs(mask) if b-a >= minimum]


def uncovered_regions(result, p, threshold=.85, minimum=25, margin=12,
                      max_frames=500, limit=20):
    """Find sustained singing outside existing line and ASR coverage.

    Regions never cross a protected line; no recovery may displace existing lyrics.
    """
    if not (0 < threshold <= 1 and minimum > 0 and margin >= 0 and max_frames >= minimum and limit > 0):
        raise ValueError("Invalid recovery window configuration")
    mask = np.zeros(len(p), dtype=bool)
    for a,b in activity_regions(p, threshold, minimum):
        mask[a:b] = True
    protected = np.zeros(len(p), dtype=bool)
    for line in result.get("lines", []):
        a,b = line["start"]//2, (line["end"]+1)//2
        protected[max(0,a-margin):min(len(p),b+margin)] = True
    for source in result.get("transcript", []):
        if source.get("rows"):
            a,b = source["start"]//2, (source["end"]+1)//2
            protected[max(0,a-margin):min(len(p),b+margin)] = True
    candidates = []
    for a,b in runs(mask & ~protected):
        if b-a < minimum:
            continue
        for start in range(a,b,max_frames):
            end = min(b,start+max_frames)
            if end-start>=minimum:
                candidates.append((int(start),int(end)))
    # Prefer sustained strong regions when the bounded retry budget is exceeded.
    candidates.sort(key=lambda x: -(x[1]-x[0])*float(np.mean(p[x[0]:x[1]])))
    return sorted(candidates[:limit])
