"""Synthetic research intervention; never called by production routing."""
from copy import deepcopy

import numpy as np

from ..ass import render, timestamp
from .review import unit_reasons

RADIUS_CS = 16
MAX_UNITS = 2000
MAX_FRAMES = 65534
MIN_ONSET_RANGE = 1.0


def refine(result, scores, rows, duration_cs, *, track, score_track, windows=None,
           tag="k", enabled=False):
    """Fixed-duration bounded monotone DP using acoustic onset scores only.

    Scores are on the original 20ms frame clock, same selected audio track.
    Baseline start/end geometry is the only timing proposal; windows are
    genuine supplied line anchors, not scoring labels. No reference argument.
    """
    if not enabled:
        return result, {"status": "off", "reason": "disabled", "moved": 0}
    def fallback(reason):
        return result, {"status": "fallback", "reason": reason, "moved": 0}

    if type(track) is not int or track < 0 or type(score_track) is not int or score_track != track:
        return fallback("track_mismatch")
    if (type(duration_cs) is not int or duration_cs <= 0 or
            result.get("duration") != duration_cs):
        return fallback("clock_mismatch")
    units = sum(map(len, rows))
    if not 0 < units <= MAX_UNITS:
        return fallback("unit_budget")
    if (not isinstance(scores, np.ndarray) or scores.ndim != 2 or scores.shape[1] < 3
            or not 0 < len(scores) <= MAX_FRAMES or len(scores) != (duration_cs+1)//2
            or not np.isfinite(scores[:, -2]).all()):
        return fallback("invalid_onset_frames")
    onset = np.clip(scores[:, -2], -5, 5)
    if np.ptp(onset) < MIN_ONSET_RANGE:
        return fallback("insufficient_onset_evidence")
    lines = result.get("lines")
    if not isinstance(lines, list) or len(lines) != len(rows):
        return fallback("baseline_line_mismatch")
    if windows is not None:
        if len(windows) != len(rows):
            return fallback("anchor_cardinality")
        previous = 0
        for a, b in windows:
            if not (previous <= a < b <= duration_cs):
                return fallback("conflicting_anchors")
            previous = b
    items = []
    previous = 0
    for i, (line, row) in enumerate(zip(lines, rows)):
        lo, hi = windows[i] if windows is not None else (0, duration_cs)
        if windows is not None and (line["start"], line["end"]) != (lo, hi):
            return fallback("baseline_anchor_mismatch")
        if [w["text"] for w in line["words"]] != list(row) or not row:
            return fallback("baseline_unit_mismatch")
        for word in line["words"]:
            start, end = word["start"], word["end"]
            if word.get("plain") or not (lo <= start < end <= hi and previous <= start):
                return fallback("unsupported_or_invalid_baseline_span")
            previous = end
            items.append((start, end-start, lo, hi))
    # <=17 possible starts per unit, including the baseline start.
    # A previous state is legal only when its fixed-duration end <= start.
    # Tie-breaking prefers no displacement, then the earlier start.
    layers = []
    prev = [(0, 0.0, 0, -1)]
    old_len = 0
    for original, length, lo, hi in items:
        layer = []
        for start in range(max(lo, original-RADIUS_CS), min(hi-length, original+RADIUS_CS)+1):
            if (start-original) % 2:
                continue
            choices = [(p[1], -p[2], -p[0], j) for j, p in enumerate(prev)
                       if p[0]+old_len <= start]
            if not choices:
                continue
            _, _, _, j = max(choices)
            shift = abs(start-original)
            local = float(onset[start//2]) - .10*shift
            layer.append((start, prev[j][1]+local, prev[j][2]+shift, j))
        if not layer:
            return fallback("no_feasible_monotone_path")
        layers.append(layer)
        prev, old_len = layer, length
    j = max(range(len(prev)), key=lambda k: (prev[k][1], -prev[k][2], -prev[k][0]))
    starts = []
    for layer in reversed(layers):
        start, _, _, j = layer[j]
        starts.append(start)
    starts.reverse()
    output = deepcopy(result)
    cursor = 0
    moved = 0
    for i, line in enumerate(output["lines"]):
        for word in line["words"]:
            start = starts[cursor]
            length = items[cursor][1]
            moved += start != word["start"]
            if start != word["start"]:
                word["start"], word["end"] = start, start+length
                word["prob"] = round(float(1/(1+np.exp(-onset[start//2]))), 4)
            cursor += 1
        if windows is None:
            line["start"], line["end"] = line["words"][0]["start"], line["words"][-1]["end"]
        line["label"] = f'{timestamp(line["start"])}  –  {timestamp(line["end"])}'
        # Preserve baseline CHECK and reasons rather than clearing uncertainty.
        line["review_reasons"] = sorted(set(line.get("review_reasons", [])) |
                                        unit_reasons(line["words"]))
        line["review"] = bool(line.get("review") or line["review_reasons"])
    output["ass"] = render(output["lines"], tag)
    return output, {"status": "applied", "reason": "bounded_monotone", "moved": moved,
                    "max_shift_cs": max(abs(s-original[0]) for s, original in zip(starts, items)),
                    "track": track, "units": units}