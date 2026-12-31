"""Whisper Small acoustic layers. Load only the encoder from a pinned checkpoint."""

import time
import wave
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

REVISION = "973afd24965f72e36ca33b3055d56a652f456b4d"
ROOT = Path("outputs/expanded-v2")
RUN = Path("outputs/lyrics108")
CACHE = RUN / "small11"
WEIGHTS = Path("models/romaji-asr.pt")
DIM = 768


def pretrained(module, prefix):
    from huggingface_hub import hf_hub_download
    from safetensors import safe_open

    opts = {
        "repo_id": "openai/whisper-small",
        "filename": "model.safetensors",
        "revision": REVISION,
    }
    try:
        path = hf_hub_download(**opts, local_files_only=True)
    except OSError:
        path = hf_hub_download(**opts)
    with safe_open(path, framework="pt") as f:
        module.load_state_dict(
            {
                k: f.get_tensor("model.encoder." + prefix + k)
                for k in module.state_dict()
            }
        )
    return module


class Attention(nn.Module):
    def __init__(self):
        super().__init__()
        self.q_proj = nn.Linear(DIM, DIM)
        self.k_proj = nn.Linear(DIM, DIM, bias=False)
        self.v_proj = nn.Linear(DIM, DIM)
        self.out_proj = nn.Linear(DIM, DIM)

    def forward(self, x):
        b, t, _ = x.shape
        q, k, v = (
            proj(x).view(b, t, 12, 64).transpose(1, 2)
            for proj in (self.q_proj, self.k_proj, self.v_proj)
        )
        h = F.scaled_dot_product_attention(q, k, v)
        return self.out_proj(h.transpose(1, 2).reshape(b, t, DIM))


class Block(nn.Module):
    def __init__(self):
        super().__init__()
        self.self_attn = Attention()
        self.self_attn_layer_norm = nn.LayerNorm(DIM)
        self.final_layer_norm = nn.LayerNorm(DIM)
        self.fc1 = nn.Linear(DIM, 4 * DIM)
        self.fc2 = nn.Linear(4 * DIM, DIM)

    def forward(self, x):
        x = x + self.self_attn(self.self_attn_layer_norm(x))
        return x + self.fc2(F.gelu(self.fc1(self.final_layer_norm(x))))


class Front(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv1 = nn.Conv1d(80, DIM, 3, padding=1)
        self.conv2 = nn.Conv1d(DIM, DIM, 3, stride=2, padding=1)
        self.embed_positions = nn.Embedding(1500, DIM)
        self.layers = nn.Sequential(*(Block() for _ in range(11)))

    def forward(self, mel):
        x = F.gelu(self.conv2(F.gelu(self.conv1(mel))))
        return self.layers(x.transpose(1, 2) + self.embed_positions.weight)


def frontend(device):
    net = pretrained(Front(), "").eval().to(device)
    return net.half() if device == "cuda" else net


@torch.inference_mode()
def features(audio, net):
    from faster_whisper.feature_extractor import FeatureExtractor

    dev = net.conv1.weight.device
    x = torch.as_tensor(audio, device=dev)
    tiles = F.pad(x, (32000, 480000)).unfold(0, 480000, 416000)
    window = torch.hann_window(400, device=dev)
    filters = torch.as_tensor(FeatureExtractor().mel_filters, device=dev)
    result = []
    for batch in tiles.split(4 if dev.type == "cuda" else 1):
        spec = (
            torch.stft(
                F.pad(batch, (0, 160)), 400, 160, window=window, return_complex=True
            )[..., :-1]
            .abs()
            .square()
        )
        mel = (filters @ spec).clamp_min(1e-10).log10()
        mel = (torch.maximum(mel, mel.amax((1, 2), keepdim=True) - 8) + 4) / 4
        hidden = net(mel[:, :, :3000].to(net.conv1.weight.dtype))
        result.append(hidden[:, 100:1400].reshape(-1, DIM).half().cpu())
    return torch.cat(result)[: (len(audio) + 319) // 320]


def cache_path(row, cache_dir=CACHE):
    return Path(cache_dir) / (row["sha256"] + ".npy")


def cache(root=ROOT, cache_dir=CACHE, device=None, progress=None):
    from ..v2.features import inventory

    torch.set_num_threads(3)
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    if device not in ("cpu", "cuda") or (device == "cuda" and not torch.cuda.is_available()):
        raise ValueError("Requested training device is unavailable")
    rows = inventory(Path(root))
    print("Validated", len(rows), device, flush=True)
    net = None
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    t = time.monotonic()
    for i, row in enumerate(rows, 1):
        dest = cache_path(row, cache_dir)
        if dest.exists():
            if progress:
                progress("features", i, len(rows))
            continue
        if net is None:
            net = frontend(device)
        with wave.open(str(row["path"]), "rb") as f:
            assert f.getparams()[:3] == (1, 2, 16000)
            audio = (
                np.frombuffer(f.readframes(f.getnframes()), "<i2").astype("f") / 32768
            )
        x = features(audio, net).numpy()
        assert np.isfinite(x).all() and x.shape[1] == DIM
        tmp = dest.with_suffix(".part")
        with tmp.open("wb") as f:
            np.save(f, x)
        tmp.replace(dest)
        if progress:
            progress("features", i, len(rows))
        if i % 5 == 0 or i == 1:
            print(i, len(rows), round(time.monotonic() - t, 1), flush=True)
    print("Finished", len(rows), flush=True)


if __name__ == "__main__":
    cache()
