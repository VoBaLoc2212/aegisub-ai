"""Derive a larger holdout from the paired ASS archive, then cache fresh Whisper segments."""
import argparse
import csv
import json
from pathlib import Path
import random
import shutil
import wave

import numpy as np

from ..checkpoints import save_json
from .features import EXPANDED, inventory
from .network import labels
from .units import latin


def choose(rows, lags, additional=9, seed=73):
    """Use original training groups only. Exclude partial and near-duplicate versions."""
    grams, eligible = {}, []
    if len({str(r["group"]) for r in rows}) != len(rows):
        raise ValueError("Select one recording per group before splitting")
    for r in rows:
        sid = str(r["id"])
        ls = labels(r)
        words = [latin(u["label"]) for line in ls for u in line["units"] if u["kind"] == "text"]
        grams[sid] = set(zip(*(words[i:] for i in range(8))))
        coverage = sum(l["end_cs"] - l["start_cs"] for l in ls)/(100*r["audio_seconds"])
        if (r["split"] == "train" and abs(lags[sid]) <= 40 and len(ls) >= 18
                and len(words) >= 300 and coverage >= .52):
            eligible.append(sid)
    for a, g in grams.items():
        for b, h in grams.items():
            n = min(len(g), len(h))
            if a < b and n and len(g & h)/n > .45:
                for sid in (a, b):
                    if sid in eligible:
                        eligible.remove(sid)
    random.Random(seed).shuffle(eligible)
    if additional < 1 or len(eligible) < additional*2:
        raise ValueError("Insufficient independent eligible recordings")
    return {sid: "validation" if i < additional else "test"
            for i, sid in enumerate(eligible[:additional*2])}


def prepare(source, root, additional=9):
    with (source/"screen.csv").open(encoding="utf-8-sig") as f:
        lags = {r["id"]: int(r["lag_ms"] or 0) for r in csv.DictReader(f)}
    rows = inventory(source)
    plan = choose(rows, lags, additional)
    root.mkdir(exist_ok=False, parents=True)
    manifest = []
    for row in rows:
        sid = str(row["id"])
        split = plan.get(sid, row["split"])
        dest = root / split / row["path"].name
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(row["path"], dest)
        with dest.with_suffix(".labels.jsonl").open("x", encoding="utf-8") as stream:
            for line in labels(row):
                print(json.dumps(dict(line, split=split), ensure_ascii=False), file=stream)
        item = {k: v for k, v in row.items() if k not in ("path", "cache", "manifest_sha256")}
        item.update(split=split, original_split=row["split"], lag_ms=lags[sid],
                    wav=dest.relative_to(root).as_posix())
        manifest.append(item)
    save_json(manifest, root/"manifest.json")


def transcribe(root):
    from ..backend.manager import ComputeLock
    from .automatic import transcriber
    import torch
    with ComputeLock():
        net = transcriber("small", "cuda" if torch.cuda.is_available() else "cpu")
        for row in inventory(root):
            if row["split"] == "train":
                continue
            out = root/"raw"/(str(row["id"]).zfill(3)+".json")
            if out.exists():
                if json.loads(out.read_text(encoding="utf-8"))["sha256"] != row["sha256"]:
                    raise ValueError("Stale ASR cache")
                continue
            with wave.open(str(row["path"]), "rb") as f:
                if f.getparams()[:3] != (1, 2, 16000):
                    raise ValueError("Expected mono 16 kHz PCM16 audio")
                x = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype("f")/32768
            segs, _ = net.transcribe(x, language="ja", task="transcribe", word_timestamps=True,
                                     beam_size=5, temperature=0., condition_on_previous_text=False,
                                     vad_filter=False)
            raw = [dict(text=s.text, start=s.start, end=s.end,
                        words=[w.probability for w in s.words or []],
                        avg_logprob=s.avg_logprob, no_speech_prob=s.no_speech_prob) for s in segs]
            save_json(dict(sha256=row["sha256"], duration=(len(x)+159)//160, segments=raw), out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--source", type=Path, default=EXPANDED)
    parser.add_argument("--additional", type=int, default=9)
    parser.add_argument("--transcribe", action="store_true")
    args = parser.parse_args()
    if args.transcribe:
        transcribe(args.root)
    else:
        prepare(args.source, args.root, args.additional)
