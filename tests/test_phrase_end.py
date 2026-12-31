"""Phrase-end stage invariants: no text/onset edits or neighboring overlap."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np

from aegisub_ai.v2.phrase_end import (DEFAULT, VERSION, apply_installed,
                                      endpoint, refine_phrase_ends, smoothed)


def row(start,end,index,text="ka",extra=None):
    result={"start":start,"end":end,"label":"", "text":text,"review":True,
            "review_reasons":["LOW_ASR_CONFIDENCE"],
            "words":[{"start":start,"end":end,"text":text,"plain":False,
                      "prob":.9,"dip":0.,"segment":index}],"source_index":index}
    if extra:
        result.update(extra)
    return result


def fixture():
    lines=[row(20,40,0),row(180,200,1,"mi")]
    source=[{"start":20,"end":40,"rows":[0],"region_frames":[0,20]},
            {"start":180,"end":200,"rows":[1],"region_frames":[89,105]}]
    result={"lines":lines,"transcript":source,"duration":240,"ass":""}
    p=np.zeros(120)
    p[10:55]=.95
    scores=np.zeros((120,30))
    scores[55,-1]=4
    return result,scores,p


class PhraseEndTests(unittest.TestCase):
    def test_sustained_tail_beyond_asr_region(self):
        base,scores,p=fixture()
        original=json.dumps(base,sort_keys=True)
        result=refine_phrase_ends(base,scores,p,tag="kf")
        self.assertEqual(json.dumps(base,sort_keys=True),original)
        self.assertEqual(result["lines"][0]["end"],110)
        self.assertEqual(result["lines"][0]["words"][-1]["end"],110)
        self.assertEqual(result["lines"][0]["start"],20)
        self.assertEqual(result["lines"][0]["text"],"ka")
        self.assertEqual(result["lines"][1],base["lines"][1])
        self.assertEqual(result["transcript"],base["transcript"])
        self.assertIn("LOW_ASR_CONFIDENCE",result["lines"][0]["review_reasons"])
        self.assertIn("0:00:01.10",result["ass"])
        self.assertEqual(result["phrase_end"]["changed_lines"],1)

    def test_no_observed_release_no_extension(self):
        base,scores,p=fixture()
        p[10:100]=.99
        result=refine_phrase_ends(base,scores,p)
        self.assertEqual(result["lines"][0],base["lines"][0])
        self.assertEqual(result["phrase_end"]["changed_lines"],0)

    def test_silence_no_extension(self):
        base,scores,p=fixture()
        p[:]=0
        result=refine_phrase_ends(base,scores,p)
        self.assertEqual(result["lines"],base["lines"])

    def test_never_cross_next_line(self):
        base,scores,p=fixture()
        base["lines"][1]=row(106,140,1)
        updated=refine_phrase_ends(base,scores,p)
        self.assertLessEqual(updated["lines"][0]["end"],106)
        self.assertEqual(updated["lines"][1]["start"],106)

    def test_recomputed_drift_and_duration_and_stale_confidence(self):
        base,scores,p=fixture()
        base["lines"][1]=row(220,240,1)
        p[:]=0
        p[10:100]=.95
        scores[:,-1]=0
        scores[100,-1]=4
        for l in base["lines"]:
            l["confidence"]=.8
        base["confidence_model"]={"status":"applied"}
        result=refine_phrase_ends(base,scores,p)
        self.assertEqual(result["lines"][0]["end"],200)
        self.assertIn("UNIT_DURATION",result["lines"][0]["review_reasons"])
        self.assertIn("TIMING_DRIFT",result["lines"][0]["review_reasons"])
        self.assertIn("LOW_ASR_CONFIDENCE",result["lines"][0]["review_reasons"])
        self.assertTrue(result["lines"][0]["review"])
        self.assertTrue(all("confidence" not in x for x in result["lines"]))
        self.assertEqual(result["confidence_model"]["status"],"stale_phrase_end")

    def test_invalid_evidence_and_config_rejected(self):
        base,scores,p=fixture()
        with self.assertRaises(ValueError):
            refine_phrase_ends(base,scores,p[:-1])
        with self.assertRaises(ValueError):
            refine_phrase_ends(base,scores,p,{**DEFAULT,"max_extend_frames":1000})
        with self.assertRaises(ValueError):
            refine_phrase_ends(base,scores,np.full(len(p),np.nan))

    def test_installed_profile_hash_gate(self):
        base,scores,p=fixture()
        with TemporaryDirectory() as d:
            path=Path(d)/"candidate.json"
            path.write_text(json.dumps({"version":VERSION,"config":DEFAULT,
                                       "binding":{"timing":"abc"},"validated":True}))
            bad=apply_installed(base,scores,p,{"timing":"different"},path=path)
            self.assertEqual(bad["phrase_end"]["status"],"incompatible")
            self.assertEqual(bad["lines"],base["lines"])
            good=apply_installed(base,scores,p,{"timing":"abc"},path=path)
            self.assertEqual(good["phrase_end"]["status"],"applied")
            self.assertEqual(len(good["phrase_end"]["sha256"]),64)
            path.write_text("broken")
            fallback=apply_installed(base,scores,p,{},path=path)
            self.assertEqual(fallback["phrase_end"]["status"],"fallback")
            self.assertEqual(fallback["lines"],base["lines"])


if __name__=="__main__":
    unittest.main()
