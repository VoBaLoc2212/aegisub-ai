"""Command-line and interactive entry point for local batch training."""

import argparse
from pathlib import Path

from aegisub_ai.batch import run
from aegisub_ai.pipeline import resolve_model

ROOT = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", type=Path, default=ROOT / "dataset")
    p.add_argument("--output", type=Path, default=ROOT / "outputs")
    p.add_argument("--language", default="vi")
    p.add_argument("--style", default="")
    p.add_argument("--model", default="small")
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    p.add_argument("--track", type=int, default=0)
    p.add_argument("--vocals", action="store_true")
    p.add_argument("--interactive", action="store_true")
    a = p.parse_args()
    if a.interactive:
        print("Auto Subtitle Timing · Học từ audio gốc và ASS thủ công")
        print(
            "Đặt các cặp cùng tên trong dataset/train. Có thể để bài kiểm tra trong dataset/test."
        )
        a.language = (
            input("Mã ngôn ngữ (vi, ja, en, ko, zh, auto) [vi]: ").strip().lower()
            or "vi"
        )
        a.style = input("Tên Style lời hát (Enter để dùng mọi dòng Dialogue): ").strip()
        a.vocals = (
            input("Tách giọng bằng UVR trước khi học? (y/N): ").strip().lower() == "y"
        )
    config = {
        "size": resolve_model(a.model),
        "language": a.language,
        "device": a.device,
        "track": a.track,
        "vocals": a.vocals,
    }
    try:
        run(a.dataset, a.output, config, a.style)
    except (ValueError, OSError, RuntimeError) as exc:
        print("Không hoàn tất:", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
