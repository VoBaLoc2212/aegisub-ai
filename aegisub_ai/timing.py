"""Phrase decoding, confidence flags and review flags."""

import math

import numpy as np


def validate(data):
    if data.get("format") != "aegisub-words-1" or not data.get("words"):
        raise ValueError("Cần tệp .words.json gốc do ứng dụng tạo.")
    last = 0
    for w in data["words"]:
        a, b = w["start"], w["end"]
        if (
            not isinstance(a, int)
            or not isinstance(b, int)
            or not last <= a < b <= data["duration"]
            or not w["text"].strip()
            or not 0 <= w["prob"] <= 1
            or not 0 <= w["dip"] <= 1
        ):
            raise ValueError("Dữ liệu từ hoặc mốc thời gian không hợp lệ.")
        last = b
    return data["words"]


def features(words, i):
    w, v = words[i : i + 2]
    gap = v["start"] - w["end"]
    tail = w["text"].rstrip()[-1]
    return [
        min(gap / 50, 2),
        gap >= 20,
        w["segment"] != v["segment"],
        tail in ".!?…。！？",
        tail in ",;:，、",
        w["dip"],
        min((w["end"] - w["start"]) / 80, 2),
        min((v["end"] - v["start"]) / 80, 2),
        v["text"].strip()[0].isupper(),
        min(w["prob"], v["prob"]),
    ]


def break_scores(ws, model):
    x = np.array([features(ws, i) for i in range(len(ws) - 1)], dtype=float)
    if not len(x):
        return []
    if model is not None:
        if model.get("format") != "aegisub-break-1":
            raise ValueError("Sai định dạng mô hình ngắt câu.")
        weights = np.asarray(model["weights"], dtype=float)
        if weights.shape != (x.shape[1] + 1,) or not np.isfinite(weights).all():
            raise ValueError("Trọng số không hợp lệ.")
        return x @ weights[:-1] + weights[-1]
    return x @ [2.8, 0.45, 1.25, 3.4, 1.65, 0.35, 0.32, 0, 0.18, 0] - 2.65


def group(data, model=None, gap=65, max_chars=44, max_time=700):
    """Use dynamic programming so a long phrase breaks at a plausible nearby pause."""
    ws = validate(data)
    if min(gap, max_chars, max_time) < 1:
        raise ValueError("Các giới hạn phải lớn hơn 0.")
    score = break_scores(ws, model)
    n = len(ws)
    best, back = [0.0] + [math.inf] * n, [0] * (n + 1)
    for j in range(1, n + 1):
        last = ws[j - 1]
        chars = 0
        for i in range(j - 1, -1, -1):
            first = ws[i]
            chars += len(first["text"])
            span = last["end"] - first["start"]
            if i < j - 1 and (
                span > max_time
                or chars > max_chars
                or ws[i + 1]["start"] - first["end"] >= gap
                or first["plain"]
                or ws[i + 1]["plain"]
            ):
                break
            penalty = max(0.0, (85 - span) / 85) * 1.4 + (0.55 if i == j - 1 else 0)
            value = best[i] + penalty - (float(score[i - 1]) if i else 0)
            if value < best[j]:
                best[j], back[j] = value, i
    groups = []
    while n:
        groups.append(ws[back[n] : n])
        n = back[n]
    groups.reverse()
    head = int(model["head"]) if model else 0
    tail = int(model["tail"]) if model else 0
    lines = []
    for i, part in enumerate(groups):
        a, b = part[0]["start"], part[-1]["end"]
        lo = (groups[i - 1][-1]["end"] + a) // 2 if i else 0
        hi = (
            (groups[i + 1][0]["start"] + b) // 2
            if i + 1 < len(groups)
            else data["duration"]
        )
        start = max(lo, min(a + head, part[0]["end"] - 1))
        end = min(hi, max(b + tail, part[-1]["start"] + 1))
        if start >= end:
            start, end = a, b
        review = any(
            w["plain"]
            or w["prob"] < 0.42
            or w["end"] - w["start"] > 200
            or len(w["text"].strip().split()) > 1
            for w in part
        )
        lines.append(
            {
                "start": start,
                "end": end,
                "words": part,
                "review": review,
                "text": "".join(w["text"] for w in part).strip(),
            }
        )
    return lines
