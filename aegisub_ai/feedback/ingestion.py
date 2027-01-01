"""Provider-neutral private ingestion contract and isolated SQLite mock.

The mock is never installed by Studio/backend startup. Its injected auth
and opaque object IDs are test-only; it has no network/provider operations,
model-write capability or admission/fitting API.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
from pathlib import Path
import re
import shutil
import sqlite3
import stat
from typing import Protocol
from uuid import uuid4

from .contract import (
    FeedbackValidationError, MAX_RECORD_BYTES, canonical_bytes,
    load_record_json, validate_record,
)

LOGGER = logging.getLogger(__name__)
UID = re.compile(r"[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
SCOPES = frozenset({"timing", "text", "statistics"})
PURPOSES = frozenset({"model_research", "aggregate_statistics"})
MANIFEST_FIELDS = frozenset({
    "event_id", "idempotency_key", "size_bytes", "sha256", "content_type",
    "destination", "consent_version", "scopes", "purposes",
})
CHUNK_BYTES = 32 * 1024
MIB = 1024 * 1024
# Reserve the maximum permitted 64 parent links plus event/CAS/index receipt
# overhead. This is a policy charge, not exact allocation accounting.
RECEIPT_BYTES = 4096 + 64 * 512
SCHEMA = 1
REASONS = frozenset({"projection_invalid", "lineage_invalid", "ancestor_withdrawn"})


class IngestionError(ValueError):
    """Base exception; messages are fixed and never contain input values."""


class IngestionUnauthorized(IngestionError):
    pass


class IngestionMissing(IngestionError):
    pass


class IngestionInvalid(IngestionError):
    pass


class IngestionConflict(IngestionError):
    pass


class IngestionCapacity(IngestionError):
    pass


class IngestionUnavailable(IngestionError):
    pass


def _uid(value):
    return type(value) is str and UID.fullmatch(value) is not None


def _digest(value):
    return type(value) is str and SHA.fullmatch(value) is not None


def _choices(value, allowed):
    return (type(value) is list and bool(value) and len(value) <= len(allowed)
            and all(type(x) is str and x in allowed for x in value)
            and len(set(value)) == len(value))


def _hash(body):
    return hashlib.sha256(body).hexdigest()


@dataclass(frozen=True)
class Limits:
    record_bytes: int = MAX_RECORD_BYTES
    owner_bytes: int = 8 * MIB
    total_bytes: int = 64 * MIB
    owner_records: int = 1024
    total_records: int = 8192
    owner_staging: int = 32
    total_staging: int = 512
    free_reserve_bytes: int = 256 * MIB

    def __post_init__(self):
        if (any(type(n) is not int or n < 1 for n in vars(self).values())
                or self.record_bytes > MAX_RECORD_BYTES):
            raise IngestionInvalid("Invalid mock storage limits")


def validate_manifest(manifest, limits=Limits()):
    """Validate the exact immutable upload declaration, before reserving bytes."""
    if (type(manifest) is not dict or set(manifest) != MANIFEST_FIELDS
            or not _uid(manifest.get("event_id")) or not _uid(manifest.get("idempotency_key"))
            or manifest["event_id"] == manifest["idempotency_key"]
            or type(manifest["size_bytes"]) is not int or manifest["size_bytes"] < 1
            or not _digest(manifest["sha256"])
            or manifest["content_type"] != "application/json"
            or manifest["destination"] != "authorized_share"
            or type(manifest["consent_version"]) is not int or manifest["consent_version"] != 1
            or not _choices(manifest["scopes"], SCOPES)
            or not _choices(manifest["purposes"], PURPOSES)
            or ("aggregate_statistics" in manifest["purposes"]
                and "statistics" not in manifest["scopes"])
            or ("model_research" not in manifest["purposes"]
                and set(manifest["scopes"]) != {"statistics"})):
        raise IngestionInvalid("Invalid or unapproved submission manifest")
    if manifest["size_bytes"] > limits.record_bytes:
        raise IngestionCapacity("Submission exceeds record limit")
    # Copy only exact declared fields; caller may mutate the original dict.
    return json.loads(canonical_bytes(manifest))


def _check_record(record, manifest):
    consent = record["consent"]
    if (record["event_id"] != manifest["event_id"]
            or record["idempotency_key"] != manifest["idempotency_key"]
            or not consent or consent["destination"] != manifest["destination"]
            or consent["version"] != manifest["consent_version"]
            or consent["scopes"] != manifest["scopes"]
            or consent["purposes"] != manifest["purposes"]
            or consent["withdrawn_at"] is not None or not consent["rights_confirmed"]
            or record["event_kind"] != "explicit_confirmation"
            or record["decision"] not in {"corrected_timing", "corrected_text", "confirmed_unchanged"}
            or record["relation_status"] == "ambiguous"):
        raise IngestionInvalid("Record is outside declared active sharing consent")


def validate_projection(raw, manifest):
    """Validate actual stored JSON bytes, not a trusted client-side object."""
    if type(raw) is not bytes or len(raw) != manifest["size_bytes"] or not hmac.compare_digest(
            _hash(raw), manifest["sha256"]):
        raise IngestionInvalid("Stored projection integrity mismatch")
    try:
        record = load_record_json(raw)
        if canonical_bytes(record) != raw:
            raise IngestionInvalid("Stored projection must be canonical JSON")
    except FeedbackValidationError:
        raise IngestionInvalid("Stored projection does not satisfy feedback contract") from None
    _check_record(record, manifest)
    return record


def prepare_submission(record, limits=Limits()):
    """Build canonical manifest/body from a separately authorized F0 envelope.

    A local-only record is rejected, never silently upgraded to sharing.
    """
    try:
        record = validate_record(record)
        body = canonical_bytes(record)
    except FeedbackValidationError:
        raise IngestionInvalid("Record does not satisfy feedback contract") from None
    consent = record["consent"] or {}
    manifest = validate_manifest({
        "event_id": record["event_id"], "idempotency_key": record["idempotency_key"],
        "size_bytes": len(body), "sha256": _hash(body), "content_type": "application/json",
        "destination": consent.get("destination"), "consent_version": consent.get("version"),
        "scopes": consent.get("scopes"), "purposes": consent.get("purposes"),
    }, limits)
    _check_record(record, manifest)
    return manifest, body


class PrivateIngestionAdapter(Protocol):
    """Provider-neutral operation semantics. Acknowledgement is not admission."""

    def begin(self, credential: str, manifest: dict) -> dict: ...
    def append(self, credential: str, event_id: str, offset: int, chunk: bytes) -> dict: ...
    def finalize(self, credential: str, event_id: str) -> dict: ...
    def create(self, credential: str, manifest: dict, body: bytes) -> dict: ...
    def status(self, credential: str, event_id: str) -> dict: ...
    def withdraw(self, credential: str, event_id: str) -> dict: ...


class MockAuthenticator:
    """Injected synthetic credential-to-owner map; no defaults, disk or network."""
    def __init__(self, principals):
        if (type(principals) is not dict or not principals or len(principals) > 4096
                or any(type(k) is not str or not k or len(k) > 512 or not _uid(v)
                       for k, v in principals.items())):
            raise IngestionInvalid("Invalid mock principal configuration")
        try:
            self._principals = tuple((k.encode("utf-8"), v) for k, v in principals.items())
        except UnicodeError:
            raise IngestionInvalid("Invalid mock principal configuration") from None

    def authenticate(self, credential):
        if type(credential) is not str or not credential or len(credential) > 512:
            raise IngestionUnauthorized("Authentication required")
        try:
            supplied = credential.encode("utf-8")
        except UnicodeError:
            raise IngestionUnauthorized("Authentication required") from None
        owner = None
        for token, identity in self._principals:
            if hmac.compare_digest(token, supplied):
                owner = identity
        if owner is None:
            raise IngestionUnauthorized("Authentication required")
        return owner


def _plain(path, directory=False):
    info = path.lstat()
    return (not stat.S_ISLNK(info.st_mode)
            and not (getattr(info, "st_file_attributes", 0) &
                     getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
            and (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1))


class LocalMockIngestion:
    """Explicitly constructed, local SQLite implementation for synthetic tests.

    A fixed dedicated mock database segregates staged bytes, accepted bytes,
    quarantine metadata and receipts. The service interface never returns
    payloads or arbitrary paths. There is no production route registration.
    """
    def __init__(self, root, authenticator, limits=Limits()):
        self.root = Path(root).absolute()
        self.db = self.root / "mock_ingestion.sqlite3"
        self.auth = authenticator
        self.limits = limits
        try:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not _plain(self.root, directory=True):
                raise IngestionUnavailable("Mock storage unavailable")
            if self.db.exists() or self.db.is_symlink():
                if not _plain(self.db):
                    raise IngestionUnavailable("Mock storage unavailable")
            with self._transaction(create=True) as con:
                con.execute("""CREATE TABLE IF NOT EXISTS mock_schema
                    (version INTEGER NOT NULL)""")
                versions = con.execute("SELECT version FROM mock_schema").fetchall()
                if not versions:
                    con.execute("INSERT INTO mock_schema VALUES (?)", (SCHEMA,))
                elif len(versions) != 1 or versions[0][0] != SCHEMA:
                    raise IngestionUnavailable("Mock storage schema unavailable")
                con.execute("""CREATE TABLE IF NOT EXISTS submissions (
                    event_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
                    owner TEXT NOT NULL, manifest BLOB, reserved_bytes INTEGER NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('staging','acknowledged','quarantined','withdrawn')),
                    acknowledgement_id TEXT UNIQUE, removal_id TEXT UNIQUE, superseded_by TEXT,
                    reason_code TEXT)""")
                con.execute("CREATE INDEX IF NOT EXISTS mock_owner ON submissions(owner,state)")
                con.execute("""CREATE TABLE IF NOT EXISTS staging (
                    event_id TEXT PRIMARY KEY REFERENCES submissions(event_id), body BLOB NOT NULL)""")
                con.execute("""CREATE TABLE IF NOT EXISTS accepted (
                    event_id TEXT PRIMARY KEY REFERENCES submissions(event_id), body BLOB NOT NULL)""")
                con.execute("""CREATE TABLE IF NOT EXISTS quarantine (
                    event_id TEXT PRIMARY KEY REFERENCES submissions(event_id), reason_code TEXT NOT NULL)""")
                con.execute("""CREATE TABLE IF NOT EXISTS parents (
                    event_id TEXT NOT NULL REFERENCES submissions(event_id),
                    parent_id TEXT NOT NULL REFERENCES submissions(event_id),
                    PRIMARY KEY(event_id,parent_id))""")
                con.execute("CREATE INDEX IF NOT EXISTS mock_parent ON parents(parent_id)")
                con.execute("""CREATE TABLE IF NOT EXISTS lifecycle (
                    event_id TEXT NOT NULL REFERENCES submissions(event_id),ordinal INTEGER NOT NULL,
                    state TEXT NOT NULL,at TEXT NOT NULL,reason_code TEXT,
                    PRIMARY KEY(event_id,ordinal))""")
        except (OSError, sqlite3.Error) as exc:
            raise IngestionUnavailable("Mock storage unavailable") from None

    @contextmanager
    def _transaction(self, *, write=True, create=False):
        con = None
        try:
            if not _plain(self.root, directory=True):
                raise IngestionUnavailable("Mock storage unavailable")
            if self.db.exists() or self.db.is_symlink():
                if not _plain(self.db):
                    raise IngestionUnavailable("Mock storage unavailable")
            elif not create:
                raise IngestionUnavailable("Mock storage unavailable")
            con = sqlite3.connect(self.db, timeout=3)
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA foreign_keys=ON")
            if write:
                con.execute("PRAGMA secure_delete=ON")
                con.execute("BEGIN IMMEDIATE")
            else:
                con.execute("BEGIN")
            yield con
            con.commit()
        except sqlite3.Error as exc:
            if con is not None:
                con.rollback()
            if getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL:
                raise IngestionCapacity("Mock storage full") from None
            raise IngestionUnavailable("Mock storage unavailable") from None
        except OSError:
            if con is not None:
                con.rollback()
            raise IngestionUnavailable("Mock storage unavailable") from None
        except BaseException:
            if con is not None:
                con.rollback()
            raise
        finally:
            if con is not None:
                con.close()

    def _owner(self, credential):
        return self.auth.authenticate(credential)

    @staticmethod
    def _row(con, owner, event_id):
        if not _uid(event_id):
            raise IngestionMissing("Submission not found")
        row = con.execute("SELECT * FROM submissions WHERE event_id=? AND owner=?",
                          (event_id, owner)).fetchone()
        if row is None:
            raise IngestionMissing("Submission not found")
        return row

    @staticmethod
    def _transition(con, event_id, state, reason=None):
        at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        ordinal = con.execute("SELECT coalesce(max(ordinal)+1,0) FROM lifecycle WHERE event_id=?",
                              (event_id,)).fetchone()[0]
        con.execute("INSERT INTO lifecycle VALUES (?,?,?,?,?)", (event_id, ordinal, state, at, reason))

    @staticmethod
    def _receipt(con, row):
        state = row["state"]
        stage = con.execute("SELECT length(body) FROM staging WHERE event_id=?",
                            (row["event_id"],)).fetchone()
        accepted = con.execute("SELECT length(body) FROM accepted WHERE event_id=?",
                               (row["event_id"],)).fetchone()
        history = [dict(r) for r in con.execute(
            "SELECT state,at,reason_code FROM lifecycle WHERE event_id=? ORDER BY ordinal", (row["event_id"],))]
        if (not history or history[-1]["state"] != state
                or any(r["state"] not in ("staging","acknowledged","quarantined","withdrawn")
                       or r["reason_code"] is not None and r["reason_code"] not in REASONS for r in history)
                or any(row[k] is not None and not _uid(row[k])
                       for k in ("acknowledgement_id","removal_id","superseded_by"))
                or (state == "quarantined" and row["reason_code"] not in REASONS)
                or (state != "quarantined" and row["reason_code"] is not None)):
            raise IngestionUnavailable("Mock receipt integrity unavailable")
        if ((state == "staging" and (stage is None or accepted is not None
                    or row["manifest"] is None or not 0 <= stage[0] <= row["reserved_bytes"]
                    or row["acknowledgement_id"] is not None))
                or (state == "acknowledged" and (accepted is None or stage is not None
                    or not row["acknowledgement_id"] or row["manifest"] is None
                    or accepted[0] != row["reserved_bytes"]))
                or (state in ("quarantined", "withdrawn") and (stage is not None
                    or accepted is not None or row["manifest"] is not None or row["reserved_bytes"] != 0))
                or (state == "withdrawn" and not row["removal_id"])):
            raise IngestionUnavailable("Mock receipt integrity unavailable")
        return {"event_id": row["event_id"], "state": state,
                "acknowledgement_id": row["acknowledgement_id"],
                "removal_id": row["removal_id"], "reason_code": row["reason_code"],
                "received_bytes": stage[0] if stage is not None else accepted[0] if accepted else 0,
                "active": state == "acknowledged" and row["superseded_by"] is None,
                "deletion_verified": state == "withdrawn" and row["removal_id"] is not None,
                "training_admitted": False, "superseded_by": row["superseded_by"], "history": history}

    @staticmethod
    def _log(event_id, state):
        # Only server-validated opaque IDs and fixed transitions. No owner,
        # credential, manifest, checksum, payload, paths or exception details.
        LOGGER.info("mock-feedback event=%s state=%s", event_id, state)

    def _check_disk(self, bytes_needed):
        if shutil.disk_usage(self.root).free < self.limits.free_reserve_bytes + bytes_needed:
            raise IngestionCapacity("Mock disk reserve reached")

    def _reserve(self, con, owner, size):
        for scope, args, byte_cap, count_cap, stage_cap in (
            ("", (), self.limits.total_bytes, self.limits.total_records, self.limits.total_staging),
            (" WHERE owner=?", (owner,), self.limits.owner_bytes,
             self.limits.owner_records, self.limits.owner_staging),
        ):
            count, reserved, staged = con.execute(
                "SELECT count(*),coalesce(sum(reserved_bytes),0),"
                "coalesce(sum(state='staging'),0) FROM submissions" + scope, args
            ).fetchone()
            if (count + 1 > count_cap or staged + 1 > stage_cap
                    or reserved + size + (count + 1) * RECEIPT_BYTES > byte_cap):
                raise IngestionCapacity("Mock contribution capacity reached")
        self._check_disk(size + RECEIPT_BYTES)

    def begin(self, credential, manifest):
        owner = self._owner(credential)
        manifest = validate_manifest(manifest, self.limits)
        event_id, idem = manifest["event_id"], manifest["idempotency_key"]
        canonical = canonical_bytes(manifest)
        created = False
        with self._transaction() as con:
            rows = con.execute("""SELECT * FROM submissions
                WHERE event_id IN (?,?) OR idempotency_key IN (?,?)""",
                (event_id, idem, event_id, idem)).fetchall()
            if rows:
                row = rows[0]
                # Same owner+event+idempotency identity only; terminal receipts
                # no longer retain the checksum or manifest.
                if (len(rows) != 1 or row["owner"] != owner or row["event_id"] != event_id
                        or row["idempotency_key"] != idem
                        or (row["manifest"] is not None and row["manifest"] != canonical)):
                    raise IngestionConflict("Submission identity conflict")
            else:
                self._reserve(con, owner, manifest["size_bytes"])
                con.execute("""INSERT INTO submissions
                    (event_id,idempotency_key,owner,manifest,reserved_bytes,state)
                    VALUES (?,?,?,?,?,'staging')""",
                    (event_id, idem, owner, canonical, manifest["size_bytes"]))
                con.execute("INSERT INTO staging VALUES (?,?)", (event_id, b""))
                self._transition(con, event_id, "staging")
                row = self._row(con, owner, event_id)
                created = True
            receipt = self._receipt(con, row)
        if created:
            self._log(event_id, "staging")
        return receipt

    def append(self, credential, event_id, offset, chunk):
        owner = self._owner(credential)
        if (type(offset) is not int or offset < 0 or type(chunk) is not bytes
                or not 1 <= len(chunk) <= CHUNK_BYTES):
            raise IngestionInvalid("Invalid bounded JSON transfer chunk")
        with self._transaction() as con:
            row = self._row(con, owner, event_id)
            if row["state"] != "staging":
                # No data writes after acceptance, quarantine or withdrawal.
                return self._receipt(con, row)
            stored = con.execute("SELECT body FROM staging WHERE event_id=?", (event_id,)).fetchone()
            if stored is None or len(stored[0]) > row["reserved_bytes"]:
                raise IngestionUnavailable("Mock staging unavailable")
            body = stored[0]
            end = offset + len(chunk)
            if offset > len(body) or end > row["reserved_bytes"]:
                raise IngestionConflict("Transfer offset or length conflict")
            overlap = min(len(chunk), len(body) - offset)
            if body[offset:offset + overlap] != chunk[:overlap]:
                raise IngestionConflict("Transfer bytes conflict")
            remainder = chunk[overlap:]
            if remainder:
                self._check_disk(len(remainder))
                con.execute("UPDATE staging SET body=? WHERE event_id=?", (body + remainder, event_id))
            return self._receipt(con, row)

    @staticmethod
    def _quarantine(con, event_id, reason):
        con.execute("DELETE FROM staging WHERE event_id=?", (event_id,))
        con.execute("DELETE FROM accepted WHERE event_id=?", (event_id,))
        con.execute("""UPDATE submissions SET manifest=NULL,reserved_bytes=0,
            state='quarantined',reason_code=? WHERE event_id=?""", (reason, event_id))
        con.execute("INSERT OR REPLACE INTO quarantine VALUES (?,?)", (event_id, reason))
        LocalMockIngestion._transition(con, event_id, "quarantined", reason)

    @staticmethod
    def _validate_lineage(con, owner, record):
        """Direct parent ownership, active state and transitive validity."""
        parent_records = {}
        for parent_id in record["parent_event_ids"]:
            row = con.execute("""SELECT s.*,a.body FROM submissions s JOIN accepted a
                ON a.event_id=s.event_id WHERE s.event_id=? AND s.owner=?""",
                (parent_id, owner)).fetchone()
            if not row or row["state"] != "acknowledged" or row["superseded_by"] is not None:
                raise IngestionInvalid("Invalid submission lineage")
            try:
                parent = validate_projection(row["body"], json.loads(row["manifest"]))
            except (IngestionError, FeedbackValidationError, ValueError, TypeError):
                raise IngestionInvalid("Invalid submission lineage") from None
            parent_records[parent_id] = parent
        try:
            validate_record(record, parent_records=parent_records)
        except FeedbackValidationError:
            raise IngestionInvalid("Invalid submission lineage") from None
        seen, visiting = set(), set()
        stack = [(parent, False) for parent in parent_records]
        while stack:
            parent, exiting = stack.pop()
            if exiting:
                visiting.remove(parent)
                seen.add(parent)
                continue
            if parent in seen:
                continue
            if parent in visiting or parent == record["event_id"] or len(seen) + len(visiting) >= 4096:
                raise IngestionInvalid("Invalid submission lineage")
            row = con.execute("""SELECT s.owner,s.state,s.manifest,a.body FROM submissions s
                JOIN accepted a ON a.event_id=s.event_id WHERE s.event_id=?""", (parent,)).fetchone()
            if row is None or row["owner"] != owner or row["state"] != "acknowledged":
                raise IngestionInvalid("Invalid submission lineage")
            try:
                body = validate_projection(row["body"], json.loads(row["manifest"]))
            except (IngestionError, ValueError, TypeError, RecursionError):
                raise IngestionInvalid("Invalid submission lineage") from None
            ancestors = [r["parent_id"] for r in con.execute(
                "SELECT parent_id FROM parents WHERE event_id=?", (parent,))]
            if (set(ancestors) != set(body["parent_event_ids"])
                    or any(value != record["provenance"][key] for key, value in body["provenance"].items()
                           if key != "edited_revision")):
                raise IngestionInvalid("Invalid submission lineage")
            visiting.add(parent)
            stack.append((parent, True))
            stack.extend((ancestor, False) for ancestor in ancestors)

    @staticmethod
    def _promote(con, row, raw, record):
        """Atomic accepted bytes + receipt + removal of stage."""
        event_id = row["event_id"]
        con.execute("INSERT INTO accepted VALUES (?,?)", (event_id, raw))
        con.execute("DELETE FROM staging WHERE event_id=?", (event_id,))
        con.executemany("INSERT INTO parents VALUES (?,?)",
                        [(event_id, parent) for parent in record["parent_event_ids"]])
        if record["supersedes_event_id"] is not None:
            con.execute("UPDATE submissions SET superseded_by=? WHERE event_id=?",
                        (event_id, record["supersedes_event_id"]))
        con.execute("""UPDATE submissions SET state='acknowledged',acknowledgement_id=?,
            reason_code=NULL WHERE event_id=?""", (uuid4().hex, event_id))
        LocalMockIngestion._transition(con, event_id, "acknowledged")

    def finalize(self, credential, event_id):
        owner = self._owner(credential)
        transition = None
        with self._transaction() as con:
            row = self._row(con, owner, event_id)
            if row["state"] == "staging":
                stage = con.execute("SELECT body FROM staging WHERE event_id=?", (event_id,)).fetchone()
                if stage is None:
                    raise IngestionUnavailable("Mock staging unavailable")
                raw = stage[0]
                if len(raw) < row["reserved_bytes"]:
                    raise IngestionConflict("Transfer incomplete")
                try:
                    manifest = validate_manifest(json.loads(row["manifest"]), self.limits)
                    record = validate_projection(raw, manifest)
                except (IngestionError, ValueError, TypeError, RecursionError):
                    self._quarantine(con, event_id, "projection_invalid")
                    transition = "quarantined"
                else:
                    try:
                        self._validate_lineage(con, owner, record)
                    except IngestionInvalid:
                        self._quarantine(con, event_id, "lineage_invalid")
                        transition = "quarantined"
                    else:
                        self._check_disk(len(raw))
                        self._promote(con, row, raw, record)
                        transition = "acknowledged"
                row = self._row(con, owner, event_id)
            receipt = self._receipt(con, row)
        if transition:
            self._log(event_id, transition)
        return receipt

    def create(self, credential, manifest, body):
        """Convenience replay-safe complete transfer, or resume interrupted one."""
        self._owner(credential)
        manifest = validate_manifest(manifest, self.limits)
        if (type(body) is not bytes or len(body) != manifest["size_bytes"]
                or not hmac.compare_digest(_hash(body), manifest["sha256"])):
            raise IngestionInvalid("Invalid complete transfer bytes")
        receipt = self.begin(credential, manifest)
        if receipt["state"] != "staging":
            return receipt
        for offset in range(0, len(body), CHUNK_BYTES):
            receipt = self.append(credential, manifest["event_id"], offset,
                                  body[offset:offset + CHUNK_BYTES])
            if receipt["state"] != "staging":
                return receipt
        return self.finalize(credential, manifest["event_id"])

    def status(self, credential, event_id):
        owner = self._owner(credential)
        with self._transaction(write=False) as con:
            return self._receipt(con, self._row(con, owner, event_id))

    def withdraw(self, credential, event_id):
        owner = self._owner(credential)
        transitioned = False
        with self._transaction() as con:
            row = self._row(con, owner, event_id)
            if row["state"] != "withdrawn":
                # No active descendants may rely on withdrawn immutable evidence.
                children = con.execute("""WITH RECURSIVE lineage(id) AS (
                    SELECT event_id FROM parents WHERE parent_id=?
                    UNION SELECT p.event_id FROM parents p JOIN lineage l ON p.parent_id=l.id
                ) SELECT id FROM lineage""", (event_id,)).fetchall()
                for child in children:
                    target = con.execute("SELECT owner,state FROM submissions WHERE event_id=?",
                                         (child["id"],)).fetchone()
                    if target is None or target["owner"] != owner:
                        raise IngestionUnavailable("Mock lineage integrity unavailable")
                    if target["state"] == "acknowledged":
                        self._quarantine(con, child["id"], "ancestor_withdrawn")
                con.execute("DELETE FROM staging WHERE event_id=?", (event_id,))
                con.execute("DELETE FROM accepted WHERE event_id=?", (event_id,))
                con.execute("DELETE FROM quarantine WHERE event_id=?", (event_id,))
                con.execute("""UPDATE submissions SET manifest=NULL,reserved_bytes=0,
                    state='withdrawn',removal_id=?,reason_code=NULL WHERE event_id=?""",
                    (uuid4().hex, event_id))
                self._transition(con, event_id, "withdrawn")
                row = self._row(con, owner, event_id)
                transitioned = True
            receipt = self._receipt(con, row)
        if transitioned:
            self._log(event_id, "withdrawn")
        return receipt
