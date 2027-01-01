"""Authenticated job-scoped local feedback receipts; no remote transport."""
import sqlite3

from fastapi import Header, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from ..feedback.contract import FeedbackValidationError, MAX_RECORD_BYTES, load_record_json
from .feedback_queue import FeedbackConflict, FeedbackMissing, FeedbackQueue, FeedbackUnavailable
from .feedback_storage import CleanupConflict, FeedbackCapacity, FeedbackFiles
from .learning_status import learning_status


def install_feedback(router, store):
    queue = FeedbackQueue(store)
    storage = FeedbackFiles(store)

    def guarded(fn, *args):
        try:
            return fn(*args)
        except FeedbackMissing:
            raise HTTPException(404, "Job or feedback receipt not found") from None
        except FeedbackValidationError:
            raise HTTPException(422, "Invalid feedback record or local consent") from None
        except FeedbackCapacity as exc:
            raise HTTPException(507, str(exc)) from None
        except CleanupConflict as exc:
            raise HTTPException(409, str(exc)) from None
        except FeedbackConflict as exc:
            # Only fixed field-less messages from the local implementation.
            raise HTTPException(409, str(exc)) from None
        except FeedbackUnavailable:
            raise HTTPException(409, "Feedback source or schema unavailable") from None
        except sqlite3.Error as exc:
            if getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL:
                raise HTTPException(507, "Feedback storage full; subtitle edits are unaffected") from None
            raise HTTPException(503, "Feedback storage unavailable; retry later") from None
        except (OSError, RuntimeError, ValueError, KeyError, TypeError):
            raise HTTPException(503, "Feedback storage unavailable; retry later") from None

    @router.get("/studio/learning-status")
    def local_learning_status():
        # Explicit user-triggered aggregate read only; not called on panel open.
        return guarded(learning_status, store)

    @router.get("/jobs/{job_id}/feedback-usage")
    def feedback_usage(job_id: str):
        # Aggregate-only; no feedback schema migration, payload read or directory writes.
        return guarded(storage.usage, job_id)

    @router.get("/jobs/{job_id}/feedback-cleanup")
    def feedback_cleanup_plan(job_id: str):
        return guarded(storage.plan, job_id)

    @router.post("/jobs/{job_id}/feedback-cleanup")
    def feedback_cleanup_apply(job_id: str, plan_token: str = Header(..., alias="X-Feedback-Cleanup-Plan"),
                               confirm: str = Header(..., alias="X-Feedback-Cleanup-Confirm")):
        # Separate deliberate invocation; no caller-supplied file/path or wildcard.
        if confirm != "DELETE_EXPIRED_ABANDONED_FEEDBACK_FILES":
            raise HTTPException(400, "Explicit feedback cleanup confirmation required")
        return guarded(lambda: storage.cleanup(job_id, plan_token, confirmed=True))

    @router.get("/jobs/{job_id}/feedback")
    def list_feedback(job_id: str, limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0)):
        return guarded(queue.list, job_id, limit, offset)

    @router.post("/jobs/{job_id}/feedback", status_code=201)
    async def submit_feedback(job_id: str, request: Request, response: Response,
                              previous_revision: str | None = Header(None, alias="X-Feedback-Previous-Revision")):
        # Read raw bounded bytes rather than a model that could echo validation input.
        length = request.headers.get("content-length")
        if length is not None:
            try:
                if int(length) > MAX_RECORD_BYTES:
                    raise HTTPException(413, "Feedback record exceeds size limit")
                if int(length) < 0:
                    raise HTTPException(400, "Invalid request length")
            except ValueError:
                raise HTTPException(400, "Invalid request length") from None
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise HTTPException(415, "Feedback requires application/json")
        raw = bytearray()
        try:
            async for part in request.stream():
                if len(raw) + len(part) > MAX_RECORD_BYTES:
                    raise HTTPException(413, "Feedback record exceeds size limit")
                raw.extend(part)
        except ClientDisconnect:
            raise HTTPException(400, "Feedback request interrupted") from None
        try:
            record = load_record_json(bytes(raw))
        except FeedbackValidationError:
            raise HTTPException(422, "Invalid feedback record or local consent") from None
        receipt, created = await run_in_threadpool(guarded, queue.submit, job_id, record, previous_revision)
        response.status_code = 201 if created else 200
        return receipt

    @router.get("/jobs/{job_id}/feedback/{event_id}")
    def get_feedback(job_id: str, event_id: str):
        return guarded(queue.get, job_id, event_id)

    @router.post("/jobs/{job_id}/feedback/{event_id}/withdraw")
    def withdraw_feedback(job_id: str, event_id: str):
        return guarded(queue.withdraw, job_id, event_id)

    @router.delete("/jobs/{job_id}/feedback/{event_id}")
    def delete_feedback(job_id: str, event_id: str):
        return guarded(queue.delete, job_id, event_id)
