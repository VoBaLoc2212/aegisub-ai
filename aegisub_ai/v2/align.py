"""Monotone alignment with optional gaps. No reference timestamps are required."""

import numpy as np

from ..ass import read_time, render, timestamp
from .features import MODEL, features
from .units import VOWELS, classes, tokenize


def prefix_max(x, index):
    best = np.maximum.accumulate(x)
    return best, np.maximum.accumulate(np.where(x == best, index, 0))


def duration_max(enter, index, penalties):
    """Exact semi-Markov update: explicit short spans and a prefix max for the tail."""
    from .duration import MIN_FRAMES, PLATEAU

    n = len(enter) - 1
    best = np.full(n + 1, -np.inf)
    ptr = np.zeros(n + 1, dtype=index.dtype)
    if n >= PLATEAU:
        best[PLATEAU:], ptr[PLATEAU:] = prefix_max(enter[:-PLATEAU], index[:-PLATEAU])
    for d, penalty in enumerate(penalties, MIN_FRAMES):
        candidate = enter[:-d] + penalty
        better = candidate >= best[d:]
        np.copyto(best[d:], candidate, where=better)
        np.copyto(ptr[d:], index[:-d], where=better)
    return best[MIN_FRAMES:], ptr[MIN_FRAMES:]


def align(scores, rows, minimum=4, prior=None, onset_scale=1.0, unit_evidence=None):
    """Maximize acoustic and transition scores using prefix maxima over possible starts."""
    n = len(scores)
    count = sum(map(len, rows))
    if not count or n < count * minimum:
        raise ValueError("Audio quá ngắn so với số âm tiết.")
    if n * count > 40000000 or n > 65534:
        raise ValueError("Bài quá dài. Hãy chia thành các đoạn ngắn hơn.")
    index = np.arange(n + 1, dtype=np.int32)
    clock = index.astype("f")
    starts = np.zeros((count, n + 1), np.uint16)
    links = np.empty_like(starts)
    prev = np.full(n + 1, -np.inf)
    prev[0] = 0
    act, on, off = scores[:, -3:].T.clip(-5, 5)
    begin = np.r_[on, on[-1]] * (1.35 * onset_scale)
    finish = np.r_[off, off[-1]] * 1.15
    unit = 0
    for row in rows:
        for j, text in enumerate(row):
            vowel, init = classes(text)
            phone = (scores[:, vowel] + 1.55) * 0.20 + (
                scores[:, len(VOWELS) + init] + 2.5
            ) * 0.105
            frame = 0.12 * act + np.clip(phone, -1.6, 0.65) - 0.12
            if unit_evidence is not None:
                extra = unit_evidence(text)
                if extra is not None:
                    if extra.shape != (n,) or not np.isfinite(extra).all():
                        raise ValueError("Invalid supplied-unit acoustic evidence")
                    frame = frame + extra
            sums = np.r_[0.0, np.cumsum(frame, dtype=float)]
            # Enter a gap from a previous end or continue at that exact boundary.
            fee, rent = (2.3, 0.065) if j else (0.0, 0.0)
            gap, source = prefix_max(prev + rent * clock, index)
            gap -= fee + rent * clock
            links[unit] = np.where(prev >= gap, index, source)
            enter = np.maximum(prev, gap) + begin - sums
            # A unit [s,t) contributes sums[t]-sums[s], s <= t-minimum.
            if prior is None:
                val, ptr = prefix_max(enter[:-minimum], index[:-minimum])
            else:
                if minimum != 4:
                    raise ValueError("Duration model requires the four-frame minimum")
                final = j == len(row)-1
                penalties = prior.penalties(text, final)
                if hasattr(prior, "tail"):
                    from .duration_tail import duration_tail_max
                    cap, slope = prior.tail(text, final)
                    val, ptr = duration_tail_max(enter, index, penalties, cap, slope)
                else:
                    val, ptr = duration_max(enter, index, penalties)
            starts[unit, minimum:] = ptr
            prev[:minimum] = -np.inf
            prev[minimum:] = val + sums[minimum:] + finish[minimum:]
            unit += 1
    end = int(prev.argmax())
    spans = []
    for i in reversed(range(count)):
        start = int(starts[i, end])
        spans.append((start, end))
        end = int(links[i, start])
    return spans[::-1]


def project(scores, rows, duration, tag="k", offset=0, prior=None, onset_scale=1.0, unit_evidence=None):
    from .review import unit_reasons

    spans = iter(align(scores, rows, prior=prior, onset_scale=onset_scale, unit_evidence=unit_evidence))
    lines = []
    for i, row in enumerate(rows):
        words = []
        for text in row:
            a, b = next(spans)
            start = offset + 2 * a
            end = min(offset + 2 * b, duration)
            # A local onset strength for inspection, not a calibrated probability.
            strength = round(
                float(1 / (1 + np.exp(-np.clip(scores[a, -2], -10, 10)))), 4
            )
            words.append(
                {
                    "start": start,
                    "end": end,
                    "text": text,
                    "plain": False,
                    "prob": strength,
                    "dip": 0.0,
                    "segment": i,
                }
            )
        review_reasons = sorted(unit_reasons(words))
        a, b = words[0]["start"], words[-1]["end"]
        lines.append(
            {
                "start": a,
                "end": b,
                "words": words,
                "text": "".join(row),
                "review": bool(review_reasons),
                "review_reasons": review_reasons,
                "label": f"{timestamp(a)}  –  {timestamp(b)}",
            }
        )
    return {"lines": lines, "ass": render(lines, tag), "duration": duration}


def parse_lyrics(lyrics):
    lines = [line.strip() for line in lyrics.splitlines() if line.strip()]
    if not any("-->" in line for line in lines):
        return tokenize(lyrics), None
    windows = []
    rows = []
    for line in lines:
        fields = line.split(maxsplit=3)
        if len(fields) != 4 or fields[1] != "-->":
            raise ValueError(
                "Cần mốc cho mọi câu. Ví dụ 0:00:01.00 --> 0:00:03.00 ka|na"
            )
        a, b = read_time(fields[0]), read_time(fields[2])
        if b <= a or (windows and a < windows[-1][1]):
            raise ValueError("Các câu phải theo thứ tự, không chồng nhau.")
        windows.append((a, b))
        rows.extend(tokenize(fields[3]))
    return rows, windows


def within_lines(scores, rows, duration, windows, tag="k", *, prior=None, onset_scale=1.0):
    lines = []
    for i, (row, (a, b)) in enumerate(zip(rows, windows, strict=True)):
        if b > duration:
            raise ValueError("Mốc câu vượt quá thời lượng audio.")
        clip = scores[a // 2 : (b + 1) // 2]
        line = project(clip, [row], b, tag, 2 * (a // 2), prior=prior, onset_scale=onset_scale)["lines"][0]
        line["start"], line["end"] = a, b
        line["label"] = f"{timestamp(a)}  –  {timestamp(b)}"
        for w in line["words"]:
            w["start"] = max(w["start"], a)
            w["segment"] = i
        lines.append(line)
    return {"lines": lines, "ass": render(lines, tag), "duration": duration}


def run(path, lyrics, track=0, tag="k", checkpoint=MODEL, *, device="cpu", use_manual_fusion=True):
    try:
        import torch

        from .network import load_model, predict
    except ImportError as e:
        raise ValueError("Hãy cài đặt PyTorch bằng train_v2.bat.") from e
    from ..recognize import decode

    torch.set_num_threads(4)
    rows, windows = parse_lyrics(lyrics)
    model, _ = load_model(checkpoint)
    audio = decode(path, track)
    if len(audio) > 65534 * 320 or (
        not windows and len(audio) * sum(map(len, rows)) > 40000000 * 320
    ):
        raise ValueError("Bài quá dài. Hãy chia thành các đoạn ngắn hơn.")
    base = features(audio)
    scores = predict(model, base)
    duration = (len(audio) + 159) // 160
    info = {"status": "off"}
    result = None
    if use_manual_fusion:
        from .manual_fusion import apply_installed
        result, info = apply_installed(scores, base, audio, rows, duration, tag,
                                       checkpoint, windows, device)
    if result is None:
        result = (within_lines(scores, rows, duration, windows, tag) if windows
                  else project(scores, rows, duration, tag))
    return {**result, "manual_fusion": info}
