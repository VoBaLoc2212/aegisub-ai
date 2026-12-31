"""Regression checks for held-out evaluation, queue writes and duration decoding."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from aegisub_ai.backend.store import Store
from aegisub_ai.checkpoints import evaluation_split, history_target, provenance, save_json
from aegisub_ai.v2.align import duration_max, project
from aegisub_ai.v2.duration import Prior, VERSION, estimate
from aegisub_ai.v2.features import inventory
from test_auto import scores
from test_stabilization import fixture, TORCH


class RegressionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_enqueue_no_post_commit_read(self):
        store = Store(self.root)
        key, folder = store.allocate()
        with patch.object(store, "get", side_effect=AssertionError("second connection")):
            job = store.enqueue(key, "subtitles", {"mode": "auto"})
        self.assertEqual(job, store.get(key))
        self.assertTrue((folder / "config.json").exists())

    def test_preserve_old_history_and_exclusive_creation(self):
        path = self.root / "a.pt"
        history = history_target(path)
        save_json([1], history)
        with self.assertRaises(FileExistsError):
            history_target(path)
        with self.assertRaises(FileExistsError):
            save_json([2], history)
        self.assertEqual(json.loads(history.read_text()), [1])
        with self.assertRaises(ValueError):
            history_target(path, path)
        alias = path.parent / "sub" / ".." / path.name
        with self.assertRaises(ValueError):
            history_target(path, alias)

    def test_validation_cannot_score_training_song(self):
        data = fixture(self.root)
        rows = inventory(self.root)
        meta = {"provenance": provenance(rows)}
        selected, _ = evaluation_split(rows, "validation", meta)
        self.assertEqual(selected[0]["id"], 2)
        data[0]["split"], data[1]["split"] = "validation", "train"
        (self.root / "manifest.json").write_text(json.dumps(data))
        changed = inventory(self.root)
        for split in ("validation", "test"):
            with self.assertRaisesRegex(ValueError, "provenance"):
                evaluation_split(changed, split, {"provenance": provenance(changed), "used": [], "groups": []}, meta)

    @unittest.skipUnless(TORCH, "requires v2")
    def test_train_only_and_label_integrity(self):
        from aegisub_ai.v2.duration import train
        fixture(self.root)
        model = train(self.root, self.root / "first.json")
        self.assertEqual(model["analysis"]["all"]["count"], 2)
        label = self.root / "2.labels.jsonl"
        label.write_text(label.read_text().replace("ka", "mi"))
        other = train(self.root, self.root / "second.json")
        self.assertEqual(other["table"], model["table"])
        with self.assertRaisesRegex(ValueError, "provenance"):
            evaluation_split(inventory(self.root), "validation", model)

    @unittest.skipUnless(TORCH, "requires v2")
    def test_legacy_cache_rebuild(self):
        from aegisub_ai.lyrics.evaluate import cached_input
        from aegisub_ai.v2.automatic import automatic_project
        (self.root / "001.before.json").write_text('{"duration":1200,"lines":[{"review":true}]}')
        raw = [{"text": "あいうえお", "start": 0.4, "end": 2.4, "no_speech_prob": 0.0,
                "avg_logprob": -0.1, "words": [0.95]}]
        (self.root / "001.raw.json").write_text(json.dumps(raw))
        duration, segments = cached_input(self.root, "001")
        line = automatic_project(scores(), segments, duration)["lines"][0]
        self.assertIn("review_reasons", line)
        self.assertNotIn("UNSPECIFIED_REVIEW", line["review_reasons"])

    def test_duration_max_matches_exhaustive_search(self):
        rng = np.random.default_rng(73)
        penalties = np.array([-3., -2., -1., -0.9, -0.3, -0.1])
        for n in range(4, 40):
            enter = rng.normal(size=n+1)
            value, ptr = duration_max(enter, np.arange(n+1), penalties)
            for t in range(4, n+1):
                choices = [enter[s] + (penalties[t-s-4] if t-s < 10 else 0)
                           for s in range(t-3)]
                self.assertAlmostEqual(value[t-4], max(choices))
                self.assertEqual(ptr[t-4], np.argmax(choices))

    def test_short_unit_still_flagged(self):
        table = estimate([("ka", True, 18)] * 20)
        prior = Prior({"version": VERSION, "table": table}, 1)
        result = project(scores()[:4], [["ka"]], 8, prior=prior)
        self.assertIn("UNIT_DURATION", result["lines"][0]["review_reasons"])
        self.assertIn("CHECK", result["ass"])

    def test_runtime_retimes_without_changing_text_or_reader_warning(self):
        from aegisub_ai.v2.automatic import automatic_project
        from aegisub_ai.v2.duration import apply_installed
        from aegisub_ai.v2.review import UNCERTAIN_READING, mark
        from aegisub_ai.checkpoints import sha256
        from test_auto import segment
        z = scores()
        baseline = automatic_project(z, [segment("あいうえお", 0.4, 2.4)], 1200)
        mark(baseline["lines"][0], {UNCERTAIN_READING})
        checkpoint = self.root / "fixture"
        checkpoint.write_bytes(b"model")
        path = self.root / "duration.json"
        model = {"timing": sha256(checkpoint), "ctc": sha256(checkpoint),
                 "table": estimate([("ka", True, 18)]), "version": VERSION, "weight": 4.0}
        save_json(model, path)
        result = apply_installed(baseline, z, "kf", checkpoint, checkpoint, path)
        self.assertEqual(result["duration_model"]["status"], "applied")
        self.assertIn(UNCERTAIN_READING, result["lines"][0]["review_reasons"])
        self.assertIn(r"\kf", result["ass"])
        self.assertEqual(result["lines"][0]["text"], baseline["lines"][0]["text"])
        checkpoint.write_bytes(b"different")
        skipped = apply_installed(baseline, z, "off", checkpoint, checkpoint, path)
        self.assertEqual(skipped["duration_model"]["status"], "incompatible")
        self.assertEqual(skipped["lines"], baseline["lines"])
        path.write_text("broken")
        fallback = apply_installed(baseline, z, "off", checkpoint, checkpoint, path)
        self.assertEqual(fallback["duration_model"]["status"], "fallback")
