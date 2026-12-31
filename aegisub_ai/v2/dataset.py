"""Create a new private manifest from a CSV of paired ASS and media files."""

import csv
import hashlib
import json
import re
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from ..ass import read_ass, read_time
from ..recognize import decode

KARAOKE = re.compile(r"\{\\(?:k[fo]?|K)(\d+)\}([^{}]*)")


def parse_ass(path, style):
    lines = []
    for row in read_ass(path, style).splitlines():
        fields = row.split(":", 1)[1].split(",", 9)
        start, end = map(read_time, fields[1:3])
        body = fields[-1].strip()
        matches = list(KARAOKE.finditer(body))
        if not matches or "".join(m[0] for m in matches) != body:
            raise ValueError(
                f"Expected clean karaoke tags in {path.name} at {fields[1]}"
            )
        cursor = start
        units = []
        for m in matches:
            d = int(m[1])
            label = m[2].strip()
            if (not d and label) or "\\" in label:
                raise ValueError("Review zero-duration text or embedded ASS commands")
            kind = "text" if label else ("gap" if d else "zero")
            units.append(
                {"start_cs": cursor, "end_cs": cursor + d, "kind": kind, "label": label}
            )
            cursor += d
        if cursor != end or not any(u["kind"] == "text" for u in units):
            raise ValueError(
                f"Duration mismatch or missing text in {path.name} at {fields[1]}"
            )
        lines.append({"start_cs": start, "end_cs": end, "units": units})
    return sorted(lines, key=lambda line: line["start_cs"])


def build(csv_path, output):
    if output.exists():
        raise ValueError("Choose a fresh dataset directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    records = []
    groups = {}
    seen = set()
    with (
        TemporaryDirectory(dir=output.parent) as tmp,
        csv_path.open(encoding="utf-8-sig", newline="") as f,
    ):
        root = Path(tmp) / "data"
        for number, r in enumerate(csv.DictReader(f), 1):
            group = r["group"].strip()
            split = r["split"].strip()
            if (
                not group
                or split not in ("train", "validation", "test")
                or groups.setdefault(group, split) != split
            ):
                raise ValueError("Invalid split or group leakage")
            path = root / split / f"{number:03d}.wav"
            path.parent.mkdir(parents=True, exist_ok=True)
            lines = parse_ass(csv_path.parent / r["ass"], r.get("style") or "Lyrics")
            audio = decode(csv_path.parent / r["media"], int(r.get("track") or 0))
            if lines[-1]["end_cs"] * 160 > len(audio) or len(audio) < 163840:
                raise ValueError("Media too short or wrong timeline")
            with wave.open(str(path), "wb") as wav:
                wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                wav.writeframes(
                    np.clip(np.rint(audio * 32768), -32768, 32767)
                    .astype("<i2")
                    .tobytes()
                )
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest in seen:
                raise ValueError("Duplicate audio")
            seen.add(digest)
            with path.with_suffix(".labels.jsonl").open("w", encoding="utf-8") as dest:
                for line in lines:
                    line.update(song_id=str(number), group=group, split=split)
                    print(json.dumps(line, ensure_ascii=False), file=dest)
            records.append(
                {
                    "id": str(number),
                    "group": group,
                    "split": split,
                    "wav": path.relative_to(root).as_posix(),
                    "sha256": digest,
                    "audio_seconds": len(audio) / 16000,
                }
            )
        if not {"train", "validation"}.issubset(groups.values()):
            raise ValueError("Provide separate train and validation songs")
        (root / "manifest.json").write_text(
            json.dumps(records, indent=2), encoding="utf-8"
        )
        root.rename(output)
    print("Prepared", len(records), "songs in", output)
