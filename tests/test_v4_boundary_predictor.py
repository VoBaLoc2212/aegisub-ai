import io
import json
import unittest
from copy import deepcopy

import numpy as np
import torch

from aegisub_ai.lyrics import v4_boundary_predictor as bp
from aegisub_ai.lyrics import v4_boundary_benchmark as bench
from aegisub_ai.lyrics.v4_coverage import PhraseWindow
from aegisub_ai.lyrics.v4_boundary_sensitivity import SongWindows


def line(times,sid,recovered=False):
    words=[dict(start=a,end=b,text="ka",plain=False,prob=.9,dip=0.,segment=sid)
           for a,b in times]
    return dict(start=times[0][0],end=times[-1][1],text="".join(w["text"] for w in words),
                words=words,source_index=sid,source_indices=[sid],review=False,
                review_reasons=[],recovered=recovered)


def result(*lines):
    return dict(duration=1000,lines=list(lines),
                transcript=[dict(rows=[i],japanese="synthetic") for i in range(len(lines))])


def p():
    return np.full((500,2),.4,dtype=np.float32)


def fake_event(key,a,b,previous=None,gap=False):
    return dict(event_key=key,source_line=len(key),disposition="retained",
                first_text_cs=a,last_text_cs=b,start_eligible=True,end_eligible=True,
                gap_eligible=gap,previous_event_key=previous)


class BoundaryPredictorTests(unittest.TestCase):
    def test_audit_stream_and_scope(self):
        pair=dict(pair_id="private-fixture",events=[],split="train")
        payload=dict(schema_version=1,split="train",pairs=[pair],aggregate={})
        self.assertEqual(list(bp.audited_pairs(io.StringIO(json.dumps(payload)))),[pair])
        with self.assertRaises(ValueError):
            list(bp.audited_pairs(io.StringIO(json.dumps(dict(payload,split="test")))))
        with self.assertRaises(ValueError):
            list(bp.audited_pairs(io.StringIO('{"pairs":[{"bad":true}],"schema_version":1')))

    def test_stream_projection_only_eligible_geometry(self):
        event=dict(fake_event("a",100,200),private_payload="not emitted")
        pair=dict(pair_id="fixture",split="train",scope="timing_and_recognition",
                  events=[event,dict(disposition="excluded",private_payload="not emitted")])
        payload=dict(schema_version=1,split="train",pairs=[pair],aggregate={})
        rows=list(bp.audited_pairs(io.StringIO(json.dumps(payload)),retain_only=True))
        self.assertEqual(rows[0]["_event_count"],2)
        self.assertEqual(rows[0]["events"],[fake_event("a",100,200)])
    def test_training_positions_exclude_unlabeled_and_boundary(self):
        pair=dict(split="train",scope="timing_and_recognition",audio_duration_cs=1000,
                  events=[fake_event("a",100,300),fake_event("b",450,700,"a",True),
                          dict(disposition="quarantined",first_text_cs=40,last_text_cs=80)])
        a=bp.training_indices(pair,500,np.random.default_rng(931))
        b=bp.training_indices(pair,500,np.random.default_rng(931))
        for got,again,expected in zip(a,b,([50,225],[150,350])):
            ch,pos,neg=got
            self.assertListEqual(pos.tolist(),expected)
            np.testing.assert_array_equal(neg,again[2])
            self.assertEqual(len(neg),6)
            self.assertTrue(all(56<=t<345 for t in neg))
            self.assertTrue(all(abs(t-bound)>5 for t in neg for bound in (50,150,225,350)))
        with self.assertRaises(ValueError):
            bp.training_indices(dict(pair,split="validation"),500,np.random.default_rng(931))

    def test_weak_pair_zero_supervision(self):
        pair=dict(split="train",scope="recognition_only",events=[])
        self.assertIsNone(bp.training_indices(pair,500,np.random.default_rng(931)))

    def test_acoustic_features_deterministic_context(self):
        a=np.zeros((12,bp.DIM),dtype="float32")
        b=np.tile(np.arange(12,dtype="float32")[:,None],(1,bp.DIM))
        z=bp.features_at(a,b,[0,5,11])
        self.assertEqual(z.shape,(3,bp.INPUT_DIM))
        self.assertEqual(z[:,2*bp.DIM].tolist(),[4.,8.,4.])
        self.assertEqual(bp.features_at(a,b,[5]).tolist(),z[1:2].tolist())

    def test_fixed_fit_and_prediction_synthetic(self):
        rng=np.random.default_rng(42)
        x=rng.normal(size=(16,bp.INPUT_DIM)).astype("float32")
        heads=np.repeat([0,1],8)
        targets=np.tile([0,1],8).astype("float32")
        was=torch.are_deterministic_algorithms_enabled()
        try:
            m,a,b,counts=bp.fit_boundary(x,heads,targets)
            m2,a2,b2,_=bp.fit_boundary(x,heads,targets)
            self.assertEqual(counts["epochs"],bp.EPOCHS)
            self.assertEqual(counts["updates"],bp.EPOCHS)
            for x1,x2 in zip(m.parameters(),m2.parameters()):
                self.assertTrue(torch.equal(x1,x2))
            raw=rng.normal(size=(16,bp.DIM)).astype("float32")
            prob=bp.predict_boundary(m,a,b,raw,raw)
            np.testing.assert_array_equal(prob,bp.predict_boundary(m2,a2,b2,raw,raw))
        finally:
            torch.use_deterministic_algorithms(was)

    def test_no_change_and_endpoint_move_both_directions(self):
        base=result(line([(100,140),(140,200)],0))
        original=deepcopy(base)
        out,c=bp.intervene(base,p(),"endpoint")
        self.assertIs(out,base)
        self.assertEqual(c["unchanged_songs"],1)
        prob=p();prob[45,0]=.95;prob[105,1]=.95
        got,c=bp.intervene(base,prob,"endpoint")
        self.assertEqual((got["lines"][0]["start"],got["lines"][0]["end"]),(90,210))
        self.assertEqual(c["start_moved"],1)
        self.assertEqual(c["end_moved"],1)
        self.assertEqual(base,original)
        self.assertTrue(bp.valid_result(got))
        # Reverse direction also works.
        prob=p();prob[55,0]=.95;prob[95,1]=.95
        got,_=bp.intervene(base,prob,"endpoint")
        self.assertEqual((got["lines"][0]["start"],got["lines"][0]["end"]),(110,190))

    def test_infeasible_bounds_and_recovered_skip(self):
        base=result(line([(100,120)],0),line([(120,145)],1,True))
        prob=p();prob[65,0]=.99;prob[70,1]=.99
        got,c=bp.intervene(base,prob,"endpoint")
        self.assertIs(got,base)
        self.assertEqual(c["recovered_skipped"],1)
        invalid=result(line([(100,150)],0),line([(130,180)],1))
        got,c=bp.intervene(invalid,prob,"split_merge")
        self.assertIs(got,invalid)
        self.assertEqual(c["invalid_fallback"],1)

    def test_split_existing_word_boundary_and_keep_transcript(self):
        base=result(line([(100,120),(120,140),(140,160),(180,200),(200,220),(220,240)],0))
        prob=p();prob[80,1]=.95;prob[90,0]=.95
        got,c=bp.intervene(base,prob,"split_merge")
        self.assertEqual(c["split"],1)
        self.assertEqual([len(l["words"]) for l in got["lines"]],[3,3])
        self.assertEqual(got["transcript"][0]["rows"],[0,1])
        self.assertTrue(bp.valid_result(got))
        self.assertEqual(bp._tokens(got["lines"]),bp._tokens(base["lines"]))

    def test_merge_short_gap_and_no_duplicate_units(self):
        base=result(line([(100,130),(130,160)],0),line([(170,200),(200,235)],1))
        prob=np.full((500,2),.1,dtype=np.float32)
        got,c=bp.intervene(base,prob,"split_merge")
        self.assertEqual(c["merged"],1)
        self.assertEqual(len(got["lines"]),1)
        self.assertTrue(bp.valid_result(got))
        self.assertEqual(got["transcript"][0]["rows"],[0])
        self.assertEqual(got["transcript"][1]["rows"],[0])
        self.assertEqual(bp._tokens(got["lines"]),bp._tokens(base["lines"]))

    def test_no_merge_recovered_and_sustained_ending(self):
        base=result(line([(100,250)],0),line([(260,300)],1,True))
        got,c=bp.intervene(base,np.full((500,2),.1,dtype=np.float32),"split_merge")
        self.assertIs(got,base)
        self.assertEqual(c["merged"],0)
        self.assertEqual(c["split"],0)

    def test_full_signed_errors_not_tolerance_conditioned(self):
        s=SongWindows((PhraseWindow("r",100,200),),
                      (PhraseWindow("p",70,250),),{"r":2})
        report=bench.all_pair_error([s])
        self.assertEqual(report["start_signed_ms"]["median"],-300)
        self.assertEqual(report["end_signed_ms"]["median"],500)

    def test_no_test_feature_read(self):
        with self.assertRaises(ValueError):
            bench.paired_features({"split":"test"},{},split="test")
        with self.assertRaises(SystemExit):
            bench.main(["--split","test"])


if __name__=="__main__":
    unittest.main()
