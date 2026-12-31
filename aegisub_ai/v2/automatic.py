"""Japanese ASR, local dictionary readings and acoustic karaoke alignment."""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..ass import render
from ..pipeline import resolve_model
from ..recognize import decode
from .align import project
from .features import MODEL, features
from .japanese import dictionary, phrases
from .review import LOW_ASR, UNCERTAIN_READING, drift_reasons, mark, reasons


@dataclass
class Phrase:
    start: int
    end: int
    text: str
    rows: list[list[str]]
    review: bool
    review_reasons: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def transcriber(size, device):
    from faster_whisper import WhisperModel

    location = resolve_model(size)
    options = {
        "device": device,
        "compute_type": "int8" if device == "cpu" else "float16",
        "cpu_threads": 4,
    }
    try:
        return WhisperModel(location, local_files_only=True, **options)
    except (OSError, ValueError):
        return WhisperModel(location, **options)


def candidates(segments, scores):
    """Read ASR in chronological order. Discard weak silence and subtitle boilerplate."""
    found = []
    skipped = 0
    for seg in segments:
        text = seg.text.strip()
        a = max(0, round(float(seg.start) * 50))
        b = min(len(scores), round(float(seg.end) * 50))
        if (
            b <= a
            or not text
            or (seg.no_speech_prob > 0.78 and seg.avg_logprob < -0.65)
        ):
            skipped += 1
            continue
        activity = scores[max(0, a - 15) : b + 15, -3]
        voiced = float((activity > 0).mean())
        if voiced < 0.06 or re.fullmatch(
            r"(?:ご視聴ありがとうございました|チャンネル登録お願いします)[。!！ ]*",
            text,
        ):
            skipped += 1
            continue
        if found and text == found[-1].text and a < found[-1].end - 10:
            skipped += 1
            continue
        rows, flag = phrases(text)
        if not rows:
            skipped += 1
            continue
        confidence = [
            w.probability for w in (seg.words or []) if w.probability is not None
        ]
        low_asr = (
            voiced < 0.35
            or seg.avg_logprob < -0.75
            or seg.no_speech_prob > 0.55
            or not confidence
            or np.mean(confidence) < 0.55
        )
        codes = tuple(code for active, code in
                      [(flag, UNCERTAIN_READING), (low_asr, LOW_ASR)] if active)
        found.append(Phrase(a, b, text, rows, bool(codes), codes))
    return found, skipped


def regions(items, size):
    """Group nearby ASR phrases and leave quiet breaks outside the search."""
    groups = []
    for p in items:
        if (
            not groups
            or p.start - groups[-1][-1].end > 50
            or p.end - groups[-1][0].start > 900
        ):
            groups.append([])
        groups[-1].append(p)
    prev = 0
    for i, group in enumerate(groups):
        end = group[-1].end
        right = (end + groups[i + 1][0].start) // 2 if i + 1 < len(groups) else size
        left = max(prev, group[0].start - 55)
        stop = min(right, end + 55, size)
        yield group, left, stop
        prev = max(prev, stop)


def automatic_project(scores, segments, duration, tag="k"):
    found, skipped = candidates(segments, scores)
    lines = []
    source = []
    for group, left, stop in regions(found, len(scores)):
        rows = [row for p in group for row in p.rows]
        count = sum(map(len, rows))
        if stop - left < 4 * count:
            # Keep unreliable source text in the review data rather than squeezing
            # units into fewer frames than the acoustic model permits.
            skipped += len(group)
            source.extend(
                {
                    "japanese": p.text,
                    "start": 2 * p.start,
                    "end": min(duration, 2 * p.end),
                    "rows": [],
                }
                for p in group
            )
            continue
        block = project(scores[left:stop], rows, duration, tag, 2 * left)
        offset = 0
        for p in group:
            ids = []
            for line in block["lines"][offset : offset + len(p.rows)]:
                i = len(lines)
                ids.append(i)
                mark(line, reasons(line) | set(p.review_reasons)
                     | drift_reasons(line, 2 * p.start, min(duration, 2 * p.end)))
                line["source_index"] = len(source)
                for unit in line["words"]:
                    unit["segment"] = i
                lines.append(line)
            offset += len(p.rows)
            source.append(
                {
                    "japanese": p.text,
                    "start": 2 * p.start,
                    "end": min(duration, 2 * p.end),
                    "rows": ids,
                    "region_frames": [left, stop],
                }
            )
    if not lines:
        raise ValueError(
            "Không tìm thấy câu hát tiếng Nhật đủ rõ. Kiểm tra track hoặc thử tách giọng hát."
        )
    return {
        "lines": lines,
        "ass": render(lines, tag),
        "duration": duration,
        "transcript": source,
        "skipped": skipped,
    }


def run_auto(
    path, track=0, tag="k", checkpoint=MODEL, size="small", device="cpu", vocals=False,
    refine=True, lyrics_checkpoint=None, use_duration=True, use_onset=True,
    recover=None, calibrate=True, use_phrase_end=True,
):
    try:
        import torch

        from .network import load_model, predict
    except ImportError as exc:
        raise ValueError("Cài đặt requirements-v2.txt để dùng Romaji tự động.") from exc
    torch.set_num_threads(4)
    dictionary()
    model, _ = load_model(checkpoint)
    original = decode(path, track)
    if len(original) > 65534 * 320:
        raise ValueError("Bản ghi quá dài. Hãy chia thành các đoạn dưới 21 phút.")
    if not len(original) or np.max(np.abs(original)) < 1e-5:
        raise ValueError("Track đang im lặng. Hãy chọn track khác.")
    audio = decode(path, track, True) if vocals else original
    base = features(original)
    scores = predict(model, base)
    whisper = transcriber(size, device)
    segments, _ = whisper.transcribe(
        audio,
        language="ja",
        task="transcribe",
        word_timestamps=True,
        beam_size=5,
        temperature=0.0,
        condition_on_previous_text=False,
        vad_filter=False,
    )
    segments = list(segments)
    result = automatic_project(scores, segments, (len(original) + 159) // 160, tag)
    weights = Path(lyrics_checkpoint) if lyrics_checkpoint is not None else Path("models/romaji-asr.pt")
    hidden = None
    if refine and size == "small" and not vocals and weights.is_file():
        try:
            from ..lyrics.refine import refine_audio

            refined, hidden = refine_audio(result, scores, segments, original, tag, device, weights,
                                           return_hidden=True)
            if use_duration:
                from .duration import apply_installed
                result = apply_installed(refined, scores, tag, checkpoint, weights,
                                         base=base, hidden=hidden, use_onset=use_onset)
            else:
                result = refined
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            # An optional local checkpoint must not block the original workflow.
            result["refinement"] = {"status": "fallback", "reason": type(exc).__name__}
    else:
        result["refinement"] = {"status": "off"}
    from .quality import apply_quality
    return apply_quality(result,base,scores,hidden,original,whisper,checkpoint,weights,tag,
                         recover=recover,calibrate=calibrate,use_phrase_end=use_phrase_end)
