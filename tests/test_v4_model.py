"""V4 character vocabulary, masks, stage isolation and bounded inference."""
import unittest
import math

import numpy as np
import torch

from aegisub_ai.lyrics.v4_model import (
    BLANK, CHARS, SingingV4, encode_text, minimum_frames, greedy_text,
    timing_targets, timing_loss,
)
from aegisub_ai.lyrics.v4_train import Clip, crop, cer_distance


class V4ModelTest(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(2)

    def test_character_vocab_and_repeat(self):
        ids=encode_text(["kā", "N", "ss"])
        self.assertEqual("".join(CHARS[i] for i in ids),"kanss")
        self.assertEqual(minimum_frames(ids),6)
        seq=[CHARS.index("s"),CHARS.index("s"),BLANK,CHARS.index("s"),CHARS.index("a")]
        logits=torch.full((len(seq),BLANK+1),-10.)
        for i,j in enumerate(seq):logits[i,j]=10.
        self.assertEqual(greedy_text(logits),"ssa")
        self.assertEqual(cer_distance("kansa","kassa"),1)

    def test_timing_mask_and_duration(self):
        lines=[dict(start_cs=10,end_cs=80,units=[
            dict(kind="text",start_cs=10,end_cs=30),
            dict(kind="gap",start_cs=30,end_cs=40),
            dict(kind="text",start_cs=40,end_cs=80)])]
        y=timing_targets(lines,60)
        self.assertEqual(y.shape,(60,6))
        self.assertEqual(float(y[:5,5].sum()),0.)
        self.assertEqual(float(y[40:,5].sum()),0.)
        self.assertEqual(float(y[5:15,0].sum()),10.)
        self.assertEqual(float(y[15:20,0].sum()),0.)
        self.assertEqual(float(y[20,3]),torch.tensor(math.log(2.)).item())
        self.assertEqual(float(y[20,4]),1.)
        self.assertEqual(float(y[5,1]),1.)

    def test_transcript_only_timing_gradient_zero(self):
        y=torch.zeros(2,20,6)
        got={k:torch.zeros(2,20,requires_grad=True) for k in
             ("vad_logits","onset_logits","offset_logits","log_duration")}
        loss,_=timing_loss(got,y)
        self.assertEqual(float(loss),0.)
        loss.backward()
        for z in got.values():
            self.assertEqual(float(z.grad.abs().sum()),0.)

    def test_stage_freeze_and_dimensions(self):
        model=SingingV4().eval()
        model.set_stage("A")
        self.assertFalse(model.timing.weight.requires_grad)
        self.assertTrue(model.char.weight.requires_grad)
        self.assertFalse(any(p.requires_grad for p in model.block.parameters()))
        model.set_stage("B")
        self.assertTrue(model.timing.weight.requires_grad)
        self.assertFalse(model.char.weight.requires_grad)
        model.set_stage("C")
        self.assertTrue(model.timing.weight.requires_grad)
        self.assertTrue(model.char.weight.requires_grad)
        with torch.inference_mode():
            got=model(torch.zeros(1,769,768))
        self.assertEqual(got["char_logits"].shape,(1,769,27))
        for k in ("vad_logits","onset_logits","offset_logits","log_duration"):
            self.assertEqual(got[k].shape,(1,769))
            self.assertTrue(torch.isfinite(got[k]).all())

    def test_validation_crop_does_not_augment(self):
        x=torch.arange(60.,dtype=torch.float32).view(60,1).repeat(1,768)
        y=torch.zeros(60,6)
        clip=Clip(x,y,[1,2],10,30,4,40,"demo")
        got,gy,ids=crop(clip)
        self.assertTrue(torch.equal(got,x[4:36]))
        self.assertTrue(torch.equal(gy,y[4:36]))
        self.assertEqual(ids,[1,2])
        aug,ay,_=crop(clip,np.random.default_rng(16))
        self.assertEqual(len(aug),len(ay))


if __name__=="__main__":
    unittest.main()
