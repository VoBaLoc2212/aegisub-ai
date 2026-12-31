"""Resolve only configured datasets and verified job artifacts; no client paths."""

from pathlib import Path

from .store import Store
from .manager import PROJECT

BUILTIN_DATASETS = {
    "onset-v1": PROJECT / "outputs" / "onset-v1",
    "expanded": PROJECT / "outputs" / "expanded-v2",
    "pilot": PROJECT / "outputs" / "media-pairing-v2" / "pilot-local",
}
BUILTIN_MODELS = {
    "timing-default": ("timing_v2", PROJECT / "models" / "romaji-v2.pt"),
    "lyrics-default": ("lyrics_ctc", PROJECT / "models" / "romaji-asr.pt"),
    "lyrics-acoustic-original": ("lyrics_acoustic", PROJECT / "outputs" / "lyrics108" / "candidate.pt"),
}
TRAIN_KINDS = {"timing_v2", "lyrics_acoustic", "lyrics_ctc"}


def dataset_path(store, identifier):
    if identifier in BUILTIN_DATASETS:
        path = BUILTIN_DATASETS[identifier]
    else:
        job = store.get(identifier)
        if not job or job["kind"] != "prepare_dataset" or job["status"] != "succeeded":
            raise KeyError("Dataset not available")
        path = store.directory(identifier) / "dataset"
    if not (path / "manifest.json").is_file():
        raise KeyError("Dataset not available")
    return path


def model_path(store, identifier, allowed=None):
    if identifier in BUILTIN_MODELS:
        kind, path = BUILTIN_MODELS[identifier]
    else:
        job = store.get(identifier)
        if not job or job["kind"] != "train" or job["status"] != "succeeded":
            raise KeyError("Model not available")
        kind = job["params"]["kind"]
        path = store.directory(identifier) / "artifacts" / "model.pt"
    if (allowed is not None and kind not in allowed) or not path.is_file():
        raise KeyError("Model not available or incompatible")
    return kind, path


def list_datasets(store):
    result = []
    for key in BUILTIN_DATASETS:
        try:
            dataset_path(store, key)
        except KeyError:
            continue
        result.append({"id": key, "origin": "local", "ready": True})
    for job in store.list(1000, kind="prepare_dataset", status="succeeded"):
        try:
            dataset_path(store, job["id"])
        except KeyError:
            continue
        result.append({"id": job["id"], "origin": "uploaded", "ready": True})
    return result


def list_models(store):
    result = []
    for key, (kind, _) in BUILTIN_MODELS.items():
        try:
            model_path(store, key)
        except KeyError:
            continue
        result.append({"id": key, "kind": kind, "origin": "local"})
    for job in store.list(1000, kind="train", status="succeeded"):
        try:
            kind, _ = model_path(store, job["id"])
        except KeyError:
            continue
        result.append({"id": job["id"], "kind": kind, "origin": "trained"})
    return result
