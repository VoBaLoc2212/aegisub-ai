"""Acoustically checked, bounded multiple-hypothesis lyric correction.

This stage only substitutes or deletes one internal unit per CHECK line.  It
never adds lines, extends timing, changes non-CHECK lines or removes review
reasons; it is distinct from missing-lyrics recovery and CTC training.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from ..ass import render
from ..checkpoints import sha256
from ..v2.review import mark, reasons
from ..v2.units import classes, latin
from ..v2.network import NV
from .sequence_train import greedy, load_sequence

VERSION = "romaji-multipass-1"
REVIEW = "MULTIPASS_REVIEW"
DEPLOYED = Path("models/romaji-multipass.json")
DEFAULT = {"delta": 4.0, "peak_delta": 0.5, "peak": 0.1, "phone": 0.0,
           "max_char_edits": 2, "rank_phone": 1.0, "substitute": True,
           "delete": False, "delete_delta": 8.0, "delete_blank": .75,
           "delete_peak": .2, "delete_active": .5, "duplicate_only": False}


def _substitute(old, unit):
    """Preserve surrounding spacing/punctuation and case; skip compound tokens."""
    match = re.fullmatch(r"([^a-zA-Z]*)([a-zA-Z]+)([^a-zA-Z]*)", old)
    if not match or not re.fullmatch(r"[a-z]+", unit):
        return None
    before, body, after = match.groups()
    if body.isupper():
        unit = unit.upper()
    elif body[0].isupper():
        unit = unit.capitalize()
    return before + unit + after


def ctc_scores(log_probs, hypotheses, blank, chunk=24):
    """Exact full-line CTC sequence scores, in nats (not length normalized)."""
    if log_probs.ndim != 2 or not hypotheses or not len(log_probs):
        raise ValueError("Invalid CTC score inputs")
    out = []
    T = len(log_probs)
    for start in range(0, len(hypotheses), chunk):
        seqs = hypotheses[start:start+chunk]
        lengths = torch.tensor([len(s) for s in seqs], dtype=torch.long)
        flat = torch.tensor([i for s in seqs for i in s], dtype=torch.long)
        if (lengths < 1).any() or (flat < 0).any() or (flat >= blank).any():
            raise ValueError("Invalid hypothesis token")
        data = log_probs[:, None, :].expand(-1, len(seqs), -1).contiguous()
        losses = F.ctc_loss(data, flat, torch.full((len(seqs),), T, dtype=torch.long),
                            lengths, blank=blank, reduction="none", zero_infinity=False)
        out.extend((-losses).tolist())
    return out


def _phone_delta(scores, word, replacement):
    a = max(0, word["start"] // 2)
    b = min(len(scores), (word["end"] + 1) // 2)
    if b <= a:
        return -math.inf
    old_v, old_i = classes(word["text"])
    new_v, new_i = classes(replacement)
    frames = scores[a:b]
    delta = (frames[:, new_v] - frames[:, old_v]
             + 0.65 * (frames[:, NV+new_i] - frames[:, NV+old_i]))
    return float(delta.mean())


def proposals(line, scores, hidden, net, vocab, lookup=None):
    """Generate locally feasible alternatives; no reference text enters here."""
    if not line.get("review") or line.get("recovered") or "RECOVERED_LYRICS" in reasons(line):
        return []
    words = line["words"]
    if not words or len(words) > 80:
        return []
    lookup = lookup if lookup is not None else {latin(u): i for i, u in enumerate(vocab) if i}
    old = [lookup.get(latin(w["text"]), 0) for w in words]
    if not all(old):
        return []
    a = max(0, line["start"] // 2 - 6)
    b = min(len(hidden), (line["end"] + 1) // 2 + 6)
    if b-a < 4 or b-a > 650:
        return []
    device = next(net.parameters()).device
    with torch.inference_mode():
        logits = net.ctc(net(hidden[a:b].float()[None].to(device)))[0]
        lp = logits.float().log_softmax(-1).cpu()
    return proposals_from_logits(line, scores, lp, vocab, old, a)


def proposals_from_logits(line, scores, lp, vocab, old, offset):
    """Rerank the original and one-slot alternatives from CTC local peaks.

    The full sequence score prevents accepting an apparently strong local
    peak that belongs to an adjacent syllable. Timing-v2 phoneme evidence
    is an additional independent check, not a replacement for exact CTC.
    """
    blank = len(vocab)
    if lp.shape[-1] != blank+1 or len(old) != len(line["words"]) or not all(old):
        return []
    lp = lp.detach().cpu().contiguous()
    if not torch.isfinite(lp).all():
        return []
    values = lp.numpy()
    candidates = []
    hyp = [old]
    from .sequence_train import edit

    decoded = greedy(lp, blank)
    for i, word in enumerate(line["words"]):
        left = max(0, word["start"]//2-offset-2)
        right = min(len(lp), (word["end"]+1)//2-offset+2)
        if right-left < 3:
            continue
        peaks = values[left:right].max(axis=0)
        means = values[left:right].mean(axis=0)
        # Local maxima and the average acoustic support generate distinct
        # hypotheses. A same-length greedy decode adds another candidate.
        options = set(np.argsort(peaks[1:blank])[-3:] + 1)
        options |= set(np.argsort(means[1:blank])[-2:] + 1)
        if len(decoded) == len(old) and 0 < decoded[i] < blank:
            options.add(decoded[i])
        for token in sorted(map(int, options)):
            if token == old[i] or not np.isfinite(peaks[token]):
                continue
            replacement = _substitute(word["text"], vocab[token])
            if replacement is None or latin(replacement) == latin(word["text"]):
                continue
            char_edits = edit(latin(word["text"]), latin(replacement))
            if char_edits > 3:
                continue
            peak_delta = float(peaks[token]-peaks[old[i]])
            peak = float(np.exp(peaks[token]))
            # Deliberately broad generation; promotion thresholds are
            # selected on validation and subsequently fixed.
            if peak_delta < -1.0 or peak < .025:
                continue
            phone = _phone_delta(scores, word, replacement)
            if not math.isfinite(phone):
                continue
            ids = list(old)
            ids[i] = token
            hyp.append(ids)
            candidates.append(dict(kind="substitute", index=i, old=word["text"], text=replacement,
                                   peak_delta=peak_delta, peak=peak, phone=phone,
                                   char_edits=char_edits))
        # Keep first and last unit intact to guarantee line endpoints. An
        # internal deletion must have acoustic silence support in addition
        # to exact full-line CTC improvement; adjacent duplicates alone
        # cannot distinguish a true repeated vocal from a hallucination.
        if 0 < i < len(old)-1 and re.fullmatch(r"[a-zA-Z]+", word["text"]):
            fa=max(0,word["start"]//2)
            fb=min(len(scores),(word["end"]+1)//2)
            if fb-fa >= 3:
                blank_mean=float(np.exp(values[left:right,blank]).mean())
                old_peak=float(np.exp(peaks[old[i]]))
                active=float((scores[fa:fb,-3]>0).mean())
                duplicate=(old[i] == old[i-1] or old[i] == old[i+1])
                if blank_mean >= .4 and old_peak <= .4 and active <= .85:
                    hyp.append(old[:i]+old[i+1:])
                    candidates.append(dict(kind="delete",index=i,old=word["text"],text="",
                                           blank=blank_mean,old_peak=old_peak,active=active,
                                           duplicate=bool(duplicate),peak_delta=0.,phone=0.,
                                           char_edits=len(latin(word["text"]))))
    if not candidates:
        return []
    values = ctc_scores(lp, hyp, blank)
    original = values[0]
    if not math.isfinite(original):
        return []
    result = []
    for p, score in zip(candidates, values[1:], strict=True):
        delta = score-original
        if math.isfinite(delta) and delta > 0:
            result.append({**p, "delta": delta})
    return sorted(result, key=lambda p: (-p["delta"], p["index"], p["text"]))


def valid_config(config):
    if set(config) != set(DEFAULT):
        return False
    if any(type(config[k]) is not bool for k in ("substitute","delete","duplicate_only")):
        return False
    try:
        v = {k:float(x) for k,x in config.items() if type(x) is not bool}
    except (ValueError, TypeError):
        return False
    return (all(math.isfinite(x) for x in v.values()) and v["delta"] > 0
            and v["peak_delta"] >= 0 and 0 < v["peak"] <= 1 and v["phone"] >= -.5
            and v["max_char_edits"] in (1,2) and 0 <= v["rank_phone"] <= 4
            and v["delete_delta"] >= 1 and .4 <= v["delete_blank"] <= 1
            and 0 < v["delete_peak"] <= .4 and 0 <= v["delete_active"] <= .85)


def choose(items, config):
    """Choose at most one acoustic substitution per line."""
    feasible = [p for p in items if p.get("kind","substitute")=="substitute"
                and config["substitute"] and p["delta"] >= config["delta"]
                and p["peak_delta"] >= config["peak_delta"]
                and p["peak"] >= config["peak"] and p["phone"] >= config["phone"]
                and p["char_edits"] <= config["max_char_edits"]]
    deletion = [p for p in items if p.get("kind")=="delete" and config["delete"]
                and p["delta"]>=config["delete_delta"] and p["blank"]>=config["delete_blank"]
                and p["old_peak"]<=config["delete_peak"] and p["active"]<=config["delete_active"]
                and (p["duplicate"] or not config["duplicate_only"])]
    if not feasible and not deletion:
        return None
    # Deletions face a separate larger minimum acoustic margin, then rank
    # by excess margin so length bias cannot dominate substitutions.
    return max(feasible+deletion, key=lambda p: (
        p["delta"]-config["delete_delta"] if p.get("kind")=="delete" else
        p["delta"]-config["delta"]+config["rank_phone"]*p["phone"],
        p["peak_delta"], -p["index"], p["text"]))


def apply_proposals(result, alternatives, config=DEFAULT, tag="off"):
    """Apply candidates while preserving boundaries, source data and CHECK."""
    if not valid_config(config):
        raise ValueError("Invalid multipass profile")
    if len(alternatives) != len(result["lines"]):
        raise ValueError("Multipass proposal count mismatch")
    lines = []
    count = 0
    for line, options in zip(result["lines"], alternatives, strict=True):
        p = choose(options, config) if line.get("review") and not line.get("recovered") and "RECOVERED_LYRICS" not in reasons(line) else None
        i = p["index"] if p else -1
        if p and 0 <= i < len(line["words"]) and line["words"][i]["text"] == p["old"]:
            words = [dict(w) for w in line["words"]]
            if p.get("kind")=="delete":
                if i==0 or i==len(words)-1 or not re.fullmatch(r"[a-zA-Z]+",p["old"]):
                    lines.append(line)
                    continue
                del words[i]
            else:
                words[i]["text"] = p["text"]
            updated = {**line, "words": words, "text": "".join(w["text"] for w in words),
                       "multipass": {"status": "corrected", "unit": i, "operation": p.get("kind","substitute"),
                                     "ctc_delta": p["delta"], "phone_delta": p["phone"]}}
            # Preserve every source/timing/recovery reason. A corrected
            # draft must still be reviewed; do not treat correction as truth.
            mark(updated, reasons(line) | {REVIEW})
            updated.pop("confidence", None)
            lines.append(updated)
            count += 1
        else:
            lines.append(line)
    output = {**result, "lines": lines,
              "multipass": {"status": "applied", "corrected_lines": count}}
    if count:
        output["ass"] = render(lines, tag)
        if "confidence_model" in result:
            # Calling before confidence calibration is preferred. If called
            # afterwards, invalidate all advisory line scores, since the
            # text-dependent model and decision distribution have changed.
            output["lines"] = [{k:v for k,v in l.items() if k != "confidence"} for l in lines]
            output["confidence_model"] = {"status": "stale", "reason": "multipass_text_changed"}
    return output


def correct_result(result, scores, hidden, net, vocab, config=DEFAULT, tag="off"):
    lookup = {latin(u): i for i, u in enumerate(vocab) if i}
    candidates = [proposals(l, scores, hidden, net, vocab, lookup) for l in result["lines"]]
    return apply_proposals(result, candidates, config, tag)


def apply_installed(result, scores, hidden, weights, timing, tag="off", profile_path=DEPLOYED):
    """Optional runtime hook: preserve the result on missing/incompatible data."""
    path = Path(profile_path)
    if hidden is None or not path.is_file():
        return result
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
        if (profile["version"] != VERSION or profile["binding"]["ctc"] != sha256(weights)
                or profile["binding"]["timing"] != sha256(timing)
                or not valid_config(profile["config"])):
            return {**result, "multipass": {"status": "incompatible"}}
        # This profile was calibrated against duration/onset/recovery output.
        # Do not silently transfer to another pipeline or a pre-recovery draft.
        for key, field in (("duration", "duration_model"), ("onset", "onset_model"),
                           ("recovery", "recovery")):
            data = result.get(field, {})
            if data.get("status") != "applied" or data.get("sha256") != profile["binding"][key]:
                return {**result, "multipass": {"status": "incompatible"}}
        net, meta = load_sequence(Path(weights))
        corrected = correct_result(result, scores, hidden, net, meta["vocab"], profile["config"], tag)
        corrected["multipass"]["sha256"] = sha256(path)
        return corrected
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AttributeError, IndexError):
        return {**result, "multipass": {"status": "fallback"}}
