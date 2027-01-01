"""F6 smoke exercises only; no training, model, media or new benchmark."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from aegisub_ai.feedback import admission as a
from aegisub_ai.feedback.contract import canonical_digest
from aegisub_ai.feedback.supervised_protocol import (
    ARMS, BUDGET, SEEDS, TASK_MINIMA, aggregate_start_decision,
    compare_synthetic, preflight, protocol, validate_plan)
from test_feedback_admission import bind, context, record, withdraw, sha

ROOT=Path(__file__).resolve().parents[1]


def plan_for(rows, receipt, task="timing_only"):
    p={"task":task,"manifest_receipt":receipt,"parent":sha(901),
       "preprocessing":sha(902),"historical_mix":sha(903),
       "frozen_exclusion":sha(904),"contributor_authority":sha(905),
       "seeds":list(SEEDS),
       "assignments":{r["target"]:"fit" for r in rows},
       "contributors":{r["target"]:sha(i+1000) for i,r in enumerate(rows)}}
    p["arms"]={arm:{k:p[k] for k in ("parent","preprocessing","historical_mix")}
               for arm in ARMS}
    for arm,slot in zip(ARMS,("none","matched_nonfeedback","approved_task")):
        p["arms"][arm].update(budget={k:0 for k in BUDGET} if arm=="stable" else dict(BUDGET),task_slot=slot)
    p["contributor_authority"]=canonical_digest(p["contributors"])
    p["split_receipt"]=canonical_digest(p["assignments"])
    return p


def f5_setup():
    auth=context()
    sub=bind(auth,record(1))
    previous=a.build_manifest([sub],auth)
    eligible=[{"target":r["tasks"]["timing_only"]["target_receipt"],"family":r["family"]}
              for r in previous["manifest"]["entries"] if "timing_only" in r["eligible_tasks"]]
    return auth,sub,previous,plan_for(eligible,previous["manifest_receipt"])


def song(i,errors=10,hit=8,check=1,review=2,runtime=100,harm=0):
    return {"song_id":sha(i),"group_id":sha(i+100),"duration_cs":600,
            "runtime_ms":runtime,"changed_line_harm":harm,"invalid_lines":0,
            "flagged_intervals":[[0,100]]*check,
            "counts":{"errors":errors,"chars":100,"check":check,"lines":5,
                      "hit100":hit,"units":10,"severe_unchecked":0,
                      "unchecked_misses":1,"unchecked":10-review,"reference_lines":5,
                      "review_units":review,"output_units":10}}


def counts_fixture():
    return {"stable":[song(1),song(2)],"no_feedback":[song(1),song(2)],
            "candidate":[song(1,errors=8,hit=9),song(2,errors=8,hit=9)]}


class SupervisedProtocolTests(unittest.TestCase):
    def test_actual_cl09_public_start_is_blocked(self):
        raw=json.loads((ROOT/"examples/feedback/cl09-producer-aggregate.json").read_text())
        report=aggregate_start_decision(raw)
        self.assertEqual(report["manifest_receipt"],"461e1a616c287fc26099366293926581e0caa145d5dbe6e763d88b05bf7ffbda")
        self.assertEqual(report["real_eligible_examples"],0)
        self.assertEqual([r["eligible_fixture_groups"] for r in report["tasks"].values()],[1,1,0,0])
        self.assertEqual(report["decision"],"blocked")
        self.assertEqual(report["optimizer_calls"],0)
        self.assertFalse(protocol()["fit_authorized"])

    def test_missing_or_claimed_authority_is_not_measured_zero(self):
        for raw in ({},None,{"actual_real_examples":5,"actual_training_allowed":True}):
            r=aggregate_start_decision(raw)
            self.assertIsNone(r["real_eligible_examples"])
            self.assertFalse(r["fit_authorized"])
            self.assertTrue(all("upstream_fixture_receipt_unverified" in t["reasons"]
                                for t in r["tasks"].values()))

    def test_preflight_actually_rechecks_f5_but_never_authorizes(self):
        auth,sub,previous,p=f5_setup()
        result=preflight(previous,[sub],auth,p)
        self.assertEqual(result["groups"],{"fit":1,"development":0,"evaluation":0})
        self.assertIn("insufficient_independent_groups",result["reasons"])
        self.assertFalse(result["fit_authorized"])

    def test_withdrawal_or_clock_change_invalidates_even_same_plan(self):
        auth,sub,previous,p=f5_setup()
        withdraw(auth,sub)
        result=preflight(previous,[sub],auth,p)
        self.assertIn("stale_or_revoked_manifest",result["reasons"])
        self.assertFalse(result["fit_authorized"])
        auth,sub,previous,p=f5_setup()
        auth["events"][sub["event_id"]]["binding"]["reference_clock"]["offset_cs"]=1
        result=preflight(previous,[sub],auth,p)
        self.assertIn("stale_or_revoked_manifest",result["reasons"])
        self.assertEqual(result["optimizer_calls"],0)

    def test_frozen_family_change_and_missing_authority_fail_closed(self):
        auth,sub,previous,p=f5_setup()
        auth["family_splits"][sha(1)]="frozen_test"
        self.assertIn("stale_or_revoked_manifest",preflight(previous,[sub],auth,p)["reasons"])
        self.assertIn("admission_evidence_unavailable",preflight(previous,[sub],{},p)["reasons"])

    def sufficient_plan(self):
        rows=[{"target":sha(i+200),"family":sha(i+300)} for i in range(20)]
        p=plan_for(rows,sha(999))
        for i,r in enumerate(rows):
            p["assignments"][r["target"]]="fit" if i<12 else ("development" if i<16 else "evaluation")
        p["split_receipt"]=canonical_digest(p["assignments"])
        return rows,p

    def test_minimum_counts_threshold_and_equal_budget(self):
        rows,p=self.sufficient_plan()
        self.assertEqual(validate_plan(p,rows),([],{ "fit":12,"development":4,"evaluation":4}))
        rows.pop();p["assignments"].pop(sha(219));p["contributors"].pop(sha(219))
        self.assertIn("insufficient_independent_groups",validate_plan(p,rows)[0])
        p["arms"]["candidate"]["budget"]["updates"]+=1
        self.assertIn("unequal_budget",validate_plan(p,rows)[0])

    def test_split_isolation_family_and_contributor(self):
        rows,p=self.sufficient_plan()
        rows[-1]["family"]=rows[0]["family"]
        p["contributors"][rows[-1]["target"]]=p["contributors"][rows[0]["target"]]
        reasons,_=validate_plan(p,rows)
        self.assertIn("recording_family_leakage",reasons)
        self.assertIn("contributor_leakage",reasons)

    def test_unsupported_task_and_missing_receipts(self):
        rows,p=self.sufficient_plan()
        p["parent"]=None
        self.assertIn("missing_parent_receipt",validate_plan(p,rows)[0])
        p["task"]="human_preference"
        self.assertIn("unsupported_supervised_task",validate_plan(p,rows)[0])

    def test_count_fixture_preserves_both_controls_and_never_promotes(self):
        r=compare_synthetic(counts_fixture())
        self.assertEqual(r["decision"],"blocked_synthetic_only")
        self.assertEqual(r["raw_totals"]["stable"]["errors"],20)
        self.assertEqual(r["raw_totals"]["candidate"]["errors"],16)
        for c in r["comparisons"].values():
            self.assertTrue(c["fixture_gate_pass"])
            self.assertEqual(len(c["paired_groups"]),2)
            self.assertTrue(c["uncertainty"]["joint100"]["available"])
        self.assertFalse(r["fit_authorized"])

    def test_workload_and_family_harm_block_aggregate_gain(self):
        arms=counts_fixture()
        arms["candidate"]=[song(1,errors=7,hit=10,check=2,review=4),song(2,errors=8,hit=7,harm=1)]
        r=compare_synthetic(arms)
        c=r["comparisons"]["stable"]
        self.assertFalse(c["fixture_gate_pass"])
        self.assertFalse(c["safety"]["check"])
        self.assertFalse(c["safety"]["family_joint"])
        self.assertFalse(c["safety"]["changed_line_harm"])

    def test_undefined_or_changed_denominators_and_missing_workload(self):
        arms=counts_fixture();arms["candidate"][0]["counts"]["chars"]=101
        self.assertEqual(compare_synthetic(arms)["decision"],"blocked_invalid_evidence")
        arms=counts_fixture();arms["candidate"][0]["counts"]["review_units"]=None
        self.assertEqual(compare_synthetic(arms)["decision"],"blocked_invalid_evidence")
        arms=counts_fixture();arms.pop("no_feedback")
        self.assertEqual(compare_synthetic(arms)["decision"],"blocked_invalid_evidence")


if __name__=="__main__":
    unittest.main()
