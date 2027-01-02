"""Isolated local intake for synthetic karaoke contributions. No Studio route or sender."""
import hashlib
import hmac
import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from starlette.concurrency import run_in_threadpool

LIFETIME = 30 * 86400
MAX_BYTES = 65536
MAX_RECEIPTS = 10000
MAX_STORAGE_BYTES = 32 * 1024 * 1024


def validate(event):
    def number(value, lo, hi):
        return type(value) is int and lo <= value <= hi

    def units(rows, duration):
        if type(rows) is not list or len(rows) > 128:
            return False
        end = 0
        for row in rows:
            if type(row) is not list or len(row) != 3:
                return False
            a, b, rest = row
            if not (number(a, end, duration) and number(b, a + 1, duration) and number(rest, 0, 1)):
                return False
            end = b
        return True

    if type(event) is not dict or set(event) != {"kind", "lines", "checks", "changes"}:
        return False
    if event["kind"] not in ("generate", "retry", "regeneration", "save", "import", "export"):
        return False
    if not number(event["lines"], 1, 30000) or not number(event["checks"], 0, event["lines"]):
        return False
    rows = event["changes"]
    if type(rows) is not list or len(rows) > min(64, event["lines"]):
        return False
    if rows and event["kind"] not in ("save", "import"):
        return False
    for row in rows:
        if type(row) is not list or len(row) != 5:
            return False
        old, offset, new, before, after = row
        if not (number(old, 1, 8640000) and number(new, 1, 8640000) and number(offset, -8640000, 8640000)):
            return False
        if not units(before, old) or not units(after, new):
            return False
    return True


def create_receiver(database: Path, key: str):
    """Construct an isolated, loopback-only receiver. No automatic startup."""
    if not isinstance(key, str) or not key.isascii() or len(key.strip()) < 32:
        raise ValueError("Dedicated receiver secret required")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    with closing(sqlite3.connect(database)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS inbox (receipt TEXT PRIMARY KEY, created INTEGER, body TEXT)")

    def process(receipt, body):
        now = int(time.time())
        with closing(sqlite3.connect(database)) as db, db:
            # Serialize tombstone/read/insert so withdrawal cannot race a submit.
            # Keep receipt digests (not raw bearer receipts) as bounded tombstones.
            # Expired contributions become inactive; removing tombstones here
            # would allow an old receipt to resurrect after expiry.
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE inbox SET body=NULL WHERE body IS NOT NULL AND created <= ?", (now - LIFETIME,))
            previous = db.execute("SELECT body FROM inbox WHERE receipt=?", (receipt,)).fetchone()
            if body is None:
                if previous:
                    db.execute("UPDATE inbox SET body=NULL WHERE receipt=?", (receipt,))
                else:
                    count = db.execute("SELECT count(*) FROM inbox").fetchone()[0]
                    if count >= MAX_RECEIPTS:
                        raise HTTPException(507, "Capacity reached")
                    db.execute("INSERT INTO inbox VALUES (?,?,NULL)", (receipt, now))
                return {"status": "withdrawn"}
            if previous:
                if previous[0] != body:
                    # Return after the transaction commits expiry maintenance.
                    return {"status": "unavailable"}
            else:
                count, size = db.execute("SELECT count(*), coalesce(sum(length(body)),0) FROM inbox").fetchone()
                if count >= MAX_RECEIPTS or size + len(body) > MAX_STORAGE_BYTES:
                    raise HTTPException(507, "Capacity reached")
                db.execute("INSERT INTO inbox VALUES (?,?,?)", (receipt, now, body))
            return {"status": "received", "training_eligible": False}

    @app.post("/v1/contributions")
    async def receive(request: Request):
        if not request.client or request.client.host not in ("127.0.0.1", "::1"):
            raise HTTPException(403, "Local only")
        if not hmac.compare_digest(request.headers.get("authorization", "").encode(), ("Bearer " + key).encode()):
            raise HTTPException(401, "Authentication required")
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "Too large")
            raw.extend(chunk)
        try:
            obj = json.loads(raw)
        except (ValueError, RecursionError):
            raise HTTPException(400, "Invalid envelope") from None
        if type(obj) is not dict or obj.get("policy") != "timing-only-v1":
            raise HTTPException(422, "Unsupported policy")
        token = obj.get("receipt")
        if not isinstance(token, str) or not re.fullmatch("[0-9a-f]{64}", token):
            raise HTTPException(422, "Invalid receipt")
        receipt = hashlib.sha256(token.encode()).hexdigest()
        fields = {"policy", "receipt", "action"}
        if obj.get("action") == "withdraw" and set(obj) == fields:
            return await run_in_threadpool(process, receipt, None)
        if (obj.get("action") != "submit" or set(obj) != fields | {"event"}
                or not validate(obj["event"])):
            raise HTTPException(422, "Invalid contribution")
        body = json.dumps(obj["event"], sort_keys=True, separators=(",", ":"))
        result = await run_in_threadpool(process, receipt, body)
        if result.get("status") == "unavailable":
            raise HTTPException(409, "Receipt unavailable")
        return result

    return app
