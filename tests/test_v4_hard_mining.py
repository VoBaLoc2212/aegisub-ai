"""Hard curriculum tests (synthetic, no held-out data)."""
import math
import unittest
import uuid
from collections import Counter
from pathlib import Path

import numpy as np
import torch

from aegisub_ai.lyrics.v4_model import BLANK
from aegisub_ai.lyrics.v4_train import (
    Clip, HARD_FRACTION, HARD_GROUP_CAP, hard_mining_plan, hard_mining_indices,
    hard_mining_epoch, score_training_clips, train,
)


def clip(row, ids=(0,1,2), weight=1.0):
    x=torch.zeros(20,768)
    y=None if weight is None else torch.zeros(20,6)
    if y is not None:
        y[:,5]=weight
    return Clip(x,y,list(ids),2,18,0,20,row)


class BlankNet(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.grad_modes=[]

    def forward(self,x):
        self.grad_modes.append(torch.is_grad_enabled())
        z=x.new_zeros((*x.shape[:2],BLANK+1))
        z[...,BLANK]=1.
        return {"char_logits":z}


class HardMiningTests(unittest.TestCase):
    def test_scoring_excludes_missing_ctc_and_disables_gradients(self):
        model=BlankNet()
        got=score_training_clips(model,[clip("a"),clip("a",ids=(1,)),clip("a",ids=())],"cpu",2)
        self.assertEqual(got,[1.,1.,None])
        self.assertTrue(model.grad_modes)
        self.assertFalse(any(model.grad_modes))

    def test_priority_is_high_error_and_rare_character_weighted(self):
        clips=[clip("a"),clip("a"),clip("a",ids=(24,25,24)),
               clip("low",weight=.5),clip("extra",weight=None)]
        scores=[0.,1.,0.,5.,5.]
        groups={"a":"group1","low":"group2","extra":"group3"}
        p=hard_mining_plan(clips,scores,groups)
        self.assertGreater(p["weights"][1],p["weights"][0])
        self.assertGreater(p["weights"][2],p["weights"][0])
        self.assertEqual(p["weights"][-2:],[0.,0.])
        self.assertEqual(p["eligible"],3)

    def test_deterministic_bounded_extra_and_all_originals(self):
        clips=[clip("a" if i<10 else "b" if i<20 else "c",weight=.5 if i==29 else None if i==28 else 1.) for i in range(30)]
        scores=[(i%4)*.3 for i in range(30)]
        p=hard_mining_plan(clips,scores,{"a":"group1","b":"group1","c":"group2"})
        extras=hard_mining_indices(p,7,1)
        self.assertEqual(extras,hard_mining_indices(p,7,1))
        self.assertEqual(len(extras),int(len(clips)*HARD_FRACTION))
        self.assertEqual(len(set(extras)),len(extras))
        self.assertTrue(all(p["weights"][i]>0. for i in extras))
        eligible=Counter(p["groups"][i] for i,w in enumerate(p["weights"]) if w>0)
        selected=Counter(p["groups"][i] for i in extras)
        self.assertTrue(all(n<=max(1,math.ceil(HARD_GROUP_CAP*eligible[g])) for g,n in selected.items()))
        combined=list(range(len(clips)))+extras
        self.assertEqual(set(combined),set(range(len(clips))))
        self.assertLessEqual(max(Counter(combined).values()),2)
        info=hard_mining_epoch(p,extras,1)
        self.assertEqual(info["base_clips"],30)
        self.assertEqual(info["extra_clips"],9)
        self.assertEqual(info["fraction"],.3)
        self.assertEqual(len(info["selection_sha256"]),64)

    def test_reject_bad_scores_or_untrusted_only(self):
        with self.assertRaisesRegex(ValueError,"Invalid parent"):
            hard_mining_plan([clip("a")],[np.nan],{"a":"g"})
        with self.assertRaisesRegex(ValueError,"No trusted"):
            hard_mining_plan([clip("a",weight=.5)]*10,[1.]*10,{"a":"g"})

    def test_opt_in_requires_resume_before_reading_data(self):
        out=Path("outputs")/("v4-hard-mining-synthetic-"+uuid.uuid4().hex)
        with self.assertRaisesRegex(ValueError,"requires.*resume"):
            train(out,device="cpu",hard_mining=True)
        self.assertFalse(out.exists())


if __name__=="__main__":
    unittest.main()
