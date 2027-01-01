"""Audit public receipts/count arithmetic only; no private data or new evaluation."""
from copy import deepcopy
import json
from pathlib import Path
import re
import unittest

from aegisub_ai.lyrics.v4_validation_decision import quality_decision
from aegisub_ai.v2.ka09_final_disposition import validate_disposition
from aegisub_ai.feedback.supervised_protocol import aggregate_start_decision

ROOT=Path(__file__).resolve().parents[1]
PUBLIC=ROOT/"examples"/"feedback"
ISSUES=set(range(97,115))|set(range(120,139))
SHA=re.compile(r"[0-9a-f]{40}\Z")
ACTUAL_ZERO=("actual_captured_for_research","actual_admitted","actual_fitted",
             "actual_evaluated","actual_released")
ACTUAL_FALSE=("actual_candidate_eligible","actual_active_training_manifest",
              "frozen_access","production_changed")


def read(name):
    return json.loads((PUBLIC/name).read_text(encoding="utf-8"))


def validate_inventory(data):
    """Structural consistency, not GitHub attestation or permission to execute."""
    if data.get("schema")!="roadmap96-final-audit-evidence-v1" or data.get("roadmap")!=96:
        raise ValueError("schema")
    rows=data["rows"]
    ids=[r["issue"] for r in rows]
    if len(ids)!=len(ISSUES) or set(ids)!=ISSUES:
        raise ValueError("issue coverage")
    if any(type(data.get(k)) is not int or data[k]!=0 for k in ACTUAL_ZERO):
        raise ValueError("actual count")
    if any(data.get(k) is not False for k in ACTUAL_FALSE):
        raise ValueError("actual authorization")
    if not all(SHA.fullmatch(data[k]) for k in ("review_base","receipt_snapshot_merge")):
        raise ValueError("snapshot")
    pending=[]
    prs=set()
    for row in rows:
        if not row.get("disposition") or not row.get("track"):
            raise ValueError("disposition")
        if row["state"]=="pending":
            if any(k in row for k in ("pr","head","merge","ci_run","tests")):
                raise ValueError("pending carries false receipt")
            pending.append(row["issue"])
            continue
        if row["state"]!="verified_disposition":
            raise ValueError("state")
        if not all(type(row.get(k)) is int and row[k]>0 for k in ("pr","ci_run","issue_completion_comment")):
            raise ValueError("receipt")
        if not all(SHA.fullmatch(row[k]) for k in ("head","merge")) or row["pr"] in prs:
            raise ValueError("identity")
        if row.get("required_ci_reported_success") is not True or not row.get("tests") or not row.get("result"):
            raise ValueError("required evidence")
        prs.add(row["pr"])
    if {r["issue"] for r in data["support"]}!={105,131} or len(data["support"])!=2:
        raise ValueError("support coverage")
    for row in data["support"]:
        if row["pr"] in prs or not all(SHA.fullmatch(row[k]) for k in ("head","merge")) or row["required_ci_reported_success"] is not True:
            raise ValueError("support identity")
        prs.add(row["pr"])
    # The audit must not assert final disposition before prerequisites exist.
    # Its own PR can only be verified after merge, outside its own commit.
    if data["status"]=="draft_incomplete":
        if not set(pending)-{114} or 114 not in pending:
            raise ValueError("draft status mismatch")
    elif data["status"]=="ready_for_own_pr":
        if pending!=[114]:
            raise ValueError("premature final review")
    else:
        raise ValueError("invalid status")
    return {"verified":len(rows)-len(pending),"pending":pending,
            "actual_candidate_eligible":False}


def counts(errors,check,hit,severe,miss,unchecked,lines=507):
    return dict(errors=errors,chars=11786,check=check,lines=lines,units=5920,
                hit100=hit,severe_unchecked=severe,unchecked_misses=miss,
                unchecked=unchecked,reference_lines=363)


class AuditTests(unittest.TestCase):
    def test_inventory_has_all_dispositions_and_no_actual_entitlement(self):
        data=read("roadmap96-final-audit-evidence.json")
        r=validate_inventory(data)
        self.assertEqual(r["verified"]+len(r["pending"]),37)
        self.assertEqual(data["status"],"ready_for_own_pr")
        self.assertEqual((r["verified"],r["pending"]),(36,[114]))
        self.assertFalse(r["actual_candidate_eligible"])

    def test_premature_closure_and_missing_duplicate_receipts_fail(self):
        data=read("roadmap96-final-audit-evidence.json")
        for mutation in ("missing","duplicate","bad_ci","fake_actual"):
            bad=deepcopy(data)
            if mutation=="missing":
                bad["rows"].pop()
            elif mutation=="duplicate":
                bad["rows"][-1]=deepcopy(bad["rows"][0])
            elif mutation=="bad_ci":
                bad["rows"][0]["required_ci_reported_success"]=False
            else:
                bad["actual_admitted"]=1
            with self.assertRaises(ValueError):
                validate_inventory(bad)
        bad=deepcopy(data)
        old=bad["rows"][0]
        bad["rows"][0]={k:old[k] for k in ("issue","track","disposition")}
        bad["rows"][0]["state"]="pending"
        with self.assertRaisesRegex(ValueError,"premature final review"):
            validate_inventory(bad)
        bad["status"]="draft_incomplete"
        self.assertEqual(validate_inventory(bad)["verified"],35)

    def test_public_producer_totals_and_no_actual_manifest(self):
        a=read("cl09-producer-aggregate.json")
        r=a["report"]
        self.assertEqual(r["inputs"],15)
        self.assertEqual(r["primary_dispositions"],
            {"admitted":3,"duplicate":1,"quarantined":5,"excluded":6,"ai_only":0})
        self.assertEqual(sum(r["primary_dispositions"].values()),15)
        self.assertTrue(r["reconciles"])
        self.assertEqual(a["actual_real_examples"],0)
        self.assertFalse(a["actual_training_allowed"])
        self.assertTrue(all(t["downstream_go"] is False for t in r["tasks"].values()))
        f6=aggregate_start_decision(a)
        self.assertEqual(f6["real_eligible_examples"],0)
        self.assertEqual(f6["optimizer_calls"],0)
        self.assertFalse(f6["fit_authorized"])
        self.assertEqual([r["eligible_fixture_groups"] for r in f6["tasks"].values()],[1,1,0,0])

    def test_archived_ka09_still_retain_stable(self):
        a=read("ka09-final-synthetic-dispositions.json")
        r=validate_disposition(a)
        self.assertEqual((r["blocked"],r["deferred"],r["promotion_eligible"]),(5,1,0))
        self.assertEqual(r["decision"],"retain_stable")
        self.assertFalse(r["actual_release_authorized"])
        self.assertFalse(r["actual_fit_authorized"])
        cases={c["issue"]:c for c in a["candidates"]}
        self.assertEqual(cases[136]["arms"]["candidate"]["workload"]["check"],7)
        self.assertEqual(cases[135]["arms"]["candidate"]["units"]["hits100"][2],20)
        self.assertEqual(cases[135]["arms"]["candidate"]["units"]["reference"],31)
        self.assertEqual(cases[137]["arms"]["candidate"]["workload"]["severe_unchecked"],2)

    def test_historical_exact_and_legacy_gates_reject_attribution(self):
        # Previously published validation aggregates, not recomputed predictions.
        stable=counts(1978,158,4361,18,877,4431)
        b1=counts(1934,159,4356,18,876,4423)
        b3=counts(1934,161,4355,17,865,4393)
        for row in (b1,b3):
            r=quality_decision(stable,row)
            self.assertTrue(r["legacy_conformance"])
            self.assertTrue(r["gates"]["cer_nonregression"])
            self.assertFalse(r["gates"]["check_nonregression"])
            self.assertFalse(r["gates"]["joint_nonregression"])
            self.assertFalse(r["quality_eligible"])
        self.assertFalse(quality_decision(stable,b1)["gates"]["unchecked_rate_nonregression"])
        self.assertTrue(quality_decision(stable,b3)["gates"]["unchecked_rate_nonregression"])
        self.assertFalse(quality_decision(stable,stable)["gates"]["meaningful"])

    def test_denominators_never_imputed_and_own_predicted_lines(self):
        stable=counts(1978,158,4361,18,877,4431)
        for key in ("chars","lines","unchecked","units"):
            row=deepcopy(stable);row[key]=0
            with self.assertRaises(ValueError):
                quality_decision(stable,row)
        row=deepcopy(stable);row["chars"]+=1
        with self.assertRaises(ValueError):
            quality_decision(stable,row)
        # Historical split/merge diagnostic had 184 CHECK on 588 outputs,
        # never 184/507. Cohort reference count unchanged.
        row=counts(1944,184,4354,19,841,4350,lines=588)
        r=quality_decision(stable,row)
        self.assertEqual(r["exact_rates"]["check_pct"],"4600/147")
        self.assertFalse(r["quality_eligible"])


if __name__=="__main__":
    unittest.main()
