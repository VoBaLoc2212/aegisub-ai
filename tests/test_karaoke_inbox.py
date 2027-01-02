"""Synthetic in-process requests only."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from aegisub_ai.feedback.karaoke_inbox import create_receiver


class InboxTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / "outputs")
        self.addCleanup(tmp.cleanup)
        self.app = create_receiver(Path(tmp.name) / "inbox.db", "x" * 40)
        self.client = TestClient(self.app, client=("127.0.0.1", 5000))
        self.headers = {"Authorization": "Bearer " + "x" * 40}
        self.event = dict(kind="save", lines=1, checks=0, changes=[[70, 0, 65, [[0,70,0]], [[0,65,0]]]])
        self.base = dict(policy="timing-only-v1", receipt="a"*64)

    def post(self, **fields):
        return self.client.post("/v1/contributions", headers=self.headers, json={**self.base, **fields})

    def test_offline_boundary(self):
        self.assertEqual(self.client.post("/v1/contributions").status_code, 401)
        self.assertEqual(TestClient(self.app).post("/v1/contributions", headers=self.headers).status_code, 403)
        self.assertEqual(self.post(action="submit", policy="timing-only-local-v1", event=self.event).status_code, 422)

    def test_reject_identifying_fields_and_malformed_data(self):
        for field in ("lyrics", "filename", "account", "job", "track", "audio"):
            self.assertEqual(self.post(action="submit", event={**self.event, field:"private"}).status_code, 422)
        for bad in ({"lines":True}, {"checks":2}, {"changes":[[1,0,1,[],[[0,3,0]]]]}):
            self.assertEqual(self.post(action="submit", event={**self.event, **bad}).status_code, 422)
        self.assertEqual(self.post(action="submit",event=self.event,lyrics="private").status_code,422)
        self.assertEqual(self.post(action="submit",event="x"*66000).status_code,413)

    def test_receipt_and_withdrawal(self):
        for _ in range(2):
            self.assertEqual(self.post(action="submit",event=self.event).json(),{"status":"received","training_eligible":False})
        self.assertEqual(self.post(action="submit",event={**self.event,"lines":2}).status_code,409)
        self.assertEqual(self.post(action="withdraw").json(),{"status":"withdrawn"})
        self.assertEqual(self.post(action="submit",event=self.event).status_code,409)
