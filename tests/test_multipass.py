"""Safety tests for acoustically checked existing-line alternatives."""
import importlib.util
import random
import tempfile
import unittest
from pathlib import Path

import numpy as np

TORCH=importlib.util.find_spec("torch") is not None


@unittest.skipUnless(TORCH,"requires V2 torch")
class MultipassTests(unittest.TestCase):
    def test_exact_ctc_rerank(self):
        import torch
        from aegisub_ai.lyrics.multipass import ctc_scores
        from aegisub_ai.lyrics.refine import ctc_score
        # The observed frame sequence supports token 2 instead of 1.
        lp=torch.tensor([[0.,-1.,4.,1.],[0.,-1.,4.,1.],[0.,-1.,0.,4.],
                         [0.,3.,0.,1.],[0.,3.,0.,1.]]).log_softmax(-1)
        h=[[1,1],[2,1],[1],[2]]
        scored=ctc_scores(lp,h,3)
        self.assertGreater(scored[1],scored[0])
        for seq,got in zip(h,scored,strict=True):
            self.assertAlmostEqual(got,ctc_score(lp,seq,3)*len(lp),places=5)

    def test_exact_character_edit(self):
        from aegisub_ai.lyrics.multipass_eval import levenshtein
        from aegisub_ai.lyrics.sequence_train import edit
        random.seed(3)
        for _ in range(60):
            a="".join(random.choices("abc",k=random.randrange(20)))
            b="".join(random.choices("abc",k=random.randrange(20)))
            self.assertEqual(levenshtein(a,b),edit(a,b))

    def fixture(self):
        words=[dict(text="ka",start=10,end=40,plain=False,prob=.8,dip=0,segment=0),
               dict(text="na",start=55,end=85,plain=False,prob=.8,dip=0,segment=0),
               dict(text="ta",start=90,end=120,plain=False,prob=.8,dip=0,segment=0)]
        line=dict(start=10,end=120,text="kanata",words=words,review=True,
                  review_reasons=["LOW_ASR_CONFIDENCE"],source_index=0,confidence=.5)
        return dict(lines=[line],transcript=[{"start":0,"end":130,"rows":[0]}],
                    duration=150,ass="",confidence_model={"status":"applied"})

    def test_substitution_preserves_timing_and_reason(self):
        from aegisub_ai.lyrics.multipass import apply_proposals, DEFAULT
        r=self.fixture()
        p=dict(kind="substitute",index=1,old="na",text="ma",delta=8.0,peak=.5,
               peak_delta=2.,phone=1.,char_edits=1)
        out=apply_proposals(r,[[p]],DEFAULT)
        self.assertEqual(out["multipass"]["corrected_lines"],1)
        self.assertEqual(out["lines"][0]["text"],"kamata")
        self.assertEqual([(w["start"],w["end"]) for w in out["lines"][0]["words"]],
                         [(w["start"],w["end"]) for w in r["lines"][0]["words"]])
        self.assertEqual(out["lines"][0]["review_reasons"],
                         ["LOW_ASR_CONFIDENCE","MULTIPASS_REVIEW"])
        self.assertTrue(out["lines"][0]["review"])
        self.assertEqual(out["confidence_model"]["status"],"stale")
        self.assertNotIn("confidence",out["lines"][0])
        self.assertEqual(r["lines"][0]["text"],"kanata")
        self.assertEqual(out["transcript"],r["transcript"])

    def test_internal_deletion_preserves_endpoints(self):
        from aegisub_ai.lyrics.multipass import apply_proposals, DEFAULT
        from aegisub_ai.ass import references
        r=self.fixture();cfg={**DEFAULT,"delete":True}
        p=dict(kind="delete",index=1,old="na",text="",delta=12.0,blank=.88,
               old_peak=.05,active=.1,duplicate=False,peak_delta=0.,phone=0.,char_edits=2)
        out=apply_proposals(r,[[p]],cfg,tag="kf")
        self.assertEqual(out["lines"][0]["text"],"kata")
        self.assertEqual((out["lines"][0]["start"],out["lines"][0]["end"]),(10,120))
        self.assertEqual([(w["start"],w["end"]) for w in out["lines"][0]["words"]],[(10,40),(90,120)])
        self.assertEqual(references(out["ass"]),[(10,120)])
        p.update(index=0,old="ka")
        self.assertEqual(apply_proposals(r,[[p]],cfg)["multipass"]["corrected_lines"],0)

    def test_guarded_lines(self):
        from aegisub_ai.lyrics.multipass import apply_proposals, DEFAULT
        p=dict(kind="substitute",index=1,old="na",text="ma",delta=8.0,peak=.5,
               peak_delta=2.,phone=1.,char_edits=1)
        for change in (dict(review=False),dict(recovered=True),dict(review_reasons=["RECOVERED_LYRICS"])):
            r=self.fixture();r["lines"][0].update(change)
            self.assertEqual(apply_proposals(r,[[p]],DEFAULT)["multipass"]["corrected_lines"],0)
        r=self.fixture();p.update(phone=-2.)
        self.assertEqual(apply_proposals(r,[[p]],DEFAULT)["multipass"]["corrected_lines"],0)

    def test_missing_profile_safe(self):
        from aegisub_ai.lyrics.multipass import apply_installed
        r=self.fixture()
        self.assertEqual(apply_installed(r,None,None,None,None),r)


if __name__=="__main__":
    unittest.main()
