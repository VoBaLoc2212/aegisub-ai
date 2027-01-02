import unittest
from aegisub_ai.v2 import wl20_regression as W


def fixture():
    rows=[dict(family=str(i),cohort="old" if i<5 else "new",authorized=True,
               exposure="synthetic",strata=W.RULES["required_strata"]) for i in range(10)]
    x=dict.fromkeys(W.HITS,8)
    x.update(reference_lines=10,reference_units=10,endpoint_support=20,
             endpoint_abs_cs=100,matched_support_receipt="a"*64,check=2,review_units=2,flagged_duration_cs=20,
             severe=0,unchecked=8,unchecked_misses=1)
    return rows,{str(i):dict(x) for i in range(10)}


class Regression(unittest.TestCase):
    def evaluate(self,rows,base,next,**kw):
        integrity=dict.fromkeys(("lyrics","explicit_boundaries","anchors","rests","valid_output"),True)
        return W.evaluate(W.register(rows),base,next,fit_performed=True,runtime_gate=True,
                          integrity=kw.pop("integrity",integrity),recovery="synthetic_verified",**kw)

    def test_old_skill_hidden_by_new_gain(self):
        rows,a=fixture()
        b={k:dict(v,endpoint_abs_cs=110 if int(k)<5 else 20) for k,v in a.items()}
        result=self.evaluate(rows,a,b)
        self.assertTrue(result["gates"]["meaningful_mae"])
        self.assertFalse(result["gates"]["old_skill"])
        self.assertEqual(result["cohorts"]["old"]["worst_mae_delta_cs"],"1/2")
        self.assertEqual(result["status"],"blocked")

    def test_family_collision_and_unapproved(self):
        rows,a=fixture()
        for key in ("replay_families","protected_families"):
            with self.assertRaisesRegex(ValueError,"family_collision"):
                W.register(rows,**{key:["0"]})
        with self.assertRaisesRegex(ValueError,"family_collision"):
            W.register(rows+[rows[0]])
        rows[0]["authorized"]=False
        with self.assertRaisesRegex(ValueError,"unauthorized"):
            W.register(rows)

    def test_missing_support_and_anchor_block(self):
        rows,a=fixture();b={k:dict(v,endpoint_abs_cs=80) for k,v in a.items()}
        self.assertEqual(self.evaluate(rows,a,b)["status"],"synthetic_review_only")
        self.assertFalse(self.evaluate(rows,a,b)["production_eligible"])
        self.assertEqual(self.evaluate(rows,a,b,integrity={"anchors":False})["status"],"blocked")
        rows[0]["strata"]=[]
        for r in rows[1:]:
            r["strata"]=[]
        self.assertFalse(self.evaluate(rows,a,b)["gates"]["stratum_support"])
        b.pop("0")
        self.assertEqual(self.evaluate(rows,a,b)["reason"],"missing_or_extra_family")

    def test_unfitted_record(self):
        rows,a=fixture()
        self.assertEqual(W.evaluate(W.register(rows),a,{},fit_performed=False)["reason"],
                         "candidate_not_fitted")

    def test_own_denominator_and_severe(self):
        rows,a=fixture(); b={k:dict(v,endpoint_abs_cs=80) for k,v in a.items()}
        b["0"].update(unchecked=4,unchecked_misses=1,severe=1)
        self.assertFalse(self.evaluate(rows,a,b)["gates"]["old_skill"])
    def test_registration_mutation_blocks(self):
        rows,a=fixture(); registration=W.register(rows)
        registration["rows"][0]["cohort"]="new"
        self.assertEqual(W.evaluate(registration,a,a,fit_performed=True)["reason"],
                         "changed_protocol")

    def test_changed_matching_support_blocks_even_same_count(self):
        rows,a=fixture(); b={k:dict(v) for k,v in a.items()}
        b["0"]["matched_support_receipt"]="b"*64
        self.assertEqual(self.evaluate(rows,a,b)["reason"],"invalid_or_changed_support")
