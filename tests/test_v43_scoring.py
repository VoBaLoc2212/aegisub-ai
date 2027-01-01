"""Synthetic-only tests for shared V4.3 scoring and workload."""
import io
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from fractions import Fraction
from unittest.mock import patch

from aegisub_ai.lyrics import v43_scoring as s


BASE=dict(errors=1978,chars=11786,check=158,lines=507,hit100=4361,units=5920,
          severe_unchecked=18,unchecked=4431,unchecked_misses=877,reference_lines=363,
          review_units=1635,output_units=6066)
ENDPOINT={**BASE,"errors":1934,"check":161,"hit100":4355,"severe_unchecked":17,
          "unchecked":4393,"unchecked_misses":865,"review_units":1656,"output_units":6049}
SPLIT={**BASE,"errors":1944,"check":184,"lines":588,"hit100":4354,"severe_unchecked":19,
       "unchecked":4350,"unchecked_misses":841,"review_units":1704,"output_units":6054}
SMALL=dict(errors=10,chars=100,check=2,lines=4,hit100=40,units=50,
           severe_unchecked=1,unchecked=10,unchecked_misses=3,reference_lines=3,
           review_units=10,output_units=20)


def work(c,duration=120000,union=20000):
    return {**s.aggregate_workload(c),"duration_cs":duration,
            "unique_flagged_duration_cs":union}


def song(identifier,group,c=SMALL,*,duration=100,intervals=((0,10),(5,15))):
    return dict(song_id=identifier,group_id=group,counts=dict(c),
                duration_cs=duration,flagged_intervals=list(intervals))


def ratio(identifier,group,n,d=10):
    return dict(song_id=identifier,group_id=group,numerator=n,denominator=d)


class SharedScoringTests(unittest.TestCase):
    def test_exact_threshold_equality_and_legacy_comparison(self):
        # Inclusive CER threshold, 0.1 pp down exactly, 0.1 to zero.
        base={**SMALL,"chars":1000,"errors":1}
        q=s._gate_result(base,{**base,"errors":0})
        self.assertTrue(q["legacy_conformance"])
        self.assertTrue(q["exact_gates"]["meaningful"])
        self.assertTrue(q["meaningful_thresholds"]["cer"])
        self.assertTrue(q["eligible"])

    def test_single_failed_quality_gate(self):
        q=s.score_counts(BASE,{**BASE,"errors":1900,"check":159})
        self.assertTrue(q["quality"]["exact_gates"]["meaningful"])
        self.assertFalse(q["quality"]["exact_gates"]["check_nonregression"])
        self.assertFalse(q["quality"]["eligible"])

    def test_conflicting_float_decision_fails_closed(self):
        base={**SMALL,"chars":1000,"errors":10}
        q=s._gate_result(base,{**base,"errors":9})
        self.assertTrue(q["exact_gates"]["meaningful"])
        self.assertFalse(q["legacy_gates"]["meaningful"])
        self.assertFalse(q["legacy_conformance"])
        self.assertFalse(q["eligible"])

    def test_historical_endpoint_and_split_counts(self):
        for candidate,fixed,absolute,extra_units in [(ENDPOINT,True,3,21),(SPLIT,False,26,69)]:
            q=s.score_counts(BASE,candidate,fixed_windows=fixed,stage_admissible=False)
            self.assertEqual(q["metrics"]["check_pct"]["numerator_change"],absolute)
            self.assertEqual(q["workload"]["metrics"]["review_units"]["value_change"],extra_units)
            self.assertEqual(q["metrics"]["check_pct"]["denominator_change"],candidate["lines"]-507)
            self.assertEqual(q["metrics"]["unchecked_miss_pct"]["after"]["denominator"],candidate["unchecked"])
            self.assertTrue(q["quality"]["legacy_conformance"])
            self.assertFalse(q["candidate_eligible"])
            self.assertIsNone(q["workload"]["gates"]["flagged_duration_cs_nonregression"])

    def test_lower_rate_cannot_hide_higher_review_volume(self):
        new={**BASE,"errors":1900,"lines":600,"check":160}
        q=s.score_counts(BASE,new,fixed_windows=False,base_workload=work(BASE),new_workload=work(new))
        self.assertLess(q["metrics"]["check_pct"]["percentage_point_change"],0)
        self.assertEqual(q["metrics"]["check_pct"]["numerator_change"],2)
        self.assertTrue(q["quality"]["eligible"])
        self.assertFalse(q["workload"]["gates"]["check_nonregression"])
        self.assertFalse(q["candidate_eligible"])

    def test_required_workload_missing_and_complete(self):
        new={**BASE,"errors":1900}
        missing=s.score_counts(BASE,new)
        self.assertTrue(missing["quality"]["eligible"])
        self.assertIsNone(missing["workload"]["gates"]["flagged_duration_cs_nonregression"])
        self.assertFalse(missing["candidate_eligible"])
        complete=s.score_counts(BASE,new,base_workload=work(BASE),new_workload=work(new,union=19000))
        self.assertTrue(complete["candidate_eligible"])
        self.assertEqual(complete["workload"]["metrics"]["unique_flagged_duration_cs"]["value_change"],-1000)
        increased=s.score_counts(BASE,new,base_workload=work(BASE),new_workload=work(new,union=21000))
        self.assertFalse(increased["candidate_eligible"])
        self.assertFalse(s.score_counts(BASE,new,base_workload=work(BASE),new_workload=work(new),
                                       stage_admissible=False)["candidate_eligible"])

    def test_undefined_unchecked_ratio_and_check_ratio(self):
        all_flagged={**BASE,"check":507,"unchecked":0,"unchecked_misses":0,
                     "severe_unchecked":0,"review_units":6066}
        q=s.score_counts(BASE,all_flagged)
        self.assertIsNone(q["metrics"]["unchecked_miss_pct"]["after"]["value"])
        self.assertFalse(q["quality"]["comparable"])
        self.assertFalse(q["candidate_eligible"])
        empty={**BASE,"errors":11786,"lines":0,"check":0,"hit100":0,
               "unchecked":0,"unchecked_misses":0,"severe_unchecked":0,
               "review_units":0,"output_units":0}
        q=s.score_counts(BASE,empty,fixed_windows=False)
        self.assertIsNone(q["metrics"]["check_pct"]["after"]["value"])
        self.assertFalse(q["candidate_eligible"])

    def test_impossible_and_incomparable_totals(self):
        for changes in [dict(errors=-1),dict(errors=True),dict(chars=11787),dict(units=5921),
                        dict(reference_lines=362),dict(check=508),dict(hit100=5921),
                        dict(unchecked_misses=4432),dict(severe_unchecked=350),
                        dict(review_units=1634),dict(check=507),dict(lines=508)]:
            with self.assertRaises(ValueError):
                s.score_counts(BASE,{**BASE,**changes})
        with self.assertRaises(ValueError):
            s.score_counts(BASE,BASE,base_workload=work(BASE),new_workload=work(BASE,duration=120001))

    def test_union_within_song_and_lines_per_minute(self):
        self.assertEqual(s.interval_union([(0,10),(5,15),(15,20),(30,31)],100),21)
        a=song("private-a","g",intervals=((0,10),(5,15)))
        c={**SMALL,"check":1}
        b=song("private-b","h",c,intervals=((0,10),))
        got=s.review_workload([a,b])
        self.assertEqual(got["unique_flagged_duration_cs"],25)
        self.assertEqual(got["check_lines_per_song"]["value"],1.5)
        self.assertEqual(got["check_lines_per_recording_minute"]["value"],90)
        self.assertNotIn("private-a",str(got))
        a.pop("group_id");self.assertEqual(s.review_workload([a])["song_count"],1)

    def test_interval_missing_invalid_and_zero_duration(self):
        a=song("a","g");del a["flagged_intervals"];a["duration_cs"]=0
        got=s.review_workload([a])
        self.assertIsNone(got["unique_flagged_duration_cs"])
        self.assertIsNone(got["check_lines_per_recording_minute"]["value"])
        for intervals in [((0,10),),((0,10),(100,120)),((0,0),(5,15)),((-1,10),(5,15))]:
            with self.assertRaises(ValueError):
                s.review_workload([song("a","g",intervals=intervals)])

    def test_group_resampling_paired_ratio_weighted_and_reproducible(self):
        old=[ratio("a","g1",4),ratio("b","g1",5),ratio("c","g2",3)]
        new=[ratio("c","g2",4),ratio("a","g1",3),ratio("b","g1",3)]
        got=s.paired_ratio_uncertainty(old,new)
        self.assertEqual(got,s.paired_ratio_uncertainty(list(reversed(old)),new))
        self.assertEqual((got["songs"],got["groups"],got["seed"],got["bootstrap_replicates"]),(3,2,931,2000))
        r=got["metrics"]["ratio"]
        self.assertEqual((r["macro_song"]["better"],r["macro_song"]["worse"]), (2,1))
        self.assertEqual(r["bootstrap"]["percentile_95_improvement"],[-10.,15.])
        self.assertEqual((r["leave_one_group_out"]["minimum"],r["leave_one_group_out"]["maximum"]),(-10.,15.))
        self.assertTrue(got["sparse_bin_lt5"])

    def test_missing_group_and_undefined_bootstrap(self):
        self.assertFalse(s.paired_ratio_uncertainty(None,None)["available"])
        row=ratio("a","g",1);row.pop("group_id")
        self.assertFalse(s.paired_ratio_uncertainty([row],[row])["available"])
        old=[ratio("a","g1",0,0),ratio("b","g2",1,10)]
        new=[ratio("a","g1",0,0),ratio("b","g2",0,10)]
        got=s.paired_ratio_uncertainty(old,new)["metrics"]["ratio"]
        self.assertIsNone(got["bootstrap"]["percentile_95_improvement"])
        self.assertLess(got["bootstrap"]["defined_replicates"],2000)
        self.assertEqual(got["macro_song"]["undefined"],1)

    def test_pair_identity_or_reference_drift_rejected(self):
        a=song("a","g");b=song("a","h")
        with self.assertRaises(ValueError):
            s.paired_uncertainty([a],[b],expected=None)
        b=song("a","g",{**SMALL,"chars":101})
        with self.assertRaises(ValueError):
            s.paired_uncertainty([a],[b],expected=None)
        with self.assertRaises(ValueError):
            s.paired_ratio_uncertainty([ratio("a","g",1,10)],[ratio("a","g",1,11)])

    def test_whole_song_uncertainty_and_private_song_deltas(self):
        old=[song("private-a","g1"),song("private-b","g2")]
        new=[song("private-a","g1",{**SMALL,"errors":8}),
             song("private-b","g2",{**SMALL,"errors":11})]
        expected={"chars":200,"units":100,"reference_lines":6}
        got=s.paired_uncertainty(old,new,expected=expected)
        m=got["metrics"]["cer"]
        self.assertEqual(m["macro_song"]["better"],1)
        self.assertEqual(m["macro_song"]["worse"],1)
        self.assertNotIn("private-a",str(got))
        private=s.paired_song_deltas(old,new,expected=expected)
        self.assertEqual({r["song_id"] for r in private},{"private-a","private-b"})

    def test_rewrite_cross_tabs_and_hard_reason_retention(self):
        row=dict(rewritten=True,stable_final_check=False,same_mode_legacy_final_check=True,
                 pre_calibration_check=True,post_calibration_check=True,mandatory_before=True,
                 mandatory_after=True,pre_reasons=[s.HARD_REASON],post_reasons=[s.HARD_REASON])
        result=s.rewrite_crosstabs([row])
        self.assertEqual(result["crosstabs"]["rewrites_cross_stable_final_CHECK"]["cells"]["true_false"],1)
        self.assertEqual(result["crosstabs"]["rewrites_cross_same_mode_legacy_CHECK"]["cells"]["true_true"],1)
        self.assertTrue(result["hard_reason_gate"]);self.assertTrue(result["eligible"])
        bad=s.rewrite_crosstabs([{**row,"post_reasons":[],"mandatory_after":False}])
        self.assertFalse(bad["hard_reason_gate"]);self.assertEqual(bad["hard_reason_counts"]["hard_lost"],1)
        missing=s.rewrite_crosstabs([{**row,"post_reasons":None}])
        self.assertIsNone(missing["hard_reason_gate"]);self.assertFalse(missing["eligible"])
        self.assertIsNone(s.rewrite_crosstabs(None)["hard_reason_gate"])

    def test_cli_refuses_frozen_split_before_execution(self):
        with patch.object(s,"run_historical",side_effect=AssertionError("ran historical")),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            s.main(["historical","--split","test"])


if __name__=="__main__":
    unittest.main()
