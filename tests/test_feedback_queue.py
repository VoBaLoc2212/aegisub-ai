"""Synthetic-only integration tests for F3's local contribution queue."""
import copy
import json
import sqlite3
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from aegisub_ai.backend.api import create_app
from aegisub_ai.backend.feedback_queue import (
    FeedbackQueue, FeedbackMissing, source_payload, model_receipt,
)
from aegisub_ai.feedback.contract import canonical_digest

KEY = "synthetic-key-01234567890123456789"
HEADERS = {"X-Aegisub-Key": KEY}


def new_id():
    return uuid.uuid4().hex


def sample_source():
    return {"lines": [
        {"start": 100, "end": 220, "text": "synthetic", "review": True, "words": [
            {"start": 100, "end": 140, "text": "syn"},
            {"start": 140, "end": 220, "text": "thetic"},
        ]},
        {"start": 300, "end": 400, "text": "fixture", "review": False, "words": [
            {"start": 300, "end": 400, "text": "fixture"},
        ]},
    ], "checkpoints": {"timing": {"id": "synthetic-timing", "sha256": "b" * 64}}}


class FeedbackQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name) / "service"
        self.app = create_app(self.root, KEY, start_worker=False)
        self.client = TestClient(self.app, base_url="http://localhost")
        self.store = self.app.state.store
        self.saved = sample_source()
        self.job_id = self.job(self.saved)

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def job(self, saved, params=None, kind="subtitles", complete=True):
        ident, path = self.store.allocate()
        self.store.enqueue(ident, kind, {"mode": "align_romaji", "track": 0, **(params or {})})
        if complete:
            with self.store.connect() as con:
                con.execute("UPDATE jobs SET status='succeeded' WHERE id=?", (ident,))
            (path / "artifacts" / "result.json").write_text(json.dumps(saved), encoding="utf-8")
            (path / "result_manifest.json").write_text(json.dumps({"artifacts": [
                {"name": "result.json", "media_type": "application/json"}]}), encoding="utf-8")
        return ident

    def url(self, job=None, tail=""):
        return f"/api/v1/jobs/{job or self.job_id}/feedback{tail}"

    def record(self, *, row=0, revision="e"*64, job=None, saved=None, params=None):
        saved = saved or self.saved
        line = source_payload(saved)["lines"][row]
        before = {"start_cs": line["start_cs"], "end_cs": line["end_cs"],
                  "units": [{k: u[k] for k in ("start_cs", "end_cs", "rest")} for u in line["units"]]}
        after = copy.deepcopy(before)
        after["end_cs"] += 10
        if after["units"]:
            after["units"][-1]["end_cs"] += 10
        return {
            "schema_version": 1, "event_id": new_id(), "idempotency_key": new_id(),
            "created_at": "2027-01-01T00:00:01.000Z",
            "parent_event_ids": [], "supersedes_event_id": None,
            "provenance": {"pairing": "unpaired", "job_id": job or self.job_id,
                "retry_parent_job_id": (params or {}).get("source_job_id"),
                "recording_family": None, "audio_track": 0, "time_base": "cs",
                "model_receipt": model_receipt(saved), "decoder_receipt": None,
                "source_revision": canonical_digest(source_payload(saved)), "edited_revision": revision},
            "event_kind": "explicit_confirmation", "operation": "timing",
            "decision": "corrected_timing", "relation_status": "unpaired",
            "consent": {"version": 1, "destination": "local_only",
                "scopes": ["timing"], "purposes": ["local_review"],
                "granted_at": "2027-01-01T00:00:00.000Z",
                "withdrawn_at": None, "rights_confirmed": False},
            "payload": {"timing": {"before": [before], "after": [after]}},
        }

    def post(self, record, expected=201, previous=None, job=None):
        headers = dict(HEADERS)
        if previous is not None:
            headers["X-Feedback-Previous-Revision"] = previous
        r = self.client.post(self.url(job), headers=headers, json=record)
        self.assertEqual(r.status_code, expected, r.text)
        return r.json()

    def list_receipts(self):
        r = self.client.get(self.url(), headers=HEADERS)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_cross_language_snapshot_vector(self):
        vector = {"lines": [
            {"start":100,"end":200,"text":"ka  な","review":True,"words":[
                {"text":"ka ","start":101,"end":144},{"text":" ","start":144,"end":152},
                {"text":"な","start":160,"end":195}]},
            {"start":220,"end":300,"text":"plain demo","review":False,"words":[
                {"text":"plain","start":221,"end":240,"plain":True},
                {"text":" demo","start":245,"end":299}]}
        ]}
        self.assertEqual(canonical_digest(source_payload(vector)),
                         "ae26c6cc2e3e73d802fce017938e94acd0c43b5944bd78bdec8861f431008fd2")
        vector["lines"][0]["review"] = False
        self.assertEqual(canonical_digest(source_payload(vector)),
                         "ae26c6cc2e3e73d802fce017938e94acd0c43b5944bd78bdec8861f431008fd2")

    def test_lazy_migration_and_auth(self):
        # Ordinary result reads and exports do not initialize feedback.
        self.assertEqual(self.client.get(f"/api/v1/jobs/{self.job_id}", headers=HEADERS).status_code, 200)
        self.assertEqual(self.client.get(f"/api/v1/jobs/{self.job_id}/render", headers=HEADERS).status_code, 200)
        with self.store.connect() as con:
            self.assertIsNone(con.execute("SELECT 1 FROM sqlite_master WHERE name='feedback_schema'").fetchone())
        self.assertEqual(self.client.get(self.url()).status_code, 401)
        self.assertEqual(self.client.post(self.url(), json=self.record()).status_code, 401)
        self.assertEqual(self.list_receipts(), {"current_edited_revision": None, "items": []})
        with self.store.connect() as con:
            self.assertEqual(con.execute("SELECT version FROM feedback_schema").fetchone()[0], 1)

    def test_explicit_local_record_restart_receipt_only(self):
        record = self.record()
        receipt = self.post(record)
        self.assertEqual(receipt["state"], "confirmed-local")
        self.assertTrue(receipt["active"])
        self.assertEqual([x["state"] for x in receipt["history"]], ["pending", "confirmed-local"])
        self.assertEqual(set(receipt), {"event_id", "state", "created_at", "updated_at", "superseded_by", "active", "history", "decision", "operation", "scopes"})
        with self.store.connect() as con:
            body = json.loads(con.execute("SELECT body FROM feedback_events").fetchone()[0])
            self.assertEqual(body, record)
            self.assertNotIn("synthetic", json.dumps(body["payload"]))
        restored = create_app(self.root, KEY, start_worker=False)
        with TestClient(restored, base_url="http://localhost") as client:
            self.assertEqual(client.get(self.url(tail="/" + record["event_id"]), headers=HEADERS).json(), receipt)
            self.assertEqual(client.get(self.url(), headers=HEADERS).json()["current_edited_revision"], "e"*64)

    def test_idempotency_semantic_duplicate_and_wrong_job(self):
        record = self.record()
        receipt = self.post(record)
        self.assertEqual(self.post(record, expected=200), receipt)
        changed = copy.deepcopy(record)
        changed["payload"]["timing"]["after"][0]["end_cs"] += 10
        self.post(changed, expected=409)
        equivalent = copy.deepcopy(record)
        equivalent["event_id"] = new_id()
        equivalent["idempotency_key"] = new_id()
        self.post(equivalent, expected=409)
        other = self.job(self.saved)
        self.post(record, expected=422, job=other)
        self.assertEqual(self.client.get(self.url(other, "/" + record["event_id"]), headers=HEADERS).status_code, 404)
        self.assertEqual(self.client.post(self.url(other, "/" + record["event_id"] + "/withdraw"), headers=HEADERS).status_code, 404)
        self.assertEqual(len(self.list_receipts()["items"]), 1)

    def test_stale_source_and_forged_before_rejected(self):
        record = self.record()
        record["provenance"]["source_revision"] = "a"*64
        self.post(record, expected=422)
        record = self.record()
        record["payload"]["timing"]["before"][0]["start_cs"] -= 10
        self.post(record, expected=422)
        record = self.record()
        changed = copy.deepcopy(self.saved)
        changed["lines"][0]["text"] = "alternate"
        changed["lines"][0]["words"] = []
        (self.store.directory(self.job_id) / "artifacts" / "result.json").write_text(json.dumps(changed), encoding="utf-8")
        self.post(record, expected=422)

    def test_scope_limits_no_sharing_or_research_or_pairing(self):
        for alter in (
            lambda r: r["consent"].update(destination="authorized_share", rights_confirmed=True),
            lambda r: r["consent"].update(purposes=["model_research"], rights_confirmed=True),
            lambda r: r["consent"]["scopes"].append("audio"),
            lambda r: r["provenance"].update(recording_family="a"*64),
            lambda r: r.update(consent=None),
            lambda r: r.update(idempotency_key=r["event_id"]),
            lambda r: r["provenance"].update(edited_revision=r["provenance"]["source_revision"]),
        ):
            record = self.record()
            alter(record)
            self.post(record, expected=422)
        self.assertEqual(self.list_receipts()["items"], [])
        r = self.client.post(self.url(), headers={**HEADERS, "Content-Type": "application/json"},
                             content=b'{"x":"private fixture","x":3}')
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("private fixture", r.text)
        r = self.client.post(self.url(), headers={**HEADERS, "Content-Type": "application/json"},
                             content=b" "*131073)
        self.assertEqual(r.status_code, 413)

    def test_revision_cas_and_supersession(self):
        first = self.record()
        self.post(first)
        self.post(self.record(row=1))
        child = self.record(revision="f"*64)
        child["parent_event_ids"] = [first["event_id"]]
        child["supersedes_event_id"] = first["event_id"]
        self.post(child, expected=409)
        self.post(child, previous="e"*64)
        receipt = self.client.get(self.url(tail="/" + first["event_id"]), headers=HEADERS).json()
        self.assertFalse(receipt["active"])
        self.assertEqual(receipt["superseded_by"], child["event_id"])
        self.post(self.record(revision="e"*64), expected=409, previous="f"*64)
        self.post(self.record(revision="c"*64), expected=409, previous="e"*64)
        self.assertEqual(self.list_receipts()["current_edited_revision"], "f"*64)

    def test_lineage_withdrawal_quarantines_descendants(self):
        first = self.record()
        self.post(first)
        # Re-submitting equivalent payload in a different revision cannot silently vote twice.
        self.post(self.record(revision="f"*64), expected=409, previous="e"*64)
        alternate = self.record(revision="f"*64)
        alternate["payload"]["timing"]["after"][0]["end_cs"] += 10
        self.post(alternate, expected=409, previous="e"*64)
        child = self.record(revision="f"*64)
        child["parent_event_ids"] = [first["event_id"]]
        child["supersedes_event_id"] = first["event_id"]
        self.post(child, previous="e"*64)
        grandchild = self.record(revision="c"*64)
        grandchild["parent_event_ids"] = [child["event_id"]]
        grandchild["supersedes_event_id"] = child["event_id"]
        self.post(grandchild, previous="f"*64)
        self.client.post(self.url(tail="/" + first["event_id"] + "/withdraw"), headers=HEADERS)
        for event in (child, grandchild):
            receipt = self.client.get(self.url(tail="/" + event["event_id"]), headers=HEADERS).json()
            self.assertEqual(receipt["state"], "quarantined")
            self.assertFalse(receipt["active"])
            self.post(event, expected=409)
        new = self.record(revision="a"*64)
        new["parent_event_ids"] = [grandchild["event_id"]]
        new["supersedes_event_id"] = grandchild["event_id"]
        self.post(new, expected=409, previous="c"*64)

    def test_withdraw_delete_tombstone_and_no_resurrection(self):
        record = self.record()
        self.post(record)
        tail = "/" + record["event_id"]
        r = self.client.post(self.url(tail=tail + "/withdraw"), headers=HEADERS)
        self.assertEqual(r.status_code, 200)
        receipt = r.json()
        self.assertEqual(receipt["state"], "withdrawn")
        self.assertIsNone(receipt["decision"])
        self.assertIsNone(receipt["operation"])
        self.assertEqual(receipt["scopes"], [])
        self.assertFalse(receipt["active"])
        self.assertEqual(self.client.post(self.url(tail=tail + "/withdraw"), headers=HEADERS).json(), receipt)
        self.post(record, expected=409)
        with self.store.connect() as con:
            row = con.execute("SELECT body,body_digest,semantic_digest,revision FROM feedback_events").fetchone()
            self.assertEqual(tuple(row), (None, None, None, None))
        deleted = self.client.delete(self.url(tail=tail), headers=HEADERS)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["state"], "deleted")
        self.post(record, expected=409)

    def test_project_delete_transaction_and_old_version_reconcile(self):
        record = self.record()
        self.post(record)
        result = self.client.delete(f"/api/v1/jobs/{self.job_id}", headers=HEADERS)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["deleted"], [self.job_id])
        self.assertEqual(self.client.get(self.url(), headers=HEADERS).status_code, 404)
        self.assertEqual(self.client.get(self.url(tail="/" + record["event_id"]), headers=HEADERS).json()["state"], "deleted")
        self.post(record, expected=409)
        self.post(self.record(), expected=404)
        # Simulate an older version removing the job metadata without F3 hook.
        other = self.job(self.saved)
        old_record = self.record(job=other)
        self.post(old_record, job=other)
        with self.store.connect() as con:
            con.execute("DELETE FROM jobs WHERE id=?", (other,))
        receipt = self.client.get(self.url(other, "/" + old_record["event_id"]), headers=HEADERS).json()
        self.assertEqual(receipt["state"], "deleted")
        with self.store.connect() as con:
            self.assertIsNone(con.execute("SELECT body FROM feedback_events WHERE event_id=?", (old_record["event_id"],)).fetchone()[0])
            self.assertIsNone(con.execute("SELECT revision FROM feedback_revisions WHERE job_id=?", (other,)).fetchone())

    def test_text_and_statistics_are_only_selected_projections(self):
        r = self.record()
        r["operation"] = "text"
        r["decision"] = "corrected_text"
        r["consent"]["scopes"] = ["statistics", "text"]
        r["payload"] = {
            "statistics": {"before_lines":1,"after_lines":1,"before_units":2,"after_units":2},
            "text": {"before":[{"text":"synthetic","units":[{"text":"syn","rest":False},
                       {"text":"thetic","rest":False}]}],
                     "after":[{"text":"sample","units":[{"text":"sam","rest":False},
                       {"text":"ple","rest":False}]}]}
        }
        receipt = self.post(r)
        self.assertEqual(receipt["scopes"], ["statistics", "text"])
        self.assertNotIn("synthetic", json.dumps(receipt))
        self.assertNotIn("sample", json.dumps(receipt))
        with self.store.connect() as con:
            body = json.loads(con.execute("SELECT body FROM feedback_events").fetchone()[0])
            self.assertEqual(set(body["payload"]), {"statistics", "text"})
        style = self.record(row=1)
        style["event_kind"] = "personal_style"
        style["operation"] = "style"
        style["decision"] = "intentional_style"
        self.post(style)
        unchanged = self.record(row=1)
        unchanged["operation"] = "unchanged"
        unchanged["decision"] = "confirmed_unchanged"
        unchanged["payload"]["timing"]["after"] = copy.deepcopy(unchanged["payload"]["timing"]["before"])
        unchanged["consent"]["scopes"] = ["statistics"]
        unchanged["payload"] = {"statistics": {"before_lines":1,"after_lines":1,
                                                "before_units":1,"after_units":1}}
        self.post(unchanged)

    def test_storage_full_rolls_back_and_jobs_still_work(self):
        record = self.record()
        error = sqlite3.OperationalError("private diagnostic")
        error.sqlite_errorcode = sqlite3.SQLITE_FULL
        with patch("aegisub_ai.backend.feedback_queue._transition", side_effect=error):
            r = self.client.post(self.url(), headers=HEADERS, json=record)
            self.assertEqual(r.status_code, 507)
            self.assertNotIn("private diagnostic", r.text)
        self.assertEqual(self.list_receipts(), {"current_edited_revision": None, "items": []})
        self.assertEqual(self.client.get(f"/api/v1/jobs/{self.job_id}/render", headers=HEADERS).status_code, 200)
        self.post(record)

    def test_unknown_schema_fails_closed_without_blocking_export(self):
        self.list_receipts()
        with self.store.connect() as con:
            con.execute("UPDATE feedback_schema SET version=2")
        self.assertEqual(self.client.get(self.url(), headers=HEADERS).status_code, 409)
        self.assertEqual(self.client.get(f"/api/v1/jobs/{self.job_id}/render", headers=HEADERS).status_code, 200)
        with self.store.connect() as con:
            self.assertEqual(con.execute("SELECT version FROM feedback_schema").fetchone()[0], 2)

    def test_concurrent_submission_and_delete_share_transaction(self):
        from aegisub_ai.backend import feedback_queue
        real = feedback_queue._read_source
        entered, release = threading.Event(), threading.Event()
        record = self.record()
        def hold(store, job):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("synthetic synchronization timed out")
            return real(store, job)
        queue = FeedbackQueue(self.store)
        with patch.object(feedback_queue, "_read_source", side_effect=hold):
            with ThreadPoolExecutor(max_workers=2) as pool:
                inserted = pool.submit(queue.submit, self.job_id, record)
                self.assertTrue(entered.wait(5))
                deleting = pool.submit(self.store.delete_history, self.job_id)
                release.set()
                self.assertTrue(inserted.result(timeout=5)[1])
                self.assertEqual(deleting.result(timeout=5)["deleted"], [self.job_id])
        self.assertEqual(queue.get(self.job_id, record["event_id"])["state"], "deleted")
        with self.store.connect() as con:
            self.assertIsNone(con.execute("SELECT body FROM feedback_events").fetchone()[0])
        with self.assertRaises(FeedbackMissing):
            queue.list(self.job_id)

    def test_retry_binding_requires_matching_source_and_retry_ids(self):
        parent = self.job(self.saved)
        retry = self.job({}, kind="retry_check", params={"source_job_id": parent})
        params = {"operation": "apply_retry", "source_job_id": parent, "retry_job_id": retry}
        saved = copy.deepcopy(self.saved)
        saved["retry_revision"] = {"source_job_id": parent, "retry_job_id": retry}
        job = self.job(saved, params=params)
        record = self.record(job=job, saved=saved, params=params)
        self.post(record, job=job)
        wrong = self.record(job=job, saved=saved, params=params, revision="f"*64)
        wrong["provenance"]["retry_parent_job_id"] = None
        self.post(wrong, expected=422, previous="e"*64, job=job)
        mismatched = copy.deepcopy(saved)
        mismatched["retry_revision"]["retry_job_id"] = new_id()
        bad_job = self.job(mismatched, params=params)
        self.post(self.record(job=bad_job, saved=mismatched, params=params), expected=409, job=bad_job)
