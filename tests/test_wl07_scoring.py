import unittest
from aegisub_ai.v2.wl07_scoring import score_recording, score_cohort, forced_lcs, rules, prediction_from_result, register, score_registered, match_recording
from aegisub_ai.v2.ka09_protocol import digest

def unit(t,a,b,rest=False):
    return dict(text=t,start_cs=a,end_cs=b,rest=rest)

def line(t,a,b,units):
    return dict(text=t,start_cs=a,end_cs=b,units=units)

def row(lines,id="r",family="f",duration=100):
    return dict(id=id,family=family,duration_cs=duration,lines=lines)

class WL07Tests(unittest.TestCase):
    def test_hand_calculated(self):
        reference=row([line("ab",10,40,[unit("a",10,20),unit("b",25,40)])])
        prediction=row([line("ab",15,51,[unit("a",15,25),unit("b",31,51)])])
        r=score_recording(reference,prediction,exposure="synthetic")
        l,u=r["levels"]["lines"],r["levels"]["units"]
        self.assertEqual([l["hits"][k]["numerator"] for k in ("start50","end50","joint50","start100","end100","joint100")],[1,0,0,1,0,0])
        self.assertEqual([u["hits"][k]["numerator"] for k in ("start50","end50","joint50","start100","end100","joint100")],[1,1,1,2,1,1])
        self.assertEqual(u["matched_errors_ms"]["mae"]["value"],67.5)
        self.assertEqual(u["matched_errors_ms"]["end_q90"]["value"],104)
        self.assertEqual(u["coverage"]["denominator"],2)
    def test_thresholds_missing_and_invalid(self):
        a=row([line("a",10,20,[unit("a",10,20)])])
        for delta,want in [(5,1),(6,0),(10,0),(11,0)]:
            b=row([line("a",10+delta,20+delta,[unit("a",10+delta,20+delta)])])
            r=score_recording(a,b)["levels"]["units"]
            self.assertEqual(r["hits"]["joint50"]["numerator"],want)
            self.assertEqual(r["hits"]["joint100"]["numerator"],delta<=10)
        self.assertEqual(score_recording(a,None)["levels"]["lines"]["unmatched_reference"],1)
        bad=row([line("a",10,20,[unit("a",10,21)])])
        r=score_recording(a,bad)
        self.assertEqual(r["status"],"invalid")
        self.assertEqual(r["levels"]["units"]["invalid_predictions"],1)
        self.assertEqual(r["levels"]["units"]["hits"]["joint100"]["numerator"],0)
        self.assertEqual(score_recording(a,dict(a,status="timeout",lines=[]))["status"],"timeout")
    def test_repeated_order_and_ambiguity(self):
        self.assertEqual(forced_lcs(["a","a","b"],["a","b"]), ([(2,1)],1))
        self.assertEqual(forced_lcs(["a","a"],["a","a"]), ([(0,0),(1,1)],0))
        self.assertEqual(forced_lcs(["a","b"],["b","a"]), ([],1))
    def test_split_merge_and_rests(self):
        a=row([line("ab",10,40,[unit("a",10,20),unit("",20,25,True),unit("b",25,40)])])
        b=row([line("ab",10,40,[unit("ab",10,40)])])
        r=score_recording(a,b)
        self.assertTrue(r["integrity"]["pass"]) # text only: annotation units are NOT user locks
        self.assertEqual((r["levels"]["units"]["matched"],r["levels"]["units"]["unmatched_reference"],r["levels"]["units"]["extra_predictions"]),(0,3,1))
        locks=[{"line_index":0,"units":a["lines"][0]["units"]}]
        self.assertFalse(score_recording(a,b,constraints=locks)["integrity"]["pass"])
        c=row([line("ab",10,40,[unit("a",10,20),unit("",20,25,True),unit("b",25,40)])])
        self.assertEqual(score_recording(a,c)["levels"]["units"]["matched"],3)
        self.assertEqual(score_recording(a,c)["levels"]["rests"]["matched"],1)
        self.assertEqual(score_recording(a,b)["levels"]["rests"]["unmatched_reference"],1)
        self.assertEqual(score_recording(a,c)["levels"]["spoken_units"]["matched"],2)
        self.assertTrue(score_recording(a,c,constraints=locks)["integrity"]["pass"])
    def test_zero_support_and_cohort(self):
        a=row([line("a",10,20,[unit("a",10,20)])],id="a")
        b=row([line("b",20,30,[unit("b",20,30)])],id="b",family="g")
        result=score_cohort([a,b],{"a":a},exposures={"a":"unknown","b":"unknown"})
        self.assertEqual((result["recordings"],result["families"]),(2,2))
        self.assertEqual(result["levels"]["units"]["hits"]["joint100"]["value"],0.5)
        self.assertEqual(result["levels"]["units"]["family_joint100_mean"]["value"],0.5)
        self.assertIsNone(result["exposure"]["independent"]["levels"]["units"]["coverage"]["value"])
        self.assertEqual(result["rules_digest"],digest(rules()))
        self.assertEqual(result,score_cohort([b,a],{"a":a},exposures={"a":"unknown","b":"unknown"}))
        self.assertNotIn("a", result) # no recording identifiers in aggregate
    def test_prediction_adapter_target_blind(self):
        result={"duration":100,"lines":[{"start":10,"end":40,"text":"ab","review":False,
              "words":[{"start":10,"end":20,"text":"a","plain":False},
                       {"start":25,"end":40,"text":"b","plain":False}]}]}
        p=prediction_from_result("r",result)
        self.assertEqual([u["text"] for u in p["lines"][0]["units"]],["a","","b"])
        self.assertTrue(p["lines"][0]["units"][1]["derived_gap"])
        a=row([line("ab",10,40,[unit("a",10,20),unit("",20,25,True),unit("b",25,40)])])
        self.assertEqual(score_recording(a,p)["levels"]["rests"]["matched"],1)
        result["lines"][0]["words"][0]["plain"]=True
        with self.assertRaisesRegex(ValueError,"plain_prediction"):prediction_from_result("r",result)
    def test_registration_rejects_reference_drift(self):
        a=row([line("a",10,20,[unit("a",10,20)])])
        exp={"r":"unknown"}
        lock=register([a],exposures=exp,conditions=["default","off"])
        self.assertEqual(score_registered(lock,[a],{"r":a},exposures=exp,condition="default")["condition"],"default")
        b=row([line("a",10,21,[unit("a",10,21)])])
        with self.assertRaisesRegex(ValueError,"registration_changed"):
            score_registered(lock,[b],{"r":b},exposures=exp,condition="default")
        with self.assertRaisesRegex(ValueError,"registration_changed"):
            score_registered(lock,[a],{"r":a},exposures=exp,condition="unregistered")
    def test_match_recording_shared_index_ledger(self):
        a=row([line("a",0,10,[unit("a",0,10)]),
               line("a",20,30,[unit("a",20,30)]),
               line("b",40,50,[unit("b",40,50)])])
        b=row([line("a",0,10,[unit("a",0,10)]),
               line("b",40,50,[unit("b",40,50)])])
        ledger=match_recording(a,b)
        self.assertEqual(ledger["status"],"ok")
        self.assertEqual(ledger["line_pairs"],[(2,1)])
        self.assertEqual(ledger["unit_pairs"],[(2,0,1,0)])
        self.assertEqual(ledger["ambiguity"]["lines"],1)
        self.assertEqual(len(ledger["unit_pairs"]),score_recording(a,b)["levels"]["units"]["matched"])
        self.assertEqual(set(ledger),{"status","line_pairs","unit_pairs","raw_counts","ambiguity"})
        bad=row([line("a",0,10,[unit("a",0,11)])])
        for prediction,status in [(bad,"invalid"),(None,"missing"),
                                  (dict(b,status="failed"),"failed"),
                                  (dict(b,status="timeout"),"timeout")]:
            l=match_recording(a,prediction)
            self.assertEqual(l["status"],status)
            self.assertEqual(l["line_pairs"],[])
            self.assertEqual(l["unit_pairs"],[])
            self.assertEqual(score_recording(a,prediction)["levels"]["lines"]["unmatched_reference"],3)
    def test_content_and_anchor_integrity(self):
        a=row([line("a",10,20,[unit("a",10,20)])])
        b=row([line("a",11,21,[unit("a",11,21)]),line("b",22,30,[unit("b",22,30)])])
        r=score_recording(a,b,constraints=[{"line_index":0,"start_cs":10}])
        self.assertEqual(r["levels"]["lines"]["extra_predictions"],1)
        self.assertFalse(r["integrity"]["pass"])
        self.assertEqual(r["integrity"]["source_constraints"]["passed"],0)

if __name__=="__main__":unittest.main()
