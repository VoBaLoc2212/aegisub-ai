"""Validation-gated supplied-lyrics alignment with exact-unit acoustic evidence."""
import math
import json
from pathlib import Path

import numpy as np

from .align import project
from .duration import Prior
from .onset import fuse
from .units import latin

VERSION = "manual-acoustic-fusion-1"
# Selected on the frozen 90/12/12 validation set, passed its regression
# test and the deployed 108/3/3 compatibility test; no lexical change.
DEPLOYED_CONFIG = (0.75, 1.6, 4.0, 0.0)
DURATION_PATH = Path("models/romaji-duration.json")
ONSET_PATH = Path("models/romaji-onset.pt")
BINDINGS = {
    "timing": "65dd807385a2f4d0cf49de5aa7536a45274f0bb796d49b2ca3b63dd4cb67d72e",
    "duration": "c155ebf6efc2d23f22393749fb4591bb6a7e5ee2f0f40066a71295c7528ed040",
    "onset": "430329cd0b23020c7a57314d6b12797e76521b14a670270549bf9c71b2e7ca36",
}


def acoustic_evidence(net, hidden, vocab):
    """Use the supervised unit classifier, excluding the CTC blank channel."""
    import torch
    from ..lyrics.model import sequence
    from .network import NV, NC

    lookup = {text: i for i, text in enumerate(vocab) if i and text}
    with torch.inference_mode():
        z = sequence(net, hidden).float()
        logp = z[:, NV+NC:-4].log_softmax(-1).cpu().numpy()
    if logp.shape != (len(hidden), len(vocab)) or not np.isfinite(logp).all():
        raise ValueError("Invalid lexical acoustic features")
    # Relative to the uniform class score, not an absolute probability.
    # Limit influence from confidently mistaken recognition. Unknown supplied
    # units deliberately receive no class evidence (phonetic V2 fallback).
    values = np.clip(logp + math.log(len(vocab)), -4.0, 1.5).astype(np.float32)
    return values, lookup


def align_supplied(scores, rows, duration, tag, config, duration_model,
                   boundary=None, acoustic=None, *, offset=0):
    mix, onset_scale, duration_weight, lexical_weight = config
    if not (0 <= mix <= 1 and 0.5 <= onset_scale <= 3 and 0 <= duration_weight <= 8
            and 0 <= lexical_weight <= 0.5):
        raise ValueError("Invalid supplied-alignment configuration")
    combined = fuse(scores, boundary, mix) if mix else scores
    prior = Prior(duration_model, duration_weight) if duration_weight else None
    unit_evidence = None
    if lexical_weight:
        if acoustic is None:
            raise ValueError("Lexical features required")
        values, lookup = acoustic
        if len(values) != len(scores):
            raise ValueError("Lexical/time feature mismatch")
        def unit_evidence(text):
            index = lookup.get(latin(text))
            return None if index is None else lexical_weight * values[:, index]
    return project(combined, rows, duration, tag, offset=offset, prior=prior,
                   onset_scale=onset_scale, unit_evidence=unit_evidence)

def apply_installed(scores, base, audio, rows, duration, tag, checkpoint, windows=None,
                    device="cpu", *, duration_path=DURATION_PATH, onset_path=ONSET_PATH):
    """Apply only the exact validated model ensemble; never replace supplied text.

    Returns (result or None, audit status). Missing assets, custom timing
    checkpoints or extraction failure keep the previous alignment path.
    """
    import torch
    from ..checkpoints import sha256
    from ..lyrics.encoder import features as small_features, frontend, REVISION
    from .onset import evidence, load_detector
    from .align import within_lines

    paths = {"timing": Path(checkpoint), "duration": Path(duration_path), "onset": Path(onset_path)}
    if any(not path.is_file() for path in paths.values()):
        return None, {"status": "unavailable", "reason": "required_local_assets_missing"}
    try:
        if {k: sha256(p) for k,p in paths.items()} != BINDINGS:
            return None, {"status": "incompatible", "reason": "checkpoint_binding"}
        model = json.loads(paths["duration"].read_text(encoding="utf8"))
        detector, detector_meta = load_detector(paths["onset"])
        if detector_meta["duration_sha256"] != BINDINGS["duration"]:
            return None, {"status": "incompatible", "reason": "onset_duration_binding"}
        target = "cuda" if device == "cuda" and torch.cuda.is_available() else "cpu"
        extractor = frontend(target)
        hidden = small_features(audio, extractor)
        del extractor
        if target == "cuda":
            torch.cuda.empty_cache()
        edges = evidence(detector, base, hidden)
        del hidden
        mix, scale, weight, _ = DEPLOYED_CONFIG
        if windows is None:
            result = align_supplied(scores, rows, duration, tag, DEPLOYED_CONFIG, model, edges)
        else:
            result = within_lines(fuse(scores, edges, mix), rows, duration, windows, tag,
                                  prior=Prior(model, weight), onset_scale=scale)
        info = {"status": "applied", "version": VERSION, "config": list(DEPLOYED_CONFIG),
                "timing_sha256": BINDINGS["timing"], "duration_sha256": BINDINGS["duration"],
                "onset_sha256": BINDINGS["onset"], "encoder_revision": REVISION,
                "device": target, "anchored": windows is not None}
        return result, info
    except (ImportError, OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError,
            AttributeError, EOFError, OverflowError) as exc:
        return None, {"status": "fallback", "reason": type(exc).__name__}
