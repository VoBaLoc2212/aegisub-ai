import unittest
import json
from pathlib import Path
from copy import deepcopy
from aegisub_ai.feedback import wl05_reselection as w
from aegisub_ai.feedback.pairing_fixtures import fixture

class WL05Tests(unittest.TestCase):
    def test_report(self):
        r=w.report()
        self.assertEqual(sum(r["pairing"]["population"].values()),29)
        self.assertEqual(r["pairing"]["false_accepts"],0)
        self.assertEqual(r["pairing"]["unknown_accepts"],0)
        self.assertEqual(r["pairing"]["unexpected"],0)
        self.assertEqual((r["comparable"]["targets"],r["comparable"]["matched"]), (9,9))
        self.assertTrue(r["comparable"]["support_pass"])
        self.assertEqual(r["lifecycle"]["states"],["cancelled","cancelled","failed"])
        self.assertEqual(r["lifecycle"]["temporary_bytes_after"],0)
        self.assertEqual(r["lifecycle"]["raw_retained_bytes"],0)
        self.assertEqual(r["lifecycle"]["feature_retained_bytes"],0)
        self.assertIsNone(r["actual_live_pairing"]["positive"])
        self.assertFalse(r["training_allowed"])

    def test_checked_in_aggregate(self):
        p=Path(__file__).resolve().parents[1]/"examples/feedback/wl05-reselection-aggregate.json"
        self.assertEqual(json.loads(p.read_text(encoding="utf8")),w.report())
        self.assertEqual(w.report()["lifecycle"]["peak_modeled_buffer_bytes"],6000)

    def test_pairing_is_not_capture_authority(self):
        req,auth=fixture(track=1,method="explicit_reselection")
        r=w.attempt("transients",req,auth)
        self.assertEqual(r["pairing_status"],"verified")
        self.assertEqual(r["evidence_status"],"pairing_only")
        self.assertIsNone(r["score"])
        req,auth=w.positive_case("transients")
        auth["media"][req["media_evidence_id"]]["method"]="approved_job"
        self.assertEqual(w.attempt("transients",req,auth)["evidence_status"],"pairing_only")

    def test_selected_stream_and_revision(self):
        req,auth=w.positive_case("steady")
        for mutate in (lambda a:a["media"][req["media_evidence_id"]].update(observed_track=1),
                       lambda a:a["sources"][req["job_id"]].update(edited_revision="f"*64),
                       lambda a:a["media"][req["media_evidence_id"]].update(available=False),
                       lambda a:a["timing"][req["timing_evidence_id"]].update(independent=False),
                       lambda a:a["media"][req["media_evidence_id"]]["clock"].update(duration_cs=599)):
            altered=deepcopy(auth); mutate(altered)
            r=w.attempt("steady",req,altered)
            self.assertEqual(r["evidence_status"],"blocked")
            self.assertIsNone(r["score"])
        r=w.attempt("transients",req,auth)
        self.assertEqual(r["evidence_status"],"pairing_only")
        self.assertIsNone(r["score"])

    def test_cancellation_never_returns_score_or_retains(self):
        req,auth=w.positive_case("transients")
        for terminal in ("cancel_before","cancel_after","failure"):
            r=w.attempt("transients",req,auth,terminal=terminal)
            self.assertIsNone(r["score"])
            self.assertEqual(r["temporary_bytes_after"],0)
            self.assertEqual(r["raw_retained_bytes"],0)
            self.assertEqual(r["feature_retained_bytes"],0)
        self.assertEqual(w.attempt("transients",req,auth)["score"]["matched"],3)
        with self.assertRaises(ValueError):
            w.attempt("real.wav",req,auth)

if __name__=="__main__":
    unittest.main()
