"""SQLite job metadata and isolated private job directories."""

import json
import logging
import os
import shutil
import stat
import time
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

VIDEO_FILES = frozenset("media." + ext for ext in "mp4 mkv webm mov avi flv ts mpeg m4v".split())
TERMINAL = {"succeeded", "failed", "cancelled"}
STUDIO_KINDS = {"subtitles", "karaoke", "retry_check"}
DEPENDENCY_KEYS = ("source_job_id", "media_source_id", "retry_job_id")
HISTORY_PREFIX = ".deleted-"
HISTORY_BATCH_LIMIT = 10000


class HistoryConflict(ValueError):
    """A job must remain available or could not safely be removed."""


def dependencies(job):
    return {job["params"][key] for key in DEPENDENCY_KEYS
            if is_job_id(job["params"].get(key)) and job["params"][key] != job["id"]}


def is_link(path):
    """Never traverse POSIX symlinks or Windows junction/reparse points."""
    info = path.lstat()
    return (stat.S_ISLNK(info.st_mode) or
            bool(getattr(info, "st_file_attributes", 0) &
                 getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)))


def now():
    return datetime.now(timezone.utc).isoformat()


def is_job_id(value):
    try:
        return uuid.UUID(value).hex == value
    except (ValueError, TypeError, AttributeError):
        return False


def atomic_json(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.jobs = self.root / "jobs"
        self.jobs.mkdir(parents=True, exist_ok=True)
        self.next_cleanup = 0.0
        self.db = self.root / "jobs.sqlite3"
        with self.connect() as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    params TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    error TEXT
                );
                CREATE TABLE IF NOT EXISTS temporary_videos (
                    job_id TEXT PRIMARY KEY, filename TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS job_queue ON jobs(status, created_at);
                CREATE TABLE IF NOT EXISTS history_gc (job_id TEXT PRIMARY KEY);
            """)
        self.recover_history()

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.db, timeout=2)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    def directory(self, job_id):
        if not is_job_id(job_id):
            raise KeyError(job_id)
        return self.jobs / job_id

    def allocate(self):
        job_id = uuid.uuid4().hex
        path = self.directory(job_id)
        path.mkdir(exist_ok=False)
        (path / "inputs").mkdir()
        (path / "artifacts").mkdir()
        return job_id, path

    def enqueue(self, job_id, kind, params, *, collect_statistics=False):
        path = self.directory(job_id)
        atomic_json(path / "config.json", {"id": job_id, "kind": kind, "params": params})
        with self.connect() as con:
            # Serialize reference creation against history deletion. A retry
            # may have read its source before a concurrent delete; recheck here
            # before committing the referencing row.
            con.execute("BEGIN IMMEDIATE")
            for key in DEPENDENCY_KEYS:
                ref = params.get(key)
                if ref is None:
                    continue
                if not is_job_id(ref) or ref == job_id or not con.execute(
                        "SELECT 1 FROM jobs WHERE id=?", (ref,)).fetchone():
                    raise HistoryConflict("Referenced project is no longer available")
            con.execute(
                "INSERT INTO jobs(id,kind,status,params,created_at) VALUES(?,?,?,?,?)",
                (job_id, kind, "queued", json.dumps(params), now()),
            )
            if (kind in {"subtitles", "karaoke", "retry_check"}
                    and params.get("temporary_video") and params.get("media_file") in VIDEO_FILES
                    and params.get("operation") != "apply_retry"):
                con.execute("INSERT INTO temporary_videos VALUES (?,?)", (job_id, params["media_file"]))
            if collect_statistics:
                from .history_private import optional_step, reserve
                optional_step(con,lambda:reserve(con,job_id,kind,params))
            return self.unpack(con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())

    @staticmethod
    def unpack(row):
        if row is None:
            return None
        data = dict(row)
        data["params"] = json.loads(data["params"])
        data["cancel_requested"] = bool(data["cancel_requested"])
        return data

    def get(self, job_id):
        if not is_job_id(job_id):
            return None
        with self.connect() as con:
            row = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self.unpack(row)

    def list(self, limit=50, offset=0, kind=None, status=None):
        filters, args = [], []
        if kind:
            filters.append("kind=?")
            args.append(kind)
        if status:
            filters.append("status=?")
            args.append(status)
        sql = "SELECT * FROM jobs" + (" WHERE " + " AND ".join(filters) if filters else "")
        with self.connect() as con:
            rows = con.execute(
                sql + " ORDER BY created_at DESC LIMIT ? OFFSET ?",
                [*args, limit, offset],
            ).fetchall()
        return [self.unpack(row) for row in rows]

    def cleanup_videos(self):
        """Keep failed unlinks queued across Windows file locks and restarts."""
        self.next_cleanup = time.monotonic() + 60
        try:
            with self.connect() as con:
                rows = con.execute("""
                    SELECT job_id, filename FROM temporary_videos JOIN jobs ON jobs.id=job_id
                    WHERE status IN ('succeeded','failed','cancelled')
                """).fetchall()
                for job_id, name in rows:
                    if not is_job_id(job_id) or name not in VIDEO_FILES:
                        continue
                    path = self.directory(job_id) / "inputs" / name
                    try:
                        if path.resolve() != path or path.is_symlink():
                            raise ValueError("Unexpected video path")
                        path.unlink(missing_ok=True)
                    except (OSError, ValueError, RuntimeError) as exc:
                        logging.warning("Video cleanup deferred for %s (%s)", job_id, type(exc).__name__)
                        continue
                    con.execute("DELETE FROM temporary_videos WHERE job_id=?", (job_id,))
        except sqlite3.Error:
            logging.warning("Video cleanup postponed until storage is available")

    def claim(self):
        if time.monotonic() >= self.next_cleanup:
            self.cleanup_videos()
            self.recover_history()
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "SELECT * FROM jobs WHERE status='queued' ORDER BY created_at, id LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            con.execute(
                "UPDATE jobs SET status='running', started_at=? WHERE id=?",
                (now(), row["id"]),
            )
            # Return the claimed row in the same transaction. A transient
            # failure in a second connection must not strand a running job.
            return self.unpack(con.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone())

    def cancel(self, job_id):
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                return None
            if row["status"] == "queued":
                con.execute(
                    "UPDATE jobs SET status='cancelled',cancel_requested=1,finished_at=? WHERE id=?",
                    (now(), job_id),
                )
                from .history_private import optional_step, forget_pending
                optional_step(con,lambda:forget_pending(con,job_id))
            elif row["status"] == "running":
                con.execute("UPDATE jobs SET cancel_requested=1 WHERE id=?", (job_id,))
        if row["status"] == "queued":
            self.cleanup_videos()
        return self.get(job_id)

    def finish(self, job_id, status, error=None):
        if status not in TERMINAL:
            raise ValueError("Invalid terminal state")
        with self.connect() as con:
            con.execute(
                """UPDATE jobs SET
                    status=CASE WHEN cancel_requested=1 THEN 'cancelled' ELSE ? END,
                    finished_at=?, error=CASE WHEN cancel_requested=1 THEN NULL ELSE ? END
                    WHERE id=? AND status='running'""",
                (status, now(), error, job_id),
            )
            from .history_private import optional_step, complete
            optional_step(con,lambda:complete(con,self,job_id))

        self.cleanup_videos()

    def recover(self):
        with self.connect() as con:
            con.execute(
                """UPDATE jobs SET
                    status=CASE WHEN cancel_requested=1 THEN 'cancelled' ELSE 'failed' END,
                    finished_at=?, error=CASE WHEN cancel_requested=1 THEN NULL
                      ELSE 'Backend stopped before this job finished; submit a new job.' END
                    WHERE status='running'""",
                (now(),),
            )

        self.cleanup_videos()

    def _check_job_tree(self, path):
        """Verify confinement and reject links before moving/removing a tree."""
        if self.jobs.resolve() != self.jobs or is_link(self.jobs):
            raise HistoryConflict("Unsafe job storage directory")
        if path.parent != self.jobs or path.resolve() != path:
            raise HistoryConflict("Unsafe project path")
        if not os.path.lexists(path):
            return False
        stack = [path]
        while stack:
            entry = stack.pop()
            if is_link(entry):
                raise HistoryConflict("Project contains a symbolic link or junction")
            if entry.is_dir():
                stack.extend(entry.iterdir())
            elif not entry.is_file():
                raise HistoryConflict("Project contains an unsupported file")
        if not path.is_dir():
            raise HistoryConflict("Project storage is not a directory")
        return True

    def _quarantine(self, job_id):
        return self.jobs / (HISTORY_PREFIX + job_id)

    def _purge_history(self, path):
        """Delete only an already-quarantined, confined project directory."""
        try:
            job_id = path.name[len(HISTORY_PREFIX):]
            if path != self._quarantine(job_id) or not is_job_id(job_id):
                raise HistoryConflict("Invalid quarantine path")
            with self.connect() as con:
                con.execute("BEGIN IMMEDIATE")
                if not con.execute("SELECT 1 FROM history_gc WHERE job_id=?",
                                   (job_id,)).fetchone():
                    # Another cleanup already completed or this path did not
                    # originate from an explicit history deletion.
                    return not os.path.lexists(path)
                if con.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone():
                    raise HistoryConflict("Live project cannot be purged")
                if self._check_job_tree(path):
                    shutil.rmtree(path)
                con.execute("DELETE FROM history_gc WHERE job_id=?", (job_id,))
            return True
        except (OSError, HistoryConflict, RuntimeError, sqlite3.Error) as exc:
            logging.warning("Project cleanup deferred for %s (%s)", path.name,
                            type(exc).__name__)
            return False

    def recover_history(self):
        """Recover moves interrupted before the DB commit; purge committed moves.

        Quarantine names include the original UUID. A live row means the move
        did not commit; it must be restored rather than deleted. A missing row
        with a committed history_gc marker means the delete committed; only
        those explicitly authorized directories may be purged.
        """
        purges = []
        try:
            with self.connect() as con:
                con.execute("BEGIN IMMEDIATE")
                if self.jobs.resolve() != self.jobs or is_link(self.jobs):
                    return
                pending = {row[0] for row in con.execute("SELECT job_id FROM history_gc")
                           if is_job_id(row[0])}
                # Include missing quarantine paths so an already purged tree
                # whose prior DB cleanup failed can retire its marker.
                paths = set(self.jobs.glob(HISTORY_PREFIX + "*"))
                paths.update(self._quarantine(j) for j in pending)
                for path in paths:
                    job_id = path.name[len(HISTORY_PREFIX):]
                    if not is_job_id(job_id):
                        continue
                    original = self.directory(job_id)
                    try:
                        exists = self._check_job_tree(path)
                        if con.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone():
                            if not exists:
                                continue
                            if os.path.lexists(original):
                                logging.warning("Project recovery requires attention for %s", job_id)
                                continue
                            self._check_job_tree(original)
                            os.replace(path, original)
                        elif job_id in pending:
                            purges.append(path)
                    except (OSError, HistoryConflict, RuntimeError) as exc:
                        logging.warning("Project recovery deferred for %s (%s)", job_id,
                                        type(exc).__name__)
        except (OSError, sqlite3.Error, RuntimeError):
            logging.warning("Project recovery postponed")
            return
        for path in purges:
            self._purge_history(path)

    def _history_plan(self, jobs, selected):
        skipped = {}
        for candidate in sorted(selected):
            job = jobs.get(candidate)
            if job is None:
                skipped[candidate] = "missing"
            elif job["kind"] not in STUDIO_KINDS:
                skipped[candidate] = "not_studio"
            elif job["status"] not in TERMINAL:
                skipped[candidate] = "active"
            else:
                try:
                    self._check_job_tree(self.directory(candidate))
                    if os.path.lexists(self._quarantine(candidate)):
                        raise HistoryConflict("Pending recovery")
                except (OSError, HistoryConflict, RuntimeError, KeyError):
                    skipped[candidate] = "unsafe_or_unavailable"
        deleted = selected - skipped.keys()
        # A retained job protects all referenced ancestors (including terminal
        # dependents, to preserve immutable retry lineage).
        while True:
            protected = {ref for j in jobs.values() if j["id"] not in deleted
                         for ref in dependencies(j) if ref in deleted}
            if not protected:
                break
            for ref in protected:
                skipped[ref] = "dependency"
            deleted -= protected
        return deleted, skipped

    @staticmethod
    def _skipped_rows(skipped):
        return [{"id": key, "reason": value} for key, value in sorted(skipped.items())]

    def preview_history(self):
        """Read-only snapshot for the explicit clear-all confirmation."""
        with self.connect() as con:
            con.execute("BEGIN")
            jobs = {row["id"]: self.unpack(row)
                    for row in con.execute("SELECT * FROM jobs")}
            selected = {j["id"] for j in jobs.values() if j["kind"] in STUDIO_KINDS}
            eligible, skipped = self._history_plan(jobs, selected)
            if len(eligible) > HISTORY_BATCH_LIMIT:
                requested = set(sorted(eligible)[:HISTORY_BATCH_LIMIT])
                omitted = eligible - requested
                eligible, retained = self._history_plan(jobs, requested)
                skipped.update({i: "snapshot_limit" for i in omitted})
                skipped.update(retained)
        return {"ids": sorted(eligible), "skipped": self._skipped_rows(skipped)}

    def delete_history(self, job_id=None, *, ids=None):
        """Remove a terminal Studio project or an explicitly confirmed snapshot.

        Reports deleted IDs, skipped requested IDs with stable reasons and IDs
        whose post-commit filesystem cleanup was deferred. Single deletions
        fail with HistoryConflict if a retained project references that job.
        The bulk method never adds a job not included in the confirmed IDs.
        """
        if job_id is not None:
            if not is_job_id(job_id) or ids is not None:
                raise KeyError(job_id)
            selected = {job_id}
        else:
            if (ids is None or len(ids) > HISTORY_BATCH_LIMIT
                    or len(ids) != len(set(ids)) or not all(is_job_id(i) for i in ids)):
                raise HistoryConflict("Explicit distinct project IDs required")
            selected = set(ids)
        moved = []
        deleted = set()
        skipped = {}
        try:
            with self.connect() as con:
                con.execute("BEGIN IMMEDIATE")
                jobs = {row["id"]: self.unpack(row)
                        for row in con.execute("SELECT * FROM jobs")}
                if job_id is not None and job_id not in jobs:
                    raise KeyError(job_id)
                deleted, skipped = self._history_plan(jobs, selected)
                if job_id is not None and skipped:
                    raise HistoryConflict(skipped[job_id])
                # Rename into quarantine before metadata commit. Any staging or
                # DB failure aborts the eligible batch and restores moved trees.
                for candidate in sorted(deleted):
                    original = self.directory(candidate)
                    target = self._quarantine(candidate)
                    if self._check_job_tree(original):
                        if os.path.lexists(target):
                            raise HistoryConflict("Pending project recovery")
                        os.replace(original, target)
                        moved.append((original, target))
                        con.execute("INSERT INTO history_gc(job_id) VALUES(?)", (candidate,))
                    con.execute("DELETE FROM temporary_videos WHERE job_id=?", (candidate,))
                    from .feedback_queue import delete_feedback_for_job
                    delete_feedback_for_job(con, candidate)
                    from .history_private import delete_for_job
                    delete_for_job(con,candidate)
                    con.execute("DELETE FROM jobs WHERE id=?", (candidate,))
        except BaseException:
            # connect() has rolled back the SQLite transaction. If restoring
            # fails, leave quarantine intact for recovery; never purge it.
            for original, target in reversed(moved):
                try:
                    if not os.path.lexists(original):
                        os.replace(target, original)
                except OSError:
                    logging.warning("Project recovery deferred for %s", original.name)
            raise
        pending = [original.name for original, target in moved
                   if not self._purge_history(target)]
        return {"deleted": sorted(deleted),
                "skipped": self._skipped_rows(skipped),
                "cleanup_pending": pending}

    def metadata(self, job):
        path = self.directory(job["id"])
        data = {**job}
        # Optional aliases are independent from operational params and history.
        # Failure here cannot block access to saved jobs or exports.
        if job["kind"] in STUDIO_KINDS:
            from .history_private import display_for_job
            try:
                with self.connect() as con:
                    data["studio_display"]=display_for_job(con,job["id"])
            except (sqlite3.Error,OSError):
                pass
        progress = path / "progress.json"
        manifest = path / "result_manifest.json"
        try:
            data["progress"] = json.loads(progress.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data["progress"] = {"stage": job["status"], "percent": 0}
        if job["status"] in TERMINAL:
            data["progress"]["stage"] = job["status"]
            if job["status"] == "succeeded":
                data["progress"]["percent"] = 100
        try:
            data["result"] = json.loads(manifest.read_text(encoding="utf-8")) if job["status"] == "succeeded" else None
        except (OSError, ValueError):
            data["result"] = None
        return data
