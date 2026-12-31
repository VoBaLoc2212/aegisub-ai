"""Offline mono foreground separation and paired Small features."""
import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from ..backend.manager import ComputeLock
from ..checkpoints import save_json, sha256
from ..recognize import decode
from ..v2.automatic import transcriber
from ..v2.features import inventory
from ..workspace_guard import PROJECT, inside
from .encoder import cache_path, features, frontend
from .segment_train import CORPUS, DATA, DEST as PREVIOUS, verify

RUN = Path("outputs/singing-v3")
CACHE = RUN / "foreground"


@torch.inference_mode()
def separate(audio, device="cpu"):
    """Soft foreground mask from nonlocal median accompaniment (16 kHz mono)."""
    if audio.ndim != 1 or not np.isfinite(audio).all():
        raise ValueError("Expected finite mono audio")
    if len(audio) < 64000:
        return audio.copy()
    x = torch.as_tensor(audio, device=device, dtype=torch.float32)
    win = torch.hann_window(1024, device=device)
    z = torch.stft(x, 1024, 256, window=win, return_complex=True)
    mag = z.abs().T.contiguous()
    # Compare 64-band envelopes outside a two-second neighborhood.
    keys = F.normalize(mag[:, :512].reshape(len(mag), 64, 8).mean(2).sqrt(), dim=1)
    keys = F.normalize(F.avg_pool1d(keys.T[None], 5, 1, 2)[0].T, dim=1)
    centers = torch.arange(len(keys), device=device)
    anchors = centers[::3]
    masks = []
    for t in centers.split(512):
        similarity = keys[t] @ keys[anchors].T
        similarity.masked_fill_((t[:, None] - anchors).abs() < 125, -2.)
        near = similarity.topk(15).indices
        bg = mag[anchors[near]].median(1).values
        fg = (mag[t] - bg).clamp_min(0)
        masks.append(fg.square() / (fg.square() + (.7 * bg).square() + 1.e-12))
    mask = F.avg_pool2d(torch.cat(masks)[None, None], (5, 3), 1, (2, 1))[0, 0]
    # Preserve quiet consonants and avoid cancelling identical repeated vocals.
    y = torch.istft(z * (.21 + .79 * mask.T), 1024, 256, window=win, length=len(x))
    gain = (x.norm() / y.norm().clamp_min(1.e-7)).clamp(1., 2.)
    return (y * gain).clamp(-1, 1).cpu().numpy()


def raw_segments(audio, whisper):
    segments, _ = whisper.transcribe(audio, language="ja", task="transcribe",
                                    word_timestamps=True, beam_size=5, temperature=0.,
                                    condition_on_previous_text=False, vad_filter=False)
    return [dict(text=s.text, start=float(s.start), end=float(s.end),
                 avg_logprob=float(s.avg_logprob), no_speech_prob=float(s.no_speech_prob),
                 words=[float(w.probability) for w in s.words or [] if w.probability is not None])
            for s in segments]


def stage(split):
    inside(PROJECT, RUN)
    torch.set_num_threads(4)
    rows = inventory(DATA)
    verify(rows, torch.load(PREVIOUS/"ctc.pt", map_location="cpu", weights_only=True))
    rows = [r for r in rows if r["split"] == split]
    if split == "train":
        extra = json.loads((CORPUS/"recognition-only/manifest.json").read_text())
        rows.append(dict(extra, path=extra["wav"]))
    if split == "test" and not (RUN/"locked.json").is_file():
        raise ValueError("Freeze validation settings before processing test")
    CACHE.mkdir(parents=True, exist_ok=True)
    net = frontend("cuda")
    whisper = transcriber("small", "cuda") if split != "train" else None
    for i, r in enumerate(rows, 1):
        path = inside(PROJECT, r["path"])
        if sha256(path) != r["sha256"]:
            raise ValueError("Incorrect source")
        dest = cache_path(r, CACHE)
        raw = RUN/split/(str(r["id"]).zfill(3)+".json")
        if dest.exists() and (not whisper or raw.exists()):
            continue
        audio = separate(decode(path), "cuda")
        if not dest.exists():
            x = features(audio, net).numpy()
            if not np.isfinite(x).all() or x.shape != np.load(cache_path(r), mmap_mode="r").shape:
                raise ValueError("Invalid foreground features")
            with dest.with_suffix(".part").open("wb") as f:
                np.save(f, x)
            dest.with_suffix(".part").replace(dest)
        if whisper and not raw.exists():
            save_json(dict(sha256=r["sha256"], segments=raw_segments(audio, whisper),
                           duration=(len(audio)+159)//160), raw)
        if i % 5 == 0 or whisper:
            print(split, i, len(rows), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("train", "validation", "test"))
    with ComputeLock():
        stage(parser.parse_args().split)
