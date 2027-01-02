"""WL06 runner tests use fake payloads and no actual model or audio."""
import unittest
from contextlib import contextmanager
from aegisub_ai.v2.wl06_baseline import lock_plan,inference,CONDITIONS,local
from pathlib import Path

class WL06Tests(unittest.TestCase):
    def test_plan_fixed(self):
        ids=list("abcde")
        p=lock_plan(ids,{"pilot_ids":["b","a"],"expansion_ids":["c","d","e"]})
        self.assertEqual(len(p),15)
        self.assertEqual([r["condition"] for r in p[:3]],list(CONDITIONS))
        self.assertEqual(sum(r["phase"]=="pilot" for r in p),6)

    def test_plan_rejects_substitution(self):
        with self.assertRaises(ValueError):
            lock_plan(list("abcde"),{"pilot_ids":["a","b"],"expansion_ids":["c","d","z"]})

    def test_target_blind_conditions(self):
        injected=[]
        @contextmanager
        def seam(enabled):
            injected.append(enabled)
            yield
        def normalized(text,fmt,return_review):
            self.assertEqual((text,fmt,return_review),("ka","auto",True))
            return "ka",[False]
        def run(path,text,**kw):
            self.assertEqual((path,text,kw["track"],kw["device"]),("toy.wav","ka",0,"cpu"))
            mode="unavailable" if injected[-1] else "applied" if kw["use_manual_fusion"] else "off"
            return {"manual_fusion":{"status":mode},"lines":[{}]}
        packet={"text":"ka","wav":"toy.wav","wav_sha256":"f"*64}
        for c in CONDITIONS:
            _,parity=inference(packet,c,run,normalized,seam)
            self.assertTrue(parity)
        self.assertEqual(injected,[False,False,True])
        with self.assertRaises(ValueError):
            inference({**packet,"reference":[]},CONDITIONS[0],run,normalized,seam)

    def test_path_escape(self):
        root=Path.cwd()
        with self.assertRaises(ValueError):local(root,"../outside.wav")
