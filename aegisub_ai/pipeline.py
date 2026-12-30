"""Shared application operations used by the interactive UI and CLI."""

from pathlib import Path

from .ass import render, timestamp
from .timing import group

MODELS = Path(__file__).resolve().parents[1] / "models"


def resolve_model(name):
    local = MODELS / name
    return str(local) if local.is_dir() else name


def export_project(data, model=None, gap=65, chars=44, tag="kf"):
    lines = group(data, model, gap, chars)
    for line in lines:
        line["label"] = timestamp(line["start"]) + "  –  " + timestamp(line["end"])
    return {"ass": render(lines, tag), "lines": lines}
