import unittest
from aegisub_ai.v2.wl09_workload import ledger_summary, aggregate, workload_gate, score_recording


def row(a,b,flag,state="correct",units=("correct",),severe=False):
    return dict(start_cs=a,end_cs=b,review=flag,state=state,severe=severe,units=list(units))


class WorkloadTests(unittest.TestCase):
    def test_known_and_unknown(self):
        r=ledger_summary([row(0,20,True,"error",("error",),True),
                          row(10,30,True,"correct"),
                          row(35,50,False,"unknown",("unknown",),None),
                          row(50,60,None,"error",("error",),True)],
                         unmatched_reference_lines=2,unmatched_reference_units=3)
        self.assertEqual(r["counts"]["flagged_union_cs"],30)
        self.assertEqual(r["counts"]["unmatched_reference_lines"],2)
        self.assertEqual(r["rates"]["check"]["value"],.5)
        self.assertEqual(r["rates"]["flag_precision"]["value"],.5)
        self.assertEqual(r["rates"]["flag_recall"]["value"],.5)
        self.assertEqual(r["rates"]["judged_coverage"]["value"],.75)
        self.assertIsNone(r["rates"]["unchecked_miss"]["value"])
        self.assertEqual(r["rates"]["unchecked_coverage"]["value"],0)

    def test_hide_all_flags_and_changed_count(self):
        b=ledger_summary([row(0,20,True,"error",("error","correct"),True),row(30,50,False)])
        c=ledger_summary([row(0,20,False,"error",("error","correct"),True),row(30,40,False),row(40,50,False)])
        self.assertLess(c["rates"]["check"]["value"],b["rates"]["check"]["value"])
        self.assertFalse(workload_gate(b,c)["pass"])
        self.assertIn("severe_unchecked_lines",workload_gate(b,c)["reasons"])
        split=ledger_summary([row(0,10,True),row(10,20,True),row(30,50,False)])
        self.assertFalse(workload_gate(b,split)["pass"])
        merged=ledger_summary([row(0,50,False)],unmatched_reference_lines=1,unmatched_reference_units=2)
        self.assertFalse(workload_gate(b,merged)["pass"])

    def test_zero_failure_and_aggregate(self):
        r=ledger_summary([],unmatched_reference_lines=2,unmatched_reference_units=5,status="failed")
        self.assertIsNone(r["rates"]["check"]["value"])
        self.assertFalse(workload_gate(r,r)["pass"])
        a=ledger_summary([row(0,10,False)])
        pooled=aggregate([a,r])
        self.assertEqual(pooled["counts"]["predicted_lines"],1)
        self.assertEqual(pooled["attempts"],{"ok":1,"failed":1})
        self.assertEqual(pooled["counts"]["unmatched_reference_units"],5)
        self.assertFalse(workload_gate(a,pooled)["pass"])
        self.assertTrue(workload_gate(a,a)["pass"])

    def test_invalid_adjudication(self):
        with self.assertRaises(ValueError):ledger_summary([row(0,1,True,"unknown",("unknown",),True)])
        with self.assertRaises(ValueError):ledger_summary([row(1,1,True)])

    def test_adapter_threshold_missing_split(self):
        def line(text,a,b,units,review=False):
            return dict(text=text,start_cs=a,end_cs=b,units=[dict(text=t,start_cs=x,end_cs=y,rest=False) for t,x,y in units],review=review)
        ref={"id":"a","duration_cs":250,"lines":[line("ab",0,100,[("a",0,50),("b",50,100)]),line("c",120,180,[("c",120,180)])]}
        pred={"id":"a","duration_cs":250,"lines":[line("ab",10,110,[("ab",10,110)]),line("c",131,180,[("c",131,180)])]}
        r=score_recording(ref,pred)
        self.assertEqual(r["counts"]["severe_unchecked_lines"],2)
        self.assertEqual(r["counts"]["unchecked_misses"],2)
        self.assertEqual(r["counts"]["unmatched_reference_units"],2)
        self.assertEqual(score_recording(ref,None)["counts"]["unmatched_reference_units"],3)
        same={"id":"a","duration_cs":250,"lines":[line("ab",10,110,[("a",10,60),("b",60,110)]),line("c",130,180,[("c",130,180)])]}
        self.assertEqual(score_recording(ref,same)["counts"]["unchecked_misses"],0)
