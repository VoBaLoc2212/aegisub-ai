"""Feedback storage accounting and explicitly confirmed scoped retention.

No media/project scan. A dedicated flat directory and registered opaque files
are the only objects eligible for cleanup; unregistered material is protected.
Admission accounting is a logical conservative budget, not SQLite page attribution.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import time

from .store import is_job_id

MIB = 1024 * 1024
MAX_FILES = 4096
CATEGORIES = ("staging", "temporary_audio", "logs", "diagnostics")
STATES = ("pending", "transfer", "retained", "abandoned")
RESERVE_PER_RECORD = 4096
RESERVE_PER_PARENT = 512


class FeedbackCapacity(ValueError):
    """No new feedback may be admitted; previously kept data remains intact."""


class CleanupConflict(ValueError):
    """The scoped plan is invalid, incomplete or stale."""


@dataclass(frozen=True)
class Budget:
    queue_bytes: int = 64 * MIB
    project_bytes: int = 8 * MIB
    queue_records: int = 8192
    project_records: int = 1024
    free_reserve_bytes: int = 256 * MIB
    staging_bytes: int = 64 * MIB

    @classmethod
    def configured(cls):
        defaults = cls()
        values = {}
        for name in defaults.__dataclass_fields__:
            raw = os.environ.get("AEGISUB_FEEDBACK_" + name.upper())
            if raw is not None:
                if not re.fullmatch(r"[0-9]{1,12}", raw) or int(raw) <= 0:
                    raise ValueError("Invalid feedback budget configuration")
                values[name] = int(raw)
        return cls(**values)


def _table(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def queue_usage(con, job_id=None):
    """Payload bytes and reserved metadata, including protected tombstones."""
    if not _table(con, "feedback_events"):
        return {"records": 0, "payload_bytes": 0, "charged_bytes": 0}
    clause = "" if job_id is None else " WHERE job_id=?"
    args = () if job_id is None else (job_id,)
    n, payload = con.execute(
        "SELECT count(*),coalesce(sum(length(body)),0) FROM feedback_events" + clause, args
    ).fetchone()
    if job_id is None:
        parents = con.execute("SELECT count(*) FROM feedback_parents").fetchone()[0]
    else:
        parents = con.execute("""SELECT count(*) FROM feedback_parents p
            JOIN feedback_events e ON e.event_id=p.event_id WHERE e.job_id=?""", args).fetchone()[0]
    return {"records": n, "payload_bytes": payload,
            "charged_bytes": payload + n * RESERVE_PER_RECORD + parents * RESERVE_PER_PARENT}


def enforce_record_budget(con, store, job, body, parents, budget):
    """Call inside the same BEGIN IMMEDIATE as new receipt insertion only."""
    charge = len(body) + RESERVE_PER_RECORD + parents * RESERVE_PER_PARENT
    for scope, max_bytes, max_records in (
        (None, budget.queue_bytes, budget.queue_records),
        (job, budget.project_bytes, budget.project_records),
    ):
        used = queue_usage(con, scope)
        if used["charged_bytes"] + charge > max_bytes or used["records"] + 1 > max_records:
            raise FeedbackCapacity("Feedback queue capacity reached; saving and exporting are unaffected")
    if shutil.disk_usage(store.root).free < budget.free_reserve_bytes + charge:
        raise FeedbackCapacity("Feedback disk reserve reached; saving and exporting are unaffected")


def _plain(info):
    return not (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink)


def _empty():
    return {"files": 0, "logical_bytes": 0, "unique_bytes": 0, "reclaimable_bytes": 0}


class FeedbackFiles:
    """Future local staging interface; not called by Save/Generate.

    All cooperating writers must acquire the job DB write lock, register files
    before use and maintain the state/reference count. No registered artifact
    can be cleaned while a job is active or a transfer/reference is retained.
    Unknown files, links, nonregular entries and replaced files are protected.
    """
    def __init__(self, store, budget=None):
        self.store = store
        self.root = store.root / "feedback-files"
        self.budget = budget

    def _config(self):
        return self.budget or Budget.configured()

    def _directory(self):
        try:
            info = self.root.lstat()
        except FileNotFoundError:
            return False
        if not _plain(info) or not stat.S_ISDIR(info.st_mode):
            raise CleanupConflict("Feedback staging directory is not a plain directory")
        return True

    @staticmethod
    def _schema(con):
        con.execute("""CREATE TABLE IF NOT EXISTS feedback_files_v1(
            file_id TEXT PRIMARY KEY,job_id TEXT NOT NULL,category TEXT NOT NULL,
            state TEXT NOT NULL,refs INTEGER NOT NULL,expires_at INTEGER NOT NULL,
            identity TEXT NOT NULL)""")

    def _info(self, file_id):
        if not is_job_id(file_id):
            return None
        try:
            info = (self.root / file_id).lstat()
        except FileNotFoundError:
            return None
        if not _plain(info) or not stat.S_ISREG(info.st_mode):
            return None
        return info

    def stage(self, file_id, job_id, category, data, expires_at):
        """Bounded synthetic/future staging primitive; no production caller.

        Reserve space before a single exclusive write under the store lock.
        New files begin pending with a reference. A crash can leave an
        unregistered file (protected and counted against staging capacity).
        """
        if (not is_job_id(file_id) or not is_job_id(job_id) or category not in CATEGORIES
                or not isinstance(data, bytes) or type(expires_at) is not int or expires_at < 0):
            raise CleanupConflict("Invalid managed file metadata")
        budget = self._config()
        with self.store.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if not con.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone():
                raise CleanupConflict("Managed file job does not exist")
            report, _ = self._scan(con, None, int(time.time()))
            if (report["entries"] >= MAX_FILES
                    or report["logical_bytes"] + len(data) > budget.staging_bytes):
                raise FeedbackCapacity("Feedback staging capacity reached")
            if shutil.disk_usage(self.store.root).free < budget.free_reserve_bytes + len(data):
                raise FeedbackCapacity("Feedback disk reserve reached")
            self._schema(con)
            if con.execute("SELECT count(*) FROM feedback_files_v1").fetchone()[0] >= MAX_FILES:
                raise FeedbackCapacity("Feedback staging registry capacity reached")
            if con.execute("SELECT 1 FROM feedback_files_v1 WHERE file_id=?", (file_id,)).fetchone():
                raise CleanupConflict("Managed file identity already exists")
            if not self._directory():
                self.root.mkdir()
            if not self._directory():
                raise CleanupConflict("Feedback staging directory unavailable")
            with (self.root / file_id).open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            info = self._info(file_id)
            if info is None:
                raise CleanupConflict("Managed file is not a regular file")
            con.execute("INSERT INTO feedback_files_v1 VALUES (?,?,?,?,?,?,?)",
                        (file_id, job_id, category, "pending", 1, expires_at,
                         json.dumps(_fingerprint(info))))

    def register(self, file_id, job_id, category, state, refs, expires_at):
        """Register a controlled existing staging file, or update its references.

        The future capture adapter must create only in this fixed directory;
        crashes before registration leave protected unknown files, not cleanup
        candidates. Re-registering the same file cannot alter its owner/category.
        """
        if (not is_job_id(file_id) or not is_job_id(job_id) or category not in CATEGORIES
                or state not in STATES or type(refs) is not int or not 0 <= refs <= 1000000
                or type(expires_at) is not int or expires_at < 0):
            raise CleanupConflict("Invalid managed file metadata")
        with self.store.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if not self._directory() or not (info := self._info(file_id)):
                raise CleanupConflict("Managed file is not a regular file")
            self._schema(con)
            if not con.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone():
                raise CleanupConflict("Managed file job does not exist")
            identity = json.dumps(_fingerprint(info))
            row = con.execute("SELECT * FROM feedback_files_v1 WHERE file_id=?", (file_id,)).fetchone()
            if row:
                if (row["job_id"], row["category"], row["identity"]) != (job_id, category, identity):
                    raise CleanupConflict("Managed file identity changed")
                con.execute("UPDATE feedback_files_v1 SET state=?,refs=?,expires_at=? WHERE file_id=?",
                            (state, refs, expires_at, file_id))
                return
            report, _ = self._scan(con, None, int(time.time()))
            budget = self._config()
            if (con.execute("SELECT count(*) FROM feedback_files_v1").fetchone()[0] >= MAX_FILES
                    or report["entries"] > MAX_FILES or report["logical_bytes"] > budget.staging_bytes):
                raise FeedbackCapacity("Feedback staging capacity reached")
            if shutil.disk_usage(self.store.root).free < budget.free_reserve_bytes:
                raise FeedbackCapacity("Feedback disk reserve reached")
            con.execute("INSERT INTO feedback_files_v1 VALUES (?,?,?,?,?,?,?)",
                        (file_id, job_id, category, state, refs, expires_at, identity))

    def _scan(self, con, job, now):
        report = {"entries": 0, "logical_bytes": 0, "unique_bytes": 0, "reclaimable_bytes": 0,
                  "protected_entries": 0, "missing_registered_entries": 0,
                  "categories": {k: _empty() for k in (*CATEGORIES, "unclassified")}}
        rows = {}
        if _table(con, "feedback_files_v1"):
            rows = {r["file_id"]: r for r in con.execute("SELECT * FROM feedback_files_v1 LIMIT ?", (MAX_FILES + 1,))}
            if len(rows) > MAX_FILES:
                raise CleanupConflict("Managed file registry exceeds inventory bound")
        if not self._directory():
            report["missing_registered_entries"] = len(rows)
            return report, []
        seen = set()
        category_seen = {key: set() for key in report["categories"]}
        found = set()
        candidates = []
        # No recursion, no following links, no reading payloads. Every name is
        # internal only and never returned in an inventory/report response.
        with os.scandir(self.root) as entries:
            for entry in entries:
                report["entries"] += 1
                if report["entries"] > MAX_FILES:
                    raise CleanupConflict("Feedback staging inventory exceeds bound")
                info = Path(entry.path).lstat()  # Windows DirEntry.stat omits inode/link count.
                row = rows.get(entry.name)
                if row:
                    found.add(entry.name)
                if not _plain(info) or not stat.S_ISREG(info.st_mode):
                    report["protected_entries"] += 1
                    continue
                category = row["category"] if row and row["category"] in CATEGORIES else "unclassified"
                bucket = report["categories"][category]
                bucket["files"] += 1
                bucket["logical_bytes"] += info.st_size
                report["logical_bytes"] += info.st_size
                # Unknown/zero inode cannot certify uniqueness or reclaimability.
                key = (info.st_dev, info.st_ino) if info.st_ino else None
                if key is not None and key not in seen:
                    report["unique_bytes"] += info.st_size
                    seen.add(key)
                if key is not None and key not in category_seen[category]:
                    bucket["unique_bytes"] += info.st_size
                    category_seen[category].add(key)
                eligible = False
                if (row and key is not None and info.st_nlink == 1 and is_job_id(entry.name)
                        and row["category"] in CATEGORIES and row["state"] == "abandoned"
                        and row["refs"] == 0 and row["expires_at"] <= now
                        and row["identity"] == json.dumps(_fingerprint(info))
                        and (job is None or row["job_id"] == job)):
                    active = con.execute("SELECT status FROM jobs WHERE id=?", (row["job_id"],)).fetchone()
                    eligible = active is not None and active["status"] in ("succeeded", "failed", "cancelled")
                if eligible:
                    report["reclaimable_bytes"] += info.st_size
                    bucket["reclaimable_bytes"] += info.st_size
                    candidates.append((entry.name, row["job_id"], row["category"], row["expires_at"],
                                       _fingerprint(info)))
                else:
                    report["protected_entries"] += 1
        report["missing_registered_entries"] = len(set(rows) - found)
        return report, sorted(candidates)

    @staticmethod
    def _token(job, candidates):
        return hashlib.sha256(json.dumps([job, candidates], separators=(",", ":")).encode()).hexdigest()

    def plan(self, job):
        """Read-only plan; no schema/directory creation, no deletion."""
        if not is_job_id(job):
            raise CleanupConflict("Invalid project scope")
        with self.store.connect() as con:
            con.execute("BEGIN")
            if not con.execute("SELECT 1 FROM jobs WHERE id=?", (job,)).fetchone():
                raise CleanupConflict("Project scope is unavailable")
            report, candidates = self._scan(con, job, int(time.time()))
        return {**report, "candidate_count": len(candidates), "plan_token": self._token(job, candidates)}

    def cleanup(self, job, token, *, confirmed=False):
        """Execute only an exact fresh project plan, after explicit confirmation."""
        if confirmed is not True or not is_job_id(job) or not isinstance(token, str):
            raise CleanupConflict("Explicit cleanup confirmation required")
        with self.store.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if not con.execute("SELECT 1 FROM jobs WHERE id=?", (job,)).fetchone():
                raise CleanupConflict("Project scope is unavailable")
            report, candidates = self._scan(con, job, int(time.time()))
            if token != self._token(job, candidates):
                raise CleanupConflict("Storage plan changed; inspect a new dry run")
            actual = removed = failed = 0
            free_before = shutil.disk_usage(self.store.root).free
            for file_id, _, _, _, identity in candidates:
                # A changed/removed/relinked file is never unlinked. This protects
                # cooperating writers via transaction and rechecks external races.
                try:
                    info = self._info(file_id) if self._directory() else None
                    if info is None or _fingerprint(info) != identity or info.st_nlink != 1:
                        failed += 1
                        continue
                    (self.root / file_id).unlink()
                except (OSError, CleanupConflict):
                    failed += 1
                    continue
                removed += 1
                actual += info.st_size
                con.execute("DELETE FROM feedback_files_v1 WHERE file_id=?", (file_id,))
            free_after = shutil.disk_usage(self.store.root).free
        return {"projected_reclaimed_bytes": report["reclaimable_bytes"],
                "actual_unlinked_unique_bytes": actual, "removed_files": removed,
                "failed_files": failed, "observed_free_delta_bytes": free_after - free_before}

    def usage(self, job):
        budget = self._config()
        if not is_job_id(job):
            raise CleanupConflict("Invalid project scope")
        with self.store.connect() as con:
            con.execute("BEGIN")
            if not con.execute("SELECT 1 FROM jobs WHERE id=?", (job,)).fetchone():
                raise CleanupConflict("Project scope is unavailable")
            queue = queue_usage(con)
            project = queue_usage(con, job)
            staged, _ = self._scan(con, job, int(time.time()))
        shared = 0
        for filename in ("jobs.sqlite3", "jobs.sqlite3-wal", "jobs.sqlite3-shm"):
            try:
                info = (self.store.root / filename).lstat()
                if _plain(info) and stat.S_ISREG(info.st_mode):
                    shared += info.st_size
            except FileNotFoundError:
                pass
        free = shutil.disk_usage(self.store.root).free
        return {"queue": queue, "project": project, "limits": vars(budget),
                "managed_files": staged, "shared_job_database_bytes": shared,
                "free_bytes": free, "collection_blocked": (
                    queue["records"] >= budget.queue_records or project["records"] >= budget.project_records
                    or queue["charged_bytes"] + RESERVE_PER_RECORD >= budget.queue_bytes
                    or project["charged_bytes"] + RESERVE_PER_RECORD >= budget.project_bytes
                    or free < budget.free_reserve_bytes + RESERVE_PER_RECORD)}
