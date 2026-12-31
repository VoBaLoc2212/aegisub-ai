"""Job subprocess entry point. AI libraries are imported only for the chosen job."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import threading
import time
from collections import Counter
from pathlib import Path

from .catalog import dataset_path, model_path
from .store import Store, atomic_json


def status(job_dir, stage, percent, detail=None):
    atomic_json(job_dir / "progress.json", {"stage": stage, "percent": percent, "detail": detail})


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def artifact(path, media_type):
    return {"name": path.name, "size_bytes": path.stat().st_size, "media_type": media_type}


def watch_parent():
    """Prevent a crashed API process from leaving an indefinitely running AI job."""
    parent = int(os.environ.get("AEGISUB_BACKEND_PARENT_PID", "0"))
    if not parent:
        return
    if os.name == "nt":
        import ctypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        handle = kernel.OpenProcess(0x00100000, False, parent)
        if not handle:
            os._exit(2)
        if kernel.WaitForSingleObject(handle, 0xffffffff) == 0:
            os._exit(2)
    else:
        while os.getppid() == parent:
            time.sleep(1)
        os._exit(2)


def normalize_lyrics(text, fmt, *, return_review=False):
    """Preserve the user's phrase boundaries and explicit Romaji unit separators."""
    if fmt not in {"auto", "romaji", "japanese"}:
        raise ValueError("Invalid lyrics format")
    if not text.strip():
        raise ValueError("Lyrics are empty")
    out = []
    uncertain = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        prefix = ""
        if "-->" in line:
            fields = line.split(maxsplit=3)
            if len(fields) != 4 or fields[1] != "-->":
                raise ValueError("Invalid anchored lyric line")
            prefix, line = " ".join(fields[:3]) + " ", fields[3]
        flag = False
        japanese = re.search("[\u3040-\u30ff\u3400-\u9fff]", line)
        if fmt == "japanese" or (fmt == "auto" and japanese):
            from ..v2.japanese import phrases
            rows, flag = phrases(line, limit=10000)
            units = [unit for row in rows for unit in row]
            if not units:
                raise ValueError("A Japanese lyric line has no readable units")
            line = "|".join(units)
        out.append(prefix + line)
        uncertain.append(bool(flag))
    normalized = "\n".join(out)
    return (normalized, uncertain) if return_review else normalized


def generate_subtitles(job_dir, params, store):
    from ..pipeline import export_project, resolve_model

    artifacts = job_dir / "artifacts"
    media = job_dir / "inputs" / params["media_file"]
    mode = params["mode"]
    tag = params["tag"]
    karaoke_enabled = params.get("karaoke", tag != "off")
    checkpoints = {}
    status(job_dir, "recognition_or_alignment", 10, mode)
    if mode == "multilingual":
        from ..recognize import recognize

        data = recognize(
            media, resolve_model(params["size"]), params["language"],
            params["device"], params["track"], "", params["vocals"]
        )
        result = export_project(data, tag="off")
        result["duration"] = data["duration"]
    else:
        _, timing = model_path(store, params["timing_model"], {"timing_v2"})
        checkpoints["timing"] = {"id": params["timing_model"], "sha256": digest(timing)}
        if mode == "align_romaji":
            from ..v2.align import run

            lyrics, uncertain = normalize_lyrics(
                (job_dir / "inputs" / "lyrics.txt").read_text(encoding="utf-8"),
                params["lyrics_format"], return_review=True,
            )
            result = run(media, lyrics, track=params["track"], tag="off", checkpoint=timing,
                         device=params.get("device", "cpu"), use_manual_fusion=params.get("manual_fusion", True))
            if result.get("manual_fusion", {}).get("status") == "applied":
                info = result["manual_fusion"]
                checkpoints["manual_fusion"] = {"id": info["version"], **info}
            from ..v2.review import UNCERTAIN_READING, mark, reasons
            for line, flag in zip(result["lines"], uncertain, strict=True):
                if flag:
                    mark(line, reasons(line) | {UNCERTAIN_READING})
        else:
            from ..v2.automatic import run_auto

            refine = params["refine"] and params["size"] == "small" and not params["vocals"]
            lyric_model = None
            if refine:
                try:
                    _, lyric_model = model_path(store, params["lyrics_model"], {"lyrics_ctc"})
                    checkpoints["lyrics"] = {"id": params["lyrics_model"], "sha256": digest(lyric_model)}
                except KeyError:
                    if params["lyrics_model"] != "lyrics-default":
                        raise
                    refine = False
            result = run_auto(
                media, track=params["track"], tag="off", checkpoint=timing,
                size=params["size"], device=params["device"], vocals=params["vocals"],
                refine=refine, lyrics_checkpoint=lyric_model,
                recover=params.get("recover"), calibrate=params.get("calibrate",True),
                use_phrase_end=params.get("phrase_end",True),
            )
            if result.get("onset_model", {}).get("status") == "applied":
                checkpoints["onset"] = {"id": "onset-default", **result["onset_model"]}
            if result.get("duration_model", {}).get("status") == "applied":
                checkpoints["duration"] = {"id": "duration-default", **result["duration_model"]}
            for key in ("vad","recovery","phrase_end","confidence_model"):
                if result.get(key,{}).get("status")=="applied" and result[key].get("sha256"):
                    checkpoints[key]={"id":key+"-default","sha256":result[key]["sha256"]}
            if result.get("refinement", {}).get("status") != "applied":
                checkpoints.pop("lyrics", None)
        data = {
            "format": "aegisub-words-1",
            "duration": result["duration"],
            "words": [w for line in result["lines"] for w in line["words"]],
            "source": mode,
            "language": "ja",
        }
        if result.get("confidence_model",{}).get("status")=="applied":
            data["line_confidence"]=[{"start":l["start"],"end":l["end"],"confidence":l["confidence"],
                                      "review_reasons":l.get("review_reasons",[]),"recovered":bool(l.get("recovered"))}
                                     for l in result["lines"]]
        for key in ("transcript", "skipped", "refinement", "duration_model", "onset_model", "vad", "recovery", "phrase_end", "confidence_model", "manual_fusion"):
            if key in result:
                data[key] = result[key]
    return write_subtitles(job_dir, params, result, data, checkpoints)


def write_subtitles(job_dir, params, result, data, checkpoints):
    from ..subtitle_export import variants
    artifacts = job_dir / "artifacts"
    mode, tag = params["mode"], params["tag"]
    karaoke_enabled = params.get("karaoke", tag != "off")
    status(job_dir, "exporting", 90)
    outputs = []
    files, export_info = variants(result["lines"], karaoke=karaoke_enabled, tag=tag)
    for name, ass in files.items():
        path = artifacts / name
        path.write_text(ass, encoding="utf-8-sig")
        outputs.append(artifact(path, "text/plain"))
    path = artifacts / "lyrics.txt"
    path.write_text("\n".join(line["text"] for line in result["lines"]), encoding="utf-8")
    outputs.append(artifact(path, "text/plain"))
    path = artifacts / "words.json"
    atomic_json(path, data)
    outputs.append(artifact(path, "application/json"))
    path = artifacts / "result.json"
    atomic_json(path, {**{k: v for k, v in result.items() if k != "ass"}, "checkpoints": checkpoints, "export": export_info})
    outputs.append(artifact(path, "application/json"))
    return {
        "mode": mode, "lines": len(result["lines"]),
        "units": len(data["words"]), "duration_cs": result["duration"],
        "check_lines": sum(bool(line["review"]) for line in result["lines"]),
        "refinement": result.get("refinement"),
        "vad": result.get("vad"), "recovery": result.get("recovery"),
        "confidence_model": result.get("confidence_model"),
        "phrase_end": result.get("phrase_end"),
        "manual_fusion": result.get("manual_fusion"),
        "checkpoints": checkpoints,
        "export": export_info,
        "artifacts": outputs,
    }


def retry_checks(job_dir, params, store):
    from .check_retry import generate_candidates
    comparison = generate_candidates(store, job_dir, params, lambda *args: status(job_dir, *args))
    path = job_dir / "artifacts" / "retry.json"
    atomic_json(path, comparison)
    available = sum(c["candidate"] is not None for c in comparison["candidates"])
    return {"source_job_id": comparison["source_job_id"], "strategy": comparison["strategy"],
            "requested": len(comparison["candidates"]), "available": available,
            "artifacts": [artifact(path, "application/json")]}


def apply_retry(job_dir, params, store):
    from .check_retry import apply_candidates, base_result, read_artifact
    source = store.get(params["source_job_id"])
    retry = store.get(params["retry_job_id"])
    if not source or not retry or retry["kind"] != "retry_check":
        raise ValueError("Retry source unavailable")
    if digest(store.directory(source["id"]) / "artifacts" / "result.json") != params["source_sha256"]:
        raise ValueError("Original timing snapshot changed")
    if digest(store.directory(retry["id"]) / "artifacts" / "retry.json") != params["retry_sha256"]:
        raise ValueError("Comparison snapshot changed")
    comparison = read_artifact(store, retry, "retry.json")
    if comparison["source_job_id"] != source["id"] or comparison["source_sha256"] != params["source_sha256"]:
        raise ValueError("Comparison source mismatch")
    original = base_result(store, source)
    result = apply_candidates(original, comparison, params["indices"])
    result["retry_revision"]["retry_job_id"] = retry["id"]
    data = {"format": "aegisub-words-1", "duration": result["duration"], "source": params["mode"],
            "language": "ja", "words": [w for line in result["lines"] for w in line["words"]],
            "retry_revision": result["retry_revision"]}
    for key in ("transcript", "skipped", "refinement", "duration_model", "onset_model", "vad", "recovery", "phrase_end", "confidence_model", "manual_fusion"):
        if key in result:
            data[key] = result[key]
    confidence = [{"start": l["start"], "end": l["end"], "confidence": l["confidence"],
                   "review_reasons": l.get("review_reasons", []), "recovered": bool(l.get("recovered"))}
                  for l in result["lines"] if "confidence" in l]
    if confidence:
        data["line_confidence"] = confidence
    return write_subtitles(job_dir, params, result, data, result.get("checkpoints", {}))


def train(job_dir, params, store):
    root = dataset_path(store, params["dataset"])
    out = job_dir / "artifacts" / "model.pt"
    history = job_dir / "artifacts" / "history.json"
    epoch_count = params["epochs"]
    kind = params["kind"]
    source_info = None

    def on_progress(stage, current, total):
        base, span = (10, 25) if stage == "features" else (35, 50)
        status(job_dir, stage, min(85, base + round(span * current / max(1, total))),
               f"{current}/{total}")

    status(job_dir, "validating_dataset", 5)
    import torch
    if params["device"] == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA PyTorch is unavailable; restart backend with CUDA runtime or select cpu")
    def verify_source(source):
        from ..checkpoints import check_source, provenance
        from ..v2.features import inventory
        rows = inventory(root)
        meta = torch.load(source, map_location="cpu", weights_only=True)
        check_source(meta, rows, provenance(rows), allow_legacy=params.get("allow_legacy_source", False))

    if kind == "timing_v2":
        from ..v2.features import prepare
        from ..v2.network import fit
        from ..v2.evaluate import evaluate

        source = None
        if params.get("source_model"):
            _, source = model_path(store, params["source_model"], {"timing_v2"})
            source_info = {"id": params["source_model"], "sha256": digest(source)}
            verify_source(source)
        rows = prepare(root, progress=on_progress)
        fit(rows, out, epoch_count, params["seed"], device=params["device"],
            progress=on_progress, history_path=history, source=source,
            allow_legacy_source=params.get("allow_legacy_source", False))
        reports = []
        if params["evaluate"]:
            for split in ("validation", "test"):
                if any(r["split"] == split for r in rows):
                    status(job_dir, f"evaluating_{split}", 90)
                    report = evaluate(root, out, split, dest=job_dir / "evaluation")
                    path = job_dir / "artifacts" / f"{split}-metrics.json"
                    atomic_json(path, report)
                    reports.append(artifact(path, "application/json"))
    else:
        from ..lyrics.encoder import cache, CACHE

        if kind == "lyrics_ctc":
            _, source = model_path(store, params["source_model"], {"lyrics_acoustic", "lyrics_ctc"})
            source_info = {"id": params["source_model"], "sha256": digest(source)}
            verify_source(source)
        cache(root, CACHE, params["device"], progress=on_progress)
        if kind == "lyrics_acoustic":
            from ..lyrics.train import train as fit_acoustic

            fit_acoustic(
                epoch_count, params["seed"], root=root, dest=out, cache_dir=CACHE,
                device=params["device"], progress=on_progress, history_path=history,
            )
        else:
            from ..lyrics.sequence_train import train as fit_sequence

            fit_sequence(
                epoch_count, root=root, dest=out, cache_dir=CACHE, source=source,
                device=params["device"], seed=params["seed"], progress=on_progress,
                history_path=history, allow_legacy_source=params.get("allow_legacy_source", False),
            )
        reports = []
    return {"model_kind": kind, "dataset": params["dataset"],
            "dataset_sha256": digest(root / "manifest.json"),
            "model_sha256": digest(out), "source_checkpoint": source_info,
            "artifacts": [artifact(out, "application/octet-stream"),
                          artifact(history, "application/json"), *reports]}


def dataset(job_dir):
    from .dataset_upload import prepare

    status(job_dir, "preparing_dataset", 10)
    prepare(job_dir / "inputs" / "dataset.zip", job_dir)
    manifest = json.loads((job_dir / "dataset" / "manifest.json").read_text(encoding="utf-8"))
    counts = dict(Counter(r["split"] for r in manifest))
    return {"songs": len(manifest), "splits": counts, "artifacts": []}


def execute(path):
    job_dir = Path(path).resolve()
    store = Store(job_dir.parent.parent)
    config = json.loads((job_dir / "config.json").read_text(encoding="utf-8"))
    if config["id"] != job_dir.name:
        raise ValueError("Invalid job configuration")
    status(job_dir, "starting", 1)
    if config["kind"] == "retry_check":
        result = retry_checks(job_dir, config["params"], store)
    elif config["kind"] == "subtitles" and config["params"].get("operation") == "apply_retry":
        result = apply_retry(job_dir, config["params"], store)
    elif config["kind"] in ("subtitles", "karaoke"):
        result = generate_subtitles(job_dir, config["params"], store)
    elif config["kind"] == "train":
        result = train(job_dir, config["params"], store)
    elif config["kind"] == "prepare_dataset":
        result = dataset(job_dir)
    else:
        raise ValueError("Unsupported job type")
    status(job_dir, "complete", 100)
    atomic_json(job_dir / "result_manifest.json", result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job_dir", type=Path)
    args = p.parse_args()
    threading.Thread(target=watch_parent, daemon=True).start()
    execute(args.job_dir)


if __name__ == "__main__":
    main()
