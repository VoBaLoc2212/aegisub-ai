"""Exercise the actual API and batch validation without downloading models."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from aegisub_ai.batch import audit
from aegisub_ai.pipeline import export_project
from app import ROOT, TOKEN, app


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1")
        self.addCleanup(self.client.close)
        self.headers = {"X-Aegisub": TOKEN}

    def test_web_train_export_matches_offline(self):
        files = [
            ("files", (name, (ROOT / "examples" / name).read_bytes()))
            for name in ("demo.words.json", "demo.ass")
        ]
        response = self.client.post("/train", files=files, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        data = self.client.get("/demo").json()
        model = response.json()
        self.assertEqual(model["stats"]["lines"], 8)
        result = self.client.post(
            "/export", json={"data": data, "model": model}, headers=self.headers
        )
        self.assertEqual(result.json(), export_project(data, model))
        self.assertEqual(
            result.json()["ass"],
            (ROOT / "examples/karaoke.ass").read_text(encoding="utf-8-sig"),
        )

    def test_local_api_access(self):
        self.assertEqual(
            self.client.get("/", headers={"Host": "external.invalid"}).status_code, 403
        )
        self.assertEqual(self.client.post("/export", json={}).status_code, 403)
        self.assertEqual(
            self.client.post(
                "/export", json={"data": {}}, headers=self.headers
            ).status_code,
            400,
        )

    def test_read_removes_upload(self):
        data = json.loads((ROOT / "examples/demo.words.json").read_text(encoding="utf-8"))
        with patch("app.recognize", return_value=data) as backend:
            response = self.client.post(
                "/read",
                files={"media": ("test.wav", b"placeholder")},
                headers=self.headers,
            )
        self.assertEqual(response.json(), data)
        self.assertFalse(backend.call_args.args[0].exists())

    def test_audit_does_not_run_asr(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch("aegisub_ai.batch.recognize") as asr,
        ):
            folder = Path(d)
            sub = folder / "song.ass"
            sub.write_bytes((ROOT / "examples/demo.ass").read_bytes())
            self.assertEqual(len(audit(folder)["issues"]), 1)
            (folder / "SONG.MP3").write_bytes(b"placeholder")
            self.assertEqual(
                audit(folder, "Lyrics"), {"ready": 1, "lines": 8, "issues": []}
            )
            self.assertEqual(audit(folder, "Missing")["ready"], 0)
            asr.assert_not_called()
            self.assertEqual(len(list(folder.iterdir())), 2)
