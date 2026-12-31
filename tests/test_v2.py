import hashlib
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

import app
from aegisub_ai.v2.align import align, parse_lyrics, project, within_lines
from aegisub_ai.v2.dataset import parse_ass
from aegisub_ai.v2.features import inventory
from aegisub_ai.v2.units import INITIALS, VOWELS, classes, tokenize


def fake():
    z = np.full((100, len(INITIALS) + len(VOWELS) + 3), -5.0, dtype="f")
    for a, b, label in [(12, 30, "ka"), (49, 67, "na")]:
        v, c = classes(label)
        z[a:b, [v, len(VOWELS) + c, -3]] = 0, 0, 4
        z[a, -2] = z[b, -1] = 5
    return z


class TestAlign(unittest.TestCase):
    def test_text(self):
        self.assertEqual(tokenize("Ka|ra o|ke!\n na"), [["Ka", "ra o", "ke!"], ["na"]])
        self.assertEqual(tokenize("Karaoke!"), [["Ka", "ra", "o", "ke!"]])
        self.assertEqual(tokenize("kanpai"), [["kan", "pa", "i"]])
        self.assertRaises(ValueError, tokenize, "a||b")
        self.assertRaises(ValueError, parse_lyrics, "0:00:01.00 --> 0:00:02.00 a\nb")

    def test_spans_and_gaps(self):
        self.assertEqual(align(fake(), [["ka", "na"]]), [(12, 30), (49, 67)])
        self.assertRaises(ValueError, align, fake()[:5], [["ka", "na"]])
        res = project(fake(), [["ka", "na"]], 200)
        self.assertIn(r"{\k36}ka{\k38}{\k36}na", res["ass"])

    def test_fixed(self):
        rows, windows = parse_lyrics("0:00:00.03 --> 0:00:01.55 ka|na")
        output = within_lines(fake(), rows, 200, windows)["ass"]
        self.assertEqual(sum(map(int, re.findall(r"\\k(\d+)", output))), 152)
        self.assertIn("0:00:00.03,0:00:01.55", output)

    def test_clean_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "kara.ass"
            content = project(fake(), [["ka", "na"]], 200)["ass"]
            p.write_text(content, encoding="utf-8")
            row = parse_ass(p, "Lyrics")[0]
            self.assertEqual([u["kind"] for u in row["units"]], ["text", "gap", "text"])
            p.write_text(content.replace(r"\k38", r"\k10"), encoding="utf-8")
            self.assertRaises(ValueError, parse_ass, p, "Lyrics")

    def test_leakage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "1.wav").write_bytes(b"a")
            a = {
                "id": "1",
                "split": "train",
                "group": 1,
                "wav": "1.wav",
                "sha256": hashlib.sha256(b"a").hexdigest(),
            }
            for group in [1, 2]:
                (root / "manifest.json").write_text(
                    json.dumps([a, dict(a, split="test", group=group)])
                )
                self.assertRaises(ValueError, inventory, root)

    def test_endpoint(self):
        client = TestClient(app.app, base_url="http://localhost")
        with patch(
            "aegisub_ai.v2.align.run", return_value=project(fake(), [["ka", "na"]], 200)
        ):
            res = client.post(
                "/v2/align",
                headers={"X-Aegisub": app.TOKEN},
                files={"media": ("x.wav", b"sound")},
                data={"lyrics": "ka|na"},
            )
            self.assertEqual(res.status_code, 200)
            versions = res.json()["versions"]
            self.assertIn(r"\kf36", versions["kf"])
            self.assertNotIn(r"\k", versions["off"])

    @unittest.skipUnless(importlib.util.find_spec("torch"), "optional v2 training")
    def test_backward(self):
        import torch

        from aegisub_ai.v2.network import Network, loss, targets

        torch.set_num_threads(2)
        y = targets(
            [{"units": [{"start_cs": 4, "end_cs": 32, "kind": "text", "label": "ka"}]}],
            64,
        )
        model = Network()
        cost = loss(model(torch.randn(1, 64, 592)), y[None])
        cost.backward()
        self.assertTrue(torch.isfinite(cost))
        self.assertEqual(y[2, 3], 1)
        self.assertEqual(y[16, 4], 1)
