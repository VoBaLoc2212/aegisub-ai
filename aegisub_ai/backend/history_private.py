"""Private display metadata and opt-in aggregate counters, never labels.

The job link, display names and opt-in epoch are operational SQLite state.
Only project_key, model_version, line_count and check_count are projected into
the statistics interface. No schema is created by ordinary reads/default jobs.
"""
import json
import re
import sqlite3
import unicodedata
import uuid

LIMIT = 200
DISPLAY_LIMIT = 200
MANIFEST_LIMIT = 128 * 1024
MODEL_VERSIONS = frozenset({
    "timing-v2-default", "timing-v2-default+manual-acoustic-fusion-1",
    "timing-v2-default-fallback", "timing-v2-custom",
})
FILENAME_RESERVED = re.compile(r"(?i)^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:[.]|$)")
DISPLAY = "studio_history_display"
SETTINGS = "studio_statistics_settings"
PENDING = "studio_statistics_pending"
LINKS = "studio_statistics_links"
COUNTERS = "studio_statistics_counters"


class HistoryPrivacyError(ValueError):
    """Stable public error without user content or identifiers."""


def _exists(con, table):
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def _display_schema(con):
    con.execute(f"""CREATE TABLE IF NOT EXISTS {DISPLAY}(
        job_id TEXT PRIMARY KEY, song_title TEXT NOT NULL, ass_basename TEXT NOT NULL,
        revision TEXT NOT NULL)""")


def _stats_schema(con):
    con.execute(f"""CREATE TABLE IF NOT EXISTS {SETTINGS}(
        singleton INTEGER PRIMARY KEY CHECK(singleton=1), enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
        epoch TEXT NOT NULL)""")
    con.execute(f"""CREATE TABLE IF NOT EXISTS {PENDING}(
        job_id TEXT PRIMARY KEY, epoch TEXT NOT NULL)""")
    con.execute(f"""CREATE TABLE IF NOT EXISTS {LINKS}(
        job_id TEXT PRIMARY KEY, project_key TEXT UNIQUE NOT NULL)""")
    con.execute(f"""CREATE TABLE IF NOT EXISTS {COUNTERS}(
        project_key TEXT PRIMARY KEY, model_version TEXT NOT NULL,
        line_count INTEGER NOT NULL CHECK(line_count>=1 AND line_count<=30000),
        check_count INTEGER NOT NULL CHECK(check_count>=0 AND check_count<=line_count))""")


def _job(con, job_id):
    from .store import STUDIO_KINDS, is_job_id
    row = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone() if is_job_id(job_id) else None
    if row is None or row["kind"] not in STUDIO_KINDS:
        raise KeyError(job_id)
    return row


def neutral_title(job_id):
    return "Project " + job_id[:10]


def _display(con, job_id):
    if not _exists(con, DISPLAY):
        return {"song_title": "", "ass_basename": "", "revision": None}
    row = con.execute(f"SELECT song_title,ass_basename,revision FROM {DISPLAY} WHERE job_id=?", (job_id,)).fetchone()
    return dict(row) if row else {"song_title": "", "ass_basename": "", "revision": None}


def display_for_job(con, job_id):
    """Used by normal job metadata; no creation or migration."""
    return _display(con, job_id)


def preview_display(store, job_id):
    with store.connect() as con:
        row = _job(con, job_id)
        current = _display(con, job_id)
        params = json.loads(row["params"])
        return {"neutral_title": neutral_title(job_id), "current": current,
                "legacy_operational_name": params.get("original_filename"),
                "operational_name_retained": True}


def _name(value, *, basename=False):
    if not isinstance(value,str) or len(value)>120 or any(unicodedata.category(c)=="Cs" for c in value) or len(value.encode("utf-8"))>480:
        raise HistoryPrivacyError("Display name exceeds the local limit")
    if any(unicodedata.category(c).startswith("C") for c in value):
        raise HistoryPrivacyError("Display name contains unsupported control characters")
    value=value.strip()
    if basename and value:
        if value.lower().endswith(".ass"):
            value=value[:-4]
        if not value or value in (".","..") or value.endswith(("."," ")) or re.search(r'[<>:"/\\|?*]',value) or FILENAME_RESERVED.match(value):
            raise HistoryPrivacyError("ASS basename must be a safe filename, not a path")
    return value


def set_display(store,job_id,song,basename,expected_revision):
    song,basename=_name(song),_name(basename,basename=True)
    with store.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        _job(con,job_id)
        current=_display(con,job_id)
        if current["revision"] != expected_revision:
            raise HistoryPrivacyError("Display changed; reopen the preview")
        if not song and not basename:
            if _exists(con,DISPLAY):
                con.execute("PRAGMA secure_delete=ON")
                con.execute(f"DELETE FROM {DISPLAY} WHERE job_id=?",(job_id,))
            return _display(con,job_id)
        _display_schema(con)
        if current["revision"] is None and con.execute(f"SELECT COUNT(*) FROM {DISPLAY}").fetchone()[0]>=DISPLAY_LIMIT:
            raise HistoryPrivacyError("Local display-name limit reached; remove an old alias")
        rev=uuid.uuid4().hex
        con.execute(f"""INSERT INTO {DISPLAY}(job_id,song_title,ass_basename,revision) VALUES(?,?,?,?)
                     ON CONFLICT(job_id) DO UPDATE SET song_title=excluded.song_title,
                     ass_basename=excluded.ass_basename,revision=excluded.revision""",(job_id,song,basename,rev))
        return _display(con,job_id)


def _settings(con):
    if not _exists(con, SETTINGS):
        return False,None
    row=con.execute(f"SELECT enabled,epoch FROM {SETTINGS} WHERE singleton=1").fetchone()
    return (bool(row["enabled"]),row["epoch"]) if row else (False,None)


def _purge_stale(con):
    if _exists(con,PENDING):
        con.execute(f"""DELETE FROM {PENDING} WHERE job_id NOT IN
                        (SELECT id FROM jobs WHERE status IN ('queued','running'))""")


def _snapshot(con):
    enabled,_=_settings(con)
    if not _exists(con,COUNTERS):
        return {"enabled":False,"limit":LIMIT,"retained":0,"pending":0,"records":[]}
    # Explicit projection; never serialize a job/link, settings epoch or entire row.
    records=[dict(row) for row in con.execute(f"""SELECT project_key,model_version,line_count,check_count
                                                  FROM {COUNTERS} ORDER BY project_key LIMIT ?""",(LIMIT,))]
    for record in records:
        try:
            key=uuid.UUID(record["project_key"])
            if key.version!=4 or key.hex!=record["project_key"] or record["model_version"] not in MODEL_VERSIONS or type(record["line_count"]) is not int or type(record["check_count"]) is not int or not 0<=record["check_count"]<=record["line_count"]<=30000 or not record["line_count"]:
                raise ValueError
        except (ValueError,TypeError,AttributeError):
            raise HistoryPrivacyError("Local statistics integrity check failed") from None
    pending=con.execute(f"""SELECT COUNT(*) FROM {PENDING} p JOIN jobs j ON p.job_id=j.id
                             WHERE j.status IN ('queued','running')""").fetchone()[0]
    return {"enabled":enabled,"limit":LIMIT,"retained":len(records),"pending":pending,"records":records}


def statistics(store):
    with store.connect() as con:
        return _snapshot(con)


def set_enabled(store,enabled):
    with store.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        old,epoch=_settings(con)
        if old==enabled and epoch is not None:
            if enabled:
                return _snapshot(con)
            # A disable is already effective; corrupt data remains erasable.
            return _snapshot(con)
        # Explicit disabling of a never-enabled store need not create schema.
        if not enabled and epoch is None:
            return _snapshot(con)
        if enabled and _exists(con,COUNTERS):
            _snapshot(con)  # refuse fresh opt-in on corrupt records
        _stats_schema(con)
        con.execute(f"INSERT INTO {SETTINGS} VALUES(1,?,?) ON CONFLICT(singleton) DO UPDATE SET enabled=excluded.enabled,epoch=excluded.epoch",
                    (int(enabled),uuid.uuid4().hex))
        con.execute(f"DELETE FROM {PENDING}")
    # The opt-out transaction commits even if corrupt rows cannot be shown.
    return statistics(store)


def erase_statistics(store):
    with store.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        if not _exists(con,SETTINGS):
            return _snapshot(con)
        con.execute("PRAGMA secure_delete=ON")
        for table in (COUNTERS, LINKS, PENDING):
            con.execute(f"DELETE FROM {table}")
        # Invalidate reservations; cannot regenerate them from old jobs.
        con.execute(f"UPDATE {SETTINGS} SET epoch=? WHERE singleton=1",(uuid.uuid4().hex,))
        return _snapshot(con)


def optional_step(con,callback):
    """Optional metadata must not abort ordinary project work.

    SAVEPOINT confines normal optional-table errors to that step. If whole DB
    transaction is unusable (e.g. failed core disk write) ordinary store
    error handling still applies; do not pretend the job succeeded.
    """
    con.execute("SAVEPOINT private_history_optional")
    try:
        callback()
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        con.execute("ROLLBACK TO private_history_optional")
    finally:
        con.execute("RELEASE private_history_optional")


def reserve(con,job_id,kind,params):
    enabled,epoch=_settings(con)
    if not enabled or kind!="subtitles" or params.get("mode")!="align_romaji" or params.get("operation"):
        return
    _purge_stale(con)
    _snapshot(con)  # corrupt records must never allow fresh collection
    count=sum(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in (COUNTERS,PENDING))
    if count>=LIMIT:
        return
    con.execute(f"INSERT OR IGNORE INTO {PENDING} VALUES(?,?)",(job_id,epoch))


def forget_pending(con,job_id):
    if _exists(con,PENDING):
        con.execute(f"DELETE FROM {PENDING} WHERE job_id=?",(job_id,))


def _model_version(params,manifest):
    if params.get("timing_model")!="timing-default":
        return "timing-v2-custom"
    info=manifest.get("manual_fusion")
    if isinstance(info,dict):
        if info.get("status")=="applied" and info.get("version")=="manual-acoustic-fusion-1":
            return "timing-v2-default+manual-acoustic-fusion-1"
        if info.get("status") in ("fallback","unavailable","incompatible","mixed"):
            return "timing-v2-default-fallback"
    return "timing-v2-default"


def _read_manifest(store,job_id):
    from .store import is_link
    directory=store.directory(job_id)
    path=directory/"result_manifest.json"
    if is_link(directory) or is_link(path) or not path.is_file() or path.stat().st_size>MANIFEST_LIMIT:
        raise ValueError("Result manifest unavailable")
    with path.open("rb") as handle:
        raw=handle.read(MANIFEST_LIMIT+1)
    if len(raw)>MANIFEST_LIMIT:
        raise ValueError("Result manifest too large")
    data=json.loads(raw.decode("utf-8"))
    if not isinstance(data,dict):
        raise ValueError("Result manifest not an object")
    return data


def complete(con,store,job_id):
    if not _exists(con,PENDING):
        return
    pending=con.execute(f"SELECT epoch FROM {PENDING} WHERE job_id=?",(job_id,)).fetchone()
    if pending is None:
        return
    forget_pending(con,job_id)
    enabled,epoch=_settings(con)
    if not enabled or pending["epoch"]!=epoch:
        return
    _snapshot(con)
    row=con.execute("SELECT kind,status,params FROM jobs WHERE id=?",(job_id,)).fetchone()
    if row is None or row["status"]!="succeeded" or row["kind"]!="subtitles":
        return
    params=json.loads(row["params"])
    if params.get("mode")!="align_romaji" or params.get("operation"):
        return
    try:
        manifest=_read_manifest(store,job_id)
        lines,checks=manifest.get("lines"),manifest.get("check_lines")
    except (OSError,ValueError,TypeError):
        return
    if manifest.get("mode")!="align_romaji" or type(lines) is not int or type(checks) is not int or not 1<=lines<=30000 or not 0<=checks<=lines:
        return
    if con.execute(f"SELECT 1 FROM {LINKS} WHERE job_id=?",(job_id,)).fetchone():
        return
    if con.execute(f"SELECT COUNT(*) FROM {COUNTERS}").fetchone()[0]>=LIMIT:
        return
    key=uuid.uuid4().hex
    model=_model_version(params,manifest)
    assert model in MODEL_VERSIONS
    con.execute(f"INSERT INTO {COUNTERS} VALUES(?,?,?,?)",(key,model,lines,checks))
    con.execute(f"INSERT INTO {LINKS} VALUES(?,?)",(job_id,key))


def delete_for_job(con,job_id):
    """Called in the history deletion transaction. Never touch feedback."""
    if _exists(con,DISPLAY):
        con.execute("PRAGMA secure_delete=ON")
        con.execute(f"DELETE FROM {DISPLAY} WHERE job_id=?",(job_id,))
    forget_pending(con,job_id)
    if _exists(con,LINKS):
        row=con.execute(f"SELECT project_key FROM {LINKS} WHERE job_id=?",(job_id,)).fetchone()
        if row is not None:
            con.execute(f"DELETE FROM {COUNTERS} WHERE project_key=?",(row["project_key"],))
        con.execute(f"DELETE FROM {LINKS} WHERE job_id=?",(job_id,))
