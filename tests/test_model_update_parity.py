"""Synthetic CL12 parity with the existing #63/#73 exact and legacy evaluator."""
import json
from pathlib import Path
import subprocess
import unittest

from aegisub_ai.lyrics.v4_validation_decision import exact_gates
from aegisub_ai.lyrics.v4_eval import eligibility

ROOT=Path(__file__).resolve().parents[1]


class ModelUpdateParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        command=(
            "const G=require('./aegisub_ai/model_packages/regression_gate.js'),"
            "M=require('./aegisub_ai/model_packages/update_mock_receipts.js');"
            "const ex={active_digest:'1'.repeat(64),candidate_digest:'2'.repeat(64),"
            "package_evaluation_receipt_sha256:'3'.repeat(64)};"
            "const variants=['improved','identical','regressed','absolute_review_drift',"
            "'unchecked_rate_drift','exact_float_disagreement','old_skill_regression'];"
            "console.log(JSON.stringify(variants.map(v=>{const r=M.fixture(ex,v),g=G.evaluate(r,ex);"
            "return {variant:v,receipt:r,result:g}})))"
        )
        cls.rows=json.loads(subprocess.run(["node","-e",command],cwd=ROOT,
                            capture_output=True,text=True,check=True,timeout=30).stdout)

    def test_exact_and_legacy_quality_rules_match_existing_python(self):
        for row in self.rows:
            with self.subTest(variant=row["variant"]):
                ev=row["receipt"]["evaluation"];result=row["result"]
                for name,base,new in [("stable",ev["stable"],ev["candidate"]),
                    ("control",ev["no_feedback"],ev["candidate"]),
                    ("older_skill",ev["older_skill"]["baseline"],ev["older_skill"]["candidate"])]:
                    exact,meaningful,_=exact_gates(base,new)
                    legacy,_=eligibility(base,new)
                    self.assertEqual(result[name]["gates"],exact)
                    self.assertEqual(result[name]["meaningful"],meaningful)
                    self.assertEqual(result[name]["legacy"],legacy)
                    self.assertEqual(result[name]["conformance"],legacy==exact)

    def test_float_threshold_disagreement_and_older_skill_are_blocking(self):
        by={r["variant"]:r["result"] for r in self.rows}
        self.assertEqual(by["exact_float_disagreement"]["reason"],"exact_legacy_disagreement")
        self.assertEqual(by["old_skill_regression"]["reason"],"older_skill_regression")
        self.assertEqual(by["absolute_review_drift"]["stable"]["workload"]["absolute_check"],False)
        self.assertEqual(by["unchecked_rate_drift"]["stable"]["gates"]["unchecked_rate_nonregression"],False)
        self.assertEqual(sum(r["result"]["eligible_for_synthetic_confirmation"] for r in self.rows),1)
        self.assertTrue(all(r["result"]["production_eligible"] is False for r in self.rows))
