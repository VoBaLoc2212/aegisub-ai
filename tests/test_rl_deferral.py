"""Fixture-only policy stop checks; no reward function or optimizer."""
from copy import deepcopy
import unittest

from aegisub_ai.feedback.rl_deferral import (
    ARMS, CONTROLS, REWARD, disposition, protocol, support_diagnostic,
    synthetic_stop)
from aegisub_ai.feedback.supervised_protocol import BUDGET
from aegisub_ai.feedback.contract import canonical_digest
from test_supervised_protocol import song, sha


def log(i=1,source="human"):
    r={"evidence":"synthetic","active_authority":True,"split":"fit",
            "holdout_overlap":False,"context":sha(i+100),"policy":sha(60),
            "parent":sha(61),"reward":REWARD,"authority":sha(62),"current_authority":sha(62),"target_policy":sha(63),
            "family":sha(i+200),"contributor":sha(i+300),"log_id":sha(i),
            "reward_source":source,"independent_gold":True,"confidence_bp":9000,
            "behavior_bp":{"retain":5000,"bounded_timing":3000,"review_abstain":2000},
            "target_bp":{"retain":4000,"bounded_timing":4000,"review_abstain":2000},
            "action":"bounded_timing",
            "action_set":{a:sha(i*10+j) for j,a in enumerate(("retain","bounded_timing","review_abstain"))}}
    r["action_set_receipt"]=canonical_digest({"context":r["context"],"actions":r["action_set"]})
    return r


def preference():
    return {"evidence":"synthetic","independent_gold":True,"groups":20,"contributors":10,
            "known":100,"decided":100,"agreement":100,"harm":0,
            "control_agreement":dict.fromkeys(CONTROLS,90)}


def controls():
    return {arm:[song(1),song(2)] for arm in CONTROLS}


def good():
    return [song(1,errors=8,hit=9),song(2,errors=8,hit=9)]


def integrity():
    return dict.fromkeys(("source_identity","locks","positive_monotone","coverage",
                          "explicit_rests","current_authority","no_reference_leakage",
                          "independent_human_evaluation"),True)


class DeferralTests(unittest.TestCase):
    def test_every_registered_arm_unrun_no_actual_candidate(self):
        d=disposition()
        self.assertEqual(set(d["arms"]),set(ARMS))
        self.assertEqual(d["candidate_count"],0)
        self.assertFalse(d["actual_fit_authorized"])
        self.assertFalse(d["release_authorized"])
        for a in d["arms"].values():
            self.assertEqual(a["status"],"unrun")
            self.assertEqual(a["updates"],0)
            self.assertIsNone(a["actual_reward"])
            self.assertIsNone(a["actual_quality"])
        self.assertIn("ai_reviewers_unvalidated",d["arms"]["offline_rlaif"]["reasons"])

    def test_equal_prospective_budgets(self):
        p=protocol()
        for arm in ARMS:
            self.assertEqual(p["arms"][arm]["budget"],{k:0 for k in BUDGET} if arm=="stable" else BUDGET)
        self.assertFalse(p["online_exploration"])
        self.assertFalse(p["frozen_test_authorized"])

    def test_good_invented_propensities_mechanics_only(self):
        r=support_diagnostic([log(1),log(2)],arm="offline_rlhf")
        self.assertEqual(r["status"],"fixture_mechanics_only")
        self.assertEqual(r["ess"],"2")
        self.assertFalse(r["actual_fit_authorized"])
        self.assertFalse(r["estimator_executed"])

    def test_missing_support_or_unsupported_action(self):
        self.assertEqual(support_diagnostic([],arm="offline_rlhf")["status"],"abort")
        x=log();x["behavior_bp"]={"retain":8000,"bounded_timing":0,"review_abstain":2000}
        self.assertIn("unsupported_action",support_diagnostic([x],arm="offline_rlhf")["reasons"])
        x=log();x["behavior_bp"]=None
        self.assertIn("invalid_or_missing_propensity",support_diagnostic([x],arm="offline_rlhf")["reasons"])

    def test_large_ratio_and_low_effective_support(self):
        x=log(1);x["behavior_bp"]={"retain":9000,"bounded_timing":1000,"review_abstain":0}
        x["target_bp"]={"retain":0,"bounded_timing":10000,"review_abstain":0}
        y=log(2);y["target_bp"]={"retain":10000,"bounded_timing":0,"review_abstain":0}
        z=log(3);z["target_bp"]=y["target_bp"]
        r=support_diagnostic([x,y,z],arm="offline_rlhf")
        self.assertIn("importance_ratio_exceeds_cap",r["reasons"])
        self.assertIn("insufficient_effective_support",r["reasons"])

    def test_reward_source_independence_version_and_confidence(self):
        x=log();x["reward"]=sha(1001);x["confidence_bp"]=7999
        r=support_diagnostic([x],arm="offline_rlaif")
        self.assertIn("reward_source_or_independence",r["reasons"])
        self.assertIn("receipt_mismatch",r["reasons"])
        self.assertIn("missing_reward_confidence",r["reasons"])

    def test_withdrawn_or_holdout_and_mixed_parent_abort(self):
        x=log();x["active_authority"]=False;x["holdout_overlap"]=True
        y=log(2);y["parent"]=sha(1002)
        r=support_diagnostic([x,y],arm="offline_rlhf")
        for reason in ("unverified_or_revoked_authority","holdout_or_unverified_split",
                       "mixed_parent_or_behavior_policy"):
            self.assertIn(reason,r["reasons"])

    def test_duplicate_log_cannot_add_support(self):
        x=log()
        self.assertIn("duplicate_or_invalid_log",support_diagnostic([x,deepcopy(x)],arm="offline_rlhf")["reasons"])

    def test_even_positive_toy_counts_pass_only_fixture(self):
        r=synthetic_stop(controls(),good(),reward_improvement=10,integrity=integrity(),preference=preference())
        self.assertEqual(r["decision"],"fixture_mechanics_only")
        self.assertEqual(set(r["comparisons"]),set(CONTROLS))
        self.assertTrue(r["retain_original"])
        self.assertFalse(r["actual_release_authorized"])

    def test_missing_or_low_independent_preference_support_aborts(self):
        p=preference();p["harm"]=10
        r=synthetic_stop(controls(),good(),reward_improvement=100,integrity=integrity(),preference=p)
        self.assertIn("independent_preference_gate_failed",r["reasons"])
        self.assertFalse(r["preference"]["gates"]["harm_upper"])
        r=synthetic_stop(controls(),good(),reward_improvement=100,integrity=integrity())
        self.assertIn("independent_preference_gate_failed",r["reasons"])

    def test_stale_action_set_and_authority_fail_closed(self):
        x=log();x["action_set"]["retain"]=sha(333);x["current_authority"]=sha(334)
        r=support_diagnostic([x],arm="offline_rlhf")
        self.assertIn("unverified_action_set",r["reasons"])
        self.assertIn("stale_authority",r["reasons"])

    def test_reward_exploit_hard_invariant_cannot_be_compensated(self):
        bad=integrity();bad["coverage"]=False;bad["locks"]=False
        r=synthetic_stop(controls(),good(),reward_improvement=100,integrity=bad)
        self.assertEqual(r["decision"],"abort")
        self.assertIn("simulated_reward_exploitation",r["reasons"])

    def test_reward_exploit_workload_family_and_correct_line_harm(self):
        candidate=[song(1,errors=5,hit=10,check=2,review=4),song(2,errors=7,hit=7,harm=1)]
        r=synthetic_stop(controls(),candidate,reward_improvement=200,integrity=integrity())
        self.assertIn("simulated_reward_exploitation",r["reasons"])
        self.assertFalse(r["comparisons"]["stable"]["safety"]["family_joint"])
        self.assertFalse(r["comparisons"]["stable"]["safety"]["check"])
        self.assertFalse(r["comparisons"]["stable"]["safety"]["changed_line_harm"])

    def test_missing_control_or_invalid_denominator_fails_closed(self):
        c=controls();c.pop("supervised")
        self.assertIn("missing_comparable_control",synthetic_stop(c,good(),reward_improvement=0,integrity=integrity())["reasons"])
        bad=good();bad[0]["counts"]["chars"]+=1
        self.assertIn("invalid_quality_evidence",synthetic_stop(controls(),bad,reward_improvement=1,integrity=integrity())["reasons"])


if __name__=="__main__":
    unittest.main()
