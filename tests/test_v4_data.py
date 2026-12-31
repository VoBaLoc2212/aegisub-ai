"""Synthetic V4 data/augmentation contracts (no private corpus required)."""
import math
import json
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import numpy as np
import torch

from aegisub_ai.checkpoints import sha256
from aegisub_ai.lyrics.v4_data import (
    _pair_check, augment_clip, augment_waveform, timing_weight,
    transcript_clips, warp_labels,
)
from aegisub_ai.workspace_guard import PROJECT


class V4DataTests(unittest.TestCase):
    def setUp(self):
        self.x = torch.linspace(-1, 1, 20 * 4).reshape(20, 4)
        self.y = torch.zeros(20, 6)
        self.y[4:12, 0] = 1
        self.y[4, 1] = 1
        self.y[11, 2] = 1
        self.y[3:6, 3] = math.log(8 / 10)
        self.y[3:6, 4] = 1
        self.y[2:14, 5] = 1

    def test_no_heldout_augmentation(self):
        for split in ("validation", "test"):
            with self.assertRaisesRegex(ValueError, "train-only"):
                augment_clip(self.x, self.y, np.random.default_rng(1), split=split)
            with self.assertRaisesRegex(ValueError, "train-only"):
                augment_waveform(np.zeros(3200, dtype=np.float32), None,
                                 np.random.default_rng(1), split=split)

    def test_speed_supervision_consistent(self):
        x0, y0 = self.x.clone(), self.y.clone()
        a, b = augment_clip(self.x, self.y, np.random.default_rng(1), speed=1.25)
        self.assertEqual(tuple(a.shape), (16, 4))
        self.assertEqual(tuple(b.shape), (16, 6))
        self.assertEqual(float(b[:, 1].max()), 1.)
        self.assertEqual(float(b[:, 2].max()), 1.)
        for k in (4, 5):
            self.assertLessEqual(set(b[:, k].tolist()), {0., 1.})
        dur = b[b[:, 4] > 0, 3]
        self.assertGreater(len(dur), 0)
        self.assertTrue(torch.allclose(dur, torch.full_like(dur, math.log(8 / 10 / 1.25))))
        self.assertTrue(torch.equal(self.x, x0))
        self.assertTrue(torch.equal(self.y, y0))

    def test_determinism_and_transcript_only(self):
        a, b = augment_clip(self.x, None, np.random.default_rng(9),
                            speed=.9, noise_std=.08, gain=1.1)
        c, d = augment_clip(self.x, None, np.random.default_rng(9),
                            speed=.9, noise_std=.08, gain=1.1)
        self.assertTrue(torch.equal(a, c))
        self.assertIsNone(b)
        self.assertIsNone(d)
        self.assertEqual(len(a), 22)

    def test_feature_half_precision_and_masks(self):
        x, y = augment_clip(self.x.half(), self.y.half(), np.random.default_rng(3), speed=.75)
        self.assertEqual(x.dtype, torch.float16)
        self.assertEqual(y.dtype, torch.float16)
        self.assertTrue(torch.isfinite(x).all())
        self.assertTrue(torch.isfinite(y).all())

    def test_invalid_targets(self):
        with self.assertRaises(ValueError):
            augment_clip(self.x, torch.zeros(20, 5), np.random.default_rng())
        with self.assertRaises(ValueError):
            augment_clip(self.x, self.y, np.random.default_rng(), speed=0)
        with self.assertRaises(ValueError):
            augment_clip(self.x, self.y, np.random.default_rng(), noise_std=float("nan"))

    def test_waveform_and_unit_spans(self):
        lines = [{"start_cs": 20, "end_cs": 60, "units": [
            {"start_cs": 20, "end_cs": 30, "label": "a", "kind": "text"},
            {"start_cs": 30, "end_cs": 30, "label": "", "kind": "zero"},
            {"start_cs": 30, "end_cs": 40, "label": "", "kind": "gap"},
            {"start_cs": 40, "end_cs": 60, "label": "b", "kind": "text"}]}]
        original = deepcopy(lines)
        audio = np.sin(np.arange(16000, dtype=np.float32) * .03) / 3
        x, target, speed = augment_waveform(audio, lines, np.random.default_rng(7), speed=1.25, gain=.7, snr_db=20)
        y, other, _ = augment_waveform(audio, lines, np.random.default_rng(7), speed=1.25, gain=.7, snr_db=20)
        self.assertEqual(len(x), 12800)
        self.assertEqual(speed, 1.25)
        self.assertTrue(np.array_equal(x, y))
        self.assertEqual(target, other)
        self.assertEqual(lines, original)
        self.assertEqual((target[0]["start_cs"], target[0]["end_cs"]), (16, 48))
        self.assertEqual([(u["start_cs"], u["end_cs"]) for u in target[0]["units"]],
                         [(16, 24), (24, 24), (24, 32), (32, 48)])
        self.assertEqual([u["label"] for u in target[0]["units"]], ["a", "", "", "b"])
        self.assertLessEqual(float(np.abs(x).max()), 1.)

    def test_warp_never_invents_collapsed_text(self):
        lines = [{"start_cs": 0, "end_cs": 1, "units": [
            {"start_cs": 0, "end_cs": 1, "label": "a", "kind": "text"}]}]
        with self.assertRaises(ValueError):
            warp_labels(lines, 2)

    def test_caution_weights(self):
        self.assertEqual(timing_weight({"split": "train", "lag_ms": -80}), .5)
        self.assertEqual(timing_weight({"split": "train", "lag_ms": 0}), 1.)
        self.assertEqual(timing_weight({"split": "train", "lag_ms": 140}), .25)
        self.assertEqual(timing_weight({"split": "train"}), .25)
        self.assertEqual(timing_weight({"split": "test", "lag_ms": 140}), 1.)

    def test_transcript_source_rejects_changed_bytes(self):
        # The strict wrapper makes the ordinary temp directory workspace-local.
        with tempfile.TemporaryDirectory(dir=PROJECT) as d:
            p = Path(d) / "weak.jsonl"
            p.write_text(json.dumps({"split": "train", "song_id": "1", "group": "g",
                                     "clip_start_cs": 5, "clip_end_cs": 10,
                                     "units": ["ra"]}), encoding="utf8")
            extra = {"id": "1", "group": "g", "audio_seconds": 1.,
                     "transcripts": p, "transcript_sha256": sha256(p)}
            self.assertEqual(len(transcript_clips(extra)), 1)
            p.write_text("changed", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "changed"):
                transcript_clips(extra)

    def test_pair_binds_source_ass(self):
        with tempfile.TemporaryDirectory(dir=PROJECT) as d:
            base = Path(d)
            wav = base / "x.wav"
            lp = base / "x.labels.jsonl"
            source = base / "x.ass"
            source.write_bytes(b"original")
            row = {"id": "1", "group": "g", "split": "train",
                   "sha256": "wavdigest", "ass_source": source.name, "media": "x.mp4"}
            pair = {**row, "scope": "timing_and_recognition", "wav_sha256": "wavdigest",
                    "label_sha256": "labeldigest", "wav": wav, "label_file": lp,
                    "ass_source": source, "ass_sha256": sha256(source), "amv_basename": "x.mp4",
                    "lines": "2", "units": "5"}
            _pair_check(pair, row, wav, lp, "labeldigest", pair["scope"], (2, 5))
            source.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Source ASS changed"):
                _pair_check(pair, row, wav, lp, "labeldigest", pair["scope"], (2, 5))


if __name__ == "__main__":
    unittest.main()
