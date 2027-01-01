"""Synthetic only: proposal accounting and exact decoder parity."""
import json
import unittest
from copy import deepcopy
from unittest.mock import patch

import numpy as np

from aegisub_ai.lyrics import v4_decode as dec


def word(t,a,b,i=0):
    return dict(text=t,start=a,end=b,prob=.3,segment=i,plain=False)


def baseline():
    return dict(duration=100,lines=[dict(start=10,end=70,label="line",text="kana",
                words=[word("ka",10,38),word("na",38,70)],review=True,
                review_reasons=["LOW_ONSET_STRENGTH"],source_index=0)],
                transcript=[dict(rows=[0])])


def view(text="kana"):
    # Strong alternating character/blank acoustic evidence; no real media.
    p=np.full((50,27),-14.,dtype=np.float32);p[:,dec.BLANK]=0.
    for t,c in zip((6,10,20,25),dec.ids_of(text)):
        p[t,dec.BLANK]=-14.;p[t,c]=0.
    z=np.zeros((50,3),dtype=np.float32);z[:,2]=14
    z[5,0]=.9;z[20,:2]=.98;z[35,1]=.9
    return dict(char=p,edges=z,vad=np.full(50,.9))


LEX={"ka":10,"na":10,"ma":10,"ta":10,"ra":10}
CFG=dict(mode="sparse",radius=3,delta=0.,min_delta=-.025,prob=0.,edit=.45,flag_only=True)


class DecoderTraceTests(unittest.TestCase):
    def capture(self,line,r=None,f=None,**kwargs):
        r=view() if r is None else r
        f=r if f is None else f
        trace=dec.DecoderTrace()
        items=dec.proposals(line,r,f,LEX,trace=trace,phrase_index=0,**kwargs)
        ref=dec.proposals(line,r,f,LEX,**kwargs)
        self.assertEqual(items,ref)
        out=trace.to_dict()
        self.assertEqual(out["generation_counts"]["unique"],
                         out["generation_counts"]["rejected"]+out["generation_counts"]["survived"])
        json.dumps(out,allow_nan=False)
        return items,trace,out["phrases"][0]

    def test_greedy_agreement_deduplicates_sources_and_skips_beam(self):
        with patch.object(dec,"prefix_beam",side_effect=AssertionError("beam called")):
            items,tr,p=self.capture(baseline()["lines"][0])
        self.assertFalse(items)
        self.assertEqual(p["generation_skips"],[
            dict(stage="beam",reason="greedy_agreement"),
            dict(stage="candidate_scoring",reason="greedy_agreement")])
        self.assertEqual(len(p["candidates"]),1)
        c=p["candidates"][0]
        self.assertEqual((c["candidate_id"],c["text"],c["sources"],c["reason"]),
                         ("p0:c0","kana",["raw_greedy","foreground_greedy","mixed_greedy"],"same_as_baseline"))
        self.assertEqual(tr.to_dict()["generation_counts"]["skipped_searches"],2)

    def test_early_recovered_empty_and_invalid_window_do_not_generate(self):
        for change,reason in [({"recovered":True},"recovered"),({"words":[]},"empty_baseline"),
                              ({"start":104,"end":105},"invalid_window")]:
            line={**baseline()["lines"][0],**change}
            with patch.object(dec,"greedy_ids",side_effect=AssertionError("greedy called")):
                items,tr,p=self.capture(line)
            self.assertEqual(p["generation_skips"],[dict(stage="all",reason=reason)])
            self.assertEqual(p["candidates"],[])
            self.assertEqual(tr.to_dict()["generation_counts"]["unique"],0)

    def test_actual_paired_acoustic_rejection(self):
        _,tr,p=self.capture(baseline()["lines"][0],view("kama"),view("kana"))
        c=next(c for c in p["candidates"] if c["text"]=="kama")
        self.assertEqual(c["outcome"],"rejected")
        self.assertEqual(c["reason"],"paired_view_delta")
        self.assertLess(c["view_deltas"][1],-.025)
        self.assertIn("raw_greedy",c["sources"])

    def test_actual_applied_trace_and_exact_result_matrix_check_parity(self):
        old=baseline();r=f=view("kama")
        items,tr,p=self.capture(old["lines"][0],r,f)
        self.assertEqual(len(items),1)
        self.assertEqual(p["candidates"][0]["sources"],
                         ["raw_greedy","foreground_greedy","mixed_greedy","mixed_beam"])
        got,matrix=dec.design(old,r,f,[items],CFG,LEX,trace=tr)
        want,m=dec.design(old,r,f,[items],CFG,LEX)
        self.assertEqual(got,want);np.testing.assert_array_equal(matrix,m)
        self.assertEqual(got["lines"][0]["text"],"kama")
        self.assertEqual(got["lines"][0]["review"],True)
        self.assertEqual(dec.calibrate(got,[.01],.3,old),dec.calibrate(want,[.01],.3,old))
        row=tr.to_dict()["design_runs"][0]["phrases"][0]
        self.assertEqual(row["applied_candidate_id"],p["candidates"][0]["candidate_id"])
        self.assertIsNone(row["fallback_reason"])
        self.assertEqual(row["candidates"][0]["outcome"],"applied")
        # Second config is a separate decision; it cannot mutate first-run records.
        got2,m2=dec.design(old,r,f,[items],{**CFG,"mode":"none"},LEX,trace=tr)
        want2,mw2=dec.design(old,r,f,[items],{**CFG,"mode":"none"},LEX)
        self.assertEqual(got2,want2);np.testing.assert_array_equal(m2,mw2)
        runs=tr.to_dict()["design_runs"]
        self.assertEqual(runs[1]["phrases"][0]["fallback_reason"],"mode_none")
        self.assertEqual(runs[1]["counts"]["not_evaluated"],1)
        self.assertEqual(runs[0]["counts"]["applied"],1)

    def test_invalid_spans_are_generation_survivor_then_aligned_rejection(self):
        old=baseline();r=f=view("kama")
        with patch.object(dec,"unit_spans",return_value=None):
            items,tr,p=self.capture(old["lines"][0],r,f)
        self.assertEqual(p["candidates"][0]["outcome"],"survived")
        self.assertIsNone(p["candidates"][0]["spans"])
        cfg={**CFG,"mode":"aligned"}
        got,matrix=dec.design(old,r,f,[items],cfg,LEX,trace=tr)
        want,m=dec.design(old,r,f,[items],cfg,LEX)
        self.assertEqual(got,want);np.testing.assert_array_equal(matrix,m)
        row=tr.to_dict()["design_runs"][0]["phrases"][0]
        self.assertEqual(row["fallback_reason"],"all_candidates_rejected")
        self.assertEqual(row["candidates"][0]["reason"],"aligned_missing_spans")

    def test_first_rejection_and_unchanged_rank_tie_order(self):
        old=baseline();r=f=view("kama")
        greedy=["kama","kata","kara"]
        def make(trace=None):
            with patch.object(dec,"greedy_ids",side_effect=[dec.ids_of(x) for x in greedy]), \
                 patch.object(dec,"prefix_beam",return_value=dec.ids_of("kama")), \
                 patch.object(dec,"ctc_score",side_effect=lambda v,ids,b: 0 if dec.text_of(ids)=="kana" else 1), \
                 patch.object(dec,"viterbi_probability",return_value=.9), \
                 patch.object(dec,"unit_spans",return_value=None):
                return dec.proposals(old["lines"][0],r,f,LEX,trace=trace,phrase_index=0)
        t1=dec.DecoderTrace();t2=dec.DecoderTrace()
        pp=make(t1)
        self.assertEqual(pp,make(t2));self.assertEqual(pp,make());self.assertEqual(t1.to_dict(),t2.to_dict())
        expected=[dec.text_of(ids) for ids in {tuple(dec.ids_of(x)) for x in greedy}]
        self.assertEqual(["".join(e["units"]) for e in pp],expected)
        cs=sorted(t1.to_dict()["phrases"][0]["candidates"],key=lambda c:c["rank"])
        self.assertEqual([c["text"] for c in cs],expected)
        # All thresholds fail; the actual first threshold is the sole attribution.
        cfg={**CFG,"delta":2,"min_delta":2,"prob":2,"edit":0}
        out,_=dec.design(old,r,f,[pp],cfg,LEX,trace=t1)
        d=t1.to_dict()["design_runs"][0]
        self.assertEqual(d["counts"]["rejection_reasons"],{"delta_threshold":3})
        self.assertEqual(d["counts"]["considered"],3)
        self.assertFalse(out["v4"]["corrected_lines"])
        # With permissive config, preserve actual first applied rank; later ones unvisited.
        dec.design(old,r,f,[pp],CFG,LEX,trace=t2)
        row=t2.to_dict()["design_runs"][0]["phrases"][0]
        self.assertEqual([c["outcome"] for c in row["candidates"]],["applied","not_evaluated","not_evaluated"])
        self.assertEqual(row["applied_candidate_id"],cs[0]["candidate_id"])

    def test_generation_filter_first_reason_and_unflagged_beam_skip(self):
        old=baseline();r=f=view("kama")
        old["lines"][0]["review"]=False
        def make(traced):
            with patch.object(dec,"greedy_ids",side_effect=[dec.ids_of(x) for x in ("kama","kata","kana")]), \
                 patch.object(dec,"prefix_beam",side_effect=AssertionError("beam called")), \
                 patch.object(dec,"ctc_score",return_value=0), \
                 patch.object(dec,"viterbi_probability",return_value=.9), \
                 patch.object(dec,"segment_units",side_effect=lambda text,*args: [] if text=="kata" else ["ka","ma"]):
                return dec.proposals(old["lines"][0],r,f,LEX,trace=traced,phrase_index=0)
        tr=dec.DecoderTrace()
        pp=make(tr)
        self.assertEqual(pp,make(None));self.assertEqual(len(pp),1)
        p=tr.to_dict()["phrases"][0]
        self.assertEqual(p["generation_skips"],[dict(stage="beam",reason="mixed_matches_unflagged")])
        self.assertEqual({c["text"]:c["reason"] for c in p["candidates"]},
                         {"kana":"same_as_baseline","kata":"segmentation","kama":None})
        got,m=dec.design(old,r,f,[pp],CFG,LEX,trace=tr)
        want,n=dec.design(old,r,f,[pp],CFG,LEX)
        self.assertEqual(got,want);np.testing.assert_array_equal(m,n)
        row=tr.to_dict()["design_runs"][0]["phrases"][0]
        self.assertEqual(row["fallback_reason"],"flag_only")

    def test_remaining_generation_rejections_are_single_and_counted(self):
        old=baseline();r=f=view("kama")
        for variants,wanted in [
            (("", "k", "bbbb","kara"), {"":"empty_text","k":"length_ratio","bbbb":"edit_distance","kara":None}),
            (("kana","kama","kara","kata"), {"kana":"same_as_baseline","kama":"nonfinite_view_delta","kara":None,"kata":None})
        ]:
            def make(traced):
                with patch.object(dec,"greedy_ids",side_effect=[dec.ids_of(x) for x in variants[:3]]), \
                     patch.object(dec,"prefix_beam",return_value=dec.ids_of(variants[3])), \
                     patch.object(dec,"ctc_score",side_effect=lambda v,ids,b: float("-inf") if dec.text_of(ids)=="kama" else 0), \
                     patch.object(dec,"viterbi_probability",return_value=.9):
                    return dec.proposals(old["lines"][0],r,f,LEX,trace=traced,phrase_index=0)
            tr=dec.DecoderTrace();pp=make(tr)
            self.assertEqual(pp,make(None))
            got=tr.to_dict()
            self.assertEqual({c["text"]:c["reason"] for c in got["phrases"][0]["candidates"]},wanted)
            self.assertEqual(got["generation_counts"]["unique"],
                             got["generation_counts"]["rejected"]+got["generation_counts"]["survived"])

    def test_nonfinite_baseline_and_missing_trace_phrase_fail_safely(self):
        old=baseline();r=f=view("kama")
        with patch.object(dec,"ctc_score",return_value=float("-inf")):
            items,tr,p=self.capture(old["lines"][0],r,f)
        self.assertEqual(p["baseline_scores"],[None,None])
        self.assertEqual(p["candidates"][0]["reason"],"nonfinite_baseline")
        self.assertEqual(items,[])
        with self.assertRaisesRegex(ValueError,"phrase set"):
            dec.design(old,r,f,[[]],CFG,LEX,trace=dec.DecoderTrace())
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            dec.proposals(old["lines"][0],r,f,LEX,trace=tr,phrase_index=0)
        self.assertEqual(tr.to_dict()["generation_counts"]["unique"],1)

    def test_recovered_design_fallback_and_no_generation_preserve_output(self):
        old=baseline();old["lines"][0]["recovered"]=True;r=f=view("kama")
        items,tr,_=self.capture(old["lines"][0],r,f)
        got,m=dec.design(old,r,f,[items],CFG,LEX,trace=tr)
        want,n=dec.design(old,r,f,[items],CFG,LEX)
        self.assertEqual(got,want);np.testing.assert_array_equal(m,n)
        row=tr.to_dict()["design_runs"][0]["phrases"][0]
        self.assertEqual(row["fallback_reason"],"recovered")
        self.assertEqual(row["candidates"],[])


if __name__=="__main__":
    unittest.main()
