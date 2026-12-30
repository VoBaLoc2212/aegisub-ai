import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from aegisub_ai.ass import read_ass
from aegisub_ai.batch import discover, run
from train_batch import ROOT


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.train = self.root / "train"
        self.test = self.root / "test"
        self.train.mkdir()
        self.test.mkdir()
        self.data = json.loads((ROOT / "examples/demo.words.json").read_text("utf-8"))
        self.ass = (ROOT / "examples/demo.ass").read_text("utf-8-sig")

    def put(self, folder, stem, payload):
        (folder / f"{stem}.flac").write_bytes(payload)
        (folder / f"{stem}.ass").write_text(self.ass, encoding="utf-8-sig")

    def test_style_and_duplicates(self):
        self.put(self.train, "Mưa", b"1")
        path = self.train / "Mưa.ass"
        path.write_text(
            self.ass + self.ass.replace("Lyrics", "Bản dịch"), encoding="utf-8"
        )
        self.assertEqual(read_ass(path, "lyrics").count("Dialogue:"), 8)
        with self.assertRaises(ValueError):
            read_ass(path)
        with self.assertRaises(ValueError):
            read_ass(path, "Sai")
        (self.train / "Mưa.mp3").touch()
        self.assertIsNotNone(next(discover(self.train))[3])

    def test_train_test_separation(self):
        self.put(self.train, "Một", b"1")
        self.put(self.test, "Hai", b"2")
        self.put(self.test, "Trùng", b"1")
        with (
            patch("aegisub_ai.batch.recognize", return_value=self.data) as asr,
            redirect_stdout(io.StringIO()),
        ):
            for _ in range(2):
                out = run(self.root, self.root / "outputs", {})
            self.assertEqual(asr.call_count, 2)
        report = json.loads((out / "report.json").read_text("utf-8"))
        self.assertEqual(report["stats"]["pairs"], 1)
        self.assertEqual(report["evaluation"]["trained"]["gold"], 8)
        self.assertEqual(len(report["skipped"]), 1)
        self.assertTrue(all(item["cached"] for item in report["files"]))
        self.assertTrue((out / "timing.profile.json").exists())
