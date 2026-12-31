"""Offline candidate for noisy ASR fragments. Never consumes reference timestamps."""
from copy import deepcopy

import numpy as np
import torch

from ..ass import render, timestamp
from ..v2.review import mark, reasons
from .recognition_v2 import apply_proposals, proposals


@torch.inference_mode()
def acoustic_evidence(result, hidden, net, vocab, boundary, vad):
    device = next(net.parameters()).device
    edges = boundary(hidden.T[None].to(device, dtype=torch.float32))[0].sigmoid().cpu().numpy()
    support = []
    for line in result["lines"]:
        a, b = line["start"] // 2, (line["end"] + 1) // 2
        if not line["review"] or line.get("recovered") or not 0 < b-a <= 650 or b > min(len(vad), len(hidden)):
            support.append((1., 1.))
            continue
        logits = net.ctc(net(hidden[a:b][None].to(device, dtype=torch.float32)))[0]
        # Require weak singing activity AND little evidence of any Romaji token.
        peak = logits.float().softmax(-1)[:, 1:-1].amax(dim=1)
        strong = float(peak.topk(min(len(line["words"]), len(peak))).values.mean())
        support.append((float(np.mean(vad[a:b])), strong))
    return edges, support, proposals(result, hidden, net, vocab)


def edge(edges, channel, cs):
    t = cs // 2
    return float(edges[channel, max(0, t-7):t+8].max(initial=0))


def regroup(result, edges, support, cfg, tag="off"):
    if len(support) != len(result["lines"]):
        raise ValueError("Wrong evidence count")
    lines, excluded = [], []
    previous = -2
    for i, (original, (voice, acoustic)) in enumerate(zip(result["lines"], support)):
        if (original["review"] and not original.get("recovered")
                and voice < cfg["vad"] and acoustic < cfg["peak"]):
            excluded.append(dict(line=deepcopy(original), voice=voice, acoustic=acoustic))
            continue
        line = deepcopy(original)
        line.pop("confidence", None)
        line["source_indices"] = [line["source_index"]]
        words = line["words"]
        if lines and previous == i-1:
            prev = lines[-1]
            gap = line["start"] - prev["end"]
            boundary = max(edge(edges, 1, prev["end"]), edge(edges, 0, line["start"]))
            if (0 <= gap <= 45 and boundary < cfg["join"]
                    and not (line.get("recovered") or prev.get("recovered"))
                    and line["review"] == prev["review"]
                    and len(words) + len(prev["words"]) <= 26
                    and line["end"] - prev["start"] <= 700):
                lines.pop()
                if not words[0]["text"].startswith(" ") and not prev["words"][-1]["text"].endswith(" "):
                    words[0]["text"] = " " + words[0]["text"]
                line["words"] = prev["words"] + words
                line["start"] = prev["start"]
                line["source_indices"] = list(dict.fromkeys(prev["source_indices"] + line["source_indices"]))
                line["source_index"] = prev["source_index"]
                mark(line, reasons(prev) | reasons(line))
        previous = i
        lines.append(line)

    if not lines:
        return result
    output = []
    for line in lines:
        words = line["words"]
        # Split long contiguous phrases at supported breaths inside a single source.
        cut = None
        if len(words) >= 18 and len(line["source_indices"]) == 1 and not line.get("recovered"):
            peaks = [(min(edge(edges, 1, words[k-1]["end"]), edge(edges, 0, words[k]["start"])), k)
                     for k in range(6, len(words)-5) if words[k]["start"] - words[k-1]["end"] >= 8]
            if peaks and max(peaks)[0] >= cfg["split"]:
                cut = max(peaks)[1]
        for chunk in ([words[:cut], words[cut:]] if cut else [words]):
            a, b = chunk[0]["start"], chunk[-1]["end"]
            output.append(dict(line, words=chunk, start=a, end=b, text="".join(w["text"] for w in chunk),
                               label=f"{timestamp(a)}  –  {timestamp(b)}"))
    sources = [dict(s, rows=[]) for s in result["transcript"]]
    for i, line in enumerate(output):
        for source in line["source_indices"]:
            sources[source]["rows"].append(i)
        for w in line["words"]:
            w["segment"] = i
    return dict(result, lines=output, transcript=sources, ass=render(output, tag),
                excluded_fragments=excluded, confidence_model={"status": "incompatible"},
                segmentation={"status": "candidate", "excluded": len(excluded)})


def decode(result, scores, evidence, prior, cfg, tag="kf"):
    edges, support, items = evidence
    revised = apply_proposals(result, scores, items, cfg["ctc"], prior=prior, tag=tag) if cfg["ctc"] else result
    return regroup(revised, edges, support, cfg, tag)
