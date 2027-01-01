"""Local, bounded, ephemeral manual-editor audio waveform extraction."""
import asyncio
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore

import numpy as np
from fastapi import APIRouter, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from ..workspace_guard import PROJECT, inside

MAX_UPLOAD = 2 * 1024**3
MAX_DURATION_CS = 30 * 60 * 100
SAMPLE_RATE = 16000
SAMPLES_PER_CS = SAMPLE_RATE // 100
MAX_SAMPLES = MAX_DURATION_CS * SAMPLES_PER_CS
UPLOAD_TIMEOUT = 180
DECODE_TIMEOUT = 120
DISK_RESERVE = 128 * 1024**2
# Only self-contained media demuxers; no playlists, concat, subtitles,
# arbitrary protocols or user-provided decoder flags.
FORMATS = {
    "wav": "wav", "mp3": "mp3", "m4a": "mov", "aac": "aac",
    "ogg": "ogg", "opus": "ogg", "flac": "flac", "wma": "asf",
    "aiff": "aiff", "aif": "aiff", "mka": "matroska",
    "mp4": "mov", "mkv": "matroska", "webm": "matroska",
    "mov": "mov", "avi": "avi", "flv": "flv", "ts": "mpegts",
    "mpeg": "mpeg", "m4v": "mov",
}
BUSY = BoundedSemaphore(1)


def ffmpeg_executable():
    """Reuse the already installed offline FFmpeg dependency; never download."""
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError, OSError):
        ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise HTTPException(503, "Local FFmpeg is unavailable")
    return ffmpeg


def format_for(extension):
    key = extension.lower().removeprefix(".")
    if key not in FORMATS:
        raise HTTPException(422, "Unsupported waveform media extension")
    return key, FORMATS[key]


def sample_peaks(pcm):
    """One absolute full-scale peak per centisecond; no normalization to song max."""
    if not pcm or len(pcm) % 2:
        raise HTTPException(422, "No valid decoded audio samples")
    samples = np.frombuffer(pcm, dtype="<i2")
    if len(samples) > MAX_SAMPLES:
        raise HTTPException(413, "Audio exceeds the 30-minute waveform limit")
    blocks, remaining = divmod(len(samples), SAMPLES_PER_CS)
    whole = samples[:blocks * SAMPLES_PER_CS].reshape(blocks, SAMPLES_PER_CS)
    # Promote extrema, not all samples: int16 -32768 must not overflow.
    values = np.maximum(whole.max(axis=1).astype(np.int32),
                        -whole.min(axis=1).astype(np.int32)).tolist() if blocks else []
    if remaining:
        tail = samples[-remaining:]
        values.append(max(int(tail.max()), -int(tail.min())))
    peaks = [round(v / 32768.0, 5) for v in values]
    return {"duration_cs": len(peaks), "step_cs": 1, "peaks": peaks, "sample_rate": SAMPLE_RATE}


def decoder_command(path, demuxer, executable):
    # Fixed input file, explicit demuxer and allowlists; no network or shell.
    # MOV external data references are disabled explicitly, including absolute
    # paths. Other allowed demuxers are self-contained; not an OS sandbox.
    opts = [executable, "-hide_banner", "-nostdin", "-loglevel", "error",
            "-max_alloc", str(128 * 1024**2),
            "-protocol_whitelist", "file,pipe",
            "-format_whitelist", demuxer,
            "-probesize", str(16 * 1024**2), "-analyzeduration", "10000000",
            "-threads", "2", "-f", demuxer]
    if demuxer == "mov":
        opts += ["-enable_drefs", "0", "-use_absolute_path", "0"]
    # Keep timestamps on a zero-based media clock; resample continuous mono
    # audio, including legitimate initial silence before a delayed audio track.
    # Decode slightly past the limit so overlong recordings are rejected, not
    # silently clipped. Bound PCM output even for malformed timestamps.
    return opts + ["-i", str(path), "-map", "0:a:0", "-vn", "-sn", "-dn",
                   "-copyts", "-start_at_zero", "-filter_threads", "1",
                   "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", str(SAMPLE_RATE),
                   "-t", str(MAX_DURATION_CS / 100 + .02), "-fs", str((MAX_SAMPLES + 320) * 2),
                   "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"]


def decode(path, demuxer):
    executable = ffmpeg_executable()
    cmd = decoder_command(path, demuxer, executable)
    try:
        # Output is bounded by -t and -fs. Do not return or retain FFmpeg error
        # messages, which can contain local paths, embedded tags or filenames.
        result = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, shell=False,
                                check=False, timeout=DECODE_TIMEOUT, cwd=path.parent)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Local waveform decoding timed out") from None
    except OSError:
        raise HTTPException(503, "Local FFmpeg is unavailable") from None
    if result.returncode:
        raise HTTPException(422, "Media has no readable audio or is unsupported")
    return sample_peaks(result.stdout)


def temporary_root():
    root = PROJECT.resolve()
    outputs = root / "outputs"
    base = outputs / "manual-waveform"
    # Reject symlink/junction redirection even to another in-workspace folder.
    if inside(root, outputs) != outputs or inside(root, base) != base:
        raise ValueError("Waveform storage outside intended workspace outputs")
    base.mkdir(parents=True, exist_ok=True)
    if inside(root, base) != base:
        raise ValueError("Waveform storage path changed")
    return base


async def extract_request(request, extension):
    key, demuxer = format_for(extension)
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/octet-stream":
        raise HTTPException(415, "Waveform requires a binary media request")
    raw_length = request.headers.get("content-length")
    expected = None
    if raw_length is not None:
        try:
            expected = int(raw_length)
        except ValueError:
            raise HTTPException(400, "Invalid waveform request length") from None
        if expected < 0:
            raise HTTPException(400, "Invalid waveform request length")
        if expected == 0:
            raise HTTPException(422, "The uploaded file is empty")
        if expected > MAX_UPLOAD:
            raise HTTPException(413, "Waveform media exceeds the 2 GiB upload limit")
    if not BUSY.acquire(blocking=False):
        raise HTTPException(409, "Another local waveform extraction is running")
    try:
        root = temporary_root()
        free = shutil.disk_usage(root).free
        if free < (expected if expected is not None else MAX_UPLOAD) + DISK_RESERVE:
            raise HTTPException(507, "Not enough free workspace storage for waveform extraction")
        with TemporaryDirectory(prefix="request-", dir=root) as directory:
            path = Path(directory) / ("media." + key)
            copied = 0
            try:
                async with asyncio.timeout(UPLOAD_TIMEOUT):
                    with path.open("xb") as stream:
                        async for chunk in request.stream():
                            copied += len(chunk)
                            if copied > MAX_UPLOAD:
                                raise HTTPException(413, "Waveform media exceeds the 2 GiB upload limit")
                            if expected is not None and copied > expected:
                                raise HTTPException(400, "Waveform request length differs")
                            if chunk:
                                stream.write(chunk)
            except TimeoutError:
                raise HTTPException(504, "Waveform media upload timed out") from None
            except ClientDisconnect:
                raise HTTPException(400, "Waveform media upload disconnected") from None
            if not copied:
                raise HTTPException(422, "The uploaded file is empty")
            if expected is not None and copied != expected:
                raise HTTPException(400, "Waveform request length differs")
            # AnyIO's thread call is non-abandoning by default. On disconnect
            # after upload, decoding may finish up to DECODE_TIMEOUT, then
            # TemporaryDirectory removes the input before releasing the slot.
            return await run_in_threadpool(decode, path, demuxer)
    except OSError:
        raise HTTPException(507, "Workspace waveform storage is unavailable") from None
    except ValueError:
        raise HTTPException(507, "Workspace waveform storage is unavailable") from None
    finally:
        BUSY.release()


def install_waveform(router: APIRouter):
    """Installed on the existing authenticated API router, never a public asset."""
    @router.post("/manual/waveform", openapi_extra={
        "requestBody": {"required": True, "content": {
            "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}},
    })
    async def manual_waveform(request: Request, extension: str = Query(..., max_length=8)):
        return await extract_request(request, extension)
