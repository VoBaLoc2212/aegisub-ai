"""V4 corpus provenance, train-only auditing and deterministic augmentation.

The original ASS, WAV and manifest files are read-only. The timing corpus and
transcript-only recording remain separate; no unannotated interval is promoted
to a timing target. All paths must resolve within the project workspace.
"""
import argparse
from collections import Counter
from copy import deepcopy
import csv
import json
import math
from pathlib import Path
import wave

import numpy as np
import torch
from torch.nn.functional import interpolate

from ..checkpoints import check_source, label_digest, provenance, save_json, sha256
from ..v2.features import inventory
from ..v2.network import labels
from ..workspace_guard import PROJECT, inside

CORPUS = Path("outputs/train100-v1")
AUDIT = Path("outputs/v4-data-audit/audit.json")
SPLITS = ("train", "validation", "test")
SAMPLE_RATE = 16000


def timing_weight(row):
    """Optional conservative train-only weighting, never altered timestamps."""
    if row.get("split") != "train":
        return 1.0
    try:
        lag = abs(float(row["lag_ms"]))
    except (KeyError, TypeError, ValueError):
        return .25
    if not math.isfinite(lag) or lag > 120:
        return .25
    return .5 if lag >= 80 else 1.0


def _wav_duration(path):
    with wave.open(str(path), "rb") as f:
        if (f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getcomptype()) != (1, 2, SAMPLE_RATE, "NONE"):
            raise ValueError("Expected 16 kHz mono PCM16")
        seconds = f.getnframes() / SAMPLE_RATE
    if not seconds:
        raise ValueError("Empty recording")
    return seconds


def _close_duration(seconds, recorded):
    return math.isfinite(float(recorded)) and abs(seconds - float(recorded)) <= .02


def _pair_check(pair, row, wav, label_file, label_hash, scope, counts):
    # The private pair index binds the exact source ASS and derived WAV/labels.
    # Do not inspect or access the original external AMV path.
    if (any(str(pair[k]) != str(row[k]) for k in ("id", "group", "split"))
            or pair["scope"] != scope or pair["wav_sha256"] != row["sha256"]
            or pair["label_sha256"] != label_hash
            or inside(PROJECT, pair["wav"]) != wav
            or inside(PROJECT, pair["label_file"]) != label_file
            or Path(pair["ass_source"]).name.casefold() != Path(row["ass_source"]).name.casefold()
            or pair["amv_basename"] != row["media"]
            or (int(pair["lines"]), int(pair["units"])) != counts):
        raise ValueError("Pair index mismatch: " + str(row["id"]))
    source = inside(PROJECT, pair["ass_source"])
    if sha256(source) != pair["ass_sha256"]:
        raise ValueError("Source ASS changed: " + str(row["id"]))
    if row.get("ass_sha256") and row["ass_sha256"] != pair["ass_sha256"]:
        raise ValueError("Manifest source ASS mismatch: " + str(row["id"]))


def transcript_clips(extra):
    """Exact supplied text and padded windows; not unit timing supervision."""
    path = inside(PROJECT, extra["transcripts"])
    if sha256(path) != extra["transcript_sha256"]:
        raise ValueError("Transcript changed")
    clips = [json.loads(s) for s in path.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
    last_start = -1
    for clip in clips:
        a, b = clip["clip_start_cs"], clip["clip_end_cs"]
        if (clip["split"] != "train" or str(clip["song_id"]) != str(extra["id"])
                or str(clip["group"]) != str(extra["group"])
                or not isinstance(a, int) or not isinstance(b, int)
                or not 0 <= a < b <= math.ceil(extra["audio_seconds"] * 100) + 1
                or a < last_start or not isinstance(clip["units"], list) or not clip["units"]
                or any(not isinstance(s, str) or not s.strip() for s in clip["units"])):
            raise ValueError("Malformed transcript-only clip")
        last_start = a
    if not clips:
        raise ValueError("Empty transcript-only corpus")
    return clips


def load_corpus(parent=None, root=CORPUS):
    """Return (timed rows, exact split snapshot, weak manifest).

    A parent's model metadata may be supplied to prove continuation lineage.
    Test bytes are hashed for identity/structural checks, never used for
    selecting augmentation parameters, calculating train quality or gradients.
    """
    root = inside(PROJECT, root)
    rows = inventory(root / "dataset-timing")
    snapshot = provenance(rows)
    if tuple(len(snapshot["splits"][s]) for s in SPLITS) != (99, 12, 12):
        raise ValueError("Unexpected corpus partitions")
    extra = json.loads((root / "recognition-only/manifest.json").read_text(encoding="utf-8-sig"))
    wav = inside(PROJECT, extra["wav"])
    transcript = inside(PROJECT, extra["transcripts"])
    identity = {"audio": sha256(wav), "group": str(extra["group"]), "transcript": sha256(transcript)}
    if (extra["split"] != "train" or extra["scope"] != "recognition_only"
            or identity["audio"] != extra["sha256"] or identity["transcript"] != extra["transcript_sha256"]
            or not _close_duration(_wav_duration(wav), extra["audio_seconds"])
            or any(identity["audio"] == r["sha256"] or identity["group"] == str(r["group"]) for r in rows)
            or any(str(r["id"]) == str(extra["id"]) for r in rows)):
        raise ValueError("Transcript-only source identity or split mismatch")
    if parent is not None:
        if not isinstance(parent, dict):
            parent = torch.load(inside(PROJECT, parent), map_location="cpu", weights_only=True)
        check_source(parent, rows, snapshot)
        if parent.get("recognition_only") != identity:
            raise ValueError("Parent transcript-only identity changed")
        if any(r["sha256"] in parent.get("used", []) or str(r["group"]) in map(str, parent.get("groups", []))
               for r in rows if r["split"] == "test"):
            raise ValueError("Parent test leakage")
    # Exact source checks on all partitions, not quality analyses of test songs.
    with (root / "pairs-verified.csv").open(encoding="utf-8-sig", newline="") as f:
        pairs = list(csv.DictReader(f))
    indexed = {r["id"]: r for r in pairs}
    if (len(indexed) != len(pairs) or len(pairs) != len(rows) + 1
            or set(indexed) != {str(r["id"]) for r in rows} | {str(extra["id"])}):
        raise ValueError("Pair index incomplete or duplicate")
    for r in rows:
        p = inside(PROJECT, r["path"])
        lp = inside(PROJECT, p.with_suffix(".labels.jsonl"))
        digest = label_digest(snapshot, r)
        exact = labels(r, digest)
        counts = (len(exact), sum(u["kind"] == "text" for l in exact for u in l["units"]))
        if not _close_duration(_wav_duration(p), r["audio_seconds"]):
            raise ValueError("Manifest duration mismatch: " + str(r["id"]))
        _pair_check(indexed[str(r["id"])], r, p, lp, digest, "timing_and_recognition", counts)
    weak = transcript_clips(extra)
    _pair_check(indexed[str(extra["id"])], extra, wav, transcript, identity["transcript"],
                "recognition_only", (len(weak), sum(len(c["units"]) for c in weak)))
    return rows, snapshot, extra


def _train_only(split):
    if split != "train":
        raise ValueError("Augmentation is train-only")


def _speed_value(speed):
    speed = float(speed)
    if not math.isfinite(speed) or not .5 <= speed <= 2.:
        raise ValueError("Invalid augmentation speed")
    return speed


def augment_clip(x, y, rng, *, split="train", speed=1., noise_std=0., gain=1.):
    """Deterministically warp a cached feature clip and its frame targets.

    x is [T,D]; y is None or [T,6] columns (VAD,onset,offset,log-duration
    relative to 10 frames,duration mask,observed mask). CTC token sequences
    are unchanged. Speed>1 shortens audio duration. Resampling cached features
    is an approximation, *not* physical pitch shift. Actual speed is T/T_new.
    Interpolate soft targets, preserve mapped boundary peaks, keep binary masks
    nearest-neighbor, and adjust supervised log durations by -log(actual speed).
    """
    _train_only(split)
    speed = _speed_value(speed)
    noise_std, gain = float(noise_std), float(gain)
    if not isinstance(rng, np.random.Generator):
        raise ValueError("Supply a deterministic NumPy Generator")
    if not math.isfinite(noise_std) or not 0 <= noise_std <= .5 or not math.isfinite(gain) or not .5 <= gain <= 2.:
        raise ValueError("Invalid feature augmentation gain/noise")
    if not isinstance(x, torch.Tensor) or x.ndim != 2 or not len(x) or not x.is_floating_point() or not torch.isfinite(x).all():
        raise ValueError("Expected finite [frames,features] tensor")
    if y is not None and (not isinstance(y, torch.Tensor) or y.shape != (len(x), 6)
                          or not y.is_floating_point() or not torch.isfinite(y).all()
                          or (y[:, [0, 1, 2, 4, 5]] < 0).any()
                          or (y[:, [0, 1, 2, 4, 5]] > 1).any()):
        raise ValueError("Expected finite [frames,6] target tensor or None")
    n = max(1, int(round(len(x) / speed)))
    actual = len(x) / n
    def resize(t, mode):
        if len(t) == n:
            return t.float().clone()
        opts = {"align_corners": False} if mode == "linear" else {}
        return interpolate(t.float().T[None], size=n, mode=mode, **opts)[0].T.contiguous()
    xx = resize(x, "linear") * gain
    if noise_std:
        # Scaled noise per feature dimension; no random state on held-out data.
        scale = xx.std(dim=0, unbiased=False).clamp_min(.01)
        noise = torch.as_tensor(rng.standard_normal(tuple(xx.shape), dtype=np.float32), device=xx.device)
        xx = xx + noise_std * noise * scale
    if y is None:
        return xx.to(x.dtype), None
    yy = torch.cat([resize(y[:, :3], "linear"), resize(y[:, 3:], "nearest-exact")], dim=1)
    if n != len(x):
        # The center-aligned map matches align_corners=False interpolation.
        # On a shorter grid, soft interpolation alone can erase high peaks.
        mapped = torch.round((torch.arange(len(y), device=y.device, dtype=torch.float32) + .5) / actual - .5)
        mapped = mapped.long().clamp_(0, n - 1)
        for c in (1, 2):
            yy[:, c].scatter_reduce_(0, mapped, y[:, c].float(), reduce="amax", include_self=True)
    active = yy[:, 4] > 0
    yy[:, 3] = torch.where(active, yy[:, 3] - math.log(actual), torch.zeros_like(yy[:, 3]))
    return xx.to(x.dtype), yy.to(y.dtype)


def warp_labels(lines, speed, *, duration_cs=None):
    """Transform exact ASS spans monotonically, rejecting collapsed text.

    Half-open boundaries are mapped once, so shared endpoints stay shared.
    Do not adjust or invent any per-unit duration to rescue a bad transform.
    """
    speed = _speed_value(speed)
    result = deepcopy(lines)
    previous = 0
    def mapping(t):
        return int(round(t / speed))
    for line in result:
        a, b = mapping(line["start_cs"]), mapping(line["end_cs"])
        if not previous <= a < b or (duration_cs is not None and b > duration_cs):
            raise ValueError("Warped line outside recording")
        line["start_cs"], line["end_cs"] = a, b
        last = a
        for u in line["units"]:
            p, q = mapping(u["start_cs"]), mapping(u["end_cs"])
            if p != last or q < p or (u["kind"] == "text" and q == p):
                raise ValueError("Warp collapses or breaks an exact timed unit")
            u["start_cs"], u["end_cs"] = p, q
            last = q
        if last != b:
            raise ValueError("Warped units disagree with line")
        previous = b
    return result


def augment_waveform(audio, lines, rng, *, split="train", speed=1., gain=1., snr_db=None):
    """Local waveform resampling (coupled speed/pitch), gain and noise.

    Returns (new waveform, transformed labels or None, actual speed).
    Output is in-memory float32; no source or feature cache is written. Raw
    re-encoding is optional and distinct from the cheaper feature-warp path.
    """
    _train_only(split)
    speed = _speed_value(speed)
    gain = float(gain)
    if not isinstance(rng, np.random.Generator) or not math.isfinite(gain) or not .1 <= gain <= 4.:
        raise ValueError("Invalid waveform controls")
    audio = np.asarray(audio)
    if audio.ndim != 1 or not len(audio) or not np.issubdtype(audio.dtype, np.floating) or not np.isfinite(audio).all():
        raise ValueError("Expected finite mono floating-point audio")
    n = max(1, int(round(len(audio) / speed)))
    actual = len(audio) / n
    positions = np.clip((np.arange(n, dtype=np.float64) + .5) * actual - .5, 0, len(audio) - 1)
    out = np.interp(positions, np.arange(len(audio)), audio).astype(np.float32) * gain
    if snr_db is not None:
        snr_db = float(snr_db)
        if not math.isfinite(snr_db) or not 5 <= snr_db <= 80:
            raise ValueError("Invalid SNR")
        rms = float(np.sqrt(np.mean(out.astype(np.float64) ** 2)))
        out += rng.standard_normal(n, dtype=np.float32) * (rms / 10 ** (snr_db / 20))
    # Preserve relative gain when clipping would otherwise be introduced.
    out /= max(1., float(np.max(np.abs(out))))
    target = None if lines is None else warp_labels(lines, actual, duration_cs=math.ceil(n / 160))
    return out, target, actual


def audit(parent=None, root=CORPUS, output=AUDIT):
    """Compute train-only quality statistics without changing labels."""
    rows, snapshot, extra = load_corpus(parent, root)
    splits = {s: {"pairs": len(snapshot["splits"][s]), "groups": len({r["group"] for r in rows if r["split"] == s})}
              for s in SPLITS}
    counts = Counter()
    songs = []
    weights = Counter()
    for r in rows:
        if r["split"] != "train":
            continue
        ls = labels(r, label_digest(snapshot, r))
        us = [u for l in ls for u in l["units"] if u["kind"] == "text"]
        d = np.array([u["end_cs"] - u["start_cs"] for u in us])
        annotated_cs = sum(l["end_cs"] - l["start_cs"] for l in ls)
        voiced_cs = int(d.sum())
        duration_cs = r["audio_seconds"] * 100
        repeated = Counter(tuple(u["label"].casefold() for u in l["units"] if u["kind"] == "text") for l in ls)
        duplicates = sum(n - 1 for n in repeated.values() if n > 1)
        try:
            lag = float(r["lag_ms"])
            if not math.isfinite(lag):
                lag = None
        except (KeyError, TypeError, ValueError):
            lag = None
        weight = timing_weight(r)
        weights[str(weight)] += 1
        item = dict(id=str(r["id"]), group=str(r["group"]), lines=len(ls), units=len(us),
                    audio_seconds=r["audio_seconds"], annotated_seconds=annotated_cs / 100,
                    annotated_coverage=annotated_cs / duration_cs, voiced_seconds=voiced_cs / 100,
                    lag_ms=lag, timing_weight=weight, short_units=int((d <= 8).sum()),
                    long_units=int((d >= 150).sum()), repeated_text_lines=duplicates)
        songs.append(item)
        counts.update(lines=len(ls), units=len(us), annotated_cs=annotated_cs, voiced_cs=voiced_cs,
                      short_units=item["short_units"], long_units=item["long_units"],
                      repeated_text_lines=duplicates, lag_missing=int(lag is None),
                      low_coverage_pairs=int(item["annotated_coverage"] < .25),
                      lag_ge80=int(lag is not None and abs(lag) >= 80),
                      lag_gt120=int(lag is not None and abs(lag) > 120))
    clips = transcript_clips(extra)
    output = inside(PROJECT, output)
    if not output.is_relative_to(PROJECT / "outputs"):
        raise ValueError("Audit output must stay under outputs")
    result = {
        "schema": 1, "manifest": snapshot["manifest_sha256"], "partitions": splits,
        "source_ass_verified": len(rows) + 1, "exact_labels_verified": len(rows),
        "timing_train": dict(counts, audio_hours=sum(r["audio_seconds"] for r in rows if r["split"] == "train") / 3600,
                             timing_weights=dict(weights)),
        "recognition_only": {"pairs": 1, "groups": 1, "clips": len(clips),
                             "units": sum(len(c["units"]) for c in clips), "boundary_supervision": False,
                             "audio": extra["sha256"], "transcript": extra["transcript_sha256"]},
        "train_songs": songs,
        "interpretation": ["Coverage is recorded annotation coverage, not proof of missing lyrics.",
                           "Repeated text may be a legitimate chorus, not duplicate supervision.",
                           "Lag weighting is optional train-only caution; no timing labels are rewritten.",
                           "Only train QA statistics are emitted; validation and test source bytes are verified."]
    }
    save_json(result, output)
    print(json.dumps({k: v for k, v in result.items() if k != "train_songs"}, indent=2), flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["audit"])
    parser.add_argument("--root", type=Path, default=CORPUS)
    parser.add_argument("--parent", type=Path)
    parser.add_argument("--output", type=Path, default=AUDIT)
    args = parser.parse_args()
    audit(args.parent, args.root, args.output)
