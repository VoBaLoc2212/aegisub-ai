import importlib.util
import unittest
from unittest.mock import patch

import numpy as np

from aegisub_ai.v2.automatic import automatic_project
from test_auto import scores, segment


@unittest.skipUnless(importlib.util.find_spec("torch"), "requires v2")
class LyricsRefinementTests(unittest.TestCase):
    def test_conservative_thresholds(self):
        from aegisub_ai.lyrics.refine import choose

        e = {"delta": 0.3, "prob": 0.6, "edit": 0.2, "ratio": 1.0, "flag": True}
        self.assertTrue(choose(e))
        for field, value in [("delta", 0.1), ("prob", 0.4), ("edit", 0.8),
                             ("ratio", 0.5), ("flag", False)]:
            self.assertFalse(choose({**e, field: value}))

    def test_refinement_preserves_uncertain_source_and_tag(self):
        from aegisub_ai.lyrics.refine import refine_result

        z = scores()
        segs = [segment("あいうえお", 0.4, 2.4, 0.1)]
        original = automatic_project(z, segs, 1200)
        self.assertTrue(original["lines"][0]["review"])
        e = {"units": ["a", "i", "u", "e", "ka"], "delta": 0.3,
             "prob": 0.6, "edit": 0.2, "ratio": 1.0, "flag": True}
        with patch("aegisub_ai.lyrics.refine.evidence", return_value=e):
            result = refine_result(original, z, segs, None, None, ["a"], "kf")
        self.assertEqual(result["refinement"]["corrected_lines"], 1)
        self.assertTrue(result["lines"][0]["review"])
        self.assertEqual(result["lines"][0]["source_index"], 0)
        self.assertEqual(original["transcript"], result["transcript"])
        self.assertIn(r"\kf", result["ass"])
        self.assertLessEqual(result["lines"][0]["end"], original["lines"][0]["end"])

    def test_reviewed_lines_only(self):
        from aegisub_ai.lyrics.refine import refine_result

        z = scores()
        segs = [segment("あいうえお", 0.4, 2.4)]
        original = automatic_project(z, segs, 1200)
        original["lines"][0]["review"] = False
        with patch("aegisub_ai.lyrics.refine.evidence") as evidence:
            result = refine_result(original, z, segs, None, None, ["a"])
        evidence.assert_not_called()
        self.assertEqual(result["lines"], original["lines"])
        self.assertEqual(result["refinement"]["corrected_lines"], 0)
