"""WL24 synthetic receiver lifecycle; no listener or real input."""
import hashlib
import io
import logging
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from aegisub_ai.feedback import karaoke_inbox as inbox


class ReceiverLifecycle(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / "outputs")
        self.addCleanup(tmp.cleanup)
        self.database = Path(tmp.name) / "synthetic.db"
        self.app = inbox.create_receiver(self.database, "z" * 40)
        self.headers = {"Authorization": "Bearer " + "z" * 40}
        self.event = dict(kind="save", lines=1, checks=0,
                          changes=[[70, 0, 65, [[0, 70, 0]], [[0, 65, 0]]]])

    def post(self, receipt="a" * 64, action="submit", **overrides):
        data = dict(policy="timing-only-v1", receipt=receipt, action=action)
        if action == "submit":
            data["event"] = self.event
        with TestClient(self.app, client=("127.0.0.1", 5000)) as client:
            return client.post("/v1/contributions", headers=self.headers, json={**data, **overrides})

    def rows(self):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute("SELECT receipt, body FROM inbox ORDER BY receipt").fetchall()

    def test_withdraw_before_arrival_never_resurrects(self):
        self.assertEqual(self.post(action="withdraw").status_code, 200)
        self.assertEqual(self.post(action="withdraw").status_code, 200)
        self.assertEqual(self.post().status_code, 409)
        self.assertEqual(self.rows(), [(hashlib.sha256(("a" * 64).encode()).hexdigest(), None)])

    def test_serialized_submit_and_withdraw(self):
        for i in range(8):
            receipt = f"{i:064x}"
            with ThreadPoolExecutor(max_workers=2) as threads:
                submit = threads.submit(self.post, receipt)
                withdraw = threads.submit(self.post, receipt, "withdraw")
                self.assertIn(submit.result().status_code, (200, 409))
                self.assertEqual(withdraw.result().status_code, 200)
            self.assertEqual(self.post(receipt).status_code, 409)
        self.assertTrue(all(body is None for _, body in self.rows()))

    def test_expiry_inactivates_exact_boundary_and_prevents_replay(self):
        with patch.object(inbox.time, "time", return_value=10000000):
            self.assertEqual(self.post().status_code, 200)
        with patch.object(inbox.time, "time", return_value=10000000 + inbox.LIFETIME - 1):
            self.assertEqual(self.post().status_code, 200)
        with patch.object(inbox.time, "time", return_value=10000000 + inbox.LIFETIME):
            self.assertEqual(self.post().status_code, 409)
        self.assertIsNone(self.rows()[0][1])

    def test_capacity_does_not_silently_drop_tombstones(self):
        with patch.object(inbox, "MAX_RECEIPTS", 1):
            self.assertEqual(self.post().status_code, 200)
            self.assertEqual(self.post(action="withdraw").status_code, 200)
            self.assertEqual(self.post("b"*64).status_code, 507)
            self.assertEqual(self.post("b"*64, "withdraw").status_code, 507)
            self.assertEqual(self.post().status_code, 409)
        self.assertEqual(len(self.rows()), 1)
        self.assertIsNone(self.rows()[0][1])

    def test_payload_allowlist_and_no_canary_in_persisted_envelopes(self):
        canary = "WL24-SYNTHETIC-PRIVATE-CANARY"
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        logger = logging.getLogger()
        logger.addHandler(handler)
        try:
            for field in ("lyrics", "audio", "ass", "filename", "job", "user", "workspace"):
                response = self.post(event={**self.event, field: canary})
                self.assertEqual(response.status_code, 422)
                self.assertNotIn(canary, response.text)
            self.assertEqual(self.post(event={**self.event, "changes": canary}).status_code, 422)
            self.assertEqual(self.post(policy="timing-only-local-v1").status_code, 422)
            self.assertEqual(self.rows(), [])
            self.assertEqual(self.post().json(), {"status": "received", "training_eligible": False})
            self.assertNotIn(canary, str(self.rows()))
            self.assertNotIn("a" * 64, str(self.rows()))
            self.assertNotIn(canary, stream.getvalue())
        finally:
            logger.removeHandler(handler)

    def test_studio_app_does_not_mount_receiver(self):
        from aegisub_ai.backend.api import create_app
        app = create_app(self.database.parent / "studio", "synthetic-wl24-key-0123456789012345",
                         start_worker=False)
        self.assertNotIn("/v1/contributions", {getattr(r, "path", "") for r in app.routes})
        self.assertFalse(any("contributions" in getattr(r, "path", "") for r in app.routes))

    def test_wrong_recipient_secret_and_storage_budget(self):
        other = inbox.create_receiver(self.database.with_name("other.db"), "y" * 40)
        with TestClient(other, client=("127.0.0.1", 5000)) as client:
            self.assertEqual(client.post("/v1/contributions", headers=self.headers).status_code, 401)
        with patch.object(inbox, "MAX_STORAGE_BYTES", 1):
            self.assertEqual(self.post().status_code, 507)
        self.assertEqual(self.rows(), [])


if __name__ == "__main__":
    unittest.main()
