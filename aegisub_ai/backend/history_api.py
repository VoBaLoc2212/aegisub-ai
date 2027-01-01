"""Authenticated local-only private history display and statistics controls."""
import sqlite3
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool, StrictStr, Field

from . import history_private as privacy


class DisplayUpdate(BaseModel):
    model_config=ConfigDict(extra="forbid")
    song_title: StrictStr = Field("",max_length=120)
    ass_basename: StrictStr = Field("",max_length=120)
    expected_revision: StrictStr | None = Field(...,max_length=32)


class RedactDisplay(BaseModel):
    model_config=ConfigDict(extra="forbid")
    confirm: Literal["REDACT_DISPLAY_ALIASES"]
    expected_revision: StrictStr | None = Field(...,max_length=32)


class StatisticsOptIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    enabled: StrictBool


class EraseStatistics(BaseModel):
    model_config=ConfigDict(extra="forbid")
    confirm: Literal["ERASE_LOCAL_STATISTICS"]


def install_private_history(router,store):
    def safe(call):
        try:
            return call()
        except KeyError:
            raise HTTPException(404,"Studio project unavailable") from None
        except privacy.HistoryPrivacyError as exc:
            raise HTTPException(409,str(exc)) from None
        except (OSError,sqlite3.Error,RuntimeError):
            raise HTTPException(409,"Local history preferences unavailable") from None

    @router.get("/jobs/{job_id}/history-display")
    def preview(job_id:str):
        return safe(lambda:privacy.preview_display(store,job_id))

    @router.post("/jobs/{job_id}/history-display")
    def update(job_id:str,spec:DisplayUpdate):
        return safe(lambda:privacy.set_display(store,job_id,spec.song_title,spec.ass_basename,spec.expected_revision))

    @router.post("/jobs/{job_id}/history-display/redact")
    def redact(job_id:str,spec:RedactDisplay):
        return safe(lambda:privacy.set_display(store,job_id,"","",spec.expected_revision))

    @router.get("/studio/local-statistics")
    def stats():
        return safe(lambda:privacy.statistics(store))

    @router.post("/studio/local-statistics")
    def opt_in(spec:StatisticsOptIn):
        return safe(lambda:privacy.set_enabled(store,spec.enabled))

    @router.post("/studio/local-statistics/clear")
    def erase(spec:EraseStatistics):
        return safe(lambda:privacy.erase_statistics(store))
