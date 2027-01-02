"""Synthetic fixtures; invented hashes, no real manifest or optimizer."""
from copy import deepcopy
import unittest

from aegisub_ai.feedback.contract import canonical_digest as digest
from aegisub_ai.feedback.supervised_protocol import TASK_MINIMA, SPLITS, SEEDS, BUDGET
from aegisub_ai.feedback.wl19_fit_gate import fixture_gate, mock_checkpoint

def sign(snapshot):
    m, r = snapshot["private_manifest"], snapshot["receipt"]
    rows = m["members"]
    r["membership_digest"] = digest(m)
    r["family_split_digest"] = digest([list(p) for p in sorted({(x["family"],x["split"]) for x in rows})])
    r["expires_at"] = min((x["expires_at"] for x in rows),default=0)
    r["permitted_tasks"] = sorted({x["task"] for x in rows})
    r["receipt_digest"] = digest({k:v for k,v in r.items() if k!="receipt_digest"})
    return snapshot

def fixture(task="timing_only", minima=None):
    rows = []
    for split,count in zip(SPLITS,minima or TASK_MINIMA[task]):
        for i in range(count):
            x = {k:digest([k,split,i]) for k in ("target","label","family","contributor","recording",
                 "confirmation_digest","candidate_digest","legacy_evidence_digest")}
            x.update(task=task,split=split,expires_at=100)
            rows.append(x)
    snap = sign({"private_manifest":{"schema":"wl18-private-membership-v1",
                 "evidence":"synthetic_only","members":rows,"exclusions":[],"legacy_authority_digest":digest("f5")},
                 "receipt":{"schema":"wl18-eligibility-v1","evidence":"synthetic_only",
                 "policy":"wl18-admission-v1","revocation_digest":digest("no_revoke"),"training_allowed":False},
                 "aggregate":{}})
    rec = snap["receipt"]
    plan = {k:digest(k) for k in ("parent","preprocessing","optimizer","replay_mix","evaluation")}
    parent = plan["parent"]
    plan["seeds"] = list(SEEDS)
    plan["arms"] = {}
    for arm,slot in (("stable","none"),("no_feedback","eligible_historical_control"),("candidate","verified_feedback")):
        plan["arms"][arm]={k:plan[k] for k in ("parent","preprocessing","optimizer","replay_mix","evaluation")}
        plan["arms"][arm].update(task_slot=slot,budget={k:0 for k in BUDGET} if arm=="stable" else dict(BUDGET))
    deps = {"wl16":dict(schema="wl16-valid-control-v1",evidence="synthetic_only",passed=True,receipt=digest("control"),parent=parent,task=task),
            "wl20":dict(schema="wl20-regression-lock-v1",evidence="synthetic_only",passed=True,receipt=digest("regression"),parent=parent,task=task),
            "downstream":dict(schema="wl24-downstream-v1",evidence="synthetic_only",passed=True,receipt=digest("downstream"),membership_receipt=rec["receipt_digest"])}
    return snap, dict(task=task,now=10,current_recheck=dict(stale=False,current_receipt=deepcopy(rec),training_allowed=False),
                      dependencies=deps,plan=plan,active_parent=parent,
                      authorization=dict(evidence="synthetic_only",separate_fit_choice=True,task=task,
                      membership_receipt=rec["receipt_digest"],parent=parent,expires_at=100),resource_ok=True)

def repin(snapshot,args):
    sign(snapshot)
    r=snapshot["receipt"]
    args["current_recheck"]["current_receipt"]=deepcopy(r)
    args["dependencies"]["downstream"]["membership_receipt"]=r["receipt_digest"]
    args["authorization"]["membership_receipt"]=r["receipt_digest"]

class WL19Gate(unittest.TestCase):
    def denied(self,snapshot,args,reason):
        g=fixture_gate(snapshot,**args)
        self.assertIn(reason,g["reasons"])
        self.assertEqual(g["decision"],"blocked")
        self.assertFalse(g["fixture_mock_eligible"])
        self.assertFalse(g["training_allowed"])
        self.assertEqual(g["actual_optimizer_steps"],0)
        self.assertEqual(g["actual_examples_consumed"],0)
        self.assertIsNone(g["scores"])
        self.assertEqual(mock_checkpoint(g)["mock_checkpoints"],0)

    def test_positive_mock_only(self):
        s,a=fixture()
        g=fixture_gate(s,**a)
        self.assertTrue(g["fixture_mock_eligible"])
        self.assertEqual(g["reasons"],["no_actual_fit_authorization"])
        self.assertEqual(g["fixture_groups"],dict(zip(SPLITS,(12,4,4))))
        self.assertFalse(g["training_allowed"])
        self.assertEqual(mock_checkpoint(g),{"mock_checkpoints":1,"actual_optimizer_steps":0,"actual_runs":0,"scores":None})

    def test_no_browser_receiver_or_screen_bypass(self):
        s,a=fixture()
        for raw in ({"kind":"save","captured":True},{"accepted":True,"receipt":digest("receiver")},
                    {"schema":"wl23-review-candidate-v1","judgment":"missing","admission":"not-evaluated"},
                    {"proposal":"dry-run-only","accepted":True}):
            self.denied(raw,a,"not_wl18_snapshot")
        s["receipt"]["training_allowed"]=True
        self.denied(s,a,"non_fixture_or_policy_mismatch")

    def test_duplicate_or_cross_split_families(self):
        s,a=fixture()
        s["private_manifest"]["members"].append(deepcopy(s["private_manifest"]["members"][0]))
        repin(s,a)
        self.denied(s,a,"duplicate_target")
        s,a=fixture()
        s["private_manifest"]["members"][-1]["contributor"]=s["private_manifest"]["members"][0]["contributor"]
        repin(s,a)
        self.denied(s,a,"family_or_contributor_overlap")

    def test_withdraw_recheck_and_same_count_swap(self):
        s,a=fixture()
        a["current_recheck"]["stale"]=True
        self.denied(s,a,"stale_or_revoked_snapshot")
        s,a=fixture()
        changed=deepcopy(s)
        changed["private_manifest"]["members"][0]["target"]=digest("new")
        sign(changed)
        a["current_recheck"]["current_receipt"]=changed["receipt"]
        self.denied(s,a,"stale_or_revoked_snapshot")
        s,a=fixture()
        a["now"]=100
        self.denied(s,a,"expired_membership")

    def test_no_bypass_on_tampered_membership(self):
        s,a=fixture()
        s["private_manifest"]["members"][0]["target"]=digest("tamper")
        self.denied(s,a,"membership_digest_mismatch")
        s,a=fixture()
        s["private_manifest"]["members"][0]["source"]="browser"
        self.denied(s,a,"malformed_member")

    def test_missing_or_old_dependencies_and_fit_scope(self):
        for key,reason in (("wl16","missing_or_mismatched_wl16_control"),("wl20","missing_or_mismatched_wl20_lock"),
                           ("downstream","missing_or_mismatched_wl24_downstream")):
            s,a=fixture()
            a["dependencies"][key]=None
            self.denied(s,a,reason)
        s,a=fixture()
        a["dependencies"]["downstream"]["membership_receipt"]=digest("old")
        self.denied(s,a,"missing_or_mismatched_wl24_downstream")
        s,a=fixture()
        a["authorization"]["separate_fit_choice"]=False
        self.denied(s,a,"missing_or_stale_separate_fit_scope")

    def test_insufficient_groups_and_task_specific_support(self):
        s,a=fixture(minima=(12,3,4))
        self.denied(s,a,"insufficient_independent_groups")
        s,a=fixture("acoustic_timing",minima=(12,4,4))
        self.denied(s,a,"insufficient_independent_groups")
        s,a=fixture("acoustic_timing")
        self.assertTrue(fixture_gate(s,**a)["fixture_mock_eligible"])

    def test_unmatched_budget_resource_and_active_parent(self):
        s,a=fixture()
        a["plan"]["arms"]["candidate"]["budget"]["updates"]+=1
        self.denied(s,a,"control_or_budget_mismatch")
        s,a=fixture()
        a["active_parent"]=digest("new_parent")
        self.denied(s,a,"control_or_budget_mismatch")
        s,a=fixture()
        a["resource_ok"]=False
        self.denied(s,a,"resource_gate")

    def test_recheck_at_safe_mock_checkpoint(self):
        s,a=fixture()
        self.assertEqual(mock_checkpoint(fixture_gate(s,**a))["mock_checkpoints"],1)
        a["current_recheck"]["stale"]=True
        g=fixture_gate(s,**a)
        self.assertEqual(mock_checkpoint(g)["mock_checkpoints"],0)
        self.assertTrue(g["quarantine_candidate"])
        self.assertIsNone(g["scores"])

if __name__ == "__main__":
    unittest.main()
