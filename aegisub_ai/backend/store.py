"""SQLite job metadata and isolated private job directories."""

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

TERMINAL = {"succeeded", "failed", "cancelled"}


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
                CREATE INDEX IF NOT EXISTS job_queue ON jobs(status, created_at);
            """)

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

    def enqueue(self, job_id, kind, params):
        path = self.directory(job_id)
        atomic_json(path / "config.json", {"id": job_id, "kind": kind, "params": params})
        with self.connect() as con:
            con.execute(
                "INSERT INTO jobs(id,kind,status,params,created_at) VALUES(?,?,?,?,?)",
                (job_id, kind, "queued", json.dumps(params), now()),
            )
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

    def claim(self):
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
            elif row["status"] == "running":
                con.execute("UPDATE jobs SET cancel_requested=1 WHERE id=?", (job_id,))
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

    def metadata(self, job):
        path = self.directory(job["id"])
        data = {**job}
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
