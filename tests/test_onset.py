import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np

from test_auto import scores, segment


@unittest.skipUnless(importlib.util.find_spec("torch"), "requires v2")
class OnsetTests(unittest.TestCase):
    def test_feature_lags_do_not_wrap(self):
        import torch
        from aegisub_ai.v2.onset import combine_features
        x = torch.arange(8)[:, None].expand(8, 592)
        h = torch.zeros(8, 768)
        z = combine_features(x, h)
        self.assertEqual(z.shape, (8, 1008))
        self.assertEqual(z[0, -81], 0)
        self.assertEqual(z[1, -81], 1)
        self.assertEqual(z[2, -1], 0)
        self.assertEqual(z[3, -1], 3)
        with self.assertRaises(ValueError):
            combine_features(x[1:], h)

    def test_boundary_fusion_preserves_phone_and_activity_scores(self):
        from aegisub_ai.v2.onset import fuse
        z = scores()
        old = z.copy()
        edges = -z[:, -2:]
        joined = fuse(z, edges, 0.5)
        np.testing.assert_allclose(joined[:, -2:], 0, atol=1e-5)
        np.testing.assert_array_equal(joined[:, :-2], z[:, :-2])
        np.testing.assert_array_equal(z, old)
        with self.assertRaises(ValueError):
            fuse(z, edges, 1.1)

    def test_sparse_matching_equals_reference(self):
        from aegisub_ai.lyrics.evaluate import timed_matches
        from aegisub_ai.v2.onset_eval import matches
        rng = np.random.default_rng(73)
        for _ in range(25):
            refs = [dict(label=rng.choice(["a", "ka"]), start_cs=i*5) for i in range(30)]
            words = [dict(text=rng.choice(["a", "ka"]), start=i*6) for i in range(25)]
            self.assertEqual(matches(refs, words, 10), timed_matches(refs, words))

    def test_selection_rejects_short_unit_regression(self):
        from aegisub_ai.v2.onset_eval import best_config
        base = dict(hit100=70, hit50=60, check=10, weak=8, short=5)
        better = dict(base, hit100=75, check=8, weak=5)
        runs = [dict(total=base), dict(total=dict(better, short=6))]
        with self.assertRaises(ValueError):
            best_config(runs)
        runs.append(dict(total=better, config=[0.5, 1.3, 5.0]))
        self.assertEqual(best_config(runs), runs[-1]["config"])

    def test_detector_fallback_and_timeline(self):
        import torch
        from aegisub_ai.v2.automatic import automatic_project
        from aegisub_ai.v2.duration import VERSION, apply_installed, estimate
        from aegisub_ai.v2.onset import ONSET_VERSION, Detector
        from aegisub_ai.checkpoints import save_json, sha256
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            timing = folder/"timing.pt"
            timing.write_bytes(b"unit-test")
            prior = folder/"duration.json"
            save_json(dict(version=VERSION, table=estimate([("a", True, 18)]),
                           weight=4, timing=sha256(timing), ctc=sha256(timing)), prior)
            z = scores()
            initial = automatic_project(z, [segment("あいうえお", 0.4, 2.4)], 1200)
            def run(enabled):
                return apply_installed(initial, z, "kf", timing, timing, prior,
                                       base=np.zeros((len(z), 592), dtype="f"),
                                       hidden=torch.zeros(len(z), 768), use_onset=enabled)
            path = folder/"romaji-onset.pt"
            path.write_bytes(b"invalid")
            fallback = run(True)
            self.assertEqual(fallback["onset_model"]["status"], "fallback")
            self.assertEqual(run(False)["lines"], fallback["lines"])
            torch.save(dict(version=ONSET_VERSION, state=Detector().state_dict(),
                            duration_sha256=sha256(prior), config=[.75, 1.9, 6]), path)
            result = run(True)
            self.assertEqual(result["onset_model"]["status"], "applied")
            self.assertIn(r"\kf", result["ass"])
            self.assertEqual(initial["lines"][0]["text"], result["lines"][0]["text"])
