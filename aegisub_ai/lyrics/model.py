"""Adapt Whisper's last audio block for direct Romaji unit recognition."""

import torch
import torch.nn.functional as F
from torch import nn

from ..v2.network import NC, NV
from .encoder import DIM, REVISION, Block, pretrained

VERSION = "romaji-small-1"
WINDOW = 512


class Recognizer(nn.Module):
    def __init__(self, count):
        super().__init__()
        self.block = Block()
        self.norm = nn.LayerNorm(DIM)
        self.reduce = nn.Sequential(nn.Dropout(0.12), nn.Linear(DIM, 256), nn.GELU())
        self.local = nn.Sequential(
            nn.Conv1d(256, 256, 5, padding=2),
            nn.GELU(),
            nn.Dropout(0.15),
            nn.Conv1d(256, 256, 1),
        )
        self.out = nn.Sequential(nn.LayerNorm(256), nn.Linear(256, count + NV + NC + 3))

    def initialize(self):
        pretrained(self.block, "layers.11.")
        pretrained(self.norm, "layer_norm.")
        return self

    def forward(self, x):
        h = self.reduce(self.norm(self.block(x)))
        return self.out(h + self.local(h.transpose(1, 2)).transpose(1, 2))


def load(path, device="cpu"):
    item = torch.load(path, map_location="cpu", weights_only=True)
    if item["version"] != VERSION or item["base"] != REVISION:
        raise ValueError("Sai phiên bản mô hình nhận diện Romaji.")
    model = Recognizer(len(item["vocab"]))
    model.load_state_dict(item["state"])
    return model.eval().to(device), item


def windows(x):
    # Keep the central 384 frames of each window. Match train and inference context.
    padded = F.pad(x, (0, 0, 64, WINDOW))
    return padded.unfold(0, WINDOW, 384).transpose(1, 2)[: (len(x) + 383) // 384]


def sequence(model, x):
    device = next(model.parameters()).device
    return torch.cat(
        [
            model(w.to(device, dtype=torch.float32))[:, 64:448].flatten(0, 1)
            for w in windows(x).split(8)
        ]
    )[: len(x)]


@torch.inference_mode()
def infer(model, x):
    y = sequence(model, x).float()
    return (
        torch.cat(
            (
                y[:, :NV].log_softmax(1),
                y[:, NV : NV + NC].log_softmax(1),
                y[:, NV + NC : -3].log_softmax(1),
                y[:, -3:],
            ),
            1,
        )
        .cpu()
        .numpy()
    )
