"""Synthetic exact-clock guard checks; no real saved files or inference."""
import copy
import unittest

from aegisub_ai.v2 import wl07_scoring as score
from scripts import verify_wl06_invalid_diagnostic as diagnostic


class ClockGuardTests(unittest.TestCase):
    def setUp(self):
        self.ref = {"id": "synthetic", "family": "synthetic-family",
                    "duration_cs": 20,
                    "lines": [{"text":"za", "start_cs":0, "end_cs":10,
                               "units":[{"text":"za","start_cs":0,"end_cs":10,"rest":False}]}]}
        self.attempt = {"id":"synthetic","status":"ok"}
        self.result = {"duration":20,
                       "lines":[{"text":"za","start":0,"end":10,
                                 "words":[{"text":"za","start":0,"end":10}]}]}

    def test_equal_then_plus_one_clock_guard_is_exact(self):
        same = diagnostic.classify(score, self.ref, self.attempt, self.result)
        self.assertEqual(same[:2], ("valid","ok"))
        ok = score.score_recording(self.ref, same[2])
        self.assertEqual(ok["status"], "ok")
        self.assertEqual(ok["levels"]["lines"]["hits"]["joint100"]["numerator"],1)
        self.assertEqual(ok["levels"]["units"]["hits"]["joint100"]["numerator"],1)

        shifted_clock = copy.deepcopy(self.result)
        shifted_clock["duration"] += 1
        shifted = diagnostic.classify(score, self.ref, self.attempt, shifted_clock)
        self.assertEqual(shifted[:2], ("identity_or_clock","duration_clock_mismatch"))
        self.assertEqual(shifted[3],1)
        bad = score.score_recording(self.ref, shifted[2])
        self.assertEqual(bad["status"],"invalid")
        for level in ("lines","units"):
            self.assertEqual(bad["levels"][level]["reference"],1)
            self.assertEqual(bad["levels"][level]["raw_predictions"],1)
            self.assertEqual(bad["levels"][level]["invalid_predictions"],1)
            self.assertEqual(bad["levels"][level]["unmatched_reference"],1)
            self.assertEqual(bad["levels"][level]["hits"]["joint100"]["numerator"],0)
        self.assertEqual(self.result["duration"],20)  # no repair or mutation

    def test_floor_and_ceiling_formula_difference_on_invented_sample_counts(self):
        for remainder in range(160):
            n = 3200 + remainder
            reference_duration = n // 160
            serving_duration = (n + 159) // 160
            self.assertEqual(serving_duration - reference_duration, int(remainder != 0))

    def test_adapter_geometry_precedes_clock_guard(self):
        data = copy.deepcopy(self.result)
        data["duration"] += 1
        data["lines"][0]["words"][0]["start"] = -1
        stage = diagnostic.classify(score, self.ref, self.attempt, data)
        self.assertEqual(stage[:2], ("adapter_geometry_or_text","invalid_word"))
        self.assertIsNone(stage[2])


if __name__ == "__main__":
    unittest.main()
