"""Explicit local feedback queue, isolated lifecycle in the job SQLite transaction.

No network, model fitting or dataset admission is performed here.
"""
import json
import re
from datetime import datetime, timezone

from ..feedback.contract import (
    FeedbackValidationError, canonical_bytes, canonical_digest, validate_record,
)
from .store import is_job_id, is_link
from .feedback_storage import Budget, enforce_record_budget

SCHEMA_VERSION = 1
STATES = ("pending", "confirmed-local", "queued", "acknowledged",
          "quarantined", "withdrawn", "deleted")
MAX_SOURCE_BYTES = 8 * 1024 * 1024
SHA = re.compile(r"[0-9a-f]{64}\Z")
# Exact ECMAScript String.trim whitespace (not Python str.strip's C0 extras).
JS_SPACE = "\u0009\u000a\u000b\u000c\u000d\u0020\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"


class FeedbackConflict(ValueError):
    """A stale, conflicting or terminal receipt cannot be changed."""


class FeedbackMissing(ValueError):
    """No feedback receipt in this job scope."""


class FeedbackUnavailable(ValueError):
    """Feedback cannot safely use the stored source or schema."""


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def _valid_cs(start, end):
    return type(start) is int and type(end) is int and 0 <= start < end <= 3599999


def _js_truthy(value):
    if value is None or value is False:
        return False
    if isinstance(value, (int, float, str)) and not value:
        return False
    return True


def source_payload(saved):
    """Match the #98 browser's exact non-UI canonical subtitle projection."""
    if not isinstance(saved, dict) or not isinstance(saved.get("lines"), list) or not saved["lines"]:
        raise FeedbackUnavailable("Source timing unavailable")
    lines = []
    for row in saved["lines"]:
        if not isinstance(row, dict):
            raise FeedbackUnavailable("Source timing unavailable")
        start, end, text = row.get("start"), row.get("end"), row.get("text")
        if not _valid_cs(start, end) or not isinstance(text, str) or not text.strip(JS_SPACE):
            raise FeedbackUnavailable("Source timing unavailable")
        words = row.get("words")
        if words is None:
            words = []
        if not isinstance(words, list) or not all(isinstance(w, dict) for w in words):
            raise FeedbackUnavailable("Source timing unavailable")
        units = []
        cursor = start
        if not any(_js_truthy(w.get("plain")) for w in words):
            for word in words:
                a, b, t = word.get("start"), word.get("end"), word.get("text")
                if (not _valid_cs(a, b) or not isinstance(t, str)
                        or a < cursor or b > end):
                    raise FeedbackUnavailable("Source timing unavailable")
                units.append({"start_cs": a, "end_cs": b, "text": t, "rest": not t.strip(JS_SPACE)})
                cursor = b
            if units and "".join(u["text"] for u in units).strip(JS_SPACE) != text.strip(JS_SPACE):
                raise FeedbackUnavailable("Source timing unavailable")
        lines.append({"start_cs": start, "end_cs": end, "text": text, "units": units})
    return {"format": "studio-subtitle-v1", "lines": lines}


def model_receipt(saved):
    checkpoints = saved.get("checkpoints")
    if not isinstance(checkpoints, dict) or not checkpoints:
        return None
    entries = []
    for name, item in sorted(checkpoints.items()):
        if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name)
                or not isinstance(item, dict) or not isinstance(item.get("id"), str)
                or not item["id"].strip(JS_SPACE) or len(item["id"]) > 512
                or not _sha(item.get("sha256"))):
            return None
        entries.append({"name": name, "id": item["id"], "sha256": item["sha256"]})
    return canonical_digest(entries)


def _read_source(store, job):
    """Read only the immutable job result, under the caller's job DB lock."""
    if job["status"] != "succeeded" or job["kind"] not in ("subtitles", "karaoke"):
        raise FeedbackConflict("A completed subtitle job is required")
    path = store.directory(job["id"])
    for entry in (store.jobs, path, path / "artifacts", path / "result_manifest.json",
                  path / "artifacts" / "result.json"):
        try:
            if is_link(entry) or entry.resolve() != entry:
                raise FeedbackUnavailable("Source timing unavailable")
        except OSError:
            raise FeedbackUnavailable("Source timing unavailable") from None
    try:
        manifest_path = path / "result_manifest.json"
        result_path = path / "artifacts" / "result.json"
        with manifest_path.open("rb") as f:
            raw_manifest = f.read(MAX_SOURCE_BYTES + 1)
            if len(raw_manifest) > MAX_SOURCE_BYTES:
                raise FeedbackUnavailable("Source timing unavailable")
            manifest = json.loads(raw_manifest)
        if not any(a["name"] == "result.json" for a in manifest["artifacts"]):
            raise FeedbackUnavailable("Source timing unavailable")
        with result_path.open("rb") as f:
            raw = f.read(MAX_SOURCE_BYTES + 1)
        if len(raw) > MAX_SOURCE_BYTES:
            raise FeedbackUnavailable("Source timing unavailable")
        saved = json.loads(raw)
        payload = source_payload(saved)
        digest = canonical_digest(payload)
        receipt = model_receipt(saved)
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        if isinstance(exc, FeedbackUnavailable):
            raise
        raise FeedbackUnavailable("Source timing unavailable") from None
    params = job["params"]
    parent = None
    revision = saved.get("retry_revision")
    if params.get("operation") == "apply_retry":
        parent = params.get("source_job_id")
        retry_id = params.get("retry_job_id")
        if not (is_job_id(parent) and is_job_id(retry_id) and isinstance(revision, dict)
                and revision.get("source_job_id") == parent
                and revision.get("retry_job_id") == retry_id):
            raise FeedbackConflict("Retry lineage changed")
    elif revision is not None or params.get("retry_job_id") or params.get("source_job_id"):
        raise FeedbackConflict("Unexpected retry lineage")
    track = params.get("track")
    if type(track) is not int or not 0 <= track <= 255:
        track = None
    return {
        "pairing": "unpaired", "job_id": job["id"], "retry_parent_job_id": parent,
        "recording_family": None, "audio_track": track, "time_base": "cs",
        "model_receipt": receipt, "decoder_receipt": None, "source_revision": digest,
    }, payload


def _validate_before(record, source):
    """A submitted before side must be an actual contiguous source projection.

    Text/timing scopes are checked against the same source window, not independently.
    Statistics-only records do not claim an identifiable source relation.
    """
    payload = record["payload"]
    lines = source["lines"]
    timing = payload.get("timing", {}).get("before")
    text = payload.get("text", {}).get("before")
    count = len(timing if timing is not None else text) if timing is not None or text is not None else None
    def project_timing(line):
        return {"start_cs": line["start_cs"], "end_cs": line["end_cs"],
                "units": [{k: unit[k] for k in ("start_cs", "end_cs", "rest")} for unit in line["units"]]}
    def project_text(line):
        return {"text": line["text"],
                "units": [{k: unit[k] for k in ("text", "rest")} for unit in line["units"]]}
    if count is not None and count and not any(
        (timing is None or timing == [project_timing(l) for l in lines[i:i+count]])
        and (text is None or text == [project_text(l) for l in lines[i:i+count]])
        for i in range(len(lines)-count+1)
    ):
        raise FeedbackValidationError("Before projection is not in the immutable source")
    stat = payload.get("statistics")
    if stat and (stat["before_lines"] > len(lines)
                 or stat["before_units"] > sum(len(l["units"]) for l in lines)):
        raise FeedbackValidationError("Before statistics exceed source")


def _schema_exists(con):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='feedback_schema'").fetchone() is not None


def _schema(con, *, create=True):
    if not _schema_exists(con):
        if not create:
            return False
        # Independent namespace/version; no global user_version or job migration.
        con.execute("CREATE TABLE feedback_schema (version INTEGER NOT NULL)")
        con.execute("INSERT INTO feedback_schema VALUES (1)")
        con.execute("""CREATE TABLE feedback_events (
            event_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
            job_id TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN
               ('pending','confirmed-local','queued','acknowledged','quarantined','withdrawn','deleted')),
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            superseded_by TEXT, revision TEXT, body_digest TEXT, semantic_digest TEXT, body BLOB)""")
        con.execute("CREATE INDEX feedback_job ON feedback_events(job_id,created_at,event_id)")
        con.execute("""CREATE TABLE feedback_revisions (
            job_id TEXT NOT NULL, revision TEXT NOT NULL, ordinal INTEGER NOT NULL,
            PRIMARY KEY(job_id,revision), UNIQUE(job_id,ordinal))""")
        con.execute("""CREATE TABLE feedback_parents (
            event_id TEXT NOT NULL, parent_id TEXT NOT NULL,
            PRIMARY KEY(event_id,parent_id))""")
        con.execute("CREATE INDEX feedback_parent_reverse ON feedback_parents(parent_id)")
        con.execute("""CREATE TABLE feedback_relations (
            event_id TEXT NOT NULL, scope TEXT NOT NULL, digest TEXT NOT NULL,
            PRIMARY KEY(event_id,scope))""")
        con.execute("CREATE INDEX feedback_relation_digest ON feedback_relations(digest)")
        con.execute("""CREATE TABLE feedback_lifecycle (
            event_id TEXT NOT NULL, ordinal INTEGER NOT NULL, state TEXT NOT NULL,
            at TEXT NOT NULL, PRIMARY KEY(event_id,ordinal))""")
    rows = con.execute("SELECT version FROM feedback_schema").fetchall()
    if len(rows) != 1 or rows[0][0] != SCHEMA_VERSION:
        raise FeedbackUnavailable("Unsupported feedback storage schema")
    return True


def _transition(con, event_id, state, at):
    con.execute("UPDATE feedback_events SET state=?, updated_at=? WHERE event_id=?",
                (state, at, event_id))
    con.execute("""INSERT INTO feedback_lifecycle(event_id,ordinal,state,at)
        SELECT ?,coalesce(max(ordinal)+1,0),?,? FROM feedback_lifecycle WHERE event_id=?""",
                (event_id, state, at, event_id))


def _quarantine_descendants(con, event_id, at):
    # Descendants have separate local consent. Do not silently erase them;
    # make them non-active when their required lineage has been withdrawn.
    descendants = con.execute("""WITH RECURSIVE lineage(id) AS (
        SELECT event_id FROM feedback_parents WHERE parent_id=?
        UNION SELECT p.event_id FROM feedback_parents p JOIN lineage l ON p.parent_id=l.id
    ) SELECT id FROM lineage""", (event_id,)).fetchall()
    for item in descendants:
        child = con.execute("SELECT state FROM feedback_events WHERE event_id=?", (item["id"],)).fetchone()
        if child and child["state"] in ("pending", "confirmed-local", "queued", "acknowledged"):
            _transition(con, item["id"], "quarantined", at)


def _redact(con, row, state, at, *, cascade=True):
    """Keep opaque anti-resurrection receipt only; erase approved content/digests."""
    if row["state"] == "deleted" or row["state"] == state:
        return
    if cascade:
        _quarantine_descendants(con, row["event_id"], at)
    con.execute("DELETE FROM feedback_relations WHERE event_id=?", (row["event_id"],))
    con.execute("""UPDATE feedback_events SET body=NULL,body_digest=NULL,semantic_digest=NULL,
                   revision=NULL WHERE event_id=?""", (row["event_id"],))
    _transition(con, row["event_id"], state, at)


def delete_feedback_for_job(con, job_id):
    """Called inside Store.delete_history's BEGIN IMMEDIATE, never initializes F3."""
    if not _schema(con, create=False):
        return
    con.execute("PRAGMA secure_delete=ON")
    at = utc_now()
    for row in con.execute("SELECT * FROM feedback_events WHERE job_id=?", (job_id,)).fetchall():
        _redact(con, row, "deleted", at, cascade=False)
    con.execute("""DELETE FROM feedback_parents WHERE event_id IN (SELECT event_id FROM feedback_events WHERE job_id=?)""", (job_id,))
    con.execute("DELETE FROM feedback_revisions WHERE job_id=?", (job_id,))


def _reconcile_orphans(con):
    """Reconcile deletions made by an older software version after rollback."""
    rows = con.execute("""SELECT DISTINCT job_id FROM feedback_events
        WHERE state!='deleted' AND NOT EXISTS(SELECT 1 FROM jobs WHERE jobs.id=feedback_events.job_id)""").fetchall()
    for row in rows:
        delete_feedback_for_job(con, row["job_id"])


class FeedbackQueue:
    def __init__(self, store):
        self.store = store

    def _begin(self, con):
        con.execute("PRAGMA secure_delete=ON")
        con.execute("BEGIN IMMEDIATE")
        _schema(con)
        _reconcile_orphans(con)

    @staticmethod
    def _job(con, job_id):
        row = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise FeedbackMissing("Job not found")
        return row

    @staticmethod
    def _event(con, job_id, event_id):
        row = con.execute("SELECT * FROM feedback_events WHERE job_id=? AND event_id=?",
                          (job_id, event_id)).fetchone()
        if row is None:
            raise FeedbackMissing("Feedback receipt not found")
        return row

    @staticmethod
    def _head(con, job_id):
        row = con.execute("SELECT revision,ordinal FROM feedback_revisions WHERE job_id=? ORDER BY ordinal DESC LIMIT 1",
                          (job_id,)).fetchone()
        return (row["revision"], row["ordinal"]) if row else (None, -1)

    @staticmethod
    def _receipt(con, row):
        # No raw text, timings, source/model digest, or consented body in receipt.
        body = json.loads(row["body"]) if row["body"] is not None else None
        return {
            "event_id": row["event_id"], "state": row["state"],
            "created_at": row["created_at"], "updated_at": row["updated_at"],
            "superseded_by": row["superseded_by"],
            "decision": body["decision"] if body else None,
            "operation": body["operation"] if body else None,
            "scopes": body["consent"]["scopes"] if body else [],
            "active": row["state"] == "confirmed-local" and row["superseded_by"] is None,
            "history": [dict(r) for r in con.execute(
                "SELECT state,at FROM feedback_lifecycle WHERE event_id=? ORDER BY ordinal",
                (row["event_id"],))],
        }

    def list(self, job_id, limit=100, offset=0):
        with self.store.connect() as con:
            self._begin(con)
            self._job(con, job_id)
            head, _ = self._head(con, job_id)
            rows = con.execute("""SELECT * FROM feedback_events WHERE job_id=?
                ORDER BY created_at,event_id LIMIT ? OFFSET ?""", (job_id, limit, offset)).fetchall()
            return {"current_edited_revision": head, "items": [self._receipt(con, r) for r in rows]}

    def get(self, job_id, event_id):
        with self.store.connect() as con:
            self._begin(con)
            # Tombstones remain accessible at the exact job/event scope after project deletion.
            return self._receipt(con, self._event(con, job_id, event_id))

    def submit(self, job_id, record, previous_revision=None):
        record = validate_record(record)
        consent = record["consent"]
        if (not consent or consent["destination"] != "local_only"
                or consent["purposes"] != ["local_review"] or consent["withdrawn_at"] is not None
                or not set(consent["scopes"]) <= {"statistics", "timing", "text"}
                or record["event_kind"] not in {"explicit_confirmation", "personal_style"}
                or record["decision"] in {"skip", "uncertain"}):
            raise FeedbackValidationError("Explicit local correction or style confirmation required")
        p = record["provenance"]
        if p["job_id"] != job_id or p["pairing"] != "unpaired":
            raise FeedbackValidationError("Feedback source binding is invalid")
        if previous_revision is not None and not _sha(previous_revision):
            raise FeedbackValidationError("Invalid previous revision")
        body = canonical_bytes(record)
        body_digest = canonical_digest(record)
        semantic = canonical_digest({
            "provenance": {k: v for k, v in p.items() if k != "edited_revision"},
            **{key: record[key] for key in
               ("event_kind", "operation", "decision", "relation_status", "payload")}
        })
        relation_digests = {scope: canonical_digest({
            "source": p["source_revision"], "kind": record["event_kind"],
            "scope": scope, "before": record["payload"][scope]["before"],
        }) for scope in ("timing", "text") if scope in record["payload"]
            and record["payload"][scope]["before"]}
        event_id, key = record["event_id"], record["idempotency_key"]
        if event_id == key:
            raise FeedbackValidationError("Event and idempotency IDs must be independent")
        with self.store.connect() as con:
            self._begin(con)
            existing = con.execute("SELECT * FROM feedback_events WHERE event_id=? OR idempotency_key=?",
                                   (event_id, key)).fetchall()
            if existing:
                old = existing[0]
                if (len(existing) == 1 and old["job_id"] == job_id and old["event_id"] == event_id
                        and old["idempotency_key"] == key and old["body_digest"] == body_digest
                        and old["state"] == "confirmed-local"):
                    # An exact retry returns the original receipt even after the head advances;
                    # no transition or new vote occurs. Tombstones never take this branch.
                    return self._receipt(con, old), False
                raise FeedbackConflict("Feedback ID or idempotency conflict")
            job = self.store.unpack(self._job(con, job_id))
            expected, source = _read_source(self.store, job)
            expected["edited_revision"] = p["edited_revision"]
            validate_record(record, expected_provenance=expected)
            _validate_before(record, source)
            if (record["decision"] in {"corrected_timing", "corrected_text", "intentional_style"}
                    and p["source_revision"] == p["edited_revision"]):
                raise FeedbackValidationError("Correction requires a changed saved revision")
            current, ordinal = self._head(con, job_id)
            target = p["edited_revision"]
            if target != current:
                if previous_revision != current:
                    raise FeedbackConflict("Saved revision changed; reopen review")
                if con.execute("SELECT 1 FROM feedback_revisions WHERE job_id=? AND revision=?",
                               (job_id, target)).fetchone():
                    raise FeedbackConflict("Historical revision cannot become active again")
            elif previous_revision is not None and previous_revision != current:
                raise FeedbackConflict("Saved revision changed; reopen review")
            parents = {}
            for parent_id in record["parent_event_ids"]:
                parent = self._event(con, job_id, parent_id)
                if parent["state"] != "confirmed-local" or parent["superseded_by"] or parent["body"] is None:
                    raise FeedbackConflict("Parent feedback is no longer active")
                parents[parent_id] = json.loads(parent["body"])
            validate_record(record, expected_provenance=expected, parent_records=parents)
            # Verify the transitive lineage too. Historical superseded ancestors
            # are allowed, but terminal/quarantined or missing ones are not.
            seen, visiting = set(), set()
            stack = [(parent, False) for parent in parents]
            while stack:
                ancestor_id, exiting = stack.pop()
                if exiting:
                    visiting.remove(ancestor_id)
                    seen.add(ancestor_id)
                    continue
                if ancestor_id in seen:
                    continue
                if ancestor_id in visiting or len(seen) + len(visiting) >= 4096:
                    raise FeedbackConflict("Feedback lineage is cyclic or too large")
                visiting.add(ancestor_id)
                stack.append((ancestor_id, True))
                ancestor = self._event(con, job_id, ancestor_id)
                if ancestor["state"] != "confirmed-local" or ancestor["body"] is None:
                    raise FeedbackConflict("Feedback lineage is not active")
                body_record = validate_record(json.loads(ancestor["body"]))
                if any(v != p[k] for k, v in body_record["provenance"].items() if k != "edited_revision"):
                    raise FeedbackConflict("Feedback lineage source mismatch")
                stored_parents = [r["parent_id"] for r in con.execute(
                    "SELECT parent_id FROM feedback_parents WHERE event_id=?", (ancestor_id,))]
                if set(stored_parents) != set(body_record["parent_event_ids"]):
                    raise FeedbackConflict("Feedback lineage mismatch")
                stack.extend((parent, False) for parent in stored_parents)
            duplicate = con.execute("""SELECT event_id FROM feedback_events
                WHERE job_id=? AND semantic_digest=? AND state='confirmed-local' AND superseded_by IS NULL""",
                (job_id, semantic)).fetchone()
            if duplicate and duplicate["event_id"] != record["supersedes_event_id"]:
                raise FeedbackConflict("Equivalent active feedback already exists")
            for digest in relation_digests.values():
                overlaps = con.execute("""SELECT e.event_id FROM feedback_relations r
                    JOIN feedback_events e ON r.event_id=e.event_id
                    WHERE e.job_id=? AND r.digest=? AND e.state='confirmed-local'
                    AND e.superseded_by IS NULL""", (job_id, digest)).fetchall()
                if any(item["event_id"] != record["supersedes_event_id"] for item in overlaps):
                    raise FeedbackConflict("Source relation already has active feedback; supersession required")
            # Check after idempotency/duplicate validation but before CAS or any
            # new receipt mutation. Withdrawals and reads never consume capacity.
            enforce_record_budget(con, self.store, job_id, body,
                                  len(record["parent_event_ids"]), Budget.configured())
            at = utc_now()
            if target != current:
                con.execute("INSERT INTO feedback_revisions VALUES (?,?,?)", (job_id, target, ordinal + 1))
            con.execute("""INSERT INTO feedback_events
                (event_id,idempotency_key,job_id,state,created_at,updated_at,revision,body_digest,semantic_digest,body)
                VALUES (?,?,?,'pending',?,?,?,?,?,?)""",
                (event_id, key, job_id, at, at, target, body_digest, semantic, body))
            con.executemany("INSERT INTO feedback_relations VALUES (?,?,?)",
                            [(event_id, scope, digest) for scope, digest in relation_digests.items()])
            con.executemany("INSERT INTO feedback_parents VALUES (?,?)",
                            [(event_id, parent) for parent in record["parent_event_ids"]])
            con.execute("INSERT INTO feedback_lifecycle VALUES (?,0,'pending',?)", (event_id, at))
            _transition(con, event_id, "confirmed-local", at)
            if record["supersedes_event_id"]:
                con.execute("UPDATE feedback_events SET superseded_by=?,updated_at=? WHERE event_id=?",
                            (event_id, at, record["supersedes_event_id"]))
            return self._receipt(con, self._event(con, job_id, event_id)), True

    def withdraw(self, job_id, event_id):
        with self.store.connect() as con:
            self._begin(con)
            row = self._event(con, job_id, event_id)
            _redact(con, row, "withdrawn", utc_now())
            return self._receipt(con, self._event(con, job_id, event_id))

    def delete(self, job_id, event_id):
        with self.store.connect() as con:
            self._begin(con)
            row = self._event(con, job_id, event_id)
            _redact(con, row, "deleted", utc_now())
            return self._receipt(con, self._event(con, job_id, event_id))
