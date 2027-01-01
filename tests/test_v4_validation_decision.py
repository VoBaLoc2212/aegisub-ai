"""Synthetic decision-gate regressions; no real input artifact is opened."""
import io
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from fractions import Fraction
from unittest.mock import patch

from aegisub_ai.lyrics import v4_validation_decision as d


DEN={"chars":1000,"units":500,"reference_lines":80}
BASE=dict(errors=100,chars=1000,check=10,lines=100,
          hit100=400,units=500,severe_unchecked=5,unchecked=400,
          unchecked_misses=100,reference_lines=80,review_units=100,output_units=500)


class ValidationDecisionTests(unittest.TestCase):
    def test_exact_threshold_equality_each_measure(self):
        variants=[
            (dict(errors=99),"cer"),
            (dict(check=9),"check_pct"),
            (dict(hit100=401),"joint100_pct"),
            (dict(severe_unchecked=3),"severe_unchecked"),
        ]
        for changes,key in variants:
            q,meaningful,improvement=d.exact_gates(BASE,{**BASE,**changes})
            self.assertTrue(meaningful[key]);self.assertTrue(all(q.values()))
            self.assertEqual(improvement[key],{
                "cer":Fraction(1,10),"check_pct":Fraction(1),
                "joint100_pct":Fraction(1,5),"severe_unchecked":Fraction(2)}[key])

    def test_unchanged_is_not_meaningful(self):
        q=d.quality_decision(BASE,BASE,DEN)
        self.assertTrue(q["legacy_conformance"])
        self.assertFalse(q["gates"]["meaningful"])
        self.assertFalse(q["quality_eligible"])

    def test_one_failed_safety_gate_blocks_large_gain(self):
        candidate={**BASE,"errors":80,"check":11}
        q=d.quality_decision(BASE,candidate,DEN)
        self.assertTrue(q["gates"]["meaningful"])
        failures=[k for k,v in q["gates"].items() if not v]
        self.assertEqual(failures,["check_nonregression"])
        self.assertFalse(q["quality_eligible"])

    def test_erosion_of_unchecked_safety_blocks_candidate(self):
        candidate={**BASE,"errors":80,"unchecked_misses":101}
        q=d.quality_decision(BASE,candidate,DEN)
        self.assertTrue(q["gates"]["meaningful"])
        self.assertFalse(q["gates"]["unchecked_rate_nonregression"])
        self.assertFalse(q["quality_eligible"])

    def test_legacy_float_threshold_conflict_fails_closed(self):
        # 1.0-.9 is slightly below .1 in binary IEEE float. The exact
        # threshold is meaningful; expose the mismatch, never promote.
        base={**BASE,"errors":10};candidate={**BASE,"errors":9}
        q=d.quality_decision(base,candidate,DEN)
        self.assertTrue(q["gates"]["meaningful"])
        self.assertFalse(q["legacy_conformance"])
        self.assertFalse(q["quality_eligible"])

    def test_incomparable_reference_and_fixed_window_denominators(self):
        for key in DEN:
            with self.assertRaisesRegex(ValueError,"reference denominator"):
                d.quality_decision(BASE,{**BASE,key:BASE[key]+1},DEN)
        with self.assertRaisesRegex(ValueError,"predicted line change"):
            d.quality_decision(BASE,{**BASE,"lines":110},DEN,fixed_lines=100)
        # Actual split/merge may add valid predicted lines; reference
        # denominators stay fixed and CHECK uses its true denominator.
        q=d.quality_decision(BASE,{**BASE,"lines":110},DEN)
        self.assertAlmostEqual(q["metrics"]["check_pct"],100*10/110)

    def test_invalid_raw_counts_and_conservation(self):
        for changes in [dict(errors=-1),dict(check=101),dict(hit100=501),
                        dict(unchecked=0),dict(unchecked_misses=401),
                        dict(severe_unchecked=91),dict(review_units=101),
                        dict(errors=10.),dict(errors=True)]:
            with self.assertRaises(ValueError):
                d.quality_decision(BASE,{**BASE,**changes},DEN)

    def test_lineage_rejects_test_or_wrong_arm(self):
        row={"schema_version":1,"split":"validation","test_scored":False,
             "production_changed":False,"arm":"control"}
        d.verify_validation(row,arm="control")
        for changes in [dict(split="test"),dict(test_scored=True),
                        dict(production_changed=True),dict(arm="expanded")]:
            with self.assertRaises(ValueError):
                d.verify_validation({**row,**changes},arm="control")

    def test_no_winner_does_not_treat_oracle_like_full_candidate(self):
        rows=[{"kind":"oracle_only","regression_candidate":True,"id":"oracle"},
              {"kind":"actual_full_validation","regression_candidate":False,"id":"failed"}]
        self.assertEqual(d.choose(rows)["status"],"retain_stable")
        self.assertIsNone(d.choose(rows)["selected"])

    def test_single_eligible_row_for_separate_review_only(self):
        rows=[{"kind":"actual_full_validation","regression_candidate":True,
               "id":"eligible","counts":{**BASE,"errors":80}}]
        self.assertEqual(d.choose(rows)["status"],"separate_review_only")
        self.assertEqual(d.choose(rows)["selected"],"eligible")

    def test_nonaggregate_private_path_refused_without_open(self):
        with patch.object(d,"inside",side_effect=AssertionError("filesystem access")):
            for path in ("phase1-ranking/control/private.json","../raw.wav","test.json"):
                with self.assertRaisesRegex(ValueError,"Unapproved aggregate"):
                    d.read_aggregate(path)
            with self.assertRaisesRegex(ValueError,"non-source"):
                d.verify_source("outputs/private/model.pt","hash")

    def test_cli_refuses_split_argument_before_action(self):
        with patch.object(d,"run",side_effect=AssertionError("run called")),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            d.main(["--split","test"])


if __name__=="__main__":
    unittest.main()
