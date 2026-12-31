"""Immutable, bounded CHECK retries and opt-in subtitle revisions.

Retry inference only receives the selected PCM windows. The original job and
all untouched lines remain immutable; apply creates a separate exportable job.
"""
import copy
import json

from ..ass import timestamp
from ..v2.review import LOW_ONSET, UNIT_DURATION, mark, reasons
from .store import is_job_id

MAX_RETRY_LINES = 1000
MARGIN_CS = 100
MAX_WINDOW_CS = 6000
RETRY_CHANGED = "RETRY_CHANGED_LYRICS"
RETRY_UNCERTAIN = "RETRY_UNCALIBRATED"


def read_artifact(store, job, name):
    if job["status"] != "succeeded":
        raise ValueError("Job is not complete")
    meta = store.metadata(job)
    if not meta.get("result") or not any(a["name"] == name for a in meta["result"]["artifacts"]):
        raise ValueError("Saved artifact is unavailable")
    path = store.directory(job["id"]) / "artifacts" / name
    return json.loads(path.read_text(encoding="utf-8"))


def base_result(store, job):
    if job["kind"] not in ("subtitles", "karaoke") or job["params"].get("mode") not in ("align_romaji", "auto_romaji"):
        raise ValueError("CHECK retry supports completed Romaji timing projects")
    result = read_artifact(store, job, "result.json")
    if not isinstance(result.get("lines"), list) or not result["lines"]:
        raise ValueError("No saved timing lines")
    return result


def selected_checks(result, indices):
    allowed = {i for i, line in enumerate(result["lines"]) if line.get("review") is True}
    picked = sorted(allowed) if indices is None else indices
    if not picked or len(picked) > MAX_RETRY_LINES or len(set(picked)) != len(picked):
        raise ValueError("Select 1–1000 distinct CHECK lines")
    if any(type(i) is not int or i not in allowed for i in picked):
        raise ValueError("Only CHECK lines can be regenerated")
    return sorted(picked)


def media_source(store, job):
    root_id = job["params"].get("media_source_id", job["id"])
    if not is_job_id(root_id):
        raise ValueError("Invalid media source")
    root = store.get(root_id)
    if not root or root["kind"] not in ("subtitles", "karaoke") or root["status"] != "succeeded":
        raise ValueError("Original media job unavailable")
    name = root["params"]["media_file"]
    base = (store.directory(root_id) / "inputs").resolve()
    media = (base / name).resolve()
    if media.parent != base or not media.is_file() or not name.startswith("media."):
        raise ValueError("Original media is unavailable")
    if root["params"].get("media_size_bytes") and media.stat().st_size != root["params"]["media_size_bytes"]:
        raise ValueError("Original media size changed")
    return root_id, media


def bounds(lines, index, duration):
    """Allocate at most half of each adjacent gap; windows can never overlap."""
    line = lines[index]
    a, b = line["start"], line["end"]
    left = max(0, a - MARGIN_CS)
    right = min(duration, b + MARGIN_CS)
    if index:
        previous = lines[index-1]["end"]
        if previous > a:
            raise ValueError("Original line overlaps previous line")
        left = max(left, (previous + a + 1) // 2)
    if index + 1 < len(lines):
        following = lines[index+1]["start"]
        if following < b:
            raise ValueError("Original line overlaps next line")
        right = min(right, (b + following) // 2)
    if not (0 <= left <= a < b <= right <= duration and 8 <= right-left <= MAX_WINDOW_CS):
        raise ValueError("Line window is outside valid media bounds or too long")
    return left, right


def offset_line(line, index, left, right):
    """Translate local candidate to the source clock, validate word invariants."""
    out = copy.deepcopy(line)
    previous = left
    for word in out["words"]:
        word["start"] += left
        word["end"] += left
        word["segment"] = index
        if not previous <= word["start"] < word["end"] <= right:
            raise ValueError("Candidate timing is out of bounds")
        previous = word["end"]
    if not out["words"]:
        raise ValueError("Candidate contains no timed units")
    out["start"] += left
    out["end"] += left
    if not left <= out["start"] <= out["words"][0]["start"] <= out["words"][-1]["end"] <= out["end"] <= right:
        raise ValueError("Candidate line is out of bounds")
    out["label"] = f"{timestamp(out['start'])}  –  {timestamp(out['end'])}"
    out.pop("confidence", None)
    return out


def merge_recognition(lines):
    """One candidate slot per selected line, even if local ASR splits the phrase."""
    if not lines:
        raise ValueError("No reliable local recognition")
    out = copy.deepcopy(lines[0])
    out["words"] = []
    codes = set()
    for i, line in enumerate(lines):
        words = copy.deepcopy(line["words"])
        if i and words and not words[0]["text"].startswith(" "):
            words[0]["text"] = " " + words[0]["text"]
        out["words"].extend(words)
        codes |= reasons(line)
    out["end"] = lines[-1]["end"]
    out["text"] = "".join(w["text"] for w in out["words"])
    out.pop("source_index", None)
    mark(out, codes)
    return out


def finalize_candidate(old, candidate, strategy, index, left, right):
    new = offset_line(candidate, index, left, right)
    codes = reasons(new)
    if strategy == "realign":
        # A timing retry cannot resolve ASR/reading/recovery concerns.
        codes |= reasons(old) - {LOW_ONSET, UNIT_DURATION}
        new["text"] = old["text"]
        if "source_index" in old:
            new["source_index"] = old["source_index"]
    else:
        # Local decoding has no validated full-song confidence calibration.
        # Changed text and otherwise unverified recognition remain CHECK.
        codes.add(RETRY_UNCERTAIN)
        if new["text"] != old["text"]:
            codes.add(RETRY_CHANGED)
    if old.get("recovered"):
        new["recovered"] = True
    mark(new, codes)
    return new


def generate_candidates(store, job_dir, params, progress):
    import numpy as np
    import torch
    from ..recognize import decode
    from ..v2.align import project
    from ..v2.automatic import automatic_project, transcriber
    from ..v2.features import features
    from ..v2.network import load_model, predict
    from .catalog import model_path
    from .worker import digest

    source = store.get(params["source_job_id"])
    result = base_result(store, source)
    indices = selected_checks(result, params["indices"])
    if params.get("temporary_video"):
        from .store import VIDEO_FILES
        if params["media_file"] not in VIDEO_FILES:
            raise ValueError("Invalid video input")
        media = job_dir / "inputs" / params["media_file"]
        if digest(media) != source["params"]["media_sha256"]:
            raise ValueError("Retry video changed")
    else:
        _, media = media_source(store, source)
    if digest(store.directory(source["id"]) / "artifacts" / "result.json") != params["source_sha256"]:
        raise ValueError("Original timing snapshot changed")
    strategy = params["strategy"]
    _, checkpoint = model_path(store, source["params"]["timing_model"], {"timing_v2"})
    torch.set_num_threads(4)
    model, _ = load_model(checkpoint)
    # Decode the exact original audio stream once, preserving the full-job
    # first_pts clock. No full-song AI inference or vocal separation is run.
    audio = decode(media, source["params"]["track"])
    duration = min(result["duration"], (len(audio)+159)//160)
    whisper = transcriber(source["params"]["size"], source["params"]["device"]) if strategy == "recognize" else None
    candidates = []
    for n, index in enumerate(indices):
        progress("retrying_checks", 10+round(80*n/len(indices)), f"{n+1}/{len(indices)}")
        old = result["lines"][index]
        item = {"index": index, "original": old, "candidate": None}
        try:
            left, right = bounds(result["lines"], index, duration)
            item["window"] = [left, right]
            clip = audio[left*160:right*160]
            if not len(clip) or float(np.max(np.abs(clip))) < 1e-5:
                raise ValueError("Selected audio is silent")
            scores = predict(model, features(clip))
            clip_duration = (len(clip)+159)//160
            if whisper is None:
                words = old.get("words", [])
                if not words or any(w.get("plain") for w in words):
                    raise ValueError("Line has no singable timing units")
                row = [w["text"] for w in words]
                local = project(scores, [row], clip_duration, tag="off")["lines"][0]
            else:
                segments, _ = whisper.transcribe(clip, language="ja", task="transcribe",
                    word_timestamps=True, beam_size=8, temperature=0.0,
                    condition_on_previous_text=False, vad_filter=False)
                local = merge_recognition(automatic_project(scores, list(segments), clip_duration, tag="off")["lines"])
            item["candidate"] = finalize_candidate(old, local, strategy, index, left, right)
            item["status"] = "candidate"
        except (ValueError, RuntimeError, OSError, IndexError, KeyError) as exc:
            item["status"] = "unavailable"
            # Avoid exposing paths or raw lyric text in errors.
            item["reason"] = str(exc) if isinstance(exc, ValueError) and str(exc) in {
                "Original line overlaps previous line", "Original line overlaps next line",
                "Line window is outside valid media bounds or too long", "Candidate timing is out of bounds",
                "Candidate line is out of bounds", "Candidate contains no timed units",
                "Selected audio is silent", "Line has no singable timing units", "No reliable local recognition"} else type(exc).__name__
        candidates.append(item)
    return {"source_job_id": source["id"], "source_sha256": params["source_sha256"],
            "strategy": strategy, "timing_checkpoint": {"id": source["params"]["timing_model"], "sha256": digest(checkpoint)},
            "candidates": candidates}


def apply_candidates(result, comparison, indices):
    """Apply only server-generated selected candidates; retain exact other lines."""
    items = {c["index"]: c for c in comparison["candidates"] if c.get("candidate") is not None}
    if not indices or len(set(indices)) != len(indices) or any(type(i) is not int or i not in items for i in indices):
        raise ValueError("Select distinct available candidates")
    out = copy.deepcopy(result)
    for i in indices:
        item = items[i]
        if out["lines"][i] != item["original"] or not out["lines"][i].get("review"):
            raise ValueError("Candidate no longer matches original CHECK line")
        a, b = item["window"]
        candidate = item["candidate"]
        if not a <= candidate["start"] < candidate["end"] <= b:
            raise ValueError("Candidate violates saved window")
        if i and candidate["start"] < out["lines"][i-1]["end"]:
            raise ValueError("Candidate overlaps preceding line")
        if i+1 < len(out["lines"]) and candidate["end"] > out["lines"][i+1]["start"]:
            raise ValueError("Candidate overlaps following line")
        out["lines"][i] = copy.deepcopy(candidate)
    # Existing confidence values on untouched lines remain valid for the old
    # pipeline. The regenerated lines deliberately carry no probability.
    if result.get("confidence_model", {}).get("status") == "applied":
        out["confidence_model"] = {**result["confidence_model"], "status": "mixed", "note": "Only untouched lines retain full-song calibration"}
    if result.get("manual_fusion", {}).get("status") == "applied":
        out["manual_fusion"] = {**result["manual_fusion"], "status": "mixed",
                                "note": "Untouched lines retain the enhanced full-song timing; local retry uses its own bounded decoder"}
    out.pop("ass", None)
    out["retry_revision"] = {"source_job_id": comparison["source_job_id"], "strategy": comparison["strategy"],
        "applied_indices": sorted(indices), "timing_checkpoint": comparison["timing_checkpoint"]}
    return out
