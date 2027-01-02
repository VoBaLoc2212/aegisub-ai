"""Browser-based desktop UI. Start on a random loopback port."""

import json
import secrets
import shutil
import socket
import webbrowser
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Timer
from typing import Literal

import uvicorn
from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from aegisub_ai.backend.manager import ComputeLock
from aegisub_ai.learn import train
from aegisub_ai.pipeline import export_project, resolve_model
from aegisub_ai.recognize import MAX_AUDIO_TRACK, recognize

ROOT = Path(__file__).resolve().parent
TOKEN = secrets.token_hex(24)
LOCK = ComputeLock(ROOT / "outputs" / "ai-compute.lock")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.headers.get("host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
        return JSONResponse({"error": "Host không hợp lệ"}, status_code=403)
    if request.method != "GET" and request.headers.get("x-aegisub") != TOKEN:
        return JSONResponse({"error": "Tải lại trang để kết nối."}, status_code=403)
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001  Surface backend errors in the local UI.
        return JSONResponse({"error": str(exc) or type(exc).__name__}, status_code=400)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/", response_class=HTMLResponse)
def page():
    return (ROOT / "index.html").read_text(encoding="utf-8").replace("__TOKEN__", TOKEN)


@app.get("/demo")
def demo():
    return json.loads(
        (ROOT / "examples" / "demo.words.json").read_text(encoding="utf-8")
    )


@app.post("/read")
def read(
    media: UploadFile,
    language: str = Form("vi"),
    device: Literal["cpu", "cuda"] = Form("cpu"),
    size: Literal["tiny", "base", "small", "medium", "large-v3"] = Form("small"),
    vocals: bool = Form(False),
    track: int = Form(0, ge=0, le=MAX_AUDIO_TRACK),
    prompt: str = Form("", max_length=300),
):
    with LOCK, TemporaryDirectory() as folder:
        path = Path(folder) / "input.media"
        with path.open("wb") as f:
            shutil.copyfileobj(media.file, f)
        return recognize(
            path,
            resolve_model(size),
            language,
            device,
            track,
            prompt,
            vocals,
        )


def karaoke_versions(result, timing_only=False):
    from aegisub_ai.ass import render

    result["versions"] = {"off": render(result["lines"], "off")}
    if not timing_only:
        result["versions"]["kf"] = render(result["lines"], "kf")
        result["versions"]["k"] = result["ass"]
    result.pop("ass")
    return result


@app.post("/v2/auto")
def automatic_romaji(
    media: UploadFile,
    track: int = Form(0, ge=0, le=MAX_AUDIO_TRACK),
    size: Literal["base", "small", "medium", "large-v3"] = Form("small"),
    device: Literal["cpu", "cuda"] = Form("cpu"),
    vocals: bool = Form(False),
    refine: bool = Form(True),
    recover: bool | None = Form(None),
    calibrate: bool = Form(True),
    phrase_end: bool = Form(True),
    timing_only: bool = Form(False),
):
    from aegisub_ai.v2.automatic import run_auto

    with LOCK, TemporaryDirectory() as folder:
        path = Path(folder) / "input.media"
        with path.open("wb") as f:
            shutil.copyfileobj(media.file, f)
        options = {"track": track, "size": size, "device": device, "vocals": vocals, "refine": refine}
        if recover is not None:
            options["recover"] = recover
        if not calibrate:
            options["calibrate"] = False
        if not phrase_end:
            options["use_phrase_end"] = False
        if timing_only:
            options["tag"] = "off"
        return karaoke_versions(run_auto(path, **options), timing_only)


@app.post("/v2/align")
def align_romaji(
    media: UploadFile,
    lyrics: str = Form(min_length=1, max_length=30000),
    track: int = Form(0, ge=0, le=MAX_AUDIO_TRACK),
    timing_only: bool = Form(False),
):
    from aegisub_ai.v2.align import run

    with LOCK, TemporaryDirectory() as folder:
        path = Path(folder) / "input.media"
        with path.open("wb") as f:
            shutil.copyfileobj(media.file, f)
        result = run(path, lyrics, track, tag="off") if timing_only else run(path, lyrics, track)
        return karaoke_versions(result, timing_only)


class RenderRequest(BaseModel):
    lines: list[dict] = Field(min_length=1, max_length=10000)
    karaoke: bool = False
    tag: Literal["k", "kf"] = "kf"


@app.post("/render/ass")
def render_timed_ass(config: RenderRequest):
    from aegisub_ai.subtitle_export import render_ass

    return {"ass": render_ass(config.lines, karaoke=config.karaoke, tag=config.tag)}


class Settings(BaseModel):
    data: dict
    model: dict | None = None
    tag: Literal["kf", "k", "off"] = "kf"
    gap: int = Field(65, ge=5, le=500)
    chars: int = Field(44, ge=8, le=150)


@app.post("/export")
def export(config: Settings):
    return export_project(
        config.data, config.model, config.gap, config.chars, config.tag
    )


@app.post("/train")
def fit(files: list[UploadFile]):
    inputs = {}
    for f in files:
        name = f.filename.casefold()
        if name in inputs:
            raise ValueError(f"Trùng tên tệp {name}")
        inputs[name] = f.file.read().decode("utf-8-sig")
    pairs = []
    for name, value in inputs.items():
        if name.endswith(".words.json"):
            target = name[:-11] + ".ass"
            if target not in inputs:
                raise ValueError(f"Thiếu {target}")
            pairs.append((name, json.loads(value), inputs[target]))
        elif not name.endswith(".ass") or name[:-4] + ".words.json" not in inputs:
            raise ValueError(f"Thiếu cặp cho {name}. Chỉ chọn .words.json và .ass.")
    return train(pairs)


if __name__ == "__main__":
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    print("Mở trong trình duyệt:", url, flush=True)
    Timer(1.2, webbrowser.open, args=(url,)).start()
    uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=[sock])
