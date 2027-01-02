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
    def test_source_receipt_and_explicit_command(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from aegisub_ai.v2.wl06_baseline import source_receipt,source_command,SOURCE_BOOTSTRAP
        root=Path.cwd().resolve()
        source=root/"outputs/roadmap177/wl06-test/worktree"
        commit="a"*40
        def git(command,**kwargs):
            self.assertEqual(command[:3],["git","-C",str(source)])
            output={("rev-parse","--show-toplevel"):str(source),
                    ("rev-parse","HEAD"):commit,
                    ("status","--porcelain","--untracked-files=all"):""}[tuple(command[3:])]
            return SimpleNamespace(stdout=output)
        with patch.object(Path,"is_file",return_value=True):
            receipt=source_receipt(root,source,commit,git)
            self.assertEqual(receipt,{"root":str(source),"sha":commit})
            command=source_command(receipt,["--child","toy","out","default","assets"])
            self.assertEqual(command[1:5],["-I","-B","-c",SOURCE_BOOTSTRAP])
            self.assertIn(str(source),command)
            self.assertIn(commit,command)
            with self.assertRaisesRegex(ValueError,"source_sha_changed"):
                source_receipt(root,source,"b"*40,git)
        with self.assertRaises(ValueError):
            source_receipt(root,root.parent,commit,git)
        with self.assertRaisesRegex(ValueError,"isolated_source_required"):
            source_receipt(root,root,commit,git)
