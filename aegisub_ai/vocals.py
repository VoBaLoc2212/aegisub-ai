"""Optional vocal separation with the UVR MDX 9482 model."""

import os
import subprocess
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

import numpy as np

NAME = "UVR_MDXNET_9482.onnx"
URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/source-separation-models/"
    + NAME
)
DIGEST = "9d78f8566fa8198065214ab628be1de966a500c57786695aa4b13e2b27a7727d"


def weights():
    path = Path(__file__).resolve().parents[1] / "models" / NAME
    if path.exists():
        if sha256(path.read_bytes()).hexdigest() != DIGEST:
            raise ValueError(
                f"Tệp {path} sai phiên bản hoặc tải dở. Kiểm tra và tải lại."
            )
    else:
        if os.environ.get("HF_HUB_OFFLINE","").lower() in {"1","true","yes","on"}:
            raise ValueError("UVR model is not staged locally; disable vocal separation in offline mode.")
        path.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(URL, timeout=120) as response:
            blob = response.read(30_000_000)
        if sha256(blob).hexdigest() != DIGEST:
            raise ValueError(
                "Không xác minh được mô hình tách giọng. Có thể tắt tách giọng để tiếp tục."
            )
        path.write_bytes(blob)
    return str(path)


def isolate(raw, ff):
    import sherpa_onnx as so

    config = so.OfflineSourceSeparationConfig(
        model=so.OfflineSourceSeparationModelConfig(
            uvr=so.OfflineSourceSeparationUvrModelConfig(model=weights()),
            num_threads=3,
            provider="cpu",
        )
    )
    if not config.validate():
        raise ValueError("Không khởi tạo được mô hình UVR.")
    sp = so.OfflineSourceSeparation(config)
    stereo = raw.reshape(-1, 2).T
    rate = 44100
    n = stereo.shape[1]
    mono = np.empty(n, dtype=np.float32)
    # Keep two seconds of context and discard the padded margins after inference.
    for start in range(0, n, rate * 45):
        end = min(n, start + rate * 45)
        a, b = max(0, start - 2 * rate), min(n, end + 2 * rate)
        chunk = np.ascontiguousarray(stereo[:, a:b])
        if b - a < 3 * rate:
            chunk = np.pad(chunk, ((0, 0), (0, 3 * rate - (b - a))))
        result = sp.process(sample_rate=rate, samples=chunk)
        vocals = result.stems[0].data
        if result.sample_rate != rate or vocals.shape[1] < end - a:
            raise ValueError("Bản tách giọng lệch thời lượng.")
        mono[start:end] = vocals[:, start - a : end - a].mean(axis=0)
    pcm = subprocess.check_output(
        [
            ff,
            "-v",
            "error",
            "-f",
            "f32le",
            "-ar",
            str(rate),
            "-ac",
            "1",
            "-i",
            "pipe:0",
            "-ar",
            "16000",
            "-f",
            "f32le",
            "pipe:1",
        ],
        input=mono.tobytes(),
    )
    return np.frombuffer(pcm, dtype="<f4").copy()
