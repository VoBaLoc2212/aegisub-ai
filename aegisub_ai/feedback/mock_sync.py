"""F4b isolated opt-in sync client for the local synthetic service only.

No production route, background worker, credential defaults, network,
live record reader or real data authority.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import shutil
from uuid import uuid4

from .contract import FeedbackValidationError, canonical_bytes, validate_record
from .ingestion import (IngestionError, IngestionMissing, IngestionUnavailable,
                        LocalMockIngestion, prepare_submission, _plain, _uid)

PRODUCTION_SYNC_ENABLED = False
DESTINATION = "local-mock-v1"
POLICY = "f4b-mock-policy-v1"
RETENTION_SECONDS = 7 * 86400
PREVIEW_SECONDS = 300
MAX_PREVIEWS = 32
MAX_ATTEMPTS = 5
CLAIM_SECONDS = 60
MAX_BYTES = 64 * 1024 * 1024
PROJECT_BYTES = 8 * 1024 * 1024
MAX_RECORDS = 8192
PROJECT_RECORDS = 1024
METADATA_BYTES = 4096
FREE_RESERVE_BYTES = 256 * 1024 * 1024
SCOPES = {"timing", "text", "statistics"}
PURPOSES = {"model_research", "aggregate_statistics"}
ACTIVE = ("queued", "retry", "blocked", "acknowledged")
DELETING = ("pending_deletion", "deletion_blocked")
TERMINAL = ("cancelled_unsent", "deleted_verified", "remote_absent")
STATES = ACTIVE + DELETING + TERMINAL


class SyncError(ValueError):
    """Fixed messages only; no record values in errors."""


def _hash(value):
    return sha256(canonical_bytes(value)).hexdigest()


def _stamp(now):
    if type(now) is not int or not 0 <= now <= 253402300000:
        raise SyncError("Invalid mock clock")
    return datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")


def _choices(values, allowed):
    if (type(values) is not list or not values or not all(type(v) is str and v in allowed for v in values)
            or len(values)!=len(set(values))):
        raise SyncError("Invalid selected scope or purpose")
    return sorted(values)


def _local(record):
    try:
        out=validate_record(record)
    except FeedbackValidationError:
        raise SyncError("Local review unavailable") from None
    c=out["consent"]
    if (not c or c["destination"]!="local_only" or c["withdrawn_at"] is not None
            or out["event_kind"]!="explicit_confirmation"
            or out["decision"] not in ("corrected_timing","corrected_text","confirmed_unchanged")
            or out["relation_status"]=="ambiguous" or not _uid(out["provenance"]["job_id"])):
        raise SyncError("Local review unavailable")
    return out


class SyntheticAuthority:
    """Separate current-review mock, no real F3 store or Save hook.

    Explicit fixture methods model the authoritative local revision/withdrawal.
    The queue never treats its own stored source digest as authority.
    """
    def __init__(self):
        self._records={}
        self._revisions={}

    def seed_review(self, record):
        r=_local(record)
        key=r["provenance"]["job_id"]
        self._revisions[key]=r["provenance"]["edited_revision"]
        self._records[r["event_id"]]=r

    def save_revision(self, project, revision):
        # Existing Save is independent. This does not create a review or submission.
        self._revisions[project]=revision

    def revoke(self, event):
        self._records.pop(event,None)

    def delete_project(self, project):
        self._revisions.pop(project,None)
        for event,r in list(self._records.items()):
            if r["provenance"]["job_id"]==project:
                del self._records[event]

    def current(self, event):
        r=self._records.get(event)
        if not r or self._revisions.get(r["provenance"]["job_id"])!=r["provenance"]["edited_revision"]:
            return None
        return _local(r)


class MockTransport:
    """Only the #103 local SQLite adapter; credential injected in memory."""
    def __init__(self, service, credential):
        if type(service) is not LocalMockIngestion:
            raise SyncError("Only local synthetic transport is allowed")
        self.service=service
        self.credential=credential

    def create(self, manifest, body):
        return self.service.create(self.credential,manifest,body)

    def status(self, event):
        return self.service.status(self.credential,event)

    def withdraw(self, event):
        return self.service.withdraw(self.credential,event)


def _projection(local, scopes, purposes, event, key, now):
    # Build a new separately approved event, never edit its local-only parent.
    # Local-parent lineage is private: #103 rejects unknown remote parent IDs.
    return {
        "schema_version":1, "event_id":event, "idempotency_key":key,
        "created_at":_stamp(now), "parent_event_ids":[], "supersedes_event_id":None,
        "provenance":local["provenance"], "event_kind":local["event_kind"],
        "operation":local["operation"], "decision":local["decision"],
        "relation_status":local["relation_status"],
        "consent":{"version":1,"destination":"authorized_share","scopes":scopes,
                   "purposes":purposes,"granted_at":_stamp(now),"withdrawn_at":None,
                   "rights_confirmed":True},
        "payload":{scope:local["payload"][scope] for scope in scopes},
    }


class MockSyncClient:
    """Durable bounded single local mock queue. Explicit tick; no scheduler."""
    def __init__(self, root, authority, transport, *, synthetic=False,
                 max_bytes=MAX_BYTES, project_bytes=PROJECT_BYTES):
        if synthetic is not True or type(authority) is not SyntheticAuthority or type(transport) is not MockTransport:
            raise SyncError("Explicit isolated synthetic mode required")
        if (type(max_bytes) is not int or not 1<=max_bytes<=MAX_BYTES or
                type(project_bytes) is not int or not 1<=project_bytes<=PROJECT_BYTES):
            raise SyncError("Invalid queue limits")
        self.authority=authority
        self.transport=transport
        self.max_bytes=max_bytes
        self.project_bytes=project_bytes
        self.previews={}
        self.root=Path(root).absolute()
        self.db=self.root/"mock_sync.sqlite3"
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        if not _plain(self.root,directory=True) or self.root.resolve()!=self.root:
            raise SyncError("Mock queue unavailable")
        with self._tx() as con:
            con.execute("CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK(id=1), paused INTEGER NOT NULL, clock INTEGER NOT NULL)")
            con.execute("INSERT OR IGNORE INTO settings VALUES (1,1,0)")
            con.execute("""CREATE TABLE IF NOT EXISTS queue (
                event TEXT PRIMARY KEY, preview TEXT UNIQUE NOT NULL, local_event TEXT NOT NULL,
                project TEXT NOT NULL, source_hash TEXT NOT NULL, policy TEXT NOT NULL,
                destination TEXT NOT NULL, expires INTEGER NOT NULL, manifest TEXT NOT NULL,
                body BLOB, state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                next_time INTEGER NOT NULL DEFAULT 0, attempted INTEGER NOT NULL DEFAULT 0,
                ack TEXT, removal TEXT, reason TEXT, claim TEXT, claim_until INTEGER NOT NULL DEFAULT 0)""")

    @contextmanager
    def _tx(self):
        if not _plain(self.root,directory=True) or self.root.resolve()!=self.root:
            raise SyncError("Mock queue unavailable")
        for suffix in ("","-wal","-shm","-journal"):
            path=Path(str(self.db)+suffix)
            if (path.exists() or path.is_symlink()) and not _plain(path):
                raise SyncError("Mock queue unavailable")
        con=sqlite3.connect(self.db,timeout=5)
        con.row_factory=sqlite3.Row
        try:
            con.execute("PRAGMA secure_delete=ON")
            con.execute("BEGIN IMMEDIATE")
            yield con
            con.commit()
        finally:
            con.close()

    def _clock(self,con,now):
        _stamp(now)
        if now<con.execute("SELECT clock FROM settings WHERE id=1").fetchone()[0]:
            raise SyncError("Mock clock regression")
        con.execute("UPDATE settings SET clock=? WHERE id=1",(now,))

    def preview(self, local_event, scopes, purposes, now, *, destination=DESTINATION,
                policy=POLICY, retention=RETENTION_SECONDS, consent_version=1):
        # No queue rows or service calls from preview. No scope preselection.
        _stamp(now)
        if (destination!=DESTINATION or policy!=POLICY or type(retention) is not int or
                not 1<=retention<=RETENTION_SECONDS or type(consent_version) is not int or consent_version!=1):
            raise SyncError("Unsupported mock destination or policy")
        scopes,purposes=_choices(scopes,SCOPES),_choices(purposes,PURPOSES)
        local=self.authority.current(local_event)
        if not local or not set(scopes)<=set(local["payload"]):
            raise SyncError("Selected scope unavailable in current local review")
        event,key,token=uuid4().hex,uuid4().hex,uuid4().hex
        try:
            projection=_projection(local,scopes,purposes,event,key,now)
            manifest,body=prepare_submission(projection)
        except (IngestionError,KeyError):
            raise SyncError("Selected projection does not satisfy sharing contract") from None
        self.previews={k:v for k,v in self.previews.items() if v["deadline"]>=now}
        if len(self.previews)>=MAX_PREVIEWS:
            raise SyncError("Too many outstanding previews")
        out={"token":token,"destination":destination,"policy":policy,"consent_version":1,
             "scopes":scopes,"purposes":purposes,"estimated_bytes":len(body),
             "retention_seconds":retention,"fields":sorted(projection["payload"]),
             "provenance_fields":sorted(projection["provenance"]),
             "revision":local["provenance"]["edited_revision"],"deadline":now+PREVIEW_SECONDS}
        self.previews[token]={**json.loads(canonical_bytes(out)),"local_event":local_event,
                              "source_hash":_hash(local),"event":event,"key":key,"shown_at":now}
        return out

    def confirm(self, preview, now, *, explicit=False, rights=False):
        _stamp(now)
        if explicit is not True or rights is not True or type(preview) is not dict:
            raise SyncError("Explicit separate sharing confirmation required")
        token=preview.get("token")
        p=self.previews.get(token) if type(token) is str else None
        if not p:
            raise SyncError("Preview missing; reconfirm")
        shown={k:p[k] for k in ("token","destination","policy","consent_version","scopes","purposes",
                                "estimated_bytes","retention_seconds","fields","provenance_fields",
                                "revision","deadline")}
        if preview!=shown or not p["shown_at"]<=now<=p["deadline"]:
            raise SyncError("Preview changed or expired; reconfirm")
        local=self.authority.current(p["local_event"])
        if not local or _hash(local)!=p["source_hash"]:
            raise SyncError("Local revision changed; reconfirm")
        manifest,body=prepare_submission(_projection(local,p["scopes"],p["purposes"],p["event"],p["key"],now))
        if len(body)!=p["estimated_bytes"]:
            raise SyncError("Preview bytes changed; reconfirm")
        project=local["provenance"]["job_id"]
        with self._tx() as con:
            self._clock(con,now)
            old=con.execute("SELECT event FROM queue WHERE preview=?",(token,)).fetchone()
            if old:
                return old[0]
            existing=con.execute("SELECT 1 FROM queue WHERE local_event=? AND state NOT IN (?,?,?)",
                                 (p["local_event"],*TERMINAL)).fetchone()
            if existing:
                raise SyncError("Withdraw current sharing before reconfirming")
            total,count=con.execute("SELECT COALESCE(SUM(COALESCE(LENGTH(body),0)+?),0),COUNT(*) FROM queue",(METADATA_BYTES,)).fetchone()
            own,own_count=con.execute("SELECT COALESCE(SUM(COALESCE(LENGTH(body),0)+?),0),COUNT(*) FROM queue WHERE project=?",(METADATA_BYTES,project)).fetchone()
            charge=len(body)+METADATA_BYTES
            if (total+charge>self.max_bytes or own+charge>self.project_bytes or
                    count>=MAX_RECORDS or own_count>=PROJECT_RECORDS or
                    shutil.disk_usage(self.root).free-charge<FREE_RESERVE_BYTES):
                raise SyncError("Sharing queue full; ordinary Save and export unaffected")
            con.execute("""INSERT INTO queue(event,preview,local_event,project,source_hash,policy,destination,
                expires,manifest,body,state,next_time) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (p["event"],token,p["local_event"],project,p["source_hash"],POLICY,DESTINATION,
                 now+p["retention_seconds"],canonical_bytes(manifest).decode(),body,"queued",now))
        return p["event"]

    def pause(self, paused):
        if type(paused) is not bool:
            raise SyncError("Invalid pause choice")
        with self._tx() as con:
            con.execute("UPDATE settings SET paused=? WHERE id=1",(int(paused),))

    def _current(self,row,now):
        local=self.authority.current(row["local_event"])
        return bool(local and _hash(local)==row["source_hash"] and row["expires"]>now
                    and row["policy"]==POLICY and row["destination"]==DESTINATION)

    def _cancel(self,con,row,now):
        state="pending_deletion" if row["attempted"] else "cancelled_unsent"
        con.execute("""UPDATE queue SET state=?,body=NULL,manifest='',attempts=0,next_time=?,
                    reason='revoked_or_stale',claim=NULL,claim_until=0 WHERE event=?""",(state,now,row["event"]))

    def withdraw(self,event,now):
        with self._tx() as con:
            self._clock(con,now)
            row=con.execute("SELECT * FROM queue WHERE event=?",(event,)).fetchone()
            if row and row["state"] in ACTIVE:
                self._cancel(con,row,now)
                return True
            return bool(row and row["state"] in DELETING+TERMINAL)

    def delete_project(self,project,now):
        # Called only by explicit project deletion in a future integration.
        # Does not delete ordinary jobs or ever erase pending deletion receipts.
        self.authority.delete_project(project)
        with self._tx() as con:
            self._clock(con,now)
            for row in con.execute("SELECT * FROM queue WHERE project=?",(project,)).fetchall():
                if row["state"] in ACTIVE:
                    self._cancel(con,row,now)

    def retry(self,event,now):
        with self._tx() as con:
            self._clock(con,now)
            row=con.execute("SELECT * FROM queue WHERE event=?",(event,)).fetchone()
            if not row or row["state"] not in ("blocked","deletion_blocked"):
                return False
            if row["state"]=="blocked" and not self._current(row,now):
                self._cancel(con,row,now)
                return False
            con.execute("UPDATE queue SET state=?,attempts=0,next_time=?,reason=NULL,claim=NULL,claim_until=0 WHERE event=?",
                        ("queued" if row["state"]=="blocked" else "pending_deletion",now,event))
            return True

    def _failure(self,con,row,now,deleting):
        n=row["attempts"]
        state=("deletion_blocked" if deleting else "blocked") if n>=MAX_ATTEMPTS else ("pending_deletion" if deleting else "retry")
        con.execute("UPDATE queue SET state=?,next_time=?,reason='mock_unavailable',claim=NULL,claim_until=0 WHERE event=?",
                    (state,now+min(60,2**n),row["event"]))

    def _apply_receipt(self,con,row,receipt,now,deleting):
        if (type(receipt) is not dict or receipt.get("event_id")!=row["event"]
                or receipt.get("training_admitted") is not False):
            raise SyncError("Invalid mock receipt")
        if deleting:
            if (receipt.get("state")!="withdrawn" or receipt.get("deletion_verified") is not True
                    or receipt.get("active") is not False or not _uid(receipt.get("removal_id"))):
                raise SyncError("Deletion not verified")
            if row["removal"] and row["removal"]!=receipt["removal_id"]:
                raise SyncError("Conflicting mock deletion receipt")
            con.execute("""UPDATE queue SET state='deleted_verified',removal=?,body=NULL,manifest='',
                         reason=NULL,claim=NULL,claim_until=0 WHERE event=?""",(receipt["removal_id"],row["event"]))
            return
        ack=receipt.get("acknowledgement_id")
        if (receipt.get("state")!="acknowledged" or receipt.get("active") is not True or not _uid(ack)
                or row["ack"] and row["ack"]!=ack):
            raise SyncError("Mock acknowledgement not active")
        con.execute("UPDATE queue SET state='acknowledged',ack=?,body=NULL,reason=NULL,claim=NULL,claim_until=0 WHERE event=?",
                    (ack,row["event"]))
        current=con.execute("SELECT * FROM queue WHERE event=?",(row["event"],)).fetchone()
        if not self._current(current,now):
            self._cancel(con,current,now)

    def tick(self,now,*,online=False):
        """Explicit one-operation dispatcher. Reconcile authority even offline.

        Attempt marker commits before calling mock. On restart or ambiguous
        acknowledgement, same event/body/key are retried; never infer success.
        """
        if type(online) is not bool:
            raise SyncError("Invalid connectivity state")
        with self._tx() as con:
            self._clock(con,now)
            for row in con.execute("SELECT * FROM queue WHERE state IN (?,?,?,?)",ACTIVE).fetchall():
                if not self._current(row,now):
                    self._cancel(con,row,now)
            if not online:
                return None
            paused=bool(con.execute("SELECT paused FROM settings WHERE id=1").fetchone()[0])
            # Expired crash leases never allow an unbounded sixth attempt.
            con.execute("""UPDATE queue SET state=CASE WHEN state='pending_deletion' THEN 'deletion_blocked' ELSE 'blocked' END,
                        claim=NULL,claim_until=0,reason='mock_unavailable'
                        WHERE state IN ('queued','retry','pending_deletion') AND attempts>=? AND claim_until<=?""",
                        (MAX_ATTEMPTS,now))
            row=con.execute("""SELECT * FROM queue WHERE state='pending_deletion' AND next_time<=? AND claim_until<=?
                ORDER BY next_time,event LIMIT 1""",(now,now)).fetchone()
            deleting=bool(row)
            if not row and not paused:
                row=con.execute("""SELECT * FROM queue WHERE state IN ('queued','retry') AND next_time<=?
                    AND claim_until<=? ORDER BY next_time,event LIMIT 1""",(now,now)).fetchone()
            if not row:
                return None
            event=row["event"]
            # Commit durable attempt marker before the service can accept.
            claim=uuid4().hex
            con.execute("UPDATE queue SET attempted=1,attempts=attempts+1,claim=?,claim_until=? WHERE event=?",
                        (claim,now+CLAIM_SECONDS,event))
        with self._tx() as con:
            row=con.execute("SELECT * FROM queue WHERE event=?",(event,)).fetchone()
            if (row["claim"]!=claim or (deleting and row["state"]!="pending_deletion") or
                    (not deleting and row["state"] not in ("queued","retry"))):
                return None
            if not deleting and not self._current(row,now):
                self._cancel(con,row,now)
                return None
            if not deleting and con.execute("SELECT paused FROM settings WHERE id=1").fetchone()[0]:
                # A concurrent pause must also prevent the actual dispatch.
                con.execute("UPDATE queue SET claim=NULL,claim_until=0,attempts=attempts-1 WHERE event=?",(event,))
                return None
            try:
                if deleting:
                    receipt=self.transport.withdraw(event)
                else:
                    # Same canonical bytes/idempotency key on every restart.
                    receipt=None
                    if row["attempts"]>1:
                        try:
                            receipt=self.transport.status(event)
                        except IngestionMissing:
                            pass
                    if receipt is None or (type(receipt) is dict and receipt.get("state")=="staging"):
                        receipt=self.transport.create(json.loads(row["manifest"]),row["body"])
                self._apply_receipt(con,row,receipt,now,deleting or (type(receipt) is dict and receipt.get("state")=="withdrawn"))
            except IngestionMissing:
                if deleting:
                    # Mock could not find that event; no deletion receipt,
                    # never claim verified deletion or retry a create.
                    con.execute("UPDATE queue SET state='remote_absent',reason='no_deletion_receipt',claim=NULL,claim_until=0 WHERE event=?",(event,))
                else:
                    self._failure(con,row,now,deleting)
            except (IngestionError,SyncError,TimeoutError,OSError):
                self._failure(con,row,now,deleting)
                if not deleting and not self._current(row,now):
                    self._cancel(con,row,now)
        return event

    def history(self):
        # UI summary only; never return bodies, local IDs, names or credentials.
        with self._tx() as con:
            rows=con.execute("SELECT event,state,attempts,next_time,ack,removal,expires,reason FROM queue ORDER BY rowid").fetchall()
            paused=bool(con.execute("SELECT paused FROM settings WHERE id=1").fetchone()[0])
            return {"mock_only":True,"production_enabled":PRODUCTION_SYNC_ENABLED,"paused":paused,
                    "records":[dict(r) for r in rows]}
