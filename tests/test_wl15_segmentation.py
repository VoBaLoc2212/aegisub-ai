import unittest
from copy import deepcopy
from aegisub_ai.v2.ka07_segmentation import _row
from aegisub_ai.v2.wl15_segmentation import preview, reject, score_registered, span_support, register

class WL15(unittest.TestCase):
    def test_preview_is_cut_only_no_mutation_reject(self):
        row=_row("a",["kana"]); original=deepcopy(row)
        p=preview(row,"kana",[2])
        self.assertEqual(p["status"],"preview")
        self.assertEqual(p["after"],[2])
        self.assertEqual(row,original)
        self.assertEqual(reject(row,p),original)
        self.assertFalse(p["actual_timing_changed"])
        row["end_cs"]+=1
        with self.assertRaisesRegex(ValueError,"stale_preview"): reject(row,p)

    def test_locks(self):
        row=_row("a",["ka","na"])
        self.assertEqual(preview(row,"ka|na",[])["reason"],"locked_boundary")
        self.assertEqual(preview(row,"0:00:00.20 kana",[],body_span=(11,15),confirmed=[2])["status"],"abstain")
        for kwargs in ({"inner_rest":True},{"gap":True}):
            r=_row("a",["ka","na"],**kwargs)
            self.assertEqual(preview(r,"kana",[])["reason"],"locked_boundary")
        r=_row("a",["kana"]);r["units"][0]["locked_start_cs"]=r["start_cs"]
        self.assertEqual(preview(r,"kana",[2])["reason"],"locked_span")

    def test_illegal_and_readings(self):
        for text,cut in (("kyana",1),("ka, na",2),("ka na",2)):
            self.assertEqual(preview(_row("a",[text]),text,[cut])["reason"],"illegal_cut")
        self.assertEqual(preview(_row("a",["kana"]),"\u304b\u306a",[2],kind="reading-row")["reason"],"reading_mapping_ambiguous")
        self.assertEqual(preview(_row("a",["ka\u306a"]),"ka\u306a",[2])["reason"],"illegal_cut")
        with self.assertRaisesRegex(ValueError,"non_nfc"):preview(_row("a",["ka\u0301na"]),"ka\u0301na",[2])

    def test_fixed_cut_denominators(self):
        cases=[{"id":"1","row":_row("a",["kana"]),"gold":[2]},
               {"id":"2","row":_row("b",["ka","na"]),"gold":[2]},
               {"id":"3","row":_row("c",["kana"]),"gold":None}]
        p=preview(cases[0]["row"],"kana",[2])
        receipt=register(cases)
        r=score_registered(cases,{"1":p},receipt)
        self.assertEqual(register(list(reversed(cases))),receipt)
        changed=deepcopy(cases); changed[0]["gold"]=[]
        with self.assertRaisesRegex(ValueError,"registration_changed"): score_registered(changed,{"1":p},receipt)
        self.assertEqual((r["known_gold_rows"],r["unknown_gold_rows"],r["missing_rows"]),(2,1,2))
        self.assertEqual(r["before"]["recall"],{"numerator":1,"denominator":2,"value":0.5})
        self.assertEqual(r["after"]["precision"],{"numerator":2,"denominator":2,"value":1})
        self.assertEqual(r["after"]["recall"]["denominator"],2)
        self.assertEqual(r["coverage"]["denominator"],3)

    def test_comparable_unit_spans(self):
        r=_row("a",["ka","na"]);p=_row("a",["kana"])
        self.assertEqual(span_support(r,p),{"reference":2,"predicted":1,"comparable":0,"unmatched_reference":2,"extra_predictions":1})
        self.assertEqual(span_support(r,r)["comparable"],2)
        with self.assertRaisesRegex(ValueError,"text_mismatch"):span_support(r,_row("a",["kane"]))

if __name__=="__main__": unittest.main()
