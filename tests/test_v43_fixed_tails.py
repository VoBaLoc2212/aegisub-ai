"""Synthetic-only fixed B5 endpoint tail and persistent identity tests."""
import io
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from fractions import Fraction
from unittest.mock import patch

from aegisub_ai.lyrics import v43_fixed_tails as t
from aegisub_ai.lyrics.v4_coverage import PhraseWindow


def predicted(ident,a,b,trackable=True,old=None):
    return dict(phrase_id=ident,start_cs=a,end_cs=b,trackable=trackable,
                baseline_phrase_id=(ident if old is None else old) if trackable else None)


def movement(old,pred,*,edge=None,displacement=0):
    def side(k,cs):
        if edge==k and displacement:
            return dict(original_cs=cs,proposal_cs=cs+displacement,accepted_cs=cs+displacement,
                        reason="accepted",current_score=.5,proposal_score=.80,second_best_score=.77)
        return dict(original_cs=cs,proposal_cs=None,accepted_cs=cs,reason="disabled",
                    current_score=None,proposal_score=None,second_best_score=None)
    return dict(phrase_id=old["phrase_id"],start=side("start",old["start_cs"]),
                end=side("end",old["end_cs"]),trackable=pred is not None,
                final_start_cs=pred["start_cs"] if pred else None,
                final_end_cs=pred["end_cs"] if pred else None)


def fixture():
    refs=[dict(phrase_id="r0",start_cs=0,end_cs=100),
          dict(phrase_id="r1",start_cs=110,end_cs=210)]
    base=[predicted("p0",0,99),predicted("p1",110,210)]
    variants={}
    for m in t.MODES:
        variants[m]=dict(counts={"lines":2,"reference_lines":2},predictions=deepcopy(base),
                         movements=[movement(p,p) for p in base])
    return dict(song_id="private-song",group_id="private-group",duration_cs=300,
                references=refs,variants=variants)


class FixedTailTests(unittest.TestCase):
    def test_touching_no_b5_overlap_exact_tolerance(self):
        refs=t.windows([dict(phrase_id="r",start_cs=0,end_cs=10)])
        preds=t.windows([dict(phrase_id="p",start_cs=10,end_cs=20)])
        b=t.b5(refs,preds)
        self.assertEqual(b["counts"]["matched"],0)
        self.assertEqual(b["counts"]["zero_overlap_references"],1)
        self.assertEqual(t.event_errors(refs,preds,"start",10),[100])
        self.assertEqual(t.event_errors(refs,preds,"start",9),[])
        e=t.event_summary([100],1,1)
        self.assertEqual((e["tp"],e["fp"],e["fn"],e["f1_exact"]),(1,0,0,"1"))

    def test_exact_50ms_equality(self):
        refs=t.windows([dict(phrase_id="r",start_cs=0,end_cs=20)])
        preds=t.windows([dict(phrase_id="p",start_cs=5,end_cs=25)])
        self.assertEqual(t.event_errors(refs,preds,"start",5),[50])
        self.assertEqual(t.event_errors(refs,preds,"end",5),[50])
        self.assertEqual(t.event_errors(refs,preds,"end",4),[])

    def test_many_to_many_chain_stable_tie_resolution(self):
        refs=[dict(phrase_id="r0",start_cs=0,end_cs=20),
              dict(phrase_id="r1",start_cs=10,end_cs=30),
              dict(phrase_id="r2",start_cs=25,end_cs=45)]
        preds=[dict(phrase_id="p0",start_cs=0,end_cs=30),
               dict(phrase_id="p1",start_cs=5,end_cs=25),
               dict(phrase_id="p2",start_cs=20,end_cs=45)]
        a=t.b5(t.windows(refs),t.windows(preds))
        b=t.b5(t.windows(list(reversed(refs))),t.windows(list(reversed(preds))))
        self.assertEqual(a["pairs"],b["pairs"])
        self.assertEqual(a["counts"]["matched"],3)

    def test_rematch_switch_does_not_erase_fixed_harm(self):
        song=fixture();base=song["variants"]["B0"]["predictions"]
        # The final windows happen to swap position; input endpoint switch
        # remains disabled in this synthetic example. Persistent IDs stay fixed.
        p0=predicted("p0",110,210);p1=predicted("p1",0,99)
        v=song["variants"]["B2"];v["predictions"]=[p1,p0]
        v["movements"]=[movement(base[1],p1),movement(base[0],p0)]
        result=t.analyze([song],split="validation")
        b=result["variants"]["B2"]
        self.assertEqual(b["rematch_churn"]["switched_pair"],2)
        self.assertEqual(b["fixed"]["end"]["worsened"],2)
        self.assertEqual(b["fixed"]["end"]["measured_pairs"],2)
        self.assertEqual(b["geometry"]["positive_overlap_lost"],2)
        self.assertEqual(b["rematched"]["end"]["absolute_ms"]["median"],
                         result["variants"]["B0"]["rematched"]["end"]["absolute_ms"]["median"])
        self.assertNotIn("private-song",str(result))
        self.assertNotIn("private-group",str(result))

    def test_prediction_reordering_keeps_frozen_assignment(self):
        song=fixture()
        frozen=t.freeze_baseline([song],split="validation")
        v=song["variants"]["B1"]
        v["predictions"].reverse();v["movements"].reverse()
        got=t.analyze([song],split="validation",frozen=frozen)
        self.assertEqual(got["variants"]["B1"]["rematch_churn"]["same_pair"],2)
        self.assertEqual(got["variants"]["B1"]["fixed"]["start"]["unchanged"],2)
        self.assertTrue(got["paired_evidence_complete"])
        bad=deepcopy(frozen);bad["songs"][0]["pairs"][0]["baseline_phrase_id"]="p1"
        with self.assertRaisesRegex(ValueError,"Frozen baseline"):
            t.analyze([song],split="validation",frozen=bad)

    def test_untrackable_explicitly_missing_fixed_pair(self):
        song=fixture();base=song["variants"]["B0"]["predictions"]
        v=song["variants"]["B2"]
        v["predictions"]=[predicted("untracked-B2-0",0,99,False),base[1]]
        v["movements"]=[movement(base[0],None),movement(base[1],base[1])]
        got=t.analyze([song],split="validation");r=got["variants"]["B2"]
        self.assertEqual((r["fixed"]["end"]["expected_pairs"],r["fixed"]["end"]["measured_pairs"],
                          r["fixed"]["end"]["untrackable_pairs"]),(2,1,1))
        self.assertEqual(r["rematch_churn"]["rematched_untrackable_prediction"],1)
        self.assertFalse(got["paired_evidence_complete"])
        self.assertFalse(got["guard_risk_support"]["EP-B5"]["supported"])

    def test_duplicate_persistent_and_bad_trace_rejected(self):
        song=fixture();v=song["variants"]["B1"]
        v["predictions"][1]["baseline_phrase_id"]="p0"
        with self.assertRaisesRegex(ValueError,"Ambiguous duplicate"):
            t.analyze([song],split="validation")
        song=fixture();v=song["variants"]["B1"]
        v["movements"][0]["final_start_cs"]=10
        with self.assertRaisesRegex(ValueError,"Movement final"):
            t.analyze([song],split="validation")

    def test_prespecified_iou_duration_gap_equalities(self):
        self.assertEqual(t.iou_bin(Fraction(1,4)),"le_025")
        self.assertEqual(t.iou_bin(Fraction(1,2)),"gt_025_le_050")
        self.assertEqual(t.iou_bin(Fraction(3,4)),"gt_050_le_075")
        w=PhraseWindow("a",0,20)
        self.assertEqual(t.duration_bin(w),"le200ms")
        self.assertEqual(t.nearest_gap_bin(w,{"a":w}),"no_neighbor")
        self.assertEqual(t.nearest_gap_bin(w,{"a":w,"b":PhraseWindow("b",20,30)}),"touching")
        self.assertEqual(t.nearest_gap_bin(w,{"a":w,"b":PhraseWindow("b",19,30)}),"overlap")
        self.assertEqual(t.nearest_gap_bin(w,{"a":w,"b":PhraseWindow("b",40,55)}),"positive_le_200ms")
        self.assertEqual(t.nearest_gap_bin(w,{"a":w,"b":PhraseWindow("b",41,55)}),"positive_201_500ms")

    def test_fixed_tail_strict_threshold_and_crossings(self):
        r=PhraseWindow("r",100,200);a=PhraseWindow("a",50,150);b=PhraseWindow("b",160,260)
        refs={"r":r,"other":PhraseWindow("other",220,230)}
        row=t.paired_row(r,a,b,refs,"end")
        q=t.paired_summary([row],1)
        self.assertEqual(q["paired_baseline"]["absolute_gt_ms"]["500"],0)
        self.assertEqual(q["variant"]["absolute_gt_ms"]["500"],1)
        self.assertEqual(q["tail_transitions"]["500"]["newly_above"],1)
        self.assertEqual(q["crossings"]["crossed_matched_annotation"],1)
        self.assertEqual(q["crossings"]["crossed_foreign"],1)

    def test_guard_margin_displacement_equality_and_support(self):
        m=dict(original_cs=100,accepted_cs=116,proposal_score=.75,current_score=.60,second_best_score=.70)
        self.assertEqual(t.margin(m),Fraction(5,100))
        self.assertEqual(t.risk_bin(m,"margin"),"at_least_005")
        self.assertEqual(t.risk_bin(m,"displacement"),"at_most_16cs")
        self.assertEqual(t.risk_bin({**m,"accepted_cs":117},"displacement"),"above_16cs")
        self.assertEqual(t.risk_bin({**m,"second_best_score":.71},"margin"),"below_005")
        self.assertEqual(t.risk_bin({**m,"current_score":None},"margin"),"missing_margin")
        r=PhraseWindow("r",100,200);a=PhraseWindow("a",100,250);b=PhraseWindow("b",100,270)
        row=t.paired_row(r,a,b,{"r":r},"end")
        self.assertTrue(t.risk_support(t.paired_summary([row]*5,5))["supported"])
        self.assertFalse(t.risk_support(t.paired_summary([row]*4,4))["supported"])
        self.assertFalse(t.risk_support(t.paired_summary([row]*5,6))["supported"])

    def test_empty_stats_missing_not_zero_error(self):
        q=t.paired_summary([],3)
        self.assertEqual(q["untrackable_pairs"],3)
        self.assertIsNone(q["variant"]["absolute_ms"]["median"])
        self.assertIsNone(q["net_absolute_delta_ms"])

    def test_no_test_or_retry_command(self):
        with patch.object(t,"prepare",side_effect=AssertionError("prepared")),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            t.main(["prepare","--attempt","1","--protocol-sha256","a"*64,
                    "--commit","b"*40,"--split","test"])
        with self.assertRaises(ValueError):
            t.analyze([fixture()],split="test")
        with self.assertRaises(ValueError):
            t.folder(2)


if __name__=="__main__":
    unittest.main()
