"""Synthetic-only tests for #40 fixed candidate filter replay."""
import io
import math
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from unittest.mock import patch

import numpy as np

from aegisub_ai.lyrics import v4_filter_benchmark as f
from aegisub_ai.lyrics import v4_decode as dec
from aegisub_ai.lyrics.v4_nbest import SEARCH_POLICIES


def item(ratio=1., edit=.2, deltas=(.02,.04), timing=True, proposal=True):
    return dict(ratio=ratio,edit=edit,deltas=deltas,
                proposal={} if proposal else None,
                timing={"sparse":timing,"aligned":False})


def word(text,start,end,index=0):
    return dict(text=text,start=start,end=end,prob=.3,segment=index,plain=False)


def baseline():
    return dict(duration=100,lines=[dict(start=10,end=70,label="line",text="kana",
                words=[word("ka",10,38),word("na",38,70)],review=True,
                review_reasons=["LOW_ONSET_STRENGTH"],source_index=0)],
                transcript=[dict(rows=[0])])


def view(text):
    p=np.full((50,27),-14.,dtype=np.float32);p[:,dec.BLANK]=0.
    for t,c in zip((6,10,20,25),dec.ids_of(text)):
        p[t,dec.BLANK]=-14.;p[t,c]=0.
    z=np.zeros((50,3),dtype=np.float32);z[:,2]=14
    z[5,0]=.9;z[20,:2]=.98;z[35,1]=.9
    return dict(char=p,edges=z,vad=np.full(50,.9))


LEX={"ka":10,"na":10,"ma":10,"ta":10}
CFG=dict(mode="sparse",radius=3,delta=0.,min_delta=-.025,prob=0.,edit=.45,flag_only=True)


class FilterTests(unittest.TestCase):
    def test_one_factor_only(self):
        for name,policy in f.POLICIES.items():
            changed=[k for k,v in f.policy_dict(policy).items()
                     if v!=f.policy_dict(f.POLICIES["F0"])[k]]
            self.assertEqual(len(changed),int(name!="F0"))

    def test_exact_inclusive_thresholds(self):
        base=f.POLICIES["F0"]
        self.assertIsNone(f.filter_reason(item(.70,.45,(-.025, .03)),base))
        self.assertIsNone(f.filter_reason(item(1.12,.45,(.1,-.025)),base))
        for values,reason in [
                (item(math.nextafter(.70,0.)),"length_ratio"),
                (item(math.nextafter(1.12,2.)),"length_ratio"),
                (item(edit=math.nextafter(.45,1.)),"edit_distance"),
                (item(deltas=(math.nextafter(-.025,-1.),.1)),"paired_view_delta")]:
            self.assertEqual(f.filter_reason(values,base),reason)

    def test_length_isolates_lower_and_upper(self):
        for name,ratio in [("F1a",.65),("F1b",1.18)]:
            i=item(ratio=ratio)
            self.assertEqual(f.filter_reason(i,f.POLICIES["F0"]),"length_ratio")
            self.assertIsNone(f.filter_reason(i,f.POLICIES[name]))
            self.assertEqual(f.filter_reason(i,f.POLICIES["F1b" if name=="F1a" else "F1a"]),
                             "length_ratio")
        # A passed length check does not waive subsequent edit or view checks.
        self.assertEqual(f.filter_reason(item(.65,.5),f.POLICIES["F1a"]),"edit_distance")
        self.assertEqual(f.filter_reason(item(.65,.3,(-.08,.8)),f.POLICIES["F1a"]),
                         "paired_view_delta")

    def test_edit_and_conflicting_views(self):
        self.assertIsNone(f.filter_reason(item(edit=.50),f.POLICIES["F2"]))
        self.assertEqual(f.filter_reason(item(edit=.50,deltas=(-.04,3.)),
                                          f.POLICIES["F2"]),"paired_view_delta")
        self.assertIsNone(f.filter_reason(item(deltas=(-.04,.1)),f.POLICIES["F3"]))
        self.assertEqual(f.filter_reason(item(deltas=(-.08,3.)),f.POLICIES["F3"]),
                         "paired_view_delta")

    def test_hard_guards_immutable_and_nonfinite(self):
        for p in f.POLICIES.values():
            for reason in f.IMMUTABLE:
                self.assertEqual(f.filter_reason({"immutable":reason},p),reason)
            self.assertEqual(f.filter_reason(item(deltas=(math.inf,.2)),p),"nonfinite_view_delta")
            self.assertEqual(f.filter_reason(item(deltas=(math.nan,.2)),p),"nonfinite_view_delta")
            self.assertEqual(f.filter_reason(item(proposal=False),p),"segmentation")

    def test_timing_guard_only_tightens(self):
        i=item(timing=False)
        self.assertIsNone(f.filter_reason(i,f.POLICIES["F0"]))
        self.assertEqual(f.filter_reason(i,f.POLICIES["F4"]),"timing_eligibility")
        self.assertIsNone(f.filter_reason(item(timing=True),f.POLICIES["F4"]))

    def test_rewrite_validation_rejects_invalid_words_and_overlap(self):
        old=baseline()["lines"][0]
        self.assertTrue(f.valid_rewrite(old,old,"kana",0))
        for field,value in [("start",0),("end",74),("words",[])]:
            self.assertFalse(f.valid_rewrite(old,{**old,field:value},"kana",0))
        bad=deepcopy(old);bad["words"][1]["start"]=37
        self.assertFalse(f.valid_rewrite(old,bad,"kana",0))
        bad=deepcopy(old);bad["words"][1]["segment"]=1
        self.assertFalse(f.valid_rewrite(old,bad,"kana",0))
        self.assertFalse(f.valid_rewrite(old,old,"kama",0))
        self.assertFalse(f.valid_rewrite({**old,"recovered":True},old,"kana",0))

    def test_full_e2_candidate_identity_baseline_and_replay(self):
        for r,g in [(view("kana"),view("kana")),
                    (view("kama"),view("kama")),(view("kama"),view("kana"))]:
            base=baseline()
            line=dec.pre_calibration(base["lines"][0])
            tr=dec.DecoderTrace()
            pp=dec.proposals(line,r,g,LEX,trace=tr,phrase_index=0,
                             search_policy=SEARCH_POLICIES["E2"])
            dec.design(base,r,g,[pp],CFG,LEX,trace=tr)
            old=tr.to_dict()
            full=[f.materialize(line,old["phrases"][0],r,g,None,LEX,0)]
            returned,trace=f.replay_filter(old,full,f.POLICIES["F0"])
            self.assertEqual(returned,[pp])
            f.check_baseline_filter(trace.to_dict(),old)
            result,_=dec.design(base,r,g,returned,CFG,LEX,trace=trace)
            self.assertEqual(trace.to_dict(),old)
            for p in f.POLICIES.values():
                cand,t=f.replay_filter(old,full,p)
                got,_=dec.design(base,r,g,cand,CFG,LEX,trace=t)
                self.assertEqual(f.frozen_identity(t.to_dict()),f.frozen_identity(old))
                dec.verify_result(got,base)
            self.assertEqual(old,tr.to_dict())

    def test_guard_empty_recovered_invalid_does_not_resurrect(self):
        for changes in [{"words":[]},{"recovered":True},{"start":104,"end":105}]:
            base=baseline()
            line=base["lines"][0];line.update(changes)
            r=g=view("kana")
            tr=dec.DecoderTrace()
            pp=dec.proposals(line,r,g,LEX,trace=tr,phrase_index=0,
                             search_policy=SEARCH_POLICIES["E2"])
            old=tr.to_dict()
            full=[f.materialize(line,old["phrases"][0],r,g,None,LEX,0)]
            for p in f.POLICIES.values():
                got,t=f.replay_filter(old,full,p)
                self.assertEqual(got,[pp])
                self.assertEqual(t.to_dict(),old)

    def test_short_phrase_stratum_separate(self):
        rows=[{"phrase_id":"p0","baseline_text":"ab"},{"phrase_id":"p1","baseline_text":"a"*11}]
        s=dict(reference_chars=4,incumbent_edits=2,generated_min_edits=0,
               surviving_min_edits=1,applied_edits=2,
               generated_candidate_exact_hit=True,surviving_candidate_exact_hit=False,
               changed=False,harmed=False)
        score={"private":{"phrases":[{"phrase_id":"p0",**s},{"phrase_id":"p1",**s}]}}
        c=f.short_count(rows,score,"F0")
        self.assertEqual(c["matched"],1);self.assertEqual(c["reference_chars"],4)
        self.assertEqual(c["generated_exact"],1);self.assertEqual(c["surviving_exact"],0)

    def test_paired_harm_to_f0_correct(self):
        old=dict(phrase_id="p0",reference_id="r0",reference_chars=4,incumbent_edits=2,
                 applied_edits=0,applied_candidate_id="c0")
        changed={**old,"applied_edits":1,"applied_candidate_id":"c1"}
        c=f.applied_paired({"s":[old]},{"s":[changed]})
        self.assertEqual((c["worsened"],c["new_damage_to_f0_exact"],c["gross_lost"]),(1,1,1))

    def test_cli_rejects_test_and_unknown_arm(self):
        for args in [["--arm","control","--split","test"],["--arm","test"]]:
            with patch.object(f,"benchmark",side_effect=AssertionError("benchmark called")),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                f.main(args)
        with self.assertRaises(ValueError):
            f.output_path("test")


if __name__=="__main__":
    unittest.main()
