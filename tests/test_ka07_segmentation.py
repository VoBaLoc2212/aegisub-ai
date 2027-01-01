import json
from copy import deepcopy
from pathlib import Path
import unittest

from aegisub_ai.v2 import ka07_segmentation as k


class KA07SegmentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.patterns, cls.evidence = k.fixture_patterns()

    def row(self, texts, **kwargs):
        return k._row("l1", texts, **kwargs)

    def test_actual_ka02_synthetic_admission_and_exact_patterns(self):
        self.assertEqual(self.evidence["approved_examples"], 2)
        self.assertEqual(self.evidence["independent_families"], 2)
        self.assertEqual(self.patterns, {("kana", ()): (2,), ("kana", (2,)): ()})

    def test_source_map_codepoint_positions_and_explicit_pipes(self):
        mapped = k.source_map("  ka|na  ", "kana", body_span=(2, 7))
        self.assertEqual(mapped["locked_pipes"], [2])
        self.assertEqual(mapped["segments"][2], {"source":[5,6],"normalized":[2,3]})
        self.assertEqual(k.propose(self.row(["ka","na"]), mapped, self.patterns)["reason"], "explicit_pipe_locked")
        with self.assertRaisesRegex(ValueError, "invalid_explicit_pipe"):
            k.source_map("ka||na", "kana")
        self.assertEqual(k.source_map("kano", "kana")["reason"], "source_text_mismatch")

    def test_japanese_row_mapping_and_uncertainty_abstain(self):
        row = self.row(["ka","na"])
        m = k.source_map("仮名", "kana", kind="reading-row")
        self.assertEqual(m["segments"], [{"source":[0,2],"normalized":[0,4]}])
        self.assertEqual(m["legal_cuts"], [])
        self.assertEqual(k.propose(row,m,self.patterns)["reason"], "reading_mapping_ambiguous")
        self.assertEqual(k.propose(row,k.source_map("仮名","kana",kind="reading-row",uncertain=True),self.patterns)["reason"], "reading_uncertain")

    def test_digraph_combining_punctuation_and_whitespace_never_cut(self):
        for text,cut in (("kya",1),("kya",2),("shi",1),("ka,na",2),("ka na",2),("a\u0301na",1)):
            row = self.row([text])
            m = k.source_map(text,text)
            self.assertNotIn(cut,m["legal_cuts"])
            self.assertEqual(k.propose(row,m,{(text,()):(cut,)})["reason"],"illegal_cut")

    def test_merge_split_and_rest_exact_clock_with_unmodified_input(self):
        m = k.source_map("kana","kana")
        row = self.row(["ka","na"],edge_rest=True)
        before = deepcopy(row)
        p = k.propose(row,m,self.patterns)
        self.assertEqual(p["status"],"suggested")
        self.assertEqual(p["after"]["units"][0],row["units"][0])
        self.assertEqual(p["after"]["units"][1]["text"],"kana")
        self.assertEqual(p["after"]["units"][1]["start_cs"],row["units"][1]["start_cs"])
        self.assertEqual(p["after"]["units"][1]["end_cs"],row["units"][-1]["end_cs"])
        self.assertEqual(row,before)
        split = k.propose(self.row(["kana"]),m,self.patterns)
        self.assertEqual(k.cuts(split["after"]),[2])
        self.assertEqual([x["text"] for x in split["after"]["units"]],["ka","na"])
        self.assertEqual(split["after"]["units"][0]["end_cs"],split["after"]["units"][1]["start_cs"])
        tiny = self.row(["kana"]);tiny["end_cs"]=21;tiny["units"][0]["end_cs"]=21
        self.assertEqual(k.propose(tiny,m,self.patterns)["reason"],"collapsed_unit")

    def test_confirmed_gap_internal_rest_and_anchor_locks(self):
        m = k.source_map("kana","kana")
        row = self.row(["ka","na"])
        self.assertEqual(k.propose(row,m,self.patterns,confirmed=[2])["reason"],"locked_boundary")
        self.assertEqual(k.propose(row,m,self.patterns,confirmed=[1])["reason"],"invalid_confirmed_cut")
        for opts in ({"gap":True},{"inner_rest":True}):
            self.assertEqual(k.propose(self.row(["ka","na"],**opts),m,self.patterns)["reason"],"locked_boundary")
        row["units"][0]["locked_start_cs"]=row["units"][0]["start_cs"]
        self.assertEqual(k.propose(row,m,self.patterns)["reason"],"locked_boundary")

    def test_conflicting_and_unseen_patterns_abstain(self):
        obs = [("kana",[2],[], "family-a"),("kana",[2],[1,2],"family-b")]
        m = k.source_map("kana","kana")
        self.assertEqual(k.propose(self.row(["ka","na"]),m,k._patterns(obs))["reason"],"conflicting_confirmations")
        self.assertEqual(k.propose(self.row(["ka","ya"]),k.source_map("kaya","kaya"),self.patterns)["reason"],"unmatched_pattern")

    def test_synthetic_report_keeps_structural_timing_failure_visible(self):
        result = k.run()
        self.assertEqual(result["decision"],"defer_production_suggestions_and_fitting")
        self.assertFalse(result["training_allowed"])
        tokenizer = result["controls"]["tokenizer"]
        self.assertEqual(tokenizer["lines"],14)
        self.assertEqual(tokenizer["suggested"],5)
        self.assertEqual(tokenizer["correct_edits"],4)
        self.assertEqual(tokenizer["edit_precision"],.8)
        self.assertEqual(tokenizer["unmatched_reference"],1)
        timing = result["ka09_fixed_id_diagnostic"]
        self.assertFalse(timing["eligible"])
        self.assertGreater(timing["arms"]["candidate"]["units_unmatched_reference"],0)
        self.assertGreater(timing["arms"]["candidate"]["severe_unchecked"],0)

    def test_committed_preview_fixture_exactly_matches_generator(self):
        case = next(c for c in k.synthetic_cases() if c["name"]=="edge_rest")
        row,mapping,confirmed,_ = case["items"][0]
        expected = k.propose(row,mapping,self.patterns,confirmed=confirmed)
        fixture = Path(__file__).resolve().parents[1]/"examples"/"ka07"/"proposal.json"
        self.assertEqual(json.loads(fixture.read_text(encoding="utf-8")),expected)


if __name__=="__main__":
    unittest.main()
