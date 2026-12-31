"""Conservative CTC-based correction after Japanese ASR and v2 alignment."""
import math
from itertools import groupby
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from ..ass import render
from ..v2.align import project
from ..v2.units import latin
from ..v2.review import (LOW_ONSET, UNIT_DURATION, TIMING_DRIFT, UNSPECIFIED,
                         drift_reasons, mark, reasons)
from .encoder import WEIGHTS, features, frontend
from .sequence_train import edit, greedy, load_sequence

# Frozen using validation songs only; do not tune on the held-out test songs.
CORRECTION = {"delta": 0.2, "prob": 0.45, "maxedit": 0.6, "flag_only": True}


def ctc_score(log_probs, ids, blank):
    if not ids or len(ids) > len(log_probs):
        return -math.inf
    loss = F.ctc_loss(
        log_probs[:, None],
        torch.tensor(ids, dtype=torch.long),
        torch.tensor([len(log_probs)]),
        torch.tensor([len(ids)]),
        blank=blank,
        reduction="sum",
    )
    return -float(loss) / len(log_probs)


def evidence(net, hidden, line, vocab, lookup):
    a = max(0, line["start"] // 2 - 6)
    b = min(len(hidden), (line["end"] + 1) // 2 + 6)
    if b <= a or b - a > 650:
        return None
    device = next(net.parameters()).device
    with torch.inference_mode():
        logits = net.ctc(net(hidden[a:b].float()[None].to(device)))[0]
        lp = logits.float().log_softmax(-1).cpu()
    blank = len(vocab)
    ids = greedy(lp, blank)
    old_ids = [lookup.get(latin(w["text"]), 0) for w in line["words"]]
    if not ids or 0 in ids or not old_ids:
        return None
    old = "".join(latin(w["text"]) for w in line["words"])
    candidate = "".join(vocab[i] for i in ids)
    if not old or old == candidate:
        return None
    values = lp.numpy()
    top = values.argmax(1)
    peaks = [
        float(np.exp(values[list(frames), token].max()))
        for token, frames in groupby(range(len(top)), key=lambda j: top[j])
        if token != blank
    ]
    if not peaks:
        return None
    new_score = ctc_score(lp, ids, blank)
    old_score = ctc_score(lp, old_ids, blank)
    if not math.isfinite(new_score) or not math.isfinite(old_score):
        return None
    return {
        "units": [vocab[i] for i in ids],
        "delta": new_score - old_score,
        "prob": float(np.mean(peaks)),
        "edit": edit(old, candidate) / len(old),
        "ratio": len(candidate) / len(old),
        "flag": line["review"],
    }


def choose(e, cfg=CORRECTION):
    return bool(
        e
        and (not cfg["flag_only"] or e["flag"])
        and e["delta"] >= cfg["delta"]
        and e["prob"] >= cfg["prob"]
        and e["edit"] <= cfg["maxedit"]
        and 0.7 <= e["ratio"] <= 1.35
    )


def refine_result(result, scores, segments, hidden, net, vocab, tag="k"):
    from ..v2.automatic import candidates

    found, _ = candidates(segments, scores)
    flags = {
        (p.text, 2 * p.start, min(result["duration"], 2 * p.end)): set(p.review_reasons)
        for p in found
    }
    lookup = {u: i for i, u in enumerate(vocab)}
    corrected = []
    count = 0
    for i, line in enumerate(result["lines"]):
        e = evidence(net, hidden, line, vocab, lookup) if line["review"] else None
        if not choose(e):
            corrected.append(line)
            continue
        a = line["start"] // 2
        b = min(len(scores), (line["end"] + 1) // 2)
        if b - a < 4 * len(e["units"]):
            corrected.append(line)
            continue
        new = project(
            scores[a:b], [e["units"]], result["duration"], tag, 2 * a
        )["lines"][0]
        source = result["transcript"][line["source_index"]]
        key = (source["japanese"], source["start"], source["end"])
        # Recompute timing heuristics, but never clear independent source
        # confidence/reading flags (or unknown reasons in legacy results).
        retained = reasons(line) - {LOW_ONSET, UNIT_DURATION, TIMING_DRIFT}
        source_flags = flags.get(key)
        if source_flags is None:
            source_flags = {UNSPECIFIED}
        mark(new, reasons(new) | retained | source_flags
             | drift_reasons(new, source["start"], source["end"]))
        new["source_index"] = line["source_index"]
        for word in new["words"]:
            word["segment"] = i
        corrected.append(new)
        count += 1
    return {
        **result,
        "lines": corrected,
        "ass": render(corrected, tag),
        "refinement": {"status": "applied", "corrected_lines": count},
    }


def refine_audio(result, scores, segments, audio, tag="k", device="cpu", weights=WEIGHTS, *, return_hidden=False):
    """Extract the same penultimate Whisper Small features used for training."""
    device = (
        "cuda" if device == "cuda" and torch.cuda.is_available() else "cpu"
    )
    net, meta = load_sequence(Path(weights), device)
    extractor = frontend(device)
    hidden = features(audio, extractor)
    del extractor
    if device == "cuda":
        torch.cuda.empty_cache()
    refined = refine_result(result, scores, segments, hidden, net, meta["vocab"], tag)
    return (refined, hidden) if return_hidden else refined
