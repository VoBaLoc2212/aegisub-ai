"""Synthetic regression tests for V4 evidence, interval and risk safety."""
import unittest
from copy import deepcopy
import numpy as np
import torch

from aegisub_ai.lyrics.v4_decode import (ALPHABET, BLANK, ids_of, text_of,
    unit_spans, greedy_ids, mixed_logp, new_line, refine_timing, design,
    verify_result, calibrate, mandatory, predict, pre_calibration, HARD_CHANGE)
from aegisub_ai.lyrics.v4_eval import eligibility, aspirations


def word(t,a,b,i=0):
    return dict(text=t,start=a,end=b,prob=.3,segment=i,plain=False)


def base():
    return dict(duration=100, lines=[dict(start=10,end=70,label="line",text="kana",
                words=[word("ka",10,38),word("na",38,70)],review=True,
                review_reasons=["LOW_ONSET_STRENGTH"],source_index=0)],
                transcript=[dict(rows=[0])])


def view():
    p=np.full((50,27),-8.,dtype=np.float32);p[:,BLANK]=0.
    p[6,10]=0.;p[10,0]=0.;p[20,13]=0.;p[25,0]=0.
    z=np.zeros((50,3),dtype=np.float32)
    z[:,2]=14
    z[5,0]=.9;z[20,:2]=.98;z[35,1]=.9
    return dict(char=p,edges=z,vad=np.full(50,.9))


class V4DecodeTests(unittest.TestCase):
    def test_repeated_chars_require_blank(self):
        p=np.full((5,27),-18.)
        p[0,0]=p[1,BLANK]=p[2,0]=p[3,BLANK]=p[4,BLANK]=0.
        self.assertEqual(text_of(greedy_ids(p)),"aa")
        self.assertEqual(unit_spans(p,[0,0]),[(0,1),(2,3)])
        self.assertIsNone(unit_spans(p[:2],[0,0]))

    def test_two_view_average_normalized(self):
        a=np.log(np.array([[.25,.75]]));b=np.log(np.array([[.5,.5]]))
        self.assertAlmostEqual(float(np.exp(mixed_logp(a,b)).sum()),1.)

    def test_shared_boundary_moves_without_overlap(self):
        item=base()["lines"][0];z=view()["edges"]
        self.assertTrue(refine_timing(item,z,3))
        self.assertEqual(item["words"][0]["end"],item["words"][1]["start"])
        self.assertEqual(item["start"],10)
        self.assertLessEqual(item["end"],70)
        self.assertEqual(item["text"],"kana")

    def test_recovered_is_immutable(self):
        item=base()["lines"][0];item["recovered"]=True
        old=deepcopy(item)
        self.assertFalse(refine_timing(item,None,3))
        self.assertEqual(item,old)
        self.assertTrue(mandatory(item))

    def test_new_line_rejects_collapsed_slots(self):
        item=base()["lines"][0]
        e=dict(units=["ka","na"],spans=[(5,6),(6,7),(8,9),(9,10)],clip=0,
            prob=.8,delta=.2,min_delta=.1,edit=.1,ratio=1.,flag=True)
        self.assertIsNone(new_line(item,e,"aligned",{},0))

    def test_sparse_candidate_protects_correction(self):
        item=base()["lines"][0]
        e=dict(units=["ka","ma"],spans=None,prob=.8,delta=.2,min_delta=.1,edit=.25,ratio=1.,flag=True)
        out=new_line(item,e,"sparse",{"ma":10},0)
        self.assertEqual(out["text"],"kama")
        self.assertIn(HARD_CHANGE,out["review_reasons"])
        self.assertEqual(out["v4_original_line"]["text"],"kana")
        self.assertTrue(mandatory(out))

    def test_calibration_never_clears_hard_reasons(self):
        old=base();old["lines"][0]["review_reasons"]=["FUTURE_HARD_REASON"]
        cfg=dict(mode="none",radius=0,delta=0.,min_delta=0.,prob=0.,edit=0.,flag_only=True)
        got,matrix=design(old,view(),view(),[[]],cfg,{})
        revised=calibrate(got,[0.01],.30,old)
        self.assertEqual(revised["lines"][0]["review_reasons"],["FUTURE_HARD_REASON"])
        self.assertTrue(np.isfinite(matrix).all())
        self.assertEqual(old["lines"][0]["review_reasons"],["FUTURE_HARD_REASON"])

    def test_prior_calibration_does_not_leak_into_current_features(self):
        old=base()["lines"][0]
        old["review_reasons"]=["HIGH_UNIT_ERROR_RISK"]
        old["timing_warnings"]=[]
        got=pre_calibration(old)
        self.assertFalse(got["review"])
        self.assertTrue(old["review"])

    def test_bad_extent_rejected(self):
        old=base();got=deepcopy(old);got["lines"][0]["end"]=90
        with self.assertRaises(ValueError):
            verify_result(got,old)

    def test_gate_rejects_hidden_errors(self):
        old=dict(errors=20,chars=100,check=40,lines=100,hit100=80,units=100,
                 unchecked_misses=10,unchecked=100,severe_unchecked=2)
        new={**old,"errors":14,"check":24,"unchecked_misses":11}
        self.assertFalse(eligibility(old,new)[1])
        self.assertTrue(aspirations(new)["cer_below_15"])
        self.assertTrue(aspirations(new)["check_below_25"])

    def test_predict_preserves_frames(self):
        class Model(torch.nn.Module):
            def __init__(self):
                super().__init__();self.p=torch.nn.Parameter(torch.zeros(1))
            def forward(self,x):
                t=x.shape[1];z=x[...,:1].squeeze(-1)*0.
                return dict(char_logits=z[:,:,None].expand(-1,-1,27),
                            onset_logits=z,offset_logits=z,log_duration=z,vad_logits=z)
        got=predict(Model(),torch.zeros(31,768),block=7,context=3)
        self.assertEqual(got["char"].shape,(31,27))
        self.assertTrue(np.allclose(got["edges"][:,2],10.))


if __name__=="__main__":
    unittest.main()
