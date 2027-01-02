"""Browser-based desktop UI. Start on a random loopback port."""

import json
import logging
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
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from aegisub_ai.backend.manager import ComputeLock
from aegisub_ai.desktop_inputs import (
    TRAIN_MAX_TOTAL_BYTES,
    RenderRequest,
    TrainingData,
    read_training_text,
    training_form,
)
from aegisub_ai.learn import train
from aegisub_ai.pipeline import export_project, resolve_model
from aegisub_ai.recognize import MAX_AUDIO_TRACK, recognize

ROOT = Path(__file__).resolve().parent
TOKEN = secrets.token_hex(24)
LOCK = ComputeLock(ROOT / "outputs" / "ai-compute.lock")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


# SEC07: public diagnostics are selected from reviewed, server-owned text.
# Unknown ValueError messages are not automatically trusted. Never stringify
# exceptions, return exception args, or forward a nested cause to the browser.
_LOG = logging.getLogger(__name__)
_UNEXPECTED = "Không thể hoàn thành yêu cầu. Vui lòng thử lại."
_INVALID_REQUEST = "Dữ liệu yêu cầu không hợp lệ. Kiểm tra các trường và giới hạn."
_SAFE_VALIDATION_MESSAGES = (
    "Audio track must be an integer from 0 to 100.",
    "Local FFmpeg is unavailable.",
    "Local FFmpeg executable is invalid.",
    "Kiểm tra lại tệp và số thứ tự kênh âm thanh.",
    "Không đọc được audio. Hãy kiểm tra định dạng và track.",
    "Mốc ASS không hợp lệ. Hãy kiểm tra định dạng thời gian.",
    "Mô hình tách giọng sai phiên bản hoặc tải dở. Kiểm tra và tải lại.",
    "Track đang im lặng. Hãy chọn track khác.",
    "Không nhận được từ nào. Thử chọn đúng ngôn ngữ hoặc dùng bản tách giọng.",
    "Audio quá ngắn so với số âm tiết.",
    "Bài quá dài. Hãy chia thành các đoạn ngắn hơn.",
    "Bản ghi quá dài. Hãy chia thành các đoạn dưới 21 phút.",
    "Các câu phải theo thứ tự, không chồng nhau.",
    "Mốc câu vượt quá thời lượng audio.",
    "Cần mốc cho mọi câu. Ví dụ 0:00:01.00 --> 0:00:03.00 ka|na",
    "Cần lời Romaji, mỗi câu một dòng.",
    "Mỗi phần giữa hai dấu | phải có chữ Latin.",
    "Hãy nhập lời Romaji.",
    "Cần audio mono hợp lệ.",
    "Hãy cài đặt PyTorch bằng train_v2.bat.",
    "Cài đặt requirements-v2.txt để dùng Romaji tự động.",
    "Chưa có mô hình Romaji. Hãy chạy train_v2.bat.",
    "Không tìm thấy câu hát tiếng Nhật đủ rõ. Kiểm tra track hoặc thử tách giọng hát.",
    "UVR model is not staged locally; disable vocal separation in offline mode.",
    "Không xác minh được mô hình tách giọng. Có thể tắt tách giọng để tiếp tục.",
    "Không khởi tạo được mô hình UVR.",
    "Bản tách giọng lệch thời lượng.",
    "Cần tệp .words.json gốc do ứng dụng tạo.",
    "Dữ liệu từ hoặc mốc thời gian không hợp lệ.",
    "Sai định dạng mô hình ngắt câu.",
    "Trọng số không hợp lệ.",
    "Các giới hạn phải lớn hơn 0.",
    "Cần tệp ASS v4+ với đủ 10 trường Dialogue.",
    "Có câu không có thời lượng.",
    "Cần một lớp lời hát với các dòng Dialogue không chồng nhau.",
    "Kiểu karaoke không hợp lệ.",
    "Invalid karaoke tag",
    "No timed subtitle lines to export",
    "Quá ít từ khớp câu. Kiểm tra tên cặp dữ liệu và độ lệch thời gian.",
    "Cần ít nhất 3 chỗ ngắt và 5 cặp từ cùng câu khớp dữ liệu.",
)
# Typed, fixed client messages for validation owned by this entry point.
_TRAIN_MESSAGES = {
    "filename": "Cần tên tệp hợp lệ.",
    "duplicate": "Trùng tên tệp. Chỉ chọn một tệp cho mỗi tên.",
    "missing_pair": "Thiếu cặp tệp. Chỉ chọn các cặp .words.json và .ass.",
    "encoding": "Dữ liệu tệp phải dùng mã hóa UTF-8.",
    "json": "Tệp .words.json không phải JSON hợp lệ.",
    "schema": "Dữ liệu từ hoặc mốc thời gian không hợp lệ.",
    "format": "Cần tệp .words.json gốc do ứng dụng tạo.",
}
_FORM_MESSAGES = {
    "track": "Track âm thanh phải là số nguyên từ 0 đến 100.",
    "media": "Cần chọn tệp audio hoặc video hợp lệ.",
    "files": "Cần chọn các tệp .words.json và .ass.",
    "lyrics": "Cần nhập lời hợp lệ, trong giới hạn 30.000 ký tự.",
    "lines": "Cần danh sách câu phụ đề hợp lệ.",
    "tag": "Kiểu karaoke không hợp lệ.",
    "device": "Thiết bị không hợp lệ. Hãy chọn cpu hoặc cuda.",
    "size": "Kích thước mô hình không hợp lệ.",
    "prompt": "Gợi ý nhận diện vượt quá giới hạn hoặc không hợp lệ.",
}


class _TrainInputError(ValueError):
    """Private error code, not caller-controlled diagnostic text."""


def _expected_validation(exc):
    if type(exc) is _TrainInputError and len(exc.args) == 1 and type(exc.args[0]) is str:
        # The values are fixed messages; the private code is never returned.
        for code, public in _TRAIN_MESSAGES.items():
            if exc.args[0] == code:
                return public
        return None
    if type(exc) is not ValueError or len(exc.args) != 1 or type(exc.args[0]) is not str:
        return None
    message = exc.args[0]
    for public in _SAFE_VALIDATION_MESSAGES:
        if message == public:
            return public
    # Existing shared errors append stderr, timestamp text, or a model path.
    # Classify the category but emit a fresh literal, never a slice or suffix.
    if message.startswith("Không đọc được audio. Hãy kiểm tra định dạng và track. "):
        return "Không đọc được audio. Hãy kiểm tra định dạng và track."
    if message.startswith("Mốc ASS không hợp lệ: "):
        return "Mốc ASS không hợp lệ. Hãy kiểm tra định dạng thời gian."
    if message.startswith("Tệp ") and message.endswith(" sai phiên bản hoặc tải dở. Kiểm tra và tải lại."):
        return "Mô hình tách giọng sai phiên bản hoặc tải dở. Kiểm tra và tải lại."
    return None


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, exc: RequestValidationError):
    # Pydantic errors can carry raw input and exception objects in input/ctx.
    # Use only known field identities to select a fixed helpful message.
    message = _INVALID_REQUEST
    for field, public in _FORM_MESSAGES.items():
        if any(error.get("loc") == ("body", field) for error in exc.errors()):
            message = public
            break
    return JSONResponse(
        {"error": message, "detail": [{"loc": ["body"], "msg": message, "type": "value_error"}]},
        status_code=422,
    )


@app.exception_handler(StarletteHTTPException)
async def http_error(_request: Request, exc: StarletteHTTPException):
    # Framework routing/multipart errors and future explicit HTTPExceptions
    # must not become a bypass around the middleware's public error boundary.
    status = exc.status_code
    if type(status) is not int or not 400 <= status <= 599:
        status = 500
    if status == 404:
        return JSONResponse({"detail": "Not Found"}, status_code=status)
    if status == 405:
        headers = {}
        allow = (exc.headers or {}).get("Allow", "")
        if type(allow) is str:
            methods = {part.strip() for part in allow.split(",")}
            safe = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
            if methods and methods.issubset(safe):
                headers["Allow"] = ", ".join(method for method in safe if method in methods)
        return JSONResponse({"detail": "Method Not Allowed"}, status_code=status, headers=headers)
    if status >= 500:
        _LOG.warning("Unexpected legacy desktop request failure.")
        return JSONResponse({"error": _UNEXPECTED}, status_code=status)
    return JSONResponse({"error": _INVALID_REQUEST}, status_code=status)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.headers.get("host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
        response = JSONResponse({"error": "Host không hợp lệ"}, status_code=403)
    elif request.method != "GET" and request.headers.get("x-aegisub") != TOKEN:
        response = JSONResponse({"error": "Tải lại trang để kết nối."}, status_code=403)
    else:
        try:
            response = await call_next(request)
        except Exception as exc:  # noqa: BLE001  Legacy HTTP boundary.
            public = _expected_validation(exc)
            if public is not None:
                response = JSONResponse({"error": public}, status_code=400)
            else:
                # No traceback, exception type/name, request body, path,
                # upload name, credential, or raw exception details in logs.
                _LOG.warning("Unexpected legacy desktop request failure.")
                response = JSONResponse({"error": _UNEXPECTED}, status_code=500)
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


@app.post("/render/ass")
def render_timed_ass(config: RenderRequest):
    from aegisub_ai.subtitle_export import render_ass

    return {
        "ass": render_ass(
            [line.model_dump() for line in config.lines],
            karaoke=config.karaoke, tag=config.tag,
        )
    }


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
async def fit(request: Request):
    form = await training_form(request)
    try:
        return await run_in_threadpool(_fit_uploads, form.getlist("files"))
    finally:
        await form.close()


def _fit_uploads(files):
    inputs = {}
    remaining = TRAIN_MAX_TOTAL_BYTES
    for f in files:
        if not f.filename:
            raise _TrainInputError("filename")
        name = f.filename.casefold()
        if name in inputs:
            raise _TrainInputError("duplicate")
        try:
            inputs[name], size = read_training_text(f.file, remaining)
            remaining -= size
        except UnicodeDecodeError:
            raise _TrainInputError("encoding") from None
    pairs = []
    for name in list(inputs):
        if name not in inputs:
            continue
        if name.endswith(".words.json"):
            target = name[:-11] + ".ass"
            if target not in inputs:
                raise _TrainInputError("missing_pair")
            try:
                data = json.loads(inputs.pop(name))
            except (ValueError, RecursionError):
                raise _TrainInputError("json") from None
            if (
                not isinstance(data, dict)
                or data.get("format") != "aegisub-words-1"
                or not data.get("words")
            ):
                raise _TrainInputError("format")
            try:
                TrainingData.model_validate(data)
            except ValidationError:
                raise _TrainInputError("schema") from None
            pairs.append((name, data, inputs.pop(target)))
        elif not name.endswith(".ass") or name[:-4] + ".words.json" not in inputs:
            raise _TrainInputError("missing_pair")
    try:
        return train(pairs)
    except ValueError as exc:
        # learn.train wraps an expected validation failure with the upload
        # filename. Recognize only a documented cause; never expose the wrapper.
        public = _expected_validation(exc.__cause__)
        if public is not None:
            raise ValueError(public) from None
        raise


if __name__ == "__main__":
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    print("Mở trong trình duyệt:", url, flush=True)
    Timer(1.2, webbrowser.open, args=(url,)).start()
    uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=[sock])
