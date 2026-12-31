"""Validate and prepare a user-supplied ZIP without extracting unsafe paths."""

import csv
import re
import shutil
import stat
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath

from ..batch import MEDIA

MAX_FILES = 4000
MAX_UNPACKED = 8 * 1024**3
MAX_PAIRS = 500


def safe_relative(name):
    if not name or "\\" in name or name.startswith("/") or re.search(r"[<>:\"|?*\x00-\x1f]", name):
        raise ValueError("Unsafe ZIP or manifest path")
    parts = name.rstrip("/").split("/")
    if any(
        not p or p in (".", "..") or p.endswith((" ", "."))
        or PureWindowsPath(p).is_reserved() for p in parts
    ):
        raise ValueError("Unsafe ZIP or manifest path")
    return Path(*parts)


def unpack_dataset(archive, dest):
    dest.mkdir(exist_ok=False)
    seen = set()
    total = 0
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        if len(members) > MAX_FILES:
            raise ValueError("Too many ZIP members")
        for member in members:
            rel = safe_relative(member.filename)
            key = rel.as_posix().casefold()
            if key in seen:
                raise ValueError("Duplicate ZIP path")
            seen.add(key)
            if stat.S_ISLNK(member.external_attr >> 16):
                raise ValueError("Symbolic links are not allowed")
            if member.is_dir():
                (dest / rel).mkdir(parents=True, exist_ok=True)
                continue
            total += member.file_size
            if total > MAX_UNPACKED:
                raise ValueError("ZIP expands beyond the configured size limit")
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(member) as source, target.open("xb") as output:
                copied = 0
                while 1:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    copied += len(chunk)
                    if copied > member.file_size:
                        raise ValueError("ZIP member size mismatch")
                    output.write(chunk)
            if copied != member.file_size:
                raise ValueError("ZIP member size mismatch")
    manifest = dest / "pairs.csv"
    if not manifest.is_file():
        raise ValueError("ZIP must contain pairs.csv at its root")
    with manifest.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not {"group", "split", "media", "ass"}.issubset(reader.fieldnames):
            raise ValueError("pairs.csv requires group, split, media and ass columns")
        count = 0
        for row in reader:
            count += 1
            if count > MAX_PAIRS:
                raise ValueError("Too many training pairs")
            for key in ("media", "ass"):
                path = dest / safe_relative(row[key])
                if not path.is_file() or not path.resolve().is_relative_to(dest.resolve()):
                    raise ValueError("Manifest references a missing or untrusted file")
                ext = path.suffix.lower().lstrip(".")
                if (key == "media" and ext not in MEDIA) or (key == "ass" and ext != "ass"):
                    raise ValueError("Unsupported media or subtitle format")
            if not row["group"].strip() or row["split"] not in {"train", "validation", "test"}:
                raise ValueError("Invalid dataset group or split")
            if int(row.get("track") or 0) < 0:
                raise ValueError("Invalid audio track")
    if not count:
        raise ValueError("Empty pairs.csv")
    return manifest


def prepare(archive, job_dir):
    from ..v2.dataset import build

    extracted = job_dir / "extracted"
    try:
        manifest = unpack_dataset(archive, extracted)
        build(manifest, job_dir / "dataset")
    finally:
        if extracted.exists():
            shutil.rmtree(extracted)
