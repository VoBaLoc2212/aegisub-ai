"""Authenticated loopback FastAPI backend for persistent Auto Subtitle Timing jobs."""

import hmac
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field, StrictInt, StrictStr
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..batch import MEDIA
from ..recognize import MAX_AUDIO_TRACK
from .catalog import dataset_path, list_datasets, list_models, model_path
from .manager import Manager, PROJECT
from .store import Store, VIDEO_FILES, HistoryConflict, HISTORY_BATCH_LIMIT
from .studio import install_studio
from .feedback_api import install_feedback
from .history_api import install_private_history
from .manual_waveform import install_waveform, MAX_UPLOAD as MAX_WAVEFORM_UPLOAD
from .check_retry import MAX_RETRY_LINES, base_result, selected_checks, media_source, read_artifact, apply_candidates
from .worker import digest
from .path_boundary import component, exact_path, owned_path

DEFAULT_ROOT = PROJECT / "outputs" / "backend"
MAX_MEDIA = 2 * 1024**3
MAX_ZIP = 8 * 1024**3
MAX_LYRICS = 30000
HEADER = "X-Aegisub-Key"


def get_token(root):
    root.mkdir(parents=True, exist_ok=True)
    configured = os.environ.get("AEGISUB_BACKEND_KEY")
    if configured:
        if len(configured) < 24:
            raise ValueError("AEGISUB_BACKEND_KEY must contain at least 24 characters")
        return configured
    path = root / "api-key.txt"
    try:
        key = path.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        key = secrets.token_urlsafe(32)
        try:
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(key + "\n")
        except FileExistsError:
            key = path.read_text(encoding="ascii").strip()
    if len(key) < 24:
        raise ValueError("Invalid saved backend key")
    return key


def save_upload(upload, path, limit):
    checksum = hashlib.sha256()
    copied = 0
    path = exact_path(path, kind="file", missing_ok=True)
    with path.open("xb") as f:
        while True:
            chunk = upload.file.read(1024 * 1024)
            if not chunk:
                break
            copied += len(chunk)
            if copied > limit:
                raise HTTPException(413, "Upload exceeds the configured size limit")
            checksum.update(chunk)
            f.write(chunk)
    if not copied:
        raise HTTPException(422, "The uploaded file is empty")
    return checksum.hexdigest()


class TrainRequest(BaseModel):
    dataset: str = Field("expanded", min_length=1, max_length=64)
    kind: Literal["timing_v2", "lyrics_acoustic", "lyrics_ctc"] = "timing_v2"
    epochs: int = Field(8, ge=1, le=100)
    seed: int = Field(73, ge=0, le=2**31-1)
    device: Literal["cpu", "cuda"] = "cuda"
    source_model: str | None = Field(None, max_length=64)
    evaluate: bool = True
    allow_legacy_source: bool = False


class RetryCheckRequest(BaseModel):
    indices: list[StrictInt] | None = Field(None, min_length=1, max_length=MAX_RETRY_LINES)
    strategy: Literal["realign", "recognize"] = "realign"


class ClearHistoryRequest(BaseModel):
    ids: list[StrictStr] = Field(..., max_length=HISTORY_BATCH_LIMIT)


class ApplyRetryRequest(BaseModel):
    indices: list[StrictInt] = Field(..., min_length=1, max_length=MAX_RETRY_LINES)


def create_app(root=DEFAULT_ROOT, token=None, *, start_worker=True, trusted_hosts=None, manager=None):
    root = Path(root).resolve()
    if root.is_relative_to(PROJECT) and not root.is_relative_to(PROJECT / "outputs"):
        raise ValueError("Keep private backend data under outputs/ or outside the repository")
    store = Store(root)
    token = token or get_token(root)
    manager = manager or Manager(store)

    @asynccontextmanager
    async def lifespan(app):
        if start_worker:
            manager.start()
        try:
            yield
        finally:
            if start_worker:
                manager.stop()

    app = FastAPI(
        title="Auto Subtitle Timing Backend", version="1.0.0",
        description="Local job API for audio/video karaoke generation, datasets and supervised training.",
        lifespan=lifespan,
    )
    app.state.store = store
    app.state.manager = manager
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=trusted_hosts or ["localhost", "127.0.0.1"])

    key_header = APIKeyHeader(name=HEADER, auto_error=False)

    def key_matches(key):
        return bool(key) and hmac.compare_digest(key.encode("utf-8"), token.encode("utf-8"))

    def require_key(key: str | None = Depends(key_header)):
        if not key_matches(key):
            raise HTTPException(401, "Missing or invalid backend key")

    @app.middleware("http")
    async def early_guard(request: Request, call_next):
        if request.url.path.startswith("/api/v1"):
            key = request.headers.get(HEADER)
            if not key_matches(key):
                return JSONResponse({"detail": "Missing or invalid backend key"}, status_code=401)
            length = request.headers.get("content-length")
            if length:
                try:
                    if request.url.path.endswith("/manual/waveform") and int(length) > MAX_WAVEFORM_UPLOAD:
                        return JSONResponse({"detail": "Waveform media exceeds the 2 GiB upload limit"}, status_code=413)
                    limit = MAX_MEDIA if request.url.path.endswith(("/karaoke/jobs", "/subtitles/jobs", "/retry-check-video")) else MAX_ZIP
                    if request.url.path.endswith(("/history-display", "/history-display/redact", "/local-statistics", "/local-statistics/clear")) and int(length)>8192:
                        return JSONResponse({"detail": "Local history preference request is too large"}, status_code=413)
                    if request.url.path.endswith(("/retry-check", "/apply-retry")) and int(length) > 65536:
                        return JSONResponse({"detail": "Retry request is too large"}, status_code=413)
                    if int(length) > limit + 4 * 1024**2:
                        return JSONResponse({"detail": "Request exceeds upload limit"}, status_code=413)
                except ValueError:
                    return JSONResponse({"detail": "Invalid request length"}, status_code=400)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/health")
    def health():
        worker = manager.readiness()
        ready = worker["ready"]
        return JSONResponse({"status": "ok" if ready or not start_worker else "degraded",
                             "version": "1.0.0", "worker": worker},
                            status_code=200 if ready or not start_worker else 503)

    @app.get("/ready")
    def ready():
        worker = manager.readiness()
        return JSONResponse({"status": "ready" if worker["ready"] else "not_ready", "worker": worker},
                            status_code=200 if worker["ready"] else 503)

    router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_key)])
    install_waveform(router)
    install_feedback(router, store)
    install_private_history(router,store)

    def job_or_404(job_id):
        job = store.get(job_id)
        if job is None:
            raise HTTPException(404, "Job not found")
        return job

    def ensure_dataset(identifier):
        try:
            return dataset_path(store, identifier)
        except KeyError:
            raise HTTPException(422, "Unknown or unavailable dataset") from None

    def ensure_model(identifier, allowed):
        try:
            return model_path(store, identifier, allowed)
        except KeyError:
            raise HTTPException(422, "Unknown, unavailable or incompatible model") from None

    def discard_created_job(job_id):
        # This is only a newly allocated, uncommitted job, never arbitrary
        # caller-supplied storage. Leave anything unsafe for local inspection.
        try:
            if store.get(job_id) is None and store._check_job_tree(job_id):
                shutil.rmtree(store.directory(job_id), ignore_errors=True)
        except (OSError, HistoryConflict, KeyError, sqlite3.Error):
            pass

    def create_job(kind, params, prepare=None, *, collect_statistics=False):
        try:
            job_id, path = store.allocate()
        except OSError:
            raise HTTPException(409, "Job storage is unsafe or unavailable") from None
        try:
            if prepare:
                prepare(path)
            job = store.enqueue(job_id, kind, params,collect_statistics=collect_statistics)
        except HistoryConflict as exc:
            discard_created_job(job_id)
            raise HTTPException(409, str(exc)) from None
        except OSError:
            discard_created_job(job_id)
            raise HTTPException(409, "Job storage is unsafe or unavailable") from None
        except BaseException:
            discard_created_job(job_id)
            raise
        manager.notify()
        return store.metadata(job)

    @router.get("/jobs")
    def jobs(
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        kind: Literal["subtitles", "karaoke", "train", "prepare_dataset", "retry_check"] | None = None,
        status: Literal["queued", "running", "succeeded", "failed", "cancelled"] | None = None,
    ):
        return {"items": [store.metadata(j) for j in store.list(limit, offset, kind, status)]}

    @router.get("/jobs/{job_id}")
    def job(job_id: str):
        return store.metadata(job_or_404(job_id))

    def remove_history(job_id=None, *, ids=None):
        try:
            return store.delete_history(job_id, ids=ids)
        except KeyError:
            raise HTTPException(404, "Job not found") from None
        except HistoryConflict as exc:
            reasons = {
                "not_studio": "Only Studio projects can be deleted",
                "active": "Queued or running projects cannot be deleted",
                "dependency": "Another project references this project",
                "unsafe_or_unavailable": "Project storage is unsafe or unavailable",
            }
            raise HTTPException(409, reasons.get(str(exc), str(exc))) from None
        except (OSError, sqlite3.Error, RuntimeError):
            raise HTTPException(409, "Project deletion could not complete safely; retry later") from None

    @router.delete("/jobs/{job_id}")
    def delete_job(job_id: str):
        return remove_history(job_id)

    @router.get("/studio/history")
    def preview_clear_history():
        try:
            return store.preview_history()
        except (OSError, sqlite3.Error, RuntimeError):
            raise HTTPException(409, "Project history unavailable; retry later") from None

    @router.delete("/studio/history")
    def clear_history(spec: ClearHistoryRequest):
        return remove_history(ids=spec.ids)

    @router.post("/jobs/{job_id}/cancel", status_code=202)
    def cancel(job_id: str):
        job_or_404(job_id)
        value = store.cancel(job_id)
        manager.notify()
        return store.metadata(value)

    @router.get("/jobs/{job_id}/log", response_class=PlainTextResponse)
    def log(job_id: str, tail_bytes: int = Query(65536, ge=1024, le=262144)):
        source = job_or_404(job_id)
        try:
            path = store.job_path(source["id"], "worker.log", kind="file")
            with path.open("rb") as f:
                f.seek(max(0, os.fstat(f.fileno()).st_size - tail_bytes))
                return f.read(tail_bytes).decode("utf-8", errors="replace")
        except FileNotFoundError:
            return ""
        except (OSError, KeyError):
            raise HTTPException(404, "Job log unavailable") from None

    @router.get("/jobs/{job_id}/artifacts")
    def artifacts(job_id: str):
        value = store.metadata(job_or_404(job_id))
        if value["status"] != "succeeded" or not value["result"]:
            raise HTTPException(409, "Job has no completed artifacts")
        return {"items": value["result"]["artifacts"]}

    @router.get("/jobs/{job_id}/artifacts/{name}")
    def download(job_id: str, name: str):
        value = store.metadata(job_or_404(job_id))
        if value["status"] != "succeeded" or not value["result"]:
            raise HTTPException(409, "Job has no completed artifacts")
        try:
            # Match the exact published server-owned manifest leaf, not a
            # request-relative path or alias. Validate it as a portable leaf.
            component(name)
            item = next(a for a in value["result"]["artifacts"] if a["name"] == name)
            stored_name = component(item["name"])
            path = store.job_path(value["id"], "artifacts", stored_name, kind="file")
            return FileResponse(path, media_type=item["media_type"], filename=stored_name)
        except (OSError, ValueError, KeyError, TypeError, StopIteration):
            raise HTTPException(404, "Artifact not found") from None

    @router.get("/jobs/{job_id}/render")
    def render_completed(job_id: str, karaoke: bool = Query(False), tag: Literal["k", "kf"] = Query("kf")):
        """Render an existing completed timing job without running AI again."""
        from ..subtitle_export import render_ass

        value = store.metadata(job_or_404(job_id))
        if value["kind"] not in ("subtitles", "karaoke"):
            raise HTTPException(422, "Job does not contain subtitle timings")
        if value["status"] != "succeeded" or not value["result"]:
            raise HTTPException(409, "Timing job is not complete")
        try:
            if not any(a["name"] == "result.json" for a in value["result"]["artifacts"]):
                raise HTTPException(409, "Saved timing data is unavailable")
            path = store.job_path(value["id"], "artifacts", "result.json", kind="file")
            saved = json.loads(path.read_text(encoding="utf-8"))
            ass = render_ass(saved["lines"], karaoke=karaoke, tag=tag)
        except (OSError, ValueError, TypeError, KeyError):
            raise HTTPException(409, "Saved timing data is invalid or unavailable") from None
        name = f"karaoke-{tag}.ass" if karaoke else "subtitles.ass"
        return Response(ass.encode("utf-8-sig"), media_type="text/plain",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @router.post("/jobs/{job_id}/retry-check", status_code=202)
    def retry_check(job_id: str, spec: RetryCheckRequest):
        return submit_retry(job_id, spec)

    @router.post("/jobs/{job_id}/retry-check-video", status_code=202)
    def retry_video(job_id: str, media: UploadFile = File(...), spec: str = Form(...)):
        try:
            parsed = RetryCheckRequest.model_validate_json(spec)
        except ValueError:
            raise HTTPException(422, "Invalid retry options") from None
        return submit_retry(job_id, parsed, media)

    def submit_retry(job_id, spec, upload=None):
        source = job_or_404(job_id)
        try:
            result = base_result(store, source)
            indices = selected_checks(result, spec.indices)
            root_id = source["params"].get("media_source_id", source["id"])
            if spec.strategy == "recognize" and source["params"]["mode"] != "auto_romaji":
                raise ValueError("Recognition retry requires an automatic Romaji job")
            if spec.strategy == "recognize" and source["params"].get("vocals"):
                raise ValueError("Recognition retry does not support vocal separation; use realign")
            source_sha = digest(store.job_path(source["id"], "artifacts", "result.json", kind="file"))
        except (ValueError, KeyError, OSError, TypeError) as exc:
            raise HTTPException(422, str(exc) if isinstance(exc, ValueError) else "Original timing or media is unavailable") from None
        ensure_model(source["params"]["timing_model"], {"timing_v2"})
        params = {**source["params"], "source_job_id": job_id, "source_sha256": source_sha,
                  "media_source_id": root_id, "indices": indices, "strategy": spec.strategy,
                  "operation": "retry_check"}
        if upload is None:
            try:
                media_source(store, source)
            except (ValueError, KeyError, OSError):
                raise HTTPException(422, "Reattach the original video for CHECK retry") from None
            return create_job("retry_check", params)
        if not params.get("temporary_video") or params["media_file"] not in VIDEO_FILES:
            raise HTTPException(422, "Expected a temporary video job")

        def prepare_retry(path):
            checksum = save_upload(upload, owned_path(path, "inputs", params["media_file"],
                                                       kind="file", missing_ok=True), MAX_MEDIA)
            if checksum != params["media_sha256"]:
                raise HTTPException(422, "Video does not match the original upload")

        return create_job("retry_check", params, prepare_retry)

    @router.post("/jobs/{job_id}/apply-retry", status_code=202)
    def apply_retry(job_id: str, spec: ApplyRetryRequest):
        retry = job_or_404(job_id)
        if retry["kind"] != "retry_check":
            raise HTTPException(422, "A completed CHECK retry is required")
        source = job_or_404(retry["params"]["source_job_id"])
        try:
            comparison = read_artifact(store, retry, "retry.json")
            result = base_result(store, source)
            root_id = source["params"].get("media_source_id", source["id"])
            source_sha = digest(store.job_path(source["id"], "artifacts", "result.json", kind="file"))
            if comparison["source_sha256"] != source_sha or comparison["source_job_id"] != source["id"]:
                raise ValueError("Original timing snapshot changed")
            apply_candidates(result, comparison, spec.indices)
            retry_sha = digest(store.job_path(retry["id"], "artifacts", "retry.json", kind="file"))
        except (ValueError, KeyError, OSError, TypeError, IndexError) as exc:
            raise HTTPException(422, str(exc) if isinstance(exc, ValueError) else "Invalid saved candidates") from None
        params = {**source["params"], "operation": "apply_retry", "source_job_id": source["id"],
                  "media_source_id": root_id, "source_sha256": source_sha,
                  "retry_job_id": job_id, "retry_sha256": retry_sha, "indices": sorted(spec.indices)}
        return create_job("subtitles", params)

    @router.get("/datasets")
    def datasets():
        return {"items": list_datasets(store)}

    @router.get("/datasets/{identifier}")
    def dataset_info(identifier: str):
        root = ensure_dataset(identifier)
        try:
            # Catalog has already checked the exact configured/job manifest.
            manifest = owned_path(root, "manifest.json", kind="file", allow_hardlinks=True)
            rows = json.loads(manifest.read_text(encoding="utf-8-sig"))
            return {
                "id": identifier, "songs": len(rows),
                "splits": dict(Counter(r["split"] for r in rows)),
                "audio_seconds": round(sum(r["audio_seconds"] for r in rows), 2),
            }
        except (OSError, ValueError, TypeError, KeyError):
            raise HTTPException(422, "Dataset manifest is invalid") from None

    @router.post("/datasets/jobs", status_code=202)
    def prepare_dataset(archive: UploadFile = File(...)):
        if Path(archive.filename or "").suffix.lower() != ".zip":
            raise HTTPException(422, "Upload a ZIP containing pairs.csv and matching media/ASS files")
        def prepare(path):
            save_upload(archive, owned_path(path, "inputs", "dataset.zip",
                                            kind="file", missing_ok=True), MAX_ZIP)
        return create_job("prepare_dataset", {}, prepare)

    @router.get("/models")
    def models():
        return {"items": list_models(store)}

    @router.post("/training/jobs", status_code=202)
    def train(spec: TrainRequest):
        ensure_dataset(spec.dataset)
        params = spec.model_dump()
        if spec.kind == "lyrics_ctc" or (spec.kind == "timing_v2" and spec.source_model):
            source = spec.source_model or "lyrics-default"
            allowed = {"lyrics_ctc", "lyrics_acoustic"} if spec.kind == "lyrics_ctc" else {"timing_v2"}
            ensure_model(source, allowed)
            source_job = store.get(source)
            source_dataset = source_job["params"]["dataset"] if source_job else "expanded"
            if spec.dataset != source_dataset:
                raise HTTPException(422, "Resume requires the source checkpoint dataset; train a new model for new data")
            params["source_model"] = source
        elif spec.source_model:
            raise HTTPException(422, "lyrics_acoustic starts from the pinned base encoder; omit source_model")
        return create_job("train", params)

    @router.post("/subtitles/jobs", status_code=202)
    @router.post("/karaoke/jobs", status_code=202, deprecated=True)
    def create_subtitles(
        request: Request,
        media: UploadFile = File(...),
        lyrics: str | None = Form(None, max_length=MAX_LYRICS),
        lyrics_file: UploadFile | None = File(None),
        mode: Literal["auto", "auto_romaji", "align_romaji", "multilingual"] = Form("auto"),
        lyrics_format: Literal["auto", "romaji", "japanese"] = Form("auto"),
        language: str = Form("ja", min_length=2, max_length=8, pattern=r"^(auto|[a-z]{2,3})$"),
        track: int = Form(0, ge=0, le=MAX_AUDIO_TRACK),
        size: Literal["tiny", "base", "small", "medium", "large-v3"] = Form("small"),
        device: Literal["cpu", "cuda"] = Form("cpu"),
        vocals: bool = Form(False),
        refine: bool = Form(True),
        recover: bool | None = Form(None),
        calibrate: bool = Form(True),
        phrase_end: bool = Form(True),
        manual_fusion: bool = Form(True),
        karaoke: bool | None = Form(None),
        tag: Literal["k", "kf", "off"] = Form("k"),
        timing_model: str = Form("timing-default", max_length=64),
        lyrics_model: str = Form("lyrics-default", max_length=64),
        studio_statistics: bool = Form(False),
    ):
        suffix = Path(media.filename or "").suffix.lower()
        # Keep a display-only basename; storage always uses the fixed safe name.
        original = (media.filename or "media"+suffix).replace(chr(92),"/").rsplit("/",1)[-1]
        original = "".join(c for c in original if ord(c)>=32 and ord(c)!=127)[:180] or "media"+suffix
        if suffix.lstrip(".") not in MEDIA:
            raise HTTPException(422, "Unsupported audio/video extension")
        if lyrics is not None and lyrics_file:
            raise HTTPException(422, "Supply either lyrics text or a TXT file, not both")
        if lyrics_file:
            if Path(lyrics_file.filename or "").suffix.lower() != ".txt":
                raise HTTPException(422, "Lyrics file must be UTF-8 TXT")
            raw = lyrics_file.file.read(MAX_LYRICS * 4 + 4)
            if len(raw) > MAX_LYRICS * 4 + 3:
                raise HTTPException(413, "Lyrics file is too large")
            try:
                lyrics = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                raise HTTPException(422, "Lyrics file must be UTF-8") from None
        if lyrics is not None and (len(lyrics) > MAX_LYRICS or not lyrics.strip()):
            raise HTTPException(422, "Supply nonempty lyrics up to 30,000 characters")
        if mode == "auto":
            mode = "align_romaji" if lyrics is not None else "auto_romaji"
        if (mode == "align_romaji") != (lyrics is not None):
            raise HTTPException(422, "align_romaji requires lyrics; automatic modes do not accept them")
        if mode != "multilingual":
            ensure_model(timing_model, {"timing_v2"})
            if mode == "auto_romaji" and size == "tiny":
                raise HTTPException(422, "Automatic Romaji requires base, small, medium or large-v3")
            if mode == "auto_romaji" and refine and lyrics_model != "lyrics-default":
                ensure_model(lyrics_model, {"lyrics_ctc"})
        legacy = request.url.path.endswith("/karaoke/jobs")
        karaoke_enabled = (legacy if karaoke is None else karaoke) and tag != "off"
        params = {
            "media_file": "media" + suffix, "original_filename": original,
            "mode": mode, "lyrics_format": lyrics_format,
            "language": language, "track": track, "size": size, "device": device,
            "vocals": vocals, "refine": refine, "recover": recover, "calibrate": calibrate,
            "phrase_end": phrase_end, "manual_fusion": manual_fusion,
            "karaoke": karaoke_enabled,
            "tag": tag if karaoke_enabled else "off",
            "timing_model": timing_model, "lyrics_model": lyrics_model,
        }
        def prepare(path):
            media_path=owned_path(path, "inputs", params["media_file"],
                                  kind="file", missing_ok=True)
            checksum = save_upload(media, media_path, MAX_MEDIA)
            if params["media_file"] in VIDEO_FILES:
                params.update(temporary_video=True, media_sha256=checksum)
            params["media_size_bytes"]=media_path.stat().st_size
            if lyrics is not None:
                with owned_path(path, "inputs", "lyrics.txt", kind="file",
                                missing_ok=True).open("x", encoding="utf-8") as stream:
                    stream.write(lyrics)
        return create_job("karaoke" if legacy else "subtitles", params, prepare,
                          collect_statistics=studio_statistics and not legacy and mode=="align_romaji")

    app.include_router(router)
    install_studio(app,token,workspace_root=store.root)
    return app
