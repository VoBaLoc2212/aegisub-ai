"""Synthetic sequence-ranking tests: no corpus, audio, or test references."""
import math
import unittest
import uuid
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch

from aegisub_ai.lyrics.v4_model import BLANK
from aegisub_ai.lyrics.v4_train import (
    Clip, RANK_CAP, RANK_FRACTION, RANK_GROUP_CAP, greedy_ids,
    mine_sequence_negatives, sequence_ranking_plan, sequence_rank_loss, train,
)


def clip(row, ids=(0,1), weight=1., marker=0.):
    x=torch.full((20,768),marker)
    y=None if weight is None else torch.zeros(20,6)
    if y is not None:
        y[:,5]=weight
    return Clip(x,y,list(ids),2,18,0,20,row)


class ParentNet(torch.nn.Module):
    """Actual best path is c, blank, d; record which crops were scored."""
    def __init__(self):
        super().__init__()
        self.grad_modes=[]
        self.markers=[]

    def forward(self,x):
        self.grad_modes.append(torch.is_grad_enabled())
        self.markers.extend(x[:,0,0].tolist())
        z=x.new_full((*x.shape[:2],BLANK+1),-8.)
        z[...,BLANK]=8.
        z[:,0,BLANK]=-8.
        z[:,0,2]=8.
        z[:,2,BLANK]=-8.
        z[:,2,3]=8.
        return {"char_logits":z}


def logits(preferred):
    z=torch.full((1,5,BLANK+1),-7.)
    z[...,BLANK]=5.
    z[0,0,BLANK]=-7.
    z[0,0,0]=7.
    z[0,2,BLANK]=-7.
    z[0,2,preferred]=7.
    return z.requires_grad_()


class SequenceRankingTest(unittest.TestCase):
    def test_parent_hypotheses_are_actual_distinct_and_trusted_only(self):
        net=ParentNet()
        clips=[clip("a",marker=1.),clip("a",ids=(2,3),marker=2.),
               clip("b",weight=.5,marker=3.),clip("extra",weight=None,marker=4.),
               clip("a",ids=(),marker=5.)]
        negatives,scored=mine_sequence_negatives(net,clips,"cpu",2)
        self.assertEqual(scored,2)
        self.assertEqual(net.markers,[1.,2.])
        self.assertFalse(any(net.grad_modes))
        self.assertEqual(negatives[0],{"ids":[2,3],"cer":1.})
        self.assertEqual(negatives[1:],[None]*4)

    def test_blank_collapse_repeated_letters(self):
        path=[2,2,BLANK,2,3,BLANK]
        z=torch.full((len(path),BLANK+1),-5.)
        for i,j in enumerate(path):
            z[i,j]=5.
        self.assertEqual(greedy_ids(z),[2,2,3])

    def test_plan_deterministic_and_bounded_without_oversampling(self):
        clips=[clip("a" if i<10 else "b",weight=.5 if i==19 else 1.) for i in range(20)]
        negatives=[{"ids":[2,3],"cer":1.} for i in range(19)]+[None]
        groups={"a":"g1","b":"g2"}
        a=sequence_ranking_plan(clips,negatives,groups,17)
        b=sequence_ranking_plan(clips,negatives,groups,17)
        self.assertEqual(a,b)
        self.assertEqual(a["eligible_pairs"],19)
        self.assertEqual(a["base_clips"],20)
        self.assertEqual(a["selected_pairs"],int(len(clips)*RANK_FRACTION))
        ids=[x["index"] for x in a["entries"]]
        self.assertEqual(len(set(ids)),len(ids))
        self.assertNotIn(19,ids)
        self.assertTrue(all(e["negative_ids"]==negatives[e["index"]]["ids"] for e in a["entries"]))
        counts=Counter(e["group"] for e in a["entries"])
        self.assertTrue(all(counts[g]<=math.ceil(RANK_GROUP_CAP*n) for g,n in {"g1":10,"g2":9}.items()))

    def test_plan_rejects_untrusted_infeasible_and_inconsistent_negatives(self):
        for bad,negative,msg in [
            (clip("a",weight=.5),{"ids":[2,3],"cer":1.},"untrusted"),
            (clip("a"),{"ids":[2]*30,"cer":15.},"Infeasible"),
            (clip("a"),{"ids":[2,3],"cer":.1},"CER mismatch"),
        ]:
            with self.subTest(msg=msg):
                with self.assertRaisesRegex(ValueError,msg):
                    sequence_ranking_plan([bad]*5,[negative]*5,{"a":"g"},1)

    def test_sequence_margin_when_correct_vs_wrong_and_bounded_gradient(self):
        positive=[[0,1]]
        negative=[[0,2]]
        lengths=torch.tensor([5])
        correct=logits(1)
        wrong=logits(2)
        low,n=sequence_rank_loss(correct,lengths,positive,negative)
        high,m=sequence_rank_loss(wrong,lengths,positive,negative)
        self.assertEqual((n,m),(1,1))
        self.assertLess(float(low.detach()),float(high.detach()))
        self.assertGreater(float(high.detach()),0.)
        self.assertLessEqual(float(high.detach()),RANK_CAP)
        high.backward()
        self.assertTrue(torch.isfinite(wrong.grad).all())
        self.assertTrue(wrong.grad.abs().sum()>0.)
        # Moderate logits exercise the gradient direction without tanh saturation.
        moderate=(logits(2).detach()*.2).requires_grad_()
        loss,_=sequence_rank_loss(moderate,lengths,positive,negative)
        loss.backward()
        self.assertLess(float(moderate.grad[0,2,1]),0.)
        self.assertGreater(float(moderate.grad[0,2,2]),0.)

    def test_infeasible_after_augmentation_does_not_create_labels(self):
        z=torch.zeros(2,3,BLANK+1,requires_grad=True)
        cost,count=sequence_rank_loss(z,torch.tensor([3,3]),[[0,1],[0,1]],[[2,2,2],None])
        self.assertEqual(count,0)
        self.assertEqual(float(cost.detach()),0.)
        cost.backward()
        self.assertEqual(float(z.grad.abs().sum()),0.)

    def test_early_flag_and_provenance_gates_precede_negative_mining(self):
        out=Path("outputs")/("v4-rank-synthetic-"+uuid.uuid4().hex)
        with self.assertRaisesRegex(ValueError,"requires.*resume"):
            train(out,device="cpu",sequence_ranking=True)
        with self.assertRaisesRegex(ValueError,"separate controlled"):
            train(out,device="cpu",resume=Path("outputs/fake.pt"),hard_mining=True,sequence_ranking=True)
        snapshot={"manifest_sha256":"manifest","splits":{"train":[],"validation":[],"test":[]}}
        collect=({"train":[clip("a")],"validation":[]},[],snapshot,
                 {"audio":"extra-audio","group":"g","transcript":"transcript"},[],{},1)
        with patch("torch.load",return_value={}),              patch("aegisub_ai.lyrics.v4_train.collect",return_value=collect),              patch("aegisub_ai.lyrics.v4_train.sha256",return_value="confirmed"),              patch("aegisub_ai.lyrics.v4_train.load_model",return_value=(ParentNet(),{"parent_sha256":"changed"})),              patch("aegisub_ai.lyrics.v4_train.mine_sequence_negatives") as mine:
            with self.assertRaisesRegex(ValueError,"Resume provenance mismatch"):
                train(out,device="cpu",resume=Path("outputs/fake.pt"),sequence_ranking=True)
            mine.assert_not_called()
        self.assertFalse(out.exists())


if __name__=="__main__":
    unittest.main()
