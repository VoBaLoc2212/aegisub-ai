import copy
import json
from pathlib import Path
import unittest

from aegisub_ai.feedback import reviewer_fixtures as f
from aegisub_ai.feedback import reviewers as r


class ReviewerTest(unittest.TestCase):
    def test_ass_generated_scope(self):
        for payload,decision in [(f.ass(),"accept"),(f.ass(r"{\k0}ka"),"reject"),
                                 (f.ass(r"{\k10}{\k20}ka{\k30}na"),"accept"),
                                 (f.ass(r"{\pos(1,2)}ka"),"abstain"),
                                 ({**f.ass(),"format":"unknown"},"abstain")]:
            self.assertEqual(r.review(f.subject("ass_validity",payload))["decision"],decision)

    def test_timing_valid_geometry_not_acoustic_certification(self):
        for payload,reason in [(f.timing(),"audio_missing"),
                               (f.timing(audio_evidence=True),"acoustic_timing_unvalidated"),
                               (f.timing(clock=None),"timing_geometry_unavailable")]:
            decision=r.review(f.subject("timing_consistency",payload))
            self.assertEqual((decision["decision"],decision["reason"]),("abstain",reason))
        mismatch=f.timing(anchors=[{"id":"u1","span":[26,70]}])
        self.assertEqual(r.review(f.subject("timing_consistency",mismatch))["reason"],"explicit_anchor_mismatch")

    def test_alternate_spelling_and_repeated_without_identity(self):
        accepted=f.lyrics("ou","oo",["oo"])
        self.assertEqual(r.review(f.subject("lyric_agreement",accepted))["decision"],"accept")
        ambiguous=f.lyrics(stable=False)
        self.assertEqual(r.review(f.subject("lyric_agreement",ambiguous))["decision"],"abstain")
        # Exact-text rule is not a linguistic equivalence detector.
        unlisted=f.lyrics("ou","oo")
        self.assertEqual(r.review(f.subject("lyric_agreement",unlisted))["decision"],"reject")

    def test_segmentation_explicit_rest_and_unspecified_split(self):
        for payload,expected in [(f.segmentation(explicit=False),"abstain"),
                                 (f.segmentation(("ka","","na"),("ka","na")),"reject"),
                                 (f.segmentation(("ka","","na"),("ka","","na")),"accept"),
                                 (f.segmentation(stable=False),"abstain")]:
            self.assertEqual(r.review(f.subject("segmentation",payload))["decision"],expected)

    def test_lineage_and_reference_block(self):
        for fields,reason in [({"reviewer":"fixture-candidate"},"self_endorsement_or_shared_lineage"),
                              ({"reviewer_ancestry":["fixture-base"]},"self_endorsement_or_shared_lineage"),
                              ({"teacher_student_cycle":True},"circular_teacher_student"),
                              ({"reference_exposed":True},"reference_leakage"),
                              ({"external":True},"external_disabled"),
                              ({"producer_ancestry":[[]]},"invalid_lineage")]:
            obj=f.subject("lyric_agreement",f.lyrics(),lineage=f.lineage(**fields))
            for kind in ("deterministic","learned"):
                out=r.review(obj,kind=kind)
                self.assertEqual((out["decision"],out["reason"]),("abstain",reason))
        obj=f.subject("lyric_agreement",f.lyrics(),gold="valid")
        self.assertEqual(r.review(obj)["reason"],"input_scope_or_reference_leakage")
        obj=f.subject("lyric_agreement",{**f.lyrics(),"reference_timing":[0,100]})
        self.assertEqual(r.review(obj)["reason"],"payload_scope_or_reference_leakage")

    def test_scope_and_payload_receipt(self):
        obj=f.subject("lyric_agreement",f.lyrics())
        obj["payload"]["provided"]="changed"
        self.assertEqual(r.review(obj)["reason"],"subject_receipt_mismatch")
        obj=f.subject("lyric_agreement",f.lyrics(),evidence="real")
        self.assertEqual(r.review(obj)["decision"],"abstain")
        obj=f.subject("lyric_agreement",f.lyrics(),subject_receipt="0"*64)
        self.assertEqual(r.review(obj)["decision"],"abstain")

    def test_no_ai_gold_or_consent_and_route_conflict(self):
        valid=r.review(f.subject("lyric_agreement",f.lyrics()))
        damaged=r.review(f.subject("lyric_agreement",f.lyrics(provided="kama")))
        for decision in [valid,damaged]:
            self.assertFalse(decision["human_gold_eligible"])
            self.assertFalse(decision["consent_granted"])
            self.assertFalse(decision["rlaif_eligible"])
        self.assertEqual(r.route([valid,damaged])["reason"],"review_subject_mismatch")
        conflicting=copy.deepcopy(valid);conflicting["decision"]="reject"
        route=r.route([valid,conflicting])
        self.assertEqual(route["reason"],"conflicting_reviewers")
        self.assertEqual(route["route"],"human_review")
        self.assertFalse(route["human_correction_changed"])
        locked=r.route([damaged],verified_human_correction=True)
        self.assertEqual(locked["reason"],"preserve_verified_human_correction")
        confidence=copy.deepcopy(valid);confidence["confidence"]=.1
        self.assertEqual(r.route([confidence])["reason"],"low_or_unvalidated_confidence")

    def test_underpowered_confusion_counts_and_harms(self):
        report=f.run()
        self.assertEqual(report,f.run())
        golden=Path(__file__).resolve().parents[1]/"examples/feedback/f7-synthetic-scorecard.json"
        self.assertEqual(report,json.loads(golden.read_text(encoding="utf8")))
        self.assertEqual(report["fixture_cases"],36)
        self.assertEqual(report["routing"],{"missing_or_insufficient_evidence":36})
        expected={"ass_validity":(4,0,2,0,0,1),
                  "timing_consistency":(2,0,0,0,1,3),
                  "lyric_agreement":(2,1,2,0,1,2),
                  "segmentation":(2,0,2,0,1,3)}
        for name,task in report["tasks"].items():
            det=task["deterministic"]; learned=task["learned"]
            c=det["confusion"]
            self.assertEqual(tuple(c[k] for k in ("true_reject","false_reject","true_accept","false_accept",
                                                 "abstain_damaged","abstain_valid")),expected[name])
            self.assertEqual(sum(c.values()),task["gold_known"])
            self.assertEqual(task["gold_known"]+task["gold_disputed"]+task["gold_unknown"],task["cases"])
            self.assertEqual(learned["known_gold_coverage"]["numerator"],0)
            self.assertIsNone(task["reviewer_disagreement"]["rate"])
            self.assertIsNone(det["confidence_agreement"]["probability_calibration"])
            self.assertEqual(det["status"],"unvalidated")
            self.assertFalse(det["gates"]["family_support"])
            self.assertFalse(det["rlaif_eligible"])
        self.assertFalse(report["training_allowed"])
        self.assertFalse(report["rlaif_eligible"])

    def test_score_rejects_duplicate_or_agent_promoted_gold(self):
        c=next(f.cases())
        row={"task":c["task"],"case_id":"one","family":c["family"],
             "gold_a":"valid","gold_b":"valid","deterministic":r.review(c["input"]),
             "learned":r.review(c["input"],kind="learned")}
        with self.assertRaises(ValueError):
            r.score([row,row])
        row["deterministic"]["human_gold_eligible"]=True
        with self.assertRaises(ValueError):
            r.score([row])

    def test_wilson_raw_support(self):
        self.assertIsNone(r.wilson(0,0))
        self.assertEqual(r.wilson(4,4),[.51010916,1.0])
        self.assertGreater(r.wilson(0,4)[1],.05)


if __name__=="__main__":
    unittest.main()