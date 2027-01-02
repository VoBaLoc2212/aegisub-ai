"""Decode the chosen audio stream once. All later times are integer centiseconds."""

import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np


# This is the product/API stream-index contract, not a caller-supplied FFmpeg
# stream-specifier grammar. The command receives only a server-owned literal
# selector from this finite table. No conversion or interpolation of the
# supplied object is used to construct a command argument.
MAX_AUDIO_TRACK = 100
_AUDIO_STREAM_SELECTORS = tuple("0:a:" + str(index) for index in range(MAX_AUDIO_TRACK + 1))


def audio_stream_selector(track):
    # bool, float, strings and int subclasses with custom behavior are not
    # valid Python API selectors. HTTP/CLI parsing yields ordinary integers.
    if type(track) is not int or not 0 <= track <= MAX_AUDIO_TRACK:
        raise ValueError("Audio track must be an integer from 0 to 100.")
    return _AUDIO_STREAM_SELECTORS[track]


def ffmpeg_executable():
    # Resolve the locally installed dependency, not a caller-supplied binary.
    ff = shutil.which("ffmpeg")
    if not ff:
        import imageio_ffmpeg

        ff = imageio_ffmpeg.get_ffmpeg_exe()
    # The imageio fallback may return a command name rather than a path.
    # Never launch a Windows .bat/.cmd file via CreateProcess/shell fallback.
    executable = Path(ff)
    if not executable.is_absolute():
        ff = shutil.which(str(executable))
        if not ff:
            raise ValueError("Local FFmpeg is unavailable.")
        executable = Path(ff)
    try:
        executable = executable.resolve(strict=True)
    except (OSError, RuntimeError):
        raise ValueError("Local FFmpeg is unavailable.") from None
    if not executable.is_file() or (os.name == "nt" and executable.suffix.lower() != ".exe"):
        raise ValueError("Local FFmpeg executable is invalid.")
    return str(executable)


def decode(path, track=0, vocals=False):
    stream = audio_stream_selector(track)
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError("Kiểm tra lại tệp và số thứ tự kênh âm thanh.")
    ff = ffmpeg_executable()
    # first_pts accounts for audio streams that start later than the video.
    rate, channels = ("44100", "2") if vocals else ("16000", "1")
    args = [
        ff,
        "-nostdin",
        "-v",
        "error",
        "-protocol_whitelist",
        "file,pipe",
        "-i",
        str(path),
        "-map",
        stream,
        "-vn",
        "-sn",
        "-dn",
        "-af",
        f"aresample={rate}:async=1:first_pts=0",
        "-ac",
        channels,
        "-ar",
        rate,
        "-f",
        "f32le",
        "pipe:1",
    ]
    run = subprocess.run(args, capture_output=True, check=False, shell=False)
    if run.returncode or not run.stdout:
        detail = run.stderr.decode(errors="replace")[-380:]
        raise ValueError(
            "Không đọc được audio. Hãy kiểm tra định dạng và track. " + detail
        )
    pcm = np.frombuffer(run.stdout, dtype="<f4")
    if vocals:
        from .vocals import isolate

        return isolate(pcm, ff)
    return pcm.copy()


@lru_cache(maxsize=1)
def engine(size, device):
    from faster_whisper import WhisperModel

    return WhisperModel(
        size,
        device=device,
        compute_type="int8" if device == "cpu" else "float16",
        cpu_threads=min(8, os.cpu_count() or 4),
    )


def dips(audio):
    # 10 ms RMS. Use relative local energy so input gain does not set the threshold.
    a = np.pad(audio, (0, (-len(audio)) % 160)).reshape(-1, 160)
    return np.sqrt(np.mean(a * a, axis=1))


def extract(segments, energy):
    words = []
    limit = len(energy)
    for sid, seg in enumerate(segments):
        candidates = [
            (w.word, w.start, w.end, w.probability, False)
            for w in (seg.words or [])
            if w.word.strip()
        ]
        if not candidates or any(
            a is None or b is None or b <= a for _, a, b, _, _ in candidates
        ):
            # Never invent individual word timestamps for an unaligned phrase.
            candidates = [(seg.text, seg.start, seg.end, 0.0, True)]
        for text, a, b, p, plain in candidates:
            start = max(round(a * 100), words[-1]["end"] if words else 0)
            end = min(limit, round(b * 100))
            if end <= start or not text.strip():
                continue
            local = energy[max(0, end - 32) : end + 32]
            near = energy[max(0, end - 5) : end + 6]
            if not energy[start:end].size or energy[start:end].max() < 1e-5:
                continue
            dip = 1 - np.percentile(near, 25) / (np.percentile(local, 85) + 1e-7)
            words.append(
                {
                    "text": text,
                    "start": start,
                    "end": end,
                    "segment": sid,
                    "prob": round(float(p or 0), 4),
                    "plain": plain,
                    "dip": round(float(np.clip(dip, 0, 1)), 4),
                }
            )
    return words


def recognize(
    path, size="small", language="vi", device="cpu", track=0, prompt="", vocals=False
):
    audio = decode(path, track, vocals)
    energy = dips(audio)
    if energy.max() < 1e-5:
        raise ValueError("Track đang im lặng. Hãy chọn track khác.")
    segments, info = engine(size, device).transcribe(
        audio,
        language=None if language == "auto" else language,
        word_timestamps=True,
        beam_size=5,
        condition_on_previous_text=False,
        vad_filter=False,
        initial_prompt=prompt.strip() or None,
    )
    words = extract(segments, energy)
    if not words:
        raise ValueError(
            "Không nhận được từ nào. Thử chọn đúng ngôn ngữ hoặc dùng bản tách giọng."
        )
    return {
        "format": "aegisub-words-1",
        "language": info.language,
        "duration": len(energy),
        "words": words,
    }
