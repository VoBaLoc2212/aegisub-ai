"""Frozen audio features, indexed in 20 ms frames."""

import hashlib
import json
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

PILOT = Path("outputs/media-pairing-v2/pilot-local")
EXPANDED = Path("outputs/expanded-v2")
CACHE = Path("outputs/v2/base-mel-v1")
MODEL = Path("models/romaji-v2.pt")
WIDTH = 592


@lru_cache(maxsize=1)
def encoder():
    from faster_whisper import WhisperModel

    opts = {"device": "cpu", "compute_type": "int8", "cpu_threads": 4}
    try:
        return WhisperModel("base", local_files_only=True, **opts)
    except (OSError, ValueError):
        return WhisperModel("base", **opts)


def features(audio):
    if not len(audio) or audio.ndim != 1 or not np.isfinite(audio).all():
        raise ValueError("Cần audio mono hợp lệ.")
    model = encoder()
    parts = []
    for pos in range(0, len(audio), 26 * 16000):
        # Each 26 s tile sees two seconds of context on either side.
        chunk = np.zeros(480000, dtype=np.float32)
        start = pos - 32000
        src = audio[max(0, start) : start + len(chunk)]
        i = max(0, -start)
        chunk[i : i + len(src)] = src
        mel = np.ascontiguousarray(model.feature_extractor(chunk)[:, :3000])
        hidden = np.asarray(model.encode(mel))[0]
        x = np.concatenate([hidden, mel.T.reshape(1500, 2, 80).mean(axis=1)], axis=1)
        parts.append(x[100:1400].copy())
    return np.concatenate(parts)[: (len(audio) + 319) // 320]


def inventory(root):
    manifest_bytes = (root / "manifest.json").read_bytes()
    rows = json.loads(manifest_bytes.decode("utf-8-sig"))
    manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest()
    groups = {}
    seen = set()
    for r in rows:
        split = r["split"]
        if (
            split not in ("train", "validation", "test")
            or groups.setdefault(r["group"], split) != split
        ):
            raise ValueError("Invalid split or group leakage")
        path = (root / r["wav"].replace(chr(92), "/")).resolve()
        if not path.is_relative_to(root.resolve()) or path.suffix.lower() != ".wav":
            raise ValueError("Invalid WAV path")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != r["sha256"] or digest in seen:
            raise ValueError(f"Duplicate or changed WAV {path.name}")
        seen.add(digest)
        r["manifest_sha256"] = manifest_sha256
        r["path"] = path
        r["cache"] = CACHE / (digest + ".npy")
    return rows


def prepare(root=PILOT, progress=None):
    rows = inventory(root)
    CACHE.mkdir(parents=True, exist_ok=True)
    for n, r in enumerate(rows, 1):
        dest = r["cache"]
        if not dest.exists():
            with wave.open(str(r["path"]), "rb") as f:
                if f.getparams()[:3] != (1, 2, 16000):
                    raise ValueError("Expected 16 kHz mono PCM16")
                audio = (
                    np.frombuffer(f.readframes(f.getnframes()), "<i2").astype("f")
                    / 32768
                )
            x = features(audio)
            tmp = dest.with_suffix(".part")
            with tmp.open("wb") as f:
                np.save(f, x.astype("float16"))
            tmp.replace(dest)
        print("Cached", n, "/", len(rows), r["split"], r["id"], flush=True)
        if progress:
            progress("features", n, len(rows))
    return rows


if __name__ == "__main__":
    prepare()
