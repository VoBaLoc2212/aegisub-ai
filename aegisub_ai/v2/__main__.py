"""Command-line interface for the optional supervised aligner."""

import argparse
from pathlib import Path

from .features import EXPANDED, MODEL, PILOT, prepare
from ..recognize import MAX_AUDIO_TRACK


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    build_parser = sub.add_parser("prepare")
    build_parser.add_argument("pairs", type=Path)
    build_parser.add_argument("--output", type=Path, required=True)
    for name in ("cache", "train", "evaluate", "align", "auto"):
        p = sub.add_parser(name)
        if name not in ("align", "auto"):
            p.add_argument("--root", type=Path, default=EXPANDED if name in ("train", "evaluate") else PILOT)
        if name != "cache":
            p.add_argument("--model", type=Path, default=None if name == "train" else MODEL)
        if name == "train":
            p.add_argument("--epochs", type=int, default=16)
            p.add_argument("--seed", type=int, default=73)
            p.add_argument("--source", type=Path, help="Continue from learned weights on the same dataset")
            p.add_argument("--allow-legacy-source", action="store_true", help="Allow matching old manifest without historical label hashes")
        if name == "evaluate":
            p.add_argument(
                "--split", choices=["validation", "test"], default="validation"
            )
            p.add_argument("--dest", type=Path, default=Path("outputs/v2"))
        if name in ("align", "auto"):
            p.add_argument("media", type=Path)
            if name == "align":
                p.add_argument("lyrics", type=Path)
                p.add_argument("--device", choices=["cuda", "cpu"], default="cpu")
                p.add_argument("--no-manual-fusion", action="store_true")
            else:
                p.add_argument(
                    "--size",
                    choices=["base", "small", "medium", "large-v3"],
                    default="small",
                )
                p.add_argument("--device", choices=["cuda", "cpu"], default="cpu")
                p.add_argument("--vocals", action="store_true")
                p.add_argument("--no-onset", action="store_true")
                group=p.add_mutually_exclusive_group()
                group.add_argument("--recover", dest="recover", action="store_true", default=None)
                group.add_argument("--no-recovery", dest="recover", action="store_false")
                p.add_argument("--no-confidence", action="store_true")
                p.add_argument("--no-phrase-end", action="store_true")
                p.add_argument("--no-duration", action="store_true")
                p.add_argument("--no-lyrics-refinement", action="store_true")
            p.add_argument("--track", type=int, choices=range(MAX_AUDIO_TRACK + 1), default=0, metavar="0..100")
            p.add_argument("--tag", choices=["k", "kf", "off"], default="k")
            p.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    if args.cmd == "prepare":
        from .dataset import build

        build(args.pairs, args.output)
    elif args.cmd == "cache":
        prepare(args.root)
    elif args.cmd == "train":
        from .network import train

        train(args.root, args.model, args.epochs, args.seed, source=args.source,
              allow_legacy_source=args.allow_legacy_source)
    elif args.cmd == "evaluate":
        from .evaluate import evaluate

        evaluate(args.root, args.model, args.split, args.dest)
    else:
        from .align import run

        if args.output.suffix.lower() != ".ass" or args.output.exists():
            parser.error("Choose a new .ass output path")
        if args.cmd == "auto":
            from .automatic import run_auto

            result = run_auto(
                args.media,
                track=args.track,
                tag=args.tag,
                checkpoint=args.model,
                size=args.size,
                device=args.device,
                vocals=args.vocals,
                refine=not args.no_lyrics_refinement,
                use_duration=not args.no_duration,
                use_onset=not args.no_onset, recover=args.recover, calibrate=not args.no_confidence,
                use_phrase_end=not args.no_phrase_end,
            )
            print("Segments skipped:", result["skipped"])
            print("Lyrics refinement:", result.get("refinement"))
        else:
            result = run(
                args.media,
                args.lyrics.read_text(encoding="utf-8-sig"),
                args.track,
                args.tag,
                args.model,
                device=args.device, use_manual_fusion=not args.no_manual_fusion,
            )
            print("Manual timing:", result.get("manual_fusion"))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8-sig") as f:
            f.write(result["ass"])
        print("Saved", len(result["lines"]), "lines to", args.output)


if __name__ == "__main__":
    main()
