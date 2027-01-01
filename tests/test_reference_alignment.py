import unittest
from copy import deepcopy
from unittest.mock import patch

from aegisub_ai.feedback.reference_alignment import review_reference, project_group
from aegisub_ai.feedback.alignment_fixtures import cases, pair, matches, aggregate, row, unit, payload
from aegisub_ai.feedback.pairing_fixtures import sha


class ReferenceAlignmentTests(unittest.TestCase):
    def setUp(self):
        self.a=payload([row(20,100,"mora",[unit(20,40,"mo"),unit(45,50,""),unit(50,100,"ra")]),
                        row(120,200,"ba")])
        self.b=payload([row(23,105,"mora",[unit(23,43,"mo"),unit(45,55,""),unit(55,105,"ra")]),
                        row(124,204,"ba")])
        self.args=pair(self.a,self.b)

    def review(self):
        return review_reference(self.a,self.b,*self.args)

    def approval(self,review=None):
        review=review or self.review()
        return {"schema":"cl07-approval-v1","review_receipt":review["review_receipt"],"confirmed":True,
                "selections":[{"id":"r1","scopes":["timing"],"decision":"corrected_timing"}],
                "exceptions":["r2"]}

    def project(self,approval=None):
        return project_group(self.a,self.b,*self.args,approval or self.approval())

    def test_fixed_labels_and_both_denominators(self):
        for name,a,b,gold in cases():
            with self.subTest(name=name):
                args=pair(a,b)
                result=review_reference(a,b,*args)
                self.assertEqual(result,review_reference(a,b,*args))
                self.assertEqual(matches(result),gold)
                self.assertEqual(result["counts"]["source_reconciled"],len(a["lines"]))
                self.assertEqual(result["counts"]["reference_reconciled"],len(b["lines"]))
                self.assertTrue(all(not r["training_eligible"] for r in result["relations"]))
                self.assertTrue(all(not r["default_included"] for r in result["relations"]))
                for r in result["relations"]:
                    u=r["unit_alignment"]
                    self.assertEqual(u["source_units"],u["source_reconciled"])
                    self.assertEqual(u["reference_units"],u["reference_reconciled"])
                self.assertFalse(result["training_allowed"])
                self.assertFalse(result["consent_granted"])

    def test_report(self):
        t=aggregate()["totals"]
        self.assertEqual((t["correct"],t["gold"],t["matched"],t["index_correct"],t["index_matched"]),(88,88,88,6,96))
        self.assertEqual((t["source"],t["reference"],t["source_mapped"],t["reference_mapped"]),(104,98,95,90))
        self.assertEqual(t["abstained_relations"],10)

    def test_rest_gap_and_exact_unit_deltas(self):
        r=self.review()["relations"][0]
        self.assertEqual(r["deltas"]["envelope"],{"start_cs":3,"end_cs":5,"duration_cs":2})
        self.assertEqual(r["deltas"]["units"][1],{"index":1,"rest":True,"start_cs":0,"end_cs":5,"duration_cs":5})
        self.assertEqual(r["unit_alignment"]["relations"][1]["delta"],{"start_cs":0,"end_cs":5,"duration_cs":5})
        self.assertEqual(r["before"],self.a["lines"][:1])
        self.assertEqual(r["after"],self.b["lines"][:1])

    def test_unit_split_and_ambiguous_segmentation(self):
        a=payload([row(20,100,"mono",[unit(20,100,"mono")])])
        b=payload([row(20,100,"mono",[unit(20,55,"mo"),unit(55,100,"no")])])
        r=review_reference(a,b,*pair(a,b))["relations"][0]
        self.assertEqual(r["unit_alignment"]["relations"],[{"source_units":[[0,0]],"reference_units":[[0,0],[0,1]],
            "kind":"split","reason":None,"delta":{"start_cs":0,"end_cs":0,"duration_cs":0}}])
        b=payload([row(20,100,"mora",[unit(20,55,"mo"),unit(55,100,"ra")])])
        r=review_reference(a,b,*pair(a,b))["relations"][0]
        self.assertIsNotNone(r["unit_alignment"]["relations"][0]["reason"])
        self.assertIsNone(r["unit_alignment"]["relations"][0]["delta"])

    def test_review_projection_timing_only_and_exceptions(self):
        original=deepcopy((self.a,self.b,self.args))
        result=self.project()
        self.assertEqual(result["status"],"review_only")
        self.assertEqual(result["exceptions"],["r2"])
        self.assertEqual(len(result["fragments"]),1)
        f=result["fragments"][0]["fragment"]
        self.assertEqual(set(f["payload"]),{"timing"})
        def no_text(o):
            if isinstance(o,dict):
                self.assertNotIn("text",o)
                for v in o.values():no_text(v)
            elif isinstance(o,list):
                for v in o:no_text(v)
        no_text(result)
        self.assertEqual(f["payload"]["timing"]["after"][0]["units"][1],{"start_cs":45,"end_cs":55,"rest":True})
        self.assertFalse(result["consent_granted"])
        self.assertEqual((self.a,self.b,self.args),original)
        p=self.approval();p["selections"][0]["scopes"]=["statistics"]
        self.assertEqual(self.project(p)["reason"],"invalid_scope_or_decision")
        p=self.approval();p["confirmed"]=False
        self.assertEqual(self.project(p)["reason"],"approval_missing_or_stale")
        p=self.approval();p["exceptions"]=["r1"]
        self.assertEqual(self.project(p)["reason"],"invalid_exceptions")

    def test_fresh_pair_receipt_and_revision_required(self):
        with patch("aegisub_ai.feedback.reference_alignment._run") as run:
            changed=deepcopy(self.b);changed["lines"][0]["end_cs"]+=1
            result=review_reference(self.a,changed,*self.args)
            self.assertEqual(result["reason"],"payload_revision_mismatch")
            request,authority,receipt,history=self.args
            authority["media"][request["media_evidence_id"]]["available"]=False
            result=self.review()
            self.assertEqual(result["reason"],"media_evidence_missing_or_deleted")
            self.assertEqual(result["relations"],[])
            self.assertEqual(result["counts"]["source_unresolved"],2)
            self.assertEqual(result["counts"]["reference_unresolved"],2)
            run.assert_not_called()

    def test_unknown_unit_mapping_disallows_timing_projection(self):
        a=payload([row(20,100,"mono",[unit(20,55,"mo"),unit(55,100,"no")])])
        b=payload([row(20,100,"mono",[unit(20,55,"m"),unit(55,100,"ono")])])
        args=pair(a,b)
        r=review_reference(a,b,*args)
        self.assertFalse(r["relations"][0]["projection_scope_availability"]["timing"])
        self.assertTrue(r["relations"][0]["projection_scope_availability"]["text"])
        approval={"schema":"cl07-approval-v1","review_receipt":r["review_receipt"],"confirmed":True,
            "selections":[{"id":"r1","decision":"corrected_text","scopes":["timing","text"]}],"exceptions":[]}
        self.assertEqual(project_group(a,b,*args,approval)["reason"],"scope_unavailable")
        approval["selections"][0]["scopes"]=["text"]
        self.assertEqual(project_group(a,b,*args,approval)["status"],"review_only")

    def test_dedup_manual_import_and_cross_revision(self):
        p=self.approval()
        request,authority,receipt,history=self.args
        history["entries"].append({"workflow":"manual_save","recording_family":receipt["recording_family"],
                                   "source_revision":receipt["source_revision"],"audio_track":receipt["audio_track"],
                                   "source_indices":[0],"event_receipt":sha(900)})
        r=self.review()
        self.assertEqual(r["relations"][0]["review_reason"],"duplicate_source_span")
        self.assertEqual(self.project(p)["reason"],"approval_missing_or_stale")
        self.assertEqual(self.project(self.approval(r))["reason"],"relation_not_approved")
        p=self.approval(r);p["selections"][0]["id"]="r2";p["exceptions"]=["r1"]
        self.assertEqual(self.project(p)["status"],"review_only")
        history["entries"][0]["workflow"]="imported_replacement"
        self.assertEqual(self.review()["relations"][0]["review_reason"],"duplicate_source_span")
        history["entries"][0]["source_revision"]=sha(901)
        self.assertEqual(self.review()["reason"],"cross_revision_mapping_unverified")


if __name__=="__main__":
    unittest.main()
