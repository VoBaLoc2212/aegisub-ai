"""CL11 synthetic dry-run control, no real scheduler or optimizer."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aegisub_ai.feedback import admission as a, dry_run_proposals as d
from aegisub_ai.feedback.contract import canonical_digest
from aegisub_ai.feedback.supervised_protocol import protocol, TASK_MINIMA
from test_feedback_admission import bind,context,record,withdraw,sha
from test_supervised_protocol import plan_for

ROOT=Path(__file__).resolve().parents[1]
NOW=100000

def build(n=20,task="timing_only",*,split_counts=None):
    auth=context()
    auth["family_splits"].update({sha(i):"train" for i in range(1,n+1)})
    is_acoustic=task.startswith("acoustic")
    kind="text" if task.endswith("text") else "timing"
    submissions=[]
    for i in range(1,n+1):
        submissions.append(bind(auth,record(i,family=i,job=i,kind=kind,acoustic="features" if is_acoustic else None),
                                acoustic="features" if is_acoustic else None))
    return prepare(submissions,auth,task,split_counts=split_counts)

def prepare(submissions,auth,task="timing_only",*,split_counts=None):
    previous=a.build_manifest(submissions,auth)
    eligible=[{"target":r["tasks"][task]["target_receipt"],"family":r["family"]}
              for r in previous["manifest"]["entries"] if task in r["eligible_tasks"]]
    eligible.sort(key=lambda x:x["family"])
    plan=plan_for(eligible,previous["manifest_receipt"],task)
    if split_counts is None:
        fit,development,evaluation=TASK_MINIMA[task]
        split_counts=(fit,development,max(0,len(eligible)-fit-development))
    f,g,_=split_counts
    for i,row in enumerate(eligible):
        plan["assignments"][row["target"]]="fit" if i<f else "development" if i<f+g else "evaluation"
    plan["split_receipt"]=canonical_digest(plan["assignments"])
    holdout={"validation_families":[sha(i) for i in range(700,712)],
             "frozen_families":[sha(i) for i in range(800,812)]}
    holdout["receipt"]=canonical_digest(holdout)
    plan["frozen_exclusion"]=holdout["receipt"]
    ctx={"schema":d.SCHEMA,"mode":"synthetic","current_parent":plan["parent"],
         "parent_package_receipt":sha(910),"recipe_receipt":sha(911),
         "matched_control_receipt":sha(912),"replay_receipt":plan["historical_mix"],
         "older_skill_receipt":sha(913),"older_skill_exposure_receipt":sha(914),
         "evaluation_receipt":sha(915),"holdout":holdout,
         "rollback":{"known_good_parent":plan["parent"],"known_good_package":sha(910),
                     "compatibility_receipt":sha(916),"verification_receipt":sha(917),
                     "health_recovery_receipt":sha(918),"staging_bytes":d.GIB//4,
                     "rollback_bytes":d.GIB//4,"explicit_confirmation_only":True,"no_activation":True},
         "resources":{"free_bytes":20*d.GIB,"work_bytes":d.GIB,"gpu_seconds":1200,
                      "cpu_seconds":600,"free_vram_bytes":6*d.GIB}}
    return previous,submissions,auth,plan,ctx


def aggregate():
    """Public aggregate only; never serialize proposal payloads or IDs."""
    raw=json.loads((ROOT/"examples/feedback/cl09-producer-aggregate.json").read_text(encoding="utf-8"))
    public=d.inspect_public(raw)
    with TemporaryDirectory(prefix="synthetic-cl11-aggregate-") as tmp:
        root=Path(tmp).resolve()
        ledger=d.DryRunLedger(root/"timing",synthetic=True)
        before=ledger.consider(*build(19),NOW)
        args=build(20)
        equal=ledger.consider(*args,NOW+1)
        repeated=d.DryRunLedger(root/"timing",synthetic=True).consider(*args,NOW+2)
        reviewed=ledger.review(equal["key"],*args,NOW+3,executor=d.MockExecutor())
        next_args=build(24)
        cooldown=ledger.consider(*next_args,NOW+4)
        next_proposal=ledger.consider(*next_args,NOW+1+d.COOLDOWN)
        withdraw(next_args[2],next_args[1][0]);next_args[1][0]["record"]=None
        revoked=ledger.review(next_proposal["key"],*next_args,NOW+2+d.COOLDOWN,executor=d.MockExecutor())
        acoustic=d.DryRunLedger(root/"acoustic",synthetic=True).consider(*build(41,"acoustic_timing"),NOW)
        rows=ledger.history()
        return {"schema":"cl11-public-synthetic-aggregate-v1","policy_receipt":d.policy_receipt(),
                "f6_protocol_receipt":d.F6_RECEIPT,"cl09_manifest_receipt":public["f6"]["manifest_receipt"],
                "actual_real_examples":public["f6"]["real_eligible_examples"],"actual_proposals":public["proposals"],
                "actual_work_scheduled":0,"actual_optimizer_calls":0,"actual_fit_allowed":False,"promotion_allowed":False,
                "cl09_task_groups":{k:v["eligible_fixture_groups"] for k,v in public["f6"]["tasks"].items()},
                "synthetic_cases":{"below":{"groups":19,"state":before["state"],"proposals":before["proposal_count"]},
                    "equal":{"groups":20,"state":equal["state"],"proposals":equal["proposal_count"]},
                    "restart":{"identical":equal==repeated,"proposals":repeated["proposal_count"]},
                    "review":{"state":reviewed["state"],"mock_reviews":reviewed["mock_review_count"],"score_performed":False},
                    "cooldown":{"state":cooldown["state"]},"new_groups":{"state":next_proposal["state"],"new_groups":next_proposal["proposal"]["new_independent_groups"]},
                    "withdrawal":{"state":revoked["state"],"mock_reviews":revoked["mock_review_count"]},
                    "above_acoustic":{"groups":41,"state":acoustic["state"],"proposals":acoustic["proposal_count"]}},
                "timing_ledger":{"rows":len(rows),"historical_proposals":sum(r["proposal_count"] for r in rows),
                                 "mock_reviews":sum(r["mock_review_count"] for r in rows)}}

class DryRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(prefix="synthetic-cl11-")
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()/"ledger"
        self.ledger=self.reopen()

    def reopen(self):
        return d.DryRunLedger(self.root,synthetic=True)

    def consider(self,args,now=NOW):
        return self.ledger.consider(*args,now)

    def no_work(self,result):
        self.assertEqual(result["work_scheduled"],0)
        self.assertEqual(result["optimizer_calls"],0)
        self.assertFalse(result["actual_fit_allowed"])
        self.assertFalse(result["promotion_allowed"])

    def test_public_synthetic_aggregate_and_policy_lock(self):
        self.assertEqual(d.policy_receipt(),"d3e590062ac1bd1960ae425c9c624164d32193ad690d6d926ced20255e9bc2b2")
        expected=json.loads((ROOT/"examples/feedback/cl11-dry-run-aggregate.json").read_text(encoding="utf-8"))
        self.assertEqual(aggregate(),expected)
        self.assertEqual(expected["actual_proposals"],0)
        self.assertEqual(expected["actual_optimizer_calls"],0)

    def test_public_actual_cl09_zero(self):
        raw=json.loads((ROOT/"examples/feedback/cl09-producer-aggregate.json").read_text(encoding="utf-8"))
        result=d.inspect_public(raw)
        self.assertEqual(result["state"],"blocked")
        self.assertEqual(result["proposals"],0)
        self.assertEqual(result["f6"]["real_eligible_examples"],0)
        self.assertEqual(result["f6"]["manifest_receipt"],
                         "461e1a616c287fc26099366293926581e0caa145d5dbe6e763d88b05bf7ffbda")
        self.assertEqual(d.F6_RECEIPT,canonical_digest(protocol()))
        self.assertEqual(self.ledger.history(),[])
        self.no_work(result)

    def test_below_threshold_waiting(self):
        r=self.consider(build(19))
        self.assertEqual(r["state"],"waiting")
        self.assertIn("insufficient_independent_groups",r["reasons"])
        self.assertEqual(r["proposal_count"],0)
        self.no_work(r)

    def test_equal_threshold_pins_and_one_proposal_across_restart(self):
        args=build(20)
        r=self.consider(args)
        self.assertEqual(r["state"],"proposed")
        self.assertEqual(r["proposal_count"],1)
        p=r["proposal"]
        self.assertEqual(p["independent_groups"],{"fit":12,"development":4,"evaluation":4})
        self.assertEqual(p["approved_targets"],20)
        self.assertEqual(p["new_approved_targets"],20)
        self.assertEqual(p["new_independent_groups"],20)
        self.assertEqual(p["manifest_receipt"],args[0]["manifest_receipt"])
        self.assertEqual(p["plan_receipt"],canonical_digest(args[3]))
        self.assertEqual(p["f6_protocol_receipt"],d.F6_RECEIPT)
        self.assertFalse(p["f6_preflight"]["fit_authorized"])
        self.assertIn("synthetic_only_no_measured_authorization",p["f6_preflight"]["reasons"])
        self.assertEqual(p["plan"]["arms"]["candidate"]["budget"],p["plan"]["arms"]["no_feedback"]["budget"])
        self.assertEqual(len(p["evidence"]["holdout"]["frozen_families"]),12)
        self.assertEqual(len(p["evidence"]["holdout"]["validation_families"]),12)
        self.assertEqual(p["rollback_requirements"],list(d.ROLLBACK_REQUIREMENTS))
        self.assertEqual(p["evaluation_requirements"],list(d.EVALUATION_REQUIREMENTS))
        self.ledger=self.reopen()
        self.assertEqual(self.consider(args,NOW+1),r)
        self.assertEqual(len(self.ledger.history()),1)
        self.no_work(r)

    def test_above_threshold_with_acoustic_fixture_only(self):
        args=build(41,"acoustic_timing")
        r=self.consider(args)
        self.assertEqual(r["state"],"proposed")
        self.assertEqual(r["proposal"]["independent_groups"],{"fit":24,"development":8,"evaluation":9})
        self.assertEqual(r["proposal"]["approved_targets"],41)
        self.no_work(r)

    def test_concurrent_workers_one_snapshot_and_mock_review(self):
        args=build()
        def work(_):
            return self.reopen().consider(*args,NOW)
        with ThreadPoolExecutor(max_workers=3) as pool:
            outputs=list(pool.map(work,range(3)))
        self.assertTrue(all(x==outputs[0] for x in outputs))
        self.assertEqual(len(self.ledger.history()),1)
        key=outputs[0]["key"]
        def review(_):
            return self.reopen().review(key,*args,NOW+1,executor=d.MockExecutor())
        with ThreadPoolExecutor(max_workers=3) as pool:
            receipts=list(pool.map(review,range(3)))
        self.assertTrue(all(x==receipts[0] for x in receipts))
        self.assertEqual(receipts[0]["state"],"reviewed")
        self.assertEqual(receipts[0]["mock_review_count"],1)
        self.assertFalse(receipts[0]["mock_receipt"]["score_performed"])
        self.assertIsNone(receipts[0]["mock_receipt"]["candidate_package"])
        self.no_work(receipts[0])

    def test_new_approvals_cooldown_and_dedup(self):
        first=self.consider(build())
        second_args=build(24)
        second=self.consider(second_args,NOW+1)
        self.assertEqual(second["state"],"waiting")
        self.assertIn("cooldown",second["reasons"])
        self.assertEqual(self.ledger.history()[0]["state"],"canceled")
        second=self.consider(second_args,NOW+d.COOLDOWN)
        self.assertEqual(second["state"],"proposed")
        self.assertEqual(second["proposal"]["new_approved_targets"],4)
        self.assertEqual(second["proposal"]["new_independent_groups"],4)
        # Repeated equivalent target through another job is deduplicated
        # by F5; a changed manifest alone is not a new example.
        _,subs,auth,_,_=build(24)
        subs.append(bind(auth,record(80,family=1,job=80)))
        third=prepare(subs,auth)
        self.assertEqual(third[0]["report"]["primary_dispositions"]["duplicate"],1)
        r=self.consider(third,NOW+2*d.COOLDOWN)
        self.assertEqual(r["state"],"waiting")
        self.assertIn("insufficient_new_approved_targets_or_groups",r["reasons"])
        self.no_work(r)

    def test_insufficient_new_families_even_many_new_ranges(self):
        self.consider(build())
        _,subs,auth,_,_=build()
        # Four disjoint same-family targets; count examples but not new
        # independent families. F5 canonical family map remains same.
        for i in range(4):
            subs.append(bind(auth,record(80+i,family=1,job=80+i),span=(2+2*i,4+2*i)))
        args=prepare(subs,auth,split_counts=(16,4,4))
        # Ensure every target belonging to family 1 stays in fit.
        r=self.consider(args,NOW+d.COOLDOWN)
        self.assertEqual(r["state"],"waiting")
        self.assertIn("insufficient_new_approved_targets_or_groups",r["reasons"])

    def test_failed_resource_and_rollback_prereqs_zero_mock_review(self):
        args=build()
        args[4]["resources"]["free_bytes"]=d.RESERVE
        r=self.consider(args)
        self.assertEqual(r["state"],"blocked");self.assertIn("insufficient_storage",r["reasons"])
        self.assertEqual(r["proposal_count"],0)
        with patch.object(d.MockExecutor,"review",side_effect=AssertionError("must not review")):
            self.assertEqual(self.ledger.review(r["key"],*args,NOW+1,executor=d.MockExecutor())["state"],"blocked")
        args[4]["resources"]["free_bytes"]=20*d.GIB
        args[4]["resources"]["gpu_seconds"]=d.MAX_GPU_SECONDS+1
        self.assertIn("compute_cap_exceeded",self.consider(args,NOW+2)["reasons"])
        args[4]["resources"]["gpu_seconds"]=1200
        args[4]["rollback"]["explicit_confirmation_only"]=False
        self.assertIn("rollback_requirements_unavailable",self.consider(args,NOW+3)["reasons"])
        args[4]["rollback"]["explicit_confirmation_only"]=True
        args[4]["older_skill_receipt"]=None
        self.assertIn("missing_older_skill_receipt",self.consider(args,NOW+4)["reasons"])
        args[4]["older_skill_receipt"]=sha(913)
        self.assertEqual(self.consider(args,NOW+5)["state"],"proposed")
        self.no_work(r)

    def test_stale_parent_and_changed_plan_cancels_no_reproposal(self):
        args=build()
        p=self.consider(args)
        args[4]["current_parent"]=sha(9999)
        r=self.consider(args,NOW+1)
        self.assertEqual(r["state"],"canceled")
        self.assertEqual(r["proposal_count"],1)
        args[4]["current_parent"]=args[3]["parent"]
        self.assertEqual(self.consider(args,NOW+2)["state"],"canceled")
        self.no_work(r)

    def test_withdrawal_before_review_and_after_mock_review(self):
        args=build();p=self.consider(args)
        withdraw(args[2],args[1][0]);args[1][0]["record"]=None
        with patch.object(d.MockExecutor,"review",side_effect=AssertionError("stale review")):
            r=self.ledger.review(p["key"],*args,NOW+1,executor=d.MockExecutor())
        self.assertEqual(r["state"],"canceled");self.assertEqual(r["mock_review_count"],0)
        self.assertIn("stale_or_revoked_manifest",r["reasons"])
        self.no_work(r)
        # New ledger: after review, changed authority still invalidates receipt.
        self.root=Path(self.tmp.name).resolve()/"second";self.ledger=self.reopen()
        args=build();p=self.consider(args)
        r=self.ledger.review(p["key"],*args,NOW+1,executor=d.MockExecutor())
        self.assertEqual(r["state"],"reviewed")
        withdraw(args[2],args[1][0]);args[1][0]["record"]=None
        r=self.ledger.review(p["key"],*args,NOW+2,executor=d.MockExecutor())
        self.assertEqual(r["state"],"canceled");self.assertEqual(r["mock_review_count"],1)

    def test_withdrawal_during_mock_review_blocks_commit(self):
        args=build()
        p=self.consider(args)
        executor=d.MockExecutor()
        original=executor.review
        def interrupt(proposal,boundary):
            mock=original(proposal,boundary)
            withdraw(args[2],args[1][0]);args[1][0]["record"]=None
            return mock
        with patch.object(executor,"review",side_effect=interrupt):
            r=self.ledger.review(p["key"],*args,NOW+1,executor=executor)
        self.assertEqual(r["state"],"canceled")
        self.assertIn("pre_commit_receipt_changed",r["reasons"])
        self.assertEqual(r["mock_review_count"],0)
        self.assertIsNone(r["mock_receipt"])
        self.no_work(r)

    def test_group_leakage_holdout_and_budget_block(self):
        args=build()
        plan=args[3]
        targets=list(plan["assignments"])
        plan["contributors"][targets[-1]]=plan["contributors"][targets[0]]
        plan["contributor_authority"]=canonical_digest(plan["contributors"])
        r=self.consider(args)
        self.assertIn("contributor_leakage",r["reasons"]);self.assertEqual(r["state"],"blocked")
        args=build();args[4]["holdout"]["frozen_families"][0]=sha(1)
        holdout=args[4]["holdout"];holdout["receipt"]=canonical_digest({k:sorted(v) for k,v in holdout.items() if k!="receipt"})
        args[3]["frozen_exclusion"]=holdout["receipt"]
        r=self.consider(args,NOW+1)
        self.assertIn("holdout_family_leakage",r["reasons"])
        args=build();args[3]["arms"]["candidate"]["budget"]["updates"]+=1
        self.assertIn("unequal_budget",self.consider(args,NOW+2)["reasons"])
        self.no_work(r)

    def test_heldout_collision_in_f5_blocks_and_missing_manifest(self):
        _,subs,auth,_,_=build(21)
        auth["family_splits"][sha(21)]="frozen_test"
        args=prepare(subs,auth)
        r=self.consider(args)
        self.assertEqual(r["state"],"blocked")
        self.assertIn("heldout_collision",r["reasons"])
        r=self.ledger.consider({},[],{},None,None,NOW+1)
        self.assertEqual(r["state"],"blocked")
        self.no_work(r)

    def test_non_synthetic_or_noncanonical_ledger_refused(self):
        with self.assertRaises(d.ProposalError):
            d.DryRunLedger(Path(self.tmp.name)/"forbidden")
        with self.assertRaises(d.ProposalError):
            d.DryRunLedger(self.root/".."/"alias",synthetic=True)
        args=build();args[4]["mode"]="real"
        self.assertEqual(self.consider(args)["state"],"blocked")
        with self.assertRaises(d.ProposalError):
            self.ledger.review("x",*args,NOW+1,executor=object())

    def test_malformed_pins_and_ledger_capacity_block(self):
        args=build();args[3]["unknown_payload"]="synthetic CANARY"
        r=self.consider(args)
        self.assertIn("plan_schema_invalid",r["reasons"])
        self.assertIsNone(r["proposal"])
        args=build()
        with patch.object(d,"LEDGER_BYTES",1):
            r=self.consider(args,NOW+1)
        self.assertEqual(r["state"],"blocked")
        self.assertIn("proposal_ledger_capacity",r["reasons"])
        self.no_work(r)


if __name__=="__main__":
    unittest.main()
