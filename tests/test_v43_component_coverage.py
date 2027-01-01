"""Synthetic-only fixed-component recognition diagnostic tests."""
import itertools
import unittest
from unittest.mock import patch

from aegisub_ai.lyrics import v43_component_coverage as audit
from aegisub_ai.lyrics.v4_coverage import PhraseWindow as W


class ComponentTests(unittest.TestCase):
    def fixture(self):
        refs = [W("r1",0,10), W("r2",20,40), W("r3",50,60), W("r4",60,70),
                W("r5",80,90), W("r6",90,100), W("r7",110,120)]
        preds = [W("p1",1,9), W("p2",20,30), W("p3",30,40), W("p4",50,70),
                 W("p5",80,91), W("p6",91,100), W("p7",120,130)]
        return refs,preds

    def score(self, refs,preds,rt,pt,**kwargs):
        frozen=audit.freeze_components(refs,preds,split="validation")
        return audit.score_components(frozen,split="validation",prediction_windows=preds,
            references=rt,predictions=pt,reference_sequence=[w.phrase_id for w in refs],
            prediction_sequence=[w.phrase_id for w in preds],**kwargs)

    def test_every_window_once_across_all_cohorts(self):
        refs,preds=self.fixture()
        frozen=audit.freeze_components(refs,preds,split="validation")
        self.assertEqual({c.category for c in frozen.components},set(audit.COHORTS))
        self.assertEqual(len(frozen.components),6)
        self.assertEqual(sorted(w.phrase_id for c in frozen.components for w in c.references),
                         sorted(w.phrase_id for w in refs))
        self.assertEqual(sorted(w.phrase_id for c in frozen.components for w in c.predictions),
                         sorted(w.phrase_id for w in preds))
        self.assertEqual(frozen,audit.freeze_components(reversed(refs),reversed(preds),split="validation"))
        text_r={w.phrase_id:"Ka" for w in refs}
        text_p={w.phrase_id:"ka" for w in preds}
        score=self.score(refs,preds,text_r,text_p)
        agg=audit.aggregate_songs([score])
        self.assertEqual(agg["component_total"]["reference_chars"],14)
        self.assertEqual(agg["whole_song"]["edits"],0)
        self.assertEqual(agg["cohorts"]["split"]["edits"],2)
        self.assertEqual(agg["cohorts"]["merged"]["edits"],2)
        self.assertEqual(agg["cohorts"]["uncovered"]["edits"],2)
        self.assertEqual(agg["cohorts"]["isolated_prediction"]["edits"],2)
        self.assertEqual(agg["component_total"]["edits"],8)
        self.assertEqual(agg["component_minus_whole_edits"],8)
        self.assertIsNone(agg["cohorts"]["isolated_prediction"]["cer"])

    def test_stable_ties_and_duplicate_text_distinct_ids(self):
        refs=[W("b",0,10),W("a",0,10)]
        preds=[W("z",0,10),W("y",0,10)]
        frozen=audit.freeze_components(refs,preds,split="validation")
        c=frozen.components[0]
        self.assertEqual(c.category,"ambiguous")
        self.assertEqual([w.phrase_id for w in c.references],["a","b"])
        self.assertEqual([w.phrase_id for w in c.predictions],["y","z"])
        for r,p in itertools.product(itertools.permutations(refs),itertools.permutations(preds)):
            self.assertEqual(audit.freeze_components(r,p,split="validation"),frozen)
        score=self.score(refs,preds,{"a":"a","b":"b"},{"z":"b","y":"a"})
        self.assertEqual(score["rows"][0]["edits"],0)

    def test_cross_component_alignment_whole_not_pooled(self):
        refs=[W("r1",0,10),W("r2",20,30)]
        preds=[W("p1",0,10),W("p2",20,30)]
        score=self.score(refs,preds,{"r1":"a","r2":"b"},{"p1":"ab","p2":""})
        agg=audit.aggregate_songs([score])
        self.assertEqual(agg["component_total"]["edits"],2)
        self.assertEqual(agg["whole_song"]["edits"],0)

    def test_missing_evidence_and_historical_fallback(self):
        refs=[W("r1",0,10),W("r2",20,30)]
        preds=[W("p1",0,10),W("p2",30,40)]
        score=self.score(refs,preds,{},{"p1":"ka","p2":"na"},
                         historical_matched={("r1","p1"):(4,3)})
        agg=audit.aggregate_songs([score])
        self.assertEqual(agg["cohorts"]["matched"]["reference_chars"],4)
        self.assertEqual(agg["cohorts"]["matched"]["edits"],3)
        self.assertIsNone(agg["cohorts"]["uncovered"]["edits"])
        self.assertEqual(agg["cohorts"]["isolated_prediction"]["reference_chars"],0)
        self.assertEqual(agg["cohorts"]["isolated_prediction"]["edits"],2)
        self.assertIsNone(agg["component_total"]["edits"])
        self.assertEqual(agg["component_total"]["known_edits"],5)
        self.assertIsNone(agg["whole_song"]["edits"])
        self.assertEqual(agg["whole_song"]["prediction_chars"],4)
        self.assertFalse(audit.aggregate_harm([(score,score)])["complete"])

    def test_harm_and_fixed_window_rejection(self):
        refs=[W("r",0,10)]
        preds=[W("p",0,10)]
        a=self.score(refs,preds,{"r":"ka"},{"p":"ka"})
        b=self.score(refs,preds,{"r":"ka"},{"p":"na"})
        agg=audit.aggregate_harm([(a,b)])
        self.assertEqual(agg["total"]["new_damage_to_exact_components"],1)
        self.assertEqual(agg["total"]["gross_added_edits"],1)
        self.assertFalse(agg["no_new_component_harm"])
        moved=[W("p",1,10)]
        moved_score=self.score(refs,moved,{"r":"ka"},{"p":"ka"})
        with self.assertRaises(ValueError):
            audit.compare_components(a,moved_score)
        with self.assertRaises(ValueError):
            audit.score_components(audit.freeze_components(refs,preds,split="validation"),
                split="validation",prediction_windows=moved,references={},predictions={})

    def test_reject_duplicate_ids_cross_split_and_oracle_mismatch(self):
        refs=[W("r",0,10)]
        preds=[W("p",0,10)]
        with self.assertRaises(ValueError):
            audit.freeze_components(refs*2,preds,split="validation")
        with self.assertRaises(ValueError):
            audit.freeze_components(refs,preds,split="test")
        with self.assertRaises(ValueError):
            self.score(refs,preds,{"r":"ka"},{"p":"ka"},historical_matched={("r","p"):(2,1)})
        with self.assertRaises(ValueError):
            self.score(refs,preds,{"r":"ka"},{"q":"ka"})

    def test_no_windows_and_no_denominator(self):
        score=self.score([],[],{}, {})
        agg=audit.aggregate_songs([score])
        self.assertEqual(agg["component_total"]["edits"],0)
        self.assertEqual(agg["whole_song"]["edits"],0)
        self.assertIsNone(agg["component_total"]["cer"])

    def test_historical_ranking_writer_mode_schema(self):
        # #41 serializes sparse_diagnostic/aligned_diagnostic, not the
        # decoder mode strings sparse/aligned. Use writer-shaped fixtures.
        historical = {
            "oracle": {"aggregate": {"counts": {
                "matched_phrases": 131, "reference_chars": 3773, "incumbent_edits": 482}}},
            "counts": {"chars": 11786},
        }
        private = {"001": {"trace": {}, "score": {}}}
        aggregate = {
            "split": "validation", "arm": "control",
            "test_scored": False, "production_changed": False,
            "R0_candidate_and_calibrated_F0_parity": True,
            "variants": {"R0": {"sparse_diagnostic": historical}},
        }
        receipts = {"ranking_aggregate": aggregate,
                    "ranking_private": {"R0": {"sparse_diagnostic": private}}}
        with patch.object(audit, "_receipt_payload",
                          side_effect=lambda inputs, arm, key: receipts[key]):
            self.assertEqual(audit._rank_receipt({}, "control", "R0"), (historical, private))
            receipts["ranking_private"] = {"R0": {"aligned_diagnostic": private}}
            self.assertEqual(audit._rank_receipt({}, "control", "R0"), (historical, None))

    def test_incomplete_ledger_rejected_before_outcome_reads(self):
        with patch("aegisub_ai.lyrics.v43_protocol.load_canonical",
                   return_value=({"stage":"other"}, "bad")):
            with self.assertRaises(ValueError):
                audit._check_ledger("protocol","source","input")


if __name__=="__main__":
    unittest.main()
