import unittest
from aegisub_ai.v2.wl08_attribution import classify,attribute,summarize,paired,protocol_digest


def unit(a,b,text="a",rest=False):
    return dict(start_cs=a,end_cs=b,text=text,rest=rest)


def line(a,b,units,text="ab"):
    return dict(start_cs=a,end_cs=b,text=text,units=units)


def example(family="f",ident="r"):
    return dict(id=ident,family=family,lines=[line(0,100,[unit(0,40),unit(40,100,"b")]),
        line(110,210,[unit(110,140),unit(140,210,"b")])])


def pred():
    return dict(lines=[line(8,108,[unit(8,35),unit(35,108,"b")]),
        line(110,210,[unit(110,140),unit(140,210,"b")]),
        line(220,230,[unit(220,230)],"a")])


class WL08(unittest.TestCase):
    def test_primary_exclusive_and_signed(self):
        a=unit(100,200)
        cases=[(unit(95,205),"within_50ms"),(unit(94,200),"early_start"),
               (unit(106,200),"late_start"),(unit(100,194),"early_end"),
               (unit(100,206),"late_end"),(unit(90,190),"early_shift"),
               (unit(110,210),"late_shift"),(unit(90,210),"duration_distortion"),
               (None,"unmatched_reference")]
        for b,c in cases:
            self.assertEqual(classify(a,b)["cause"],c)
        self.assertEqual(classify(a,unit(90,210))["errors"],dict(start_cs=-10,end_cs=10,duration_cs=20))

    def test_gold_conservation_and_drift(self):
        r=example();p=pred()
        m=dict(status="ok",line_pairs=[(0,0)],unit_pairs=[(0,0,0,0),(0,1,0,1)])
        rec=attribute(r,p,m)
        s=summarize([rec]);u=s["units"];l=s["lines"]
        self.assertEqual((l["reference"],l["matched"],l["extra_predictions"]),(2,1,2))
        self.assertEqual((u["reference"],u["matched"],u["extra_predictions"]),(4,2,3))
        self.assertEqual(sum(u["primary"].values()),4)
        self.assertEqual(u["primary"]["unmatched_reference"],2)
        self.assertEqual(rec["units"][0]["errors"]["drift_end_cs"],-13)
        self.assertEqual(u["descriptors"]["drift"],2)
        self.assertEqual(u["strata"]["tempo:unknown"]["reference"],4)
        self.assertEqual(u["strata"]["sustain:unknown"]["reference"],4)
        self.assertTrue(u["sparse"])
        self.assertEqual(l["strata"]["repeated:yes"]["reference"],2)

    def test_pair_fixed_rematched_and_missing(self):
        r=example();p=pred()
        a=attribute(r,p,dict(status="ok",line_pairs=[(0,0),(1,1)],unit_pairs=[(0,0,0,0),(1,0,1,0)]))
        b=attribute(r,p,dict(status="ok",line_pairs=[(1,1)],unit_pairs=[(1,0,1,0)]))
        x=paired([a],[b])["lines"]
        self.assertEqual((x["reference"],x["stable_matched"],x["other_matched"],x["fixed_common_matched"]),(2,2,1,1))
        self.assertEqual(x["fixed_worst_family_delta_ms"],0)
        self.assertEqual(x["rematched_worst_family_delta_ms"],-40)
        missing=attribute(r,None,dict(status="missing",line_pairs=[],unit_pairs=[]))
        z=paired([a],[missing])["lines"]
        self.assertEqual(z["fixed_common_matched"],0)
        self.assertIsNone(z["fixed_worst_family_delta_ms"])

    def test_bad_mappings_and_pair_identity(self):
        r=example();p=pred()
        with self.assertRaisesRegex(ValueError,"duplicate_match"):
            attribute(r,p,dict(status="ok",line_pairs=[(0,0),(0,1)],unit_pairs=[]))
        with self.assertRaisesRegex(ValueError,"unit_index"):
            attribute(r,p,dict(status="ok",line_pairs=[(0,0)],unit_pairs=[(0,0,1,0)]))
        a=attribute(r,None,dict(status="missing",line_pairs=[],unit_pairs=[]))
        b=attribute(example("other"),None,dict(status="missing",line_pairs=[],unit_pairs=[]))
        with self.assertRaisesRegex(ValueError,"cohort_mismatch"):paired([a],[b])

    def test_strata_are_reference_only_and_zero_support_visible(self):
        r=example()
        a=attribute(r,None,dict(status="timeout",line_pairs=[],unit_pairs=[]),
                    tempo_bpm=120,sustain_labels={(0,0):"held"})
        s=summarize([a])["units"]
        self.assertEqual(s["strata"]["tempo:medium"]["reference"],4)
        self.assertEqual(s["strata"]["tempo:unknown"]["reference"],0)
        self.assertEqual(s["strata"]["sustain:held"]["reference"],1)
        self.assertEqual(s["strata"]["sustain:unknown"]["reference"],3)
        self.assertEqual(s["outside_50ms_or_unmatched"],4)
        self.assertEqual(s["attempt_status"],{"timeout":1})
        self.assertEqual(s["valid_predicted"],0)
        self.assertIsNone(s["absolute_start_ms"]["q90"])

    def test_digest_and_empty(self):
        self.assertEqual(len(protocol_digest()),64)
        z=summarize([])["units"]
        self.assertEqual(z["reference"],0);self.assertIsNone(z["absolute_endpoint_ms"]["q90"])


if __name__=="__main__":unittest.main()
