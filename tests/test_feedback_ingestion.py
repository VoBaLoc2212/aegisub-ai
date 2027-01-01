"""F4a synthetic-only service contract, no real provider or project data."""
import copy
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from aegisub_ai.feedback.contract import canonical_bytes
from aegisub_ai.feedback.ingestion import (
    CHUNK_BYTES, RECEIPT_BYTES, IngestionCapacity, IngestionConflict,
    IngestionInvalid, IngestionMissing, IngestionUnauthorized, IngestionUnavailable,
    Limits, LocalMockIngestion, MockAuthenticator, prepare_submission,
)

OWNER_A, OWNER_B = "aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa", "bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb"
AUTH_A, AUTH_B = "synthetic-auth-A-DO-NOT-LOG", "synthetic-auth-B-DO-NOT-LOG"
BODY_CANARY = "synthetic-content-CANARY-never-log"
PATH_CANARY = "synthetic-path-CANARY-never-log"
LOGGER = "aegisub_ai.feedback.ingestion"


def record(*, text=False):
    return {
        "schema_version": 1, "event_id": uuid4().hex, "idempotency_key": uuid4().hex,
        "created_at": "2027-01-01T00:00:01.000Z",
        "parent_event_ids": [], "supersedes_event_id": None,
        "provenance": {"pairing": "unpaired", "job_id": uuid4().hex,
            "retry_parent_job_id": None, "recording_family": None, "audio_track": 0,
            "time_base": "cs", "model_receipt": "a" * 64, "decoder_receipt": None,
            "source_revision": "b" * 64, "edited_revision": "c" * 64},
        "event_kind": "explicit_confirmation", "operation": "text" if text else "timing",
        "decision": "corrected_text" if text else "corrected_timing", "relation_status": "unpaired",
        "consent": {"version": 1, "destination": "authorized_share",
            "scopes": ["text" if text else "timing"], "purposes": ["model_research"],
            "granted_at": "2027-01-01T00:00:00.000Z", "withdrawn_at": None,
            "rights_confirmed": True},
        "payload": ({"text": {"before": [{"text": "synthetic before", "units": []}],
                                "after": [{"text": BODY_CANARY, "units": []}]}} if text else
                    {"timing": {"before": [{"start_cs": 100, "end_cs": 200, "units": []}],
                                "after": [{"start_cs": 110, "end_cs": 220, "units": []}]}}),
    }


def alter_manifest(manifest, body):
    return {**manifest, "size_bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


class MockIngestionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="synthetic-ingestion-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "private-mock"
        self.auth = MockAuthenticator({AUTH_A: OWNER_A, AUTH_B: OWNER_B})
        self.service = LocalMockIngestion(self.root, self.auth)

    def new_service(self, limits):
        return LocalMockIngestion(Path(self.temp.name) / uuid4().hex, self.auth, limits)

    def counts(self, service=None):
        with closing(sqlite3.connect((service or self.service).db)) as con:
            return {table: con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                    for table in ("submissions", "staging", "accepted", "quarantine", "parents")}

    def submit(self, obj=None, who=AUTH_A, service=None):
        manifest, body = prepare_submission(obj or record())
        return (service or self.service).create(who, manifest, body)

    def test_complete_create_replay_status_restart_and_no_network(self):
        obj = record(text=True)
        manifest, body = prepare_submission(obj)
        # Explicit adapter has no network path, even while performing the full lifecycle.
        with patch("socket.socket", side_effect=AssertionError("unexpected network")):
            ack = self.service.create(AUTH_A, manifest, body)
            self.assertEqual(ack["state"], "acknowledged")
            self.assertTrue(ack["active"])
            self.assertFalse(ack["training_admitted"])
            self.assertEqual(ack["received_bytes"], len(body))
            self.assertNotEqual(ack["acknowledgement_id"], obj["event_id"])
            self.assertEqual(self.service.create(AUTH_A, manifest, body), ack)
            reopened = LocalMockIngestion(self.root, self.auth)
            self.assertEqual(reopened.status(AUTH_A, obj["event_id"]), ack)
            self.assertEqual(reopened.finalize(AUTH_A, obj["event_id"]), ack)
        self.assertEqual(self.counts(), {"submissions": 1, "staging": 0, "accepted": 1,
                                        "quarantine": 0, "parents": 0})
        with closing(sqlite3.connect(self.service.db)) as con:
            self.assertEqual(con.execute("SELECT body FROM accepted").fetchone()[0], body)
        self.assertNotIn(BODY_CANARY, json.dumps(ack))
        self.assertEqual(set(ack), {"event_id", "state", "acknowledgement_id", "removal_id",
                                   "reason_code", "received_bytes", "active",
                                   "deletion_verified", "training_admitted", "superseded_by", "history"})
        self.assertEqual([r["state"] for r in ack["history"]], ["staging", "acknowledged"])

    def test_cross_user_read_write_delete_and_global_identity_conflict(self):
        manifest, body = prepare_submission(record())
        ident = manifest["event_id"]
        self.service.begin(AUTH_A, manifest)
        for action in (lambda: self.service.status(AUTH_B, ident),
                       lambda: self.service.append(AUTH_B, ident, 0, body[:10]),
                       lambda: self.service.finalize(AUTH_B, ident),
                       lambda: self.service.withdraw(AUTH_B, ident)):
            with self.assertRaisesRegex(IngestionMissing, "^Submission not found$"):
                action()
        with self.assertRaisesRegex(IngestionConflict, "^Submission identity conflict$"):
            self.service.begin(AUTH_B, manifest)
        with self.assertRaises(IngestionUnauthorized):
            self.service.status("unverified-secret", ident)
        self.assertEqual(self.service.status(AUTH_A, ident)["received_bytes"], 0)
        self.assertEqual(self.service.create(AUTH_A, manifest, body)["state"], "acknowledged")
        other = self.submit(who=AUTH_B)
        self.assertEqual(other["state"], "acknowledged")
        with self.assertRaises(IngestionMissing):
            self.service.withdraw(AUTH_A, other["event_id"])

    def test_same_id_different_payload_or_key_and_crossfield_collision(self):
        obj = record()
        manifest, body = prepare_submission(obj)
        first = self.service.create(AUTH_A, manifest, body)
        changed = copy.deepcopy(obj)
        changed["payload"]["timing"]["after"][0]["end_cs"] = 225
        new_manifest, _ = prepare_submission(changed)
        with self.assertRaises(IngestionConflict):
            self.service.begin(AUTH_A, new_manifest)
        for field, value in (("event_id", uuid4().hex), ("idempotency_key", uuid4().hex)):
            changed = {**manifest, field: value}
            with self.assertRaises(IngestionConflict):
                self.service.begin(AUTH_A, changed)
        swapped = {**manifest, "event_id": manifest["idempotency_key"],
                   "idempotency_key": uuid4().hex}
        with self.assertRaises(IngestionConflict):
            self.service.begin(AUTH_A, swapped)
        self.assertEqual(self.service.status(AUTH_A, manifest["event_id"]), first)

    def test_partial_interrupt_restart_exact_overlap_and_resume(self):
        manifest, body = prepare_submission(record())
        ident = manifest["event_id"]
        pending = self.service.begin(AUTH_A, manifest)
        self.assertIsNone(pending["acknowledgement_id"])
        self.assertFalse(pending["active"])
        first = self.service.append(AUTH_A, ident, 0, body[:31])
        self.assertEqual(self.service.append(AUTH_A, ident, 0, body[:31]), first)
        with self.assertRaises(IngestionConflict):
            self.service.append(AUTH_A, ident, 0, b"wrong")
        with self.assertRaises(IngestionConflict):
            self.service.append(AUTH_A, ident, 32, body[32:40])
        with self.assertRaises(IngestionConflict):
            self.service.finalize(AUTH_A, ident)
        self.assertEqual(self.counts()["accepted"], 0)
        reopened = LocalMockIngestion(self.root, self.auth)
        self.assertEqual(reopened.status(AUTH_A, ident), first)
        # Overlapping exact prefix plus new suffix is safe; complete create resumes.
        self.assertEqual(reopened.append(AUTH_A, ident, 20, body[20:50])["received_bytes"], 50)
        self.assertEqual(reopened.create(AUTH_A, manifest, body)["state"], "acknowledged")
        self.assertEqual(self.counts()["accepted"], 1)
        self.assertEqual(self.counts()["staging"], 0)

    def test_actual_stored_checksum_and_canonical_projection_must_validate(self):
        manifest, body = prepare_submission(record(text=True))
        ident = manifest["event_id"]
        self.service.begin(AUTH_A, manifest)
        self.service.append(AUTH_A, ident, 0, body)
        changed = body.replace(b"CANARY", b"WRONG!")
        self.assertEqual(len(changed), len(body))
        with closing(sqlite3.connect(self.service.db)) as con:
            con.execute("UPDATE staging SET body=? WHERE event_id=?", (changed, ident)); con.commit()
        q = self.service.finalize(AUTH_A, ident)
        self.assertEqual(q["state"], "quarantined")
        self.assertEqual(q["reason_code"], "projection_invalid")
        self.assertIsNone(q["acknowledgement_id"])
        self.assertEqual(self.counts()["accepted"], 0)
        self.assertEqual(self.counts()["staging"], 0)
        with closing(sqlite3.connect(self.service.db)) as con:
            self.assertEqual(con.execute("SELECT manifest,reserved_bytes FROM submissions").fetchone(), (None, 0))
        obj = record()
        manifest, _ = prepare_submission(obj)
        pretty = json.dumps(obj, indent=2).encode("utf-8")
        q = self.service.create(AUTH_A, alter_manifest(manifest, pretty), pretty)
        self.assertEqual(q["state"], "quarantined")
        self.assertEqual(self.counts()["quarantine"], 2)

    def test_manifest_limits_unapproved_binary_local_only_and_undeclared_fields(self):
        manifest, body = prepare_submission(record())
        for invalid in (
            {**manifest, "content_type": "application/octet-stream"},
            {**manifest, "scopes": ["audio"]},
            {**manifest, "scopes": ["features"]},
            {**manifest, "scopes": ["timing", "timing"]},
            {**manifest, "purposes": ["aggregate_statistics"]},
            {**manifest, "scopes": ["statistics", "text"], "purposes": ["aggregate_statistics"]},
            {**manifest, "owner_id": OWNER_B},
            {**manifest, "model_release": "forged"},
            {**manifest, "attachments": [PATH_CANARY]},
        ):
            with self.subTest(fields=set(invalid)):
                with self.assertRaises(IngestionInvalid):
                    self.service.begin(AUTH_A, invalid)
        with self.assertRaises(IngestionCapacity):
            self.service.begin(AUTH_A, {**manifest, "size_bytes": 131073})
        with self.assertRaises(IngestionInvalid):
            self.service.create(AUTH_A, manifest, "not bytes")
        self.assertEqual(self.counts()["submissions"], 0)
        local = record()
        local["consent"].update(destination="local_only", purposes=["local_review"], rights_confirmed=False)
        with self.assertRaises(IngestionInvalid):
            prepare_submission(local)
        # Manifest declares authorized_share but actual stored F0 says local_only.
        valid = copy.deepcopy(local)
        valid["consent"].update(destination="authorized_share", purposes=["model_research"], rights_confirmed=True)
        real_manifest, _ = prepare_submission(valid)
        payload = canonical_bytes(local)
        q = self.service.create(AUTH_A, alter_manifest(real_manifest, payload), payload)
        self.assertEqual(q["state"], "quarantined")

    def test_stored_scope_and_rights_validation_and_no_content_log_canaries(self):
        valid = record(text=True)
        manifest, body = prepare_submission(valid)
        bad = record()
        bad["payload"]["text"] = {"before": [], "after": [{"text": BODY_CANARY, "units": []}]}
        bad_manifest, _ = prepare_submission(record())
        bad_manifest = {**bad_manifest, "event_id": bad["event_id"], "idempotency_key": bad["idempotency_key"]}
        raw = canonical_bytes(bad)
        with self.assertLogs(LOGGER, "INFO") as logs:
            ack = self.service.create(AUTH_A, manifest, body)
            q = self.service.create(AUTH_A, alter_manifest(bad_manifest, raw), raw)
            self.assertEqual(q["state"], "quarantined")
            self.service.withdraw(AUTH_A, ack["event_id"])
            try:
                self.service.begin(PATH_CANARY, manifest)
            except IngestionUnauthorized as exc:
                self.assertNotIn(PATH_CANARY, str(exc))
        output = "\n".join(logs.output)
        for canary in (BODY_CANARY, PATH_CANARY, AUTH_A, AUTH_B, OWNER_A, OWNER_B,
                       manifest["sha256"], str(self.root), "synthetic before"):
            self.assertNotIn(canary, output)
        self.assertIn(ack["event_id"], output)
        self.assertIn("acknowledged", output)
        for change in ("withdrawn", "rights", "scope"):
            obj = record()
            m, _ = prepare_submission(obj)
            if change == "withdrawn":
                obj["consent"]["withdrawn_at"] = "2027-01-01T00:00:02.000Z"
            elif change == "rights":
                obj["consent"]["rights_confirmed"] = False
            else:
                m["scopes"] = ["text"]
            raw = canonical_bytes(obj)
            q = self.service.create(AUTH_A, alter_manifest(m, raw), raw)
            self.assertEqual(q["state"], "quarantined")
        self.assertEqual(self.counts()["accepted"], 0)

    def test_aggregate_only_scope_minimized_and_not_admitted(self):
        entry = record()
        entry.update(operation="unchanged", decision="confirmed_unchanged")
        entry["provenance"]["edited_revision"] = entry["provenance"]["source_revision"]
        entry["consent"].update(scopes=["statistics"], purposes=["aggregate_statistics"])
        entry["payload"] = {"statistics": {"before_lines": 1, "after_lines": 1,
                                           "before_units": 0, "after_units": 0}}
        manifest, body = prepare_submission(entry)
        receipt = self.service.create(AUTH_A, manifest, body)
        self.assertEqual(receipt["state"], "acknowledged")
        self.assertFalse(receipt["training_admitted"])
        self.assertEqual(set(entry["payload"]), {"statistics"})
        self.assertNotIn(b"start_cs", body)
        self.assertNotIn(BODY_CANARY.encode(), body)
        self.assertNotIn("statistics", json.dumps(receipt))  # receipt has no scope/payload

    def test_binary_duplicate_json_or_unknown_asset_never_acknowledged(self):
        for raw in (b"\x00\xffbinary", b'{"event_id":1,"event_id":2}', b'{"path":"private"}'):
            manifest, _ = prepare_submission(record())
            q = self.service.create(AUTH_A, alter_manifest(manifest, raw), raw)
            self.assertEqual(q["state"], "quarantined")
            self.assertIsNone(q["acknowledgement_id"])
        self.assertEqual(self.counts()["accepted"], 0)
        self.assertEqual(self.counts()["staging"], 0)
        self.assertEqual(self.counts()["quarantine"], 3)

    def test_withdraw_staging_and_accepted_logical_deletion_no_resurrection(self):
        for accepted in (False, True):
            manifest, body = prepare_submission(record(text=True))
            ident = manifest["event_id"]
            if accepted:
                self.service.create(AUTH_A, manifest, body)
            else:
                self.service.begin(AUTH_A, manifest)
                self.service.append(AUTH_A, ident, 0, body[:20])
            w = self.service.withdraw(AUTH_A, ident)
            self.assertEqual(w["state"], "withdrawn")
            self.assertTrue(w["deletion_verified"])
            self.assertFalse(w["active"])
            self.assertEqual(w["received_bytes"], 0)
            self.assertIsNotNone(w["removal_id"])
            self.assertEqual([r["state"] for r in w["history"]],
                             ["staging", "acknowledged", "withdrawn"] if accepted else ["staging", "withdrawn"])
            self.assertEqual(self.service.withdraw(AUTH_A, ident), w)
            self.assertEqual(self.service.create(AUTH_A, manifest, body), w)
            self.assertEqual(self.service.append(AUTH_A, ident, 0, body[:20]), w)
            self.assertEqual(self.service.finalize(AUTH_A, ident), w)
            self.assertIn("withdrawn", json.dumps(self.service.status(AUTH_A, ident)))
            with closing(sqlite3.connect(self.service.db)) as con:
                self.assertEqual(con.execute("SELECT manifest,reserved_bytes FROM submissions WHERE event_id=?",
                                             (ident,)).fetchone(), (None, 0))
        self.assertEqual(self.counts()["accepted"], 0)
        self.assertEqual(self.counts()["staging"], 0)
        self.assertEqual(self.counts()["submissions"], 2)

    def test_parent_owner_transitive_supersession_and_withdrawal(self):
        root = record()
        p = self.submit(root)
        child = copy.deepcopy(root)
        child.update(event_id=uuid4().hex, idempotency_key=uuid4().hex,
                     parent_event_ids=[root["event_id"]], supersedes_event_id=root["event_id"])
        child["created_at"] = "2027-01-01T00:00:02.000Z"
        child["provenance"]["edited_revision"] = "d" * 64
        foreign = copy.deepcopy(child)
        foreign.update(event_id=uuid4().hex, idempotency_key=uuid4().hex)
        f = self.submit(foreign, AUTH_B)
        self.assertEqual(f["state"], "quarantined")
        self.assertEqual(f["reason_code"], "lineage_invalid")
        c = self.submit(child)
        self.assertEqual(c["state"], "acknowledged")
        self.assertFalse(self.service.status(AUTH_A, p["event_id"])["active"])
        grand = copy.deepcopy(child)
        grand.update(event_id=uuid4().hex, idempotency_key=uuid4().hex,
                     parent_event_ids=[child["event_id"]], supersedes_event_id=child["event_id"])
        grand["created_at"] = "2027-01-01T00:00:03.000Z"
        grand["provenance"]["edited_revision"] = "e" * 64
        g = self.submit(grand)
        self.assertEqual(g["state"], "acknowledged")
        self.service.withdraw(AUTH_A, root["event_id"])
        for obj in (child, grand):
            q = self.service.status(AUTH_A, obj["event_id"])
            self.assertEqual(q["state"], "quarantined")
            self.assertEqual(q["reason_code"], "ancestor_withdrawn")
            self.assertFalse(q["active"])
            self.assertEqual(q["received_bytes"], 0)
        late = copy.deepcopy(grand)
        late.update(event_id=uuid4().hex, idempotency_key=uuid4().hex,
                    parent_event_ids=[grand["event_id"]], supersedes_event_id=grand["event_id"])
        late["created_at"] = "2027-01-01T00:00:04.000Z"
        self.assertEqual(self.submit(late)["state"], "quarantined")
        self.assertEqual(self.counts()["accepted"], 0)

    def test_transaction_interrupted_after_promote_rolls_back_and_replay_succeeds(self):
        manifest, body = prepare_submission(record())
        ident = manifest["event_id"]
        self.service.begin(AUTH_A, manifest)
        self.service.append(AUTH_A, ident, 0, body)
        promote = LocalMockIngestion._promote
        def fail(*args):
            promote(*args)
            raise sqlite3.OperationalError(PATH_CANARY)
        with patch.object(LocalMockIngestion, "_promote", side_effect=fail):
            with self.assertRaises(IngestionUnavailable) as exc:
                self.service.finalize(AUTH_A, ident)
            self.assertNotIn(PATH_CANARY, str(exc.exception))
        self.assertEqual(self.service.status(AUTH_A, ident)["state"], "staging")
        self.assertEqual(self.counts()["accepted"], 0)
        self.assertEqual(self.counts()["staging"], 1)
        ack = self.service.finalize(AUTH_A, ident)
        self.assertEqual(ack["state"], "acknowledged")
        self.assertEqual(self.service.finalize(AUTH_A, ident), ack)
        self.assertEqual(self.counts()["accepted"], 1)

    def test_reservation_budget_concurrent_begin_and_tombstone_count(self):
        service = self.new_service(Limits(owner_records=1))
        manifests = [prepare_submission(record())[0] for _ in range(2)]
        barrier = threading.Barrier(2)
        def begin(manifest):
            barrier.wait(timeout=5)
            try:
                return service.begin(AUTH_A, manifest)
            except IngestionCapacity:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(begin, manifests))
        self.assertEqual(sum(x is not None for x in outcomes), 1)
        index = next(i for i, x in enumerate(outcomes) if x is not None)
        selected = manifests[index]
        self.assertEqual(service.begin(AUTH_A, selected), outcomes[index])
        service.withdraw(AUTH_A, selected["event_id"])
        with self.assertRaises(IngestionCapacity):
            service.begin(AUTH_A, manifests[1-index])
        service.begin(AUTH_B, manifests[1-index])
        self.assertEqual(self.counts(service)["submissions"], 2)

    def test_byte_staging_and_disk_capacity_reserve_before_writing(self):
        manifest, body = prepare_submission(record())
        service = self.new_service(Limits(owner_bytes=RECEIPT_BYTES + len(body)))
        service.begin(AUTH_A, manifest)
        with self.assertRaises(IngestionCapacity):
            service.begin(AUTH_A, prepare_submission(record())[0])
        self.assertEqual(service.status(AUTH_A, manifest["event_id"])["received_bytes"], 0)
        service = self.new_service(Limits(owner_staging=1))
        service.begin(AUTH_A, manifest)
        with self.assertRaises(IngestionCapacity):
            service.begin(AUTH_A, prepare_submission(record())[0])
        with self.assertRaises(IngestionInvalid):
            service.append(AUTH_A, manifest["event_id"], 0, b"x" * (CHUNK_BYTES + 1))
        with patch("aegisub_ai.feedback.ingestion.shutil.disk_usage",
                   return_value=SimpleNamespace(free=0)):
            with self.assertRaises(IngestionCapacity):
                service.append(AUTH_A, manifest["event_id"], 0, body)
            with self.assertRaises(IngestionCapacity):
                service.begin(AUTH_B, prepare_submission(record())[0])
        self.assertEqual(self.counts(service)["accepted"], 0)
        self.assertEqual(self.counts(service)["staging"], 1)
        self.assertEqual(service.create(AUTH_A, manifest, body)["state"], "acknowledged")

    def test_absolute_record_limit_and_unsafe_database_alias_rejected(self):
        with self.assertRaises(IngestionInvalid):
            Limits(record_bytes=131073)
        with self.assertRaises(IngestionInvalid):
            MockAuthenticator({"credential": "not an opaque uuid"})
        alias = self.root / "alias.sqlite3"
        os.link(self.service.db, alias)
        try:
            with self.assertRaises(IngestionUnavailable):
                self.service.status(AUTH_A, uuid4().hex)
        finally:
            alias.unlink()

    def test_real_backend_does_not_activate_mock_or_routes(self):
        from aegisub_ai.backend.api import create_app
        root = Path(self.temp.name) / "ordinary-synthetic-backend"
        app = create_app(root, "synthetic-api-test-key", start_worker=False)
        self.assertFalse((root / "mock_ingestion.sqlite3").exists())
        self.assertFalse(any("ingestion" in route or "mock" in route for route in app.openapi()["paths"]))
