import unittest
from aegisub_ai.v2.wl03_exposure import build_population, exposure, validate_aliases, select_attempts


def row(i, g, split="train", scope="timing_and_recognition"):
    return dict(id=str(i), group=g, split=split, scope=scope,
                audio=f"{i:064x}", labels=f"{i+100:064x}")


class ExposureTests(unittest.TestCase):
    def setUp(self):
        self.rows = [row(1,"a"),row(2,"a"),row(3,"b"),row(4,"c"),
                     row(5,"w",scope="recognition_only"),row(6,"v","validation"),
                     row(7,"t","test")]
        self.graph = {"timing_v2":{"families":["a"],"parents":[]},
                      "onset":{"families":[],"parents":["timing_v2"]},
                      "duration":{"families":[],"parents":["missing"]},
                      "base_encoder":{"families":[],"parents":[]}}

    def test_reordered_lock_and_group_assignment(self):
        a = build_population(self.rows,self.graph,folds=2)
        b = build_population(list(reversed(self.rows)),self.graph,folds=2)
        self.assertEqual(a,b)
        self.assertEqual(len(a["candidates"]),4)
        family_a = [r for r in a["candidates"] if r["family"]=="a"]
        self.assertEqual(family_a[0]["fold"],family_a[1]["fold"])
        self.assertTrue(all(r["condition_exposure"]["default"]=="in_sample" for r in family_a))
        self.assertFalse(a["independence_claim_allowed"])
        self.assertEqual(sum(f["recognition_only_pairs"] for f in a["private_folds"]["folds"]),1)

    def test_protected_identity_collision(self):
        with self.assertRaisesRegex(ValueError,"cross_split_family"):
            validate_aliases(self.rows + [row(8,"a","test")])
        with self.assertRaisesRegex(ValueError,"identity"):
            validate_aliases(self.rows + [row(1,"new")])

    def test_aliases_fail_closed(self):
        self.assertTrue(validate_aliases(self.rows,[("1","2")]))
        for edge in [("1","6"),("1","3"),("1","missing")]:
            with self.assertRaises(ValueError):
                validate_aliases(self.rows,[edge])

    def test_transitive_and_unknown_exposure(self):
        self.assertEqual(exposure("a","onset",self.graph),"in_sample")
        self.assertEqual(exposure("b","duration",self.graph),"unknown")
        self.assertEqual(exposure("b","timing_v2",self.graph),"unknown")
        self.assertEqual(exposure("b","unknown",self.graph),"unknown")
        self.assertEqual(exposure("b","x",{"x":{"parents":["x"]}}),"unknown")


    def test_admission_preflight_selection_is_deterministic(self):
        pop=build_population(self.rows,self.graph,folds=2)
        a=select_attempts(pop,["1","2","3","4"])
        self.assertEqual(a,select_attempts(pop,["4","3","2","1"]))
        self.assertEqual(set(a["pilot_ids"]+a["expansion_ids"]),{"1","2","3","4"})
        self.assertEqual("1" in a["pilot_ids"],"2" in a["pilot_ids"])
        self.assertEqual(select_attempts(pop,["1"])["excluded_ids"],
                         [r["id"] for r in pop["candidates"] if r["id"]!="1"])
        for bad in [["5"],["6"],["1","1"]]:
            with self.assertRaises(ValueError):
                select_attempts(pop,bad)
