import copy
from pathlib import Path
import tempfile
import unittest

import numpy as np

from aegisub_ai.v2.ka03_alignment import refine
from aegisub_ai.v2.ka03_fixtures import CASES, acoustic_scores, run_experiment


def fixture():
    words = [{"text":u, "start":a,"end":b,"prob":.8,"plain":False,"dip":0.0,"segment":0}
             for u,a,b in [("ka",10,30),("na",40,60)]]
    result = {"duration":100,"lines":[{"start":10,"end":60,"words":words,"text":"kana",
                                      "review":True,"review_reasons":["manual_check"],"label":""}]}
    z = np.full((50,3),-5,dtype=np.float32)
    z[9,-2]=5
    z[23,-2]=5
    return result,z


class AlignmentTests(unittest.TestCase):
    def test_disabled_and_track_mismatch_are_identity(self):
        result,z=fixture()
        for enabled,track,score_track in [(False,1,1),(True,1,0)]:
            out,receipt=refine(result,z,[["ka","na"]],100,track=track,score_track=score_track,enabled=enabled)
            self.assertIs(out,result)
            self.assertEqual(receipt["moved"],0)

    def test_moves_fixed_duration_order_and_bounds(self):
        result,z=fixture()
        old=copy.deepcopy(result)
        out,receipt=refine(result,z,[["ka","na"]],100,track=1,score_track=1,enabled=True)
        self.assertEqual(result,old)
        self.assertEqual(receipt["moved"],2)
        self.assertEqual([(w["text"],w["start"],w["end"]) for w in out["lines"][0]["words"]],
                         [("ka",18,38),("na",46,66)])
        self.assertTrue(out["lines"][0]["review"])
        self.assertIn("manual_check",out["lines"][0]["review_reasons"])
        self.assertIn(r"\k20",out["ass"])

    def test_anchor_and_global_order(self):
        result,z=fixture()
        result["lines"][0].update(start=10,end=60)
        out,receipt=refine(result,z,[["ka","na"]],100,track=1,score_track=1,
                           windows=[(10,60)],enabled=True)
        self.assertEqual(receipt["status"],"applied")
        line=out["lines"][0]
        self.assertEqual((line["start"],line["end"]),(10,60))
        self.assertLessEqual(line["words"][0]["end"],line["words"][1]["start"])
        self.assertLessEqual(line["words"][1]["end"],60)

    def test_fallback_bad_evidence_anchor_and_geometry(self):
        result,z=fixture()
        variants=[
            (z[:20],None,"invalid_onset_frames"),
            (np.zeros_like(z),None,"insufficient_onset_evidence"),
            (z,[(60,10)],"conflicting_anchors"),
            (z,[(0,100)],"baseline_anchor_mismatch"),
        ]
        for score,anchors,reason in variants:
            out,receipt=refine(result,score,[["ka","na"]],100,track=1,score_track=1,
                               windows=anchors,enabled=True)
            self.assertIs(out,result)
            self.assertEqual(receipt["reason"],reason)
        z[0,-2]=np.nan
        self.assertEqual(refine(result,z,[["ka","na"]],100,track=1,score_track=1,
                                enabled=True)[1]["reason"],"invalid_onset_frames")

    def test_reference_mutation_cannot_change_acoustic_scores(self):
        for c in CASES:
            corrupt=copy.deepcopy(c)
            corrupt["spans"]=[]
            np.testing.assert_array_equal(acoustic_scores(c),acoustic_scores(corrupt))

    def test_actual_synthetic_worker_and_protocol(self):
        local = Path.cwd() / "outputs"
        local.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=local) as directory:
            receipt=run_experiment(directory)
        self.assertEqual(receipt["release"],"retain_stable")
        comparison=receipt["comparison"]
        self.assertFalse(comparison["protocol_pass"])
        self.assertEqual(comparison["baseline"]["units"]["matched"],12)
        self.assertEqual(comparison["candidate"]["units"]["matched"],12)
        for arm, cases in receipt["arms"].items():
            self.assertEqual(len(cases),6)
            self.assertEqual([c["recording_id"] for c in cases if c["status"]=="rejected"],
                             ["conflicting","insufficient"])
            self.assertEqual(sum(c["asr_calls"] for c in cases),0)
            self.assertEqual(sum(c["status"]=="valid" for c in cases),4)
        self.assertEqual(receipt["arms"]["candidate"][3]["candidate"]["status"],"fallback")


if __name__=="__main__":
    unittest.main()