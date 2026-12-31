"""Vocal gap recovery and confidence safety regressions."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

import app
from aegisub_ai.v2.automatic import automatic_project
from aegisub_ai.v2.confidence import FEATURES, examples, fit, predict, quality, apply, matched_predictions
from test_auto import scores,segment

TORCH=importlib.util.find_spec("torch") is not None


def fixture():
    z=scores()
    result=automatic_project(z,[segment("\u3042\u3044\u3046\u3048\u304a",.4,2.4)],1200,"off")
    p=np.zeros(len(z),dtype=float)
    p[350:470]=1
    return z,result,p


@unittest.skipUnless(TORCH,"requires v2")
class VocalActivityTests(unittest.TestCase):
    def test_gap_masks_protect_existing_asr_and_line(self):
        from aegisub_ai.v2.vad import uncovered_regions,activity_regions
        z,base,p=fixture()
        p[15:120]=1
        gaps=uncovered_regions(base,p)
        self.assertTrue(gaps)
        self.assertTrue(all(a>130 for a,b in gaps))
        self.assertTrue(activity_regions(p))
        self.assertEqual(uncovered_regions(base,np.zeros(len(p))),[])

    def test_gap_budget_and_no_overlap(self):
        from aegisub_ai.v2.vad import uncovered_regions
        p=np.ones(1000)
        r={"lines":[{"start":800,"end":1200}],"transcript":[]}
        g=uncovered_regions(r,p,minimum=25,max_frames=150,limit=2)
        self.assertEqual(len(g),2)
        self.assertTrue(all(b-a<=150 and (b<=388 or a>=612) for a,b in g))

    def test_checkpoint_probability_bounds(self):
        import torch
        from aegisub_ai.v2.vad import VocalActivity,probabilities,load_vad,VERSION
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"vad.pt"
            net=VocalActivity()
            torch.save({"version":VERSION,"state":net.state_dict()},path)
            model,_=load_vad(path)
            p=probabilities(model,np.zeros((50,592),dtype=np.float32))
            self.assertEqual(p.shape,(50,))
            self.assertTrue(((p>=0)&(p<=1)).all())
            with self.assertRaises(ValueError):
                probabilities(model,np.zeros((50,2)))


@unittest.skipUnless(TORCH,"requires v2")
class RecoveryTests(unittest.TestCase):
    def decoded(self,base,p):
        from aegisub_ai.v2.vad import uncovered_regions
        a,b=uncovered_regions(base,p)[0]
        seg=dict(text="\u3042\u3044\u3046\u3048\u304a",start=.1,end=1.8,
                 avg_logprob=-.3,no_speech_prob=.05,words=[.9]*5)
        return [{"start":a,"end":b,"segments":[seg]}]

    def test_add_only_and_indices_remapped(self):
        from aegisub_ai.v2.recovery import recover_result
        z,base,p=fixture()
        original=json.loads(json.dumps(base["lines"]))
        result=recover_result(base,z,p,self.decoded(base,p))
        self.assertEqual(result["recovery"]["recovered_lines"],1)
        self.assertEqual(result["lines"][0],original[0])
        new=result["lines"][1]
        self.assertTrue(new["review"] and new["recovered"])
        self.assertIn("RECOVERED_LYRICS",new["review_reasons"])
        self.assertGreaterEqual(new["start"],original[0]["end"])
        self.assertEqual(result["transcript"][new["source_index"]]["rows"],[1])
        self.assertTrue(all(w["segment"]==1 for w in new["words"]))
        self.assertIn("CHECK",result["ass"])
        self.assertEqual(base["lines"],original)

    def test_reject_untrusted_window_and_low_confidence(self):
        from aegisub_ai.v2.recovery import recover_result
        z,base,p=fixture()
        bad=self.decoded(base,p)
        bad[0]["start"]=0
        result=recover_result(base,z,p,bad)
        self.assertEqual(result["lines"],base["lines"])
        self.assertEqual(result["recovery"]["rejected"]["invalid_window"],1)
        bad=self.decoded(base,p);bad[0]["segments"][0]["words"]=[.1]
        result=recover_result(base,z,p,bad)
        self.assertEqual(result["recovery"]["recovered_lines"],0)
        self.assertEqual(result["recovery"]["rejected"]["asr_confidence"],1)

    def test_decode_local_clip_and_failure_isolated(self):
        from aegisub_ai.v2.recovery import decode_windows
        class Fake:
            def transcribe(self,x,**kwargs):
                self.length=len(x)
                self.kwargs=kwargs
                return [segment("\u3042\u3044",0,1)],None
        model=Fake()
        d=decode_windows(np.zeros(32000,dtype=np.float32),[(10,70)],model)
        self.assertEqual(model.length,60*320)
        self.assertEqual(model.kwargs["language"],"ja")
        self.assertFalse(model.kwargs["condition_on_previous_text"])
        self.assertEqual(len(d[0]["segments"]),1)
        with patch.object(model,"transcribe",side_effect=RuntimeError("unavailable")):
            self.assertEqual(decode_windows(np.zeros(32000),[(10,70)],model)[0]["error"],"RuntimeError")


class ConfidenceTests(unittest.TestCase):
    def test_matching_is_one_to_one(self):
        refs=[{"label":"ka","start_cs":10},{"label":"ka","start_cs":11},{"label":"na","start_cs":50}]
        w=[{"text":"ka","start":10},{"text":"na","start":50}]
        self.assertEqual(matched_predictions(refs,w),{0,1})
        if TORCH:
            from aegisub_ai.v2.onset_eval import matches
            self.assertEqual(len(matched_predictions(refs,w)),matches(refs,w,10))

    def test_fit_and_advisory_preserves_flags(self):
        rng=np.random.default_rng(1)
        X=rng.normal(size=(200,len(FEATURES)))
        y=(X[:,0]>0).astype(float)
        model=fit(X,y,.01)
        p=predict(model,X)
        self.assertLess(quality(y,p)["brier"],.12)
        z,base,vad=fixture()
        output=apply(base,model,vad)
        for before,after in zip(base["lines"],output["lines"]):
            self.assertEqual({k:v for k,v in after.items() if k!="confidence"},before)
            self.assertTrue(0<=after["confidence"]<=1)
        self.assertEqual(output["ass"],base["ass"])
        self.assertEqual(output["confidence_model"]["status"],"applied")

    def test_examples_target_strict_unit_match(self):
        z,base,vad=fixture()
        refs=[{"label":w["text"],"start_cs":w["start"]} for l in base["lines"] for w in l["words"]]
        X,y=examples(base,refs,vad)
        self.assertEqual(X.shape[1],len(FEATURES))
        self.assertTrue(y.all())
        _,y=examples(base,[],vad)
        self.assertFalse(y.any())


@unittest.skipUnless(TORCH,"requires v2")
class QualityIntegrationTests(unittest.TestCase):
    def test_missing_vad_is_safe(self):
        from aegisub_ai.v2.quality import apply_quality
        z,r,p=fixture()
        with tempfile.TemporaryDirectory() as d:
            got=apply_quality(r,None,z,None,None,None,None,None,"off",vad_path=Path(d)/"missing.pt")
            self.assertEqual(got,r)

    def test_corrupt_vad_is_safe(self):
        from aegisub_ai.v2.quality import apply_quality
        z,r,p=fixture()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"bad.pt";path.write_bytes(b"invalid")
            got=apply_quality(r,None,z,None,None,None,None,None,"off",vad_path=path)
            self.assertEqual(got["lines"],r["lines"])
            self.assertEqual(got["vad"]["status"],"fallback")

    def test_api_forwards_explicit_quality_choices(self):
        _,r,_=fixture()
        client=TestClient(app.app,base_url="http://localhost")
        with patch("aegisub_ai.v2.automatic.run_auto",return_value=r) as call:
            response=client.post("/v2/auto",headers={"X-Aegisub":app.TOKEN},
                                 files={"media":("clip.wav",b"test")},
                                 data={"recover":"false","calibrate":"false","timing_only":"true"})
        self.assertEqual(response.status_code,200,response.text[:100])
        self.assertFalse(call.call_args.kwargs["recover"])
        self.assertFalse(call.call_args.kwargs["calibrate"])


if __name__=="__main__":
    unittest.main()
