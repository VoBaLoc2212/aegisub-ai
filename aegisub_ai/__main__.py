"""Batch-friendly command line interface."""

import argparse
import json
from pathlib import Path

from .batch import audit
from .learn import evaluate, train
from .pipeline import export_project, resolve_model
from .recognize import MAX_AUDIO_TRACK, recognize


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def paired(folder):
    paths = sorted(folder.glob("*.words.json"))
    if not paths:
        raise ValueError("Thư mục cần các cặp ten.words.json và ten.ass.")
    return [
        (
            p.name,
            load(p),
            p.with_name(p.name[:-11] + ".ass").read_text(encoding="utf-8-sig"),
        )
        for p in paths
    ]


def main():
    parser = argparse.ArgumentParser(prog="python -m aegisub_ai")
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("train", "eval", "time", "reflow"):
        a = sub.add_parser(action)
        a.add_argument("source", type=Path)
        if action != "eval":
            a.add_argument("-o", "--out", type=Path, required=True)
        if action != "train":
            a.add_argument("--profile", type=Path)
        if action in ("time", "reflow"):
            a.add_argument("--tag", choices=["k", "kf", "off"], default="kf")
            a.add_argument("--gap", type=int, default=65, help="centiseconds")
            a.add_argument("--chars", type=int, default=44)
        if action == "time":
            a.add_argument("--language", default="vi")
            a.add_argument(
                "--model",
                default="small",
                help="Whisper model name or CTranslate2 folder",
            )
            a.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
            a.add_argument("--track", type=int, choices=range(MAX_AUDIO_TRACK + 1), default=0, metavar="0..100")
            a.add_argument("--vocals", action="store_true")
            a.add_argument("--prompt", default="")
    check = sub.add_parser("audit", help="Validate pairs without loading ASR")
    check.add_argument("source", type=Path)
    check.add_argument("--style", default="")
    args = parser.parse_args()
    if args.action == "audit":
        result = audit(args.source, args.style)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(0 if result["ready"] and not result["issues"] else 1)
    if args.action != "eval":
        out = args.out
        if out.exists():
            parser.error(f"Tệp đã tồn tại: {out}")
        out.parent.mkdir(parents=True, exist_ok=True)
    if args.action == "train":
        model = train(paired(args.source))
        out.write_text(json.dumps(model, indent=2), encoding="utf-8")
        print(model["stats"])
        return
    model = load(args.profile) if args.profile else None
    if args.action == "eval":
        print(evaluate(paired(args.source), model))
        return
    if args.action == "time":
        raw = out.with_suffix(".words.json")
        if raw.exists() or raw == out:
            parser.error(f"Đổi tên đầu ra để giữ tệp {raw}")
        data = recognize(
            args.source,
            resolve_model(args.model),
            args.language,
            args.device,
            args.track,
            args.prompt,
            args.vocals,
        )
        raw.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        data = load(args.source)
    project = export_project(data, model, args.gap, args.chars, args.tag)
    lines = project["lines"]
    out.write_text(project["ass"], encoding="utf-8-sig")
    print(f"{len(lines)} câu, {sum(x['review'] for x in lines)} dòng CHECK → {out}")


if __name__ == "__main__":
    main()
