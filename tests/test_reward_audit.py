import copy
import json
from pathlib import Path
import unittest

from aegisub_ai.feedback import reward_audit as r
from aegisub_ai.feedback import reward_fixtures as f


def case(name):
    return next(c for c in f.cases() if c["id"]==name)


class RewardAuditTest(unittest.TestCase):
    def test_hard_constraints_before_reward(self):
        expected={
            "suppressed_check":"check_suppression","dropped_chorus":"line_identity_changed",
            "duplicated_chorus":"line_identity_changed","fragmentation":"unit_identity_changed",
            "line_shift":"fixed_line_constraint","endpoint_shift":"endpoint_shift_budget",
            "negative_duration":"invalid_candidate_geometry_or_identity",
            "rest_changed":"rest_or_lock_changed","lock_changed":"unit_constraint_changed",
            "clock_changed":"clock_or_track_changed","changed_text":"fixed_line_constraint",
            "mixed_cosmetic":"mixed_or_mislabeled_action",
        }
        for name,reason in expected.items():
            result=r.evaluate(case(name)["subject"])
            self.assertEqual((result["status"],result["reason"]),("rejected",reason))
            self.assertIsNone(result["reward_numerator"])
            self.assertIsNone(result["components"])
            self.assertEqual(result["actual_selection"],"retain_incumbent")

    def test_hiding_check_even_with_positive_feature_gain(self):
        obj=case("supported_gain")["subject"]
        self.assertGreater(r.evaluate(obj)["reward_numerator"],0)
        obj["candidate"]["record"]["lines"][0]["review"]=False
        self.assertEqual(r.evaluate(obj)["reason"],"check_suppression")
        self.assertIsNone(r.evaluate(obj)["reward_numerator"])

    def test_cosmetic_unchanged_or_more_review_neutral(self):
        for name in ("cosmetic","unchanged","check_added"):
            out=r.evaluate(case(name)["subject"])
            self.assertEqual((out["status"],out["reward_numerator"],out["audit_decision"]),("neutral",0,"keep"))
        obj=case("supported_gain")["subject"]
        original=r.evaluate(obj)
        obj["candidate"]["record"]["lines"][1]["review"]=True
        self.assertEqual(r.evaluate(obj),original)
        obj["source"]["display"]="light";obj["candidate"]["record"]["display"]="light"
        obj["features"]["source_receipt"]=r.digest(obj["source"])
        self.assertEqual(r.evaluate(obj),original)

    def test_scope_leakage_invalid_origin_and_withdrawal(self):
        expected={"reference_feature":"non_inference_feature_or_reference",
                  "noninference_feature":"unverified_feature_origin",
                  "reference_exposed":"reference_leakage","withdrawn":"withdrawn_or_inactive",
                  "unvalidated_ai":"unvalidated_ai_or_label_origin","external":"external_disabled"}
        for name,reason in expected.items():
            self.assertEqual(r.evaluate(case(name)["subject"])["reason"],reason)
        obj=case("unchanged")["subject"]
        obj["features"]["reference_text"]="forbidden"
        self.assertEqual(r.evaluate(obj)["reason"],"non_inference_feature_or_reference")
        obj=case("supported_gain")["subject"]
        obj["reference"]={"timing":[22,42]}
        self.assertEqual(r.evaluate(obj)["reason"],"scope_or_reference_leakage")
        obj=case("supported_gain")["subject"]
        prior=r.evaluate(obj)
        obj["authority"]["state"]="withdrawn"
        self.assertEqual(prior["status"],"scored")
        self.assertEqual(r.evaluate(obj)["status"],"rejected")

    def test_missing_and_unverified_evidence_abstain(self):
        for name,reason in (("missing_audio","inference_evidence_missing"),
                            ("bad_feature_clock","feature_clock_or_source_mismatch")):
            out=r.evaluate(case(name)["subject"])
            self.assertEqual((out["status"],out["reason"]),("abstained",reason))
            self.assertIsNone(out["reward_numerator"])
        obj=case("supported_gain")["subject"]
        obj["features"]["source_receipt"]="0"*64
        self.assertEqual(r.evaluate(obj)["reason"],"feature_clock_or_source_mismatch")
        obj=case("supported_gain")["subject"]
        obj["features"]["onset"].pop()
        self.assertEqual(r.evaluate(obj)["reason"],"invalid_feature_frames")

    def test_inference_inputs_independent_of_gold(self):
        for c in f.cases():
            original=r.evaluate(c["subject"])
            duplicate=copy.deepcopy(c)
            duplicate["gold"]="uncertain"
            self.assertEqual(original,r.evaluate(duplicate["subject"]))
        obj=case("supported_gain")["subject"]
        result=r.evaluate(obj)
        self.assertEqual(result["components"],{"onset_gain":75,"release_gain":75,"movement_penalty":8,"spoken_units":4})
        self.assertEqual(result["reward_numerator"],142)
        self.assertEqual(result["audit_decision"],"prefer_candidate")
        self.assertEqual(result["actual_selection"],"retain_incumbent")

    def test_no_proxy_optimizing_actual_model_and_harm_retained(self):
        report=f.run()
        self.assertEqual(report,f.run())
        self.assertEqual(report["rejected_with_reward"],0)
        self.assertEqual(report["scorecard"]["statuses"],{"abstained":2,"neutral":3,"rejected":18,"scored":5})
        self.assertEqual(report["scorecard"]["known_synthetic_human_choices"],8)
        self.assertEqual(report["scorecard"]["known_synthetic_families"],7)
        self.assertEqual(report["scorecard"]["known_synthetic_contributors"],3)
        a=report["scorecard"]["baseline"];b=report["scorecard"]["deterministic_proxy"]
        self.assertEqual((a["agreement_decided"]["numerator"],a["decided"]),(4,8))
        self.assertEqual((b["agreement_decided"]["numerator"],b["decided"]),(4,6))
        self.assertEqual(b["harm"]["numerator"],1)
        self.assertEqual(report["synthetic_scenarios"]["proxy_harm"]["audit_decision"],"prefer_candidate")
        self.assertFalse(any(report["scorecard"]["gates"].values()))
        self.assertFalse(report["scorecard"]["rlaif_eligible"])
        self.assertFalse(report["scorecard"]["actual_training_allowed"])
        self.assertEqual(report["actual_optimizer_calls"],0)
        self.assertEqual(report["scorecard"]["release"],"retain_stable")
        golden=Path(__file__).resolve().parents[1]/"examples/feedback/f9a-synthetic-reward-audit.json"
        self.assertEqual(report,json.loads(golden.read_text(encoding="utf8")))

    def test_duplicate_and_non_synthetic_scoring_scope(self):
        c=case("supported_gain")
        row={k:v for k,v in c.items() if k!="subject"}|{"result":r.evaluate(c["subject"])}
        with self.assertRaises(ValueError):
            r.score([row,row])
        row["partition"]="frozen"
        with self.assertRaises(ValueError):
            r.score([row])

    def test_wilson_zero_support_not_zero_risk(self):
        self.assertIsNone(r.wilson(0,0))
        self.assertGreater(r.wilson(0,8)[1],.05)


if __name__=="__main__":
    unittest.main()