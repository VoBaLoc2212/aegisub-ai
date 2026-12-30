"""Learn a phrase-break classifier and robust line offsets from corrected ASS files."""

import itertools
from bisect import bisect_right

import numpy as np

from .ass import references
from .timing import features, group, validate


def examples(data, ass):
    ws, refs = validate(data), references(ass)
    starts = [a for a, _ in refs]
    positions = [[] for _ in refs]
    labels = []
    for i, w in enumerate(ws):
        mid = (w["start"] + w["end"]) / 2
        k = bisect_right(starts, mid) - 1
        if k >= 0 and mid < refs[k][1] and not w["plain"]:
            positions[k].append(i)
            labels.append(k)
        else:
            labels.append(-1)
    x, y, heads, tails = [], [], [], []
    for i, (a, b) in enumerate(itertools.pairwise(labels)):
        if min(a, b) >= 0 and b - a in (0, 1):
            x.append(features(ws, i))
            y.append(int(a != b))
    for (a, b), ids in zip(refs, positions):
        if ids:
            heads.append(a - ws[ids[0]]["start"])
            tails.append(b - ws[ids[-1]]["end"])
    if len(heads) < 0.6 * len(refs) or labels.count(-1) > 0.5 * len(ws):
        raise ValueError(
            "Quá ít từ khớp câu. Kiểm tra tên cặp dữ liệu và độ lệch thời gian."
        )
    return x, y, heads, tails


def train(pairs):
    X, Y, H, T = [], [], [], []
    for name, data, ass in pairs:
        try:
            x, y, h, t = examples(data, ass)
        except ValueError as e:
            raise ValueError(f"{name}: {e}") from e
        X.extend(x)
        Y.extend(y)
        H.extend(h)
        T.extend(t)
    if sum(Y) < 3 or len(Y) - sum(Y) < 5:
        raise ValueError("Cần ít nhất 3 chỗ ngắt và 5 cặp từ cùng câu khớp dữ liệu.")
    # Regularized binary logistic regression via damped Newton steps.
    x = np.column_stack((X, np.ones(len(X))))
    y = np.asarray(Y, dtype=float)
    w = np.zeros(x.shape[1])
    reg = np.eye(len(w)) * 0.6
    reg[-1, -1] = 1e-6
    for _ in range(45):
        p = 1 / (1 + np.exp(-np.clip(x @ w, -30, 30)))
        gradient = x.T @ (p - y) + reg @ w
        hessian = x.T @ ((p * (1 - p))[:, None] * x) + reg
        step = np.linalg.solve(hessian, gradient)
        w -= 0.8 * step
        if np.linalg.norm(step) < 1e-6:
            break
    return {
        "format": "aegisub-break-1",
        "weights": w.tolist(),
        "head": int(np.clip(np.median(H), -35, 20)),
        "tail": int(np.clip(np.median(T), -20, 35)),
        "stats": {
            "pairs": len(pairs),
            "lines": len(H),
            "breaks": sum(Y),
            "boundaries": len(Y),
        },
    }


def evaluate(pairs, model=None, tolerance=25):
    """One-to-one event matching. Both edges must be within tolerance."""
    hits = gold = guesses = 0
    for _, data, ass in pairs:
        refs, lines = references(ass), group(data, model)
        gold += len(refs)
        guesses += len(lines)
        i = j = 0
        while i < len(refs) and j < len(lines):
            a, b = refs[i]
            x, y = lines[j]["start"], lines[j]["end"]
            if abs(a - x) <= tolerance and abs(b - y) <= tolerance:
                hits += 1
                i += 1
                j += 1
            elif x < a - tolerance or (abs(x - a) <= tolerance and y < b):
                j += 1
            else:
                i += 1
    return {
        "tolerance_ms": tolerance * 10,
        "matches": hits,
        "gold": gold,
        "predicted": guesses,
        "f1": round(2 * hits / max(1, gold + guesses), 4),
    }
