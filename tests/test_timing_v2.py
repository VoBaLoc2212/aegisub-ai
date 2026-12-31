"""Synthetic checks for bounded acoustic changes and risk calibration."""
import unittest
from copy import deepcopy

import numpy as np
import torch

from aegisub_ai.lyrics.timing_train import target, TimingNet
from aegisub_ai.lyrics.timing_refine import (calibrate, design, fit, mandatory, risk,
                                              move, HARD)
from aegisub_ai.v2.review import LOW_ONSET


def sample():
    words = [dict(text="ka", start=0, end=20, prob=.7, segment=0, plain=False),
             dict(text="na", start=20, end=44, prob=.1, segment=0, plain=False)]
    return dict(words=words, start=0, end=44, text="kana", review=True,
                review_reasons=[LOW_ONSET], source_index=0)


class TimingV2Tests(unittest.TestCase):
    def test_duration_and_edges(self):
        y = target([dict(units=[dict(kind="gap"),dict(kind="text",start_cs=10,end_cs=50)])],40)
        self.assertEqual(y[:,:2].argmax(0).tolist(),[5,25])
        self.assertAlmostEqual(float(y[5,2]),np.log(2),places=5)
        self.assertEqual(y[5,3],1.)
        self.assertEqual(y[10,3],0.)

    def test_network_keeps_frame_count(self):
        with torch.no_grad():
            output = TimingNet().eval()(torch.zeros(1,53,768))
        self.assertEqual(tuple(output.shape),(1,53,3))
        self.assertTrue(torch.isfinite(output).all())

    def test_neighbor_peak_retains_order(self):
        line = sample()
        z = np.zeros((30,3))
        z[:,2] = 10
        z[9,0] = .8
        z[16,0] = .99
        move(line,z,3)
        a,b = line["words"]
        self.assertEqual(b["start"],18)
        self.assertLessEqual(a["end"],b["start"])
        self.assertEqual(b["end"],44)
        self.assertEqual(line["text"],"kana")

    def test_recovered_line_unchanged(self):
        line = dict(sample(),recovered=True)
        before = deepcopy(line)
        move(line,None,3)
        self.assertEqual(line,before)
        self.assertTrue(mandatory(line))

    def test_hard_and_unknown_warnings_survive(self):
        for code in HARD | {"FUTURE_REASON"}:
            line = dict(sample(),review_reasons=[code])
            result = calibrate(dict(lines=[line]),[.01],.34)
            self.assertIn(code,result["lines"][0]["review_reasons"])
            self.assertIn("CHECK",result["ass"])

    def test_original_warning_remains_auditable(self):
        old = dict(lines=[sample()])
        z = np.ones((30,3))
        z[:,2] = 10
        designed,x = design(old,(z,[[.1,.2,.8]]),0)
        got = calibrate(designed,[.12],.34)
        self.assertFalse(got["lines"][0]["review"])
        self.assertEqual(got["lines"][0]["original_review_reasons"],[LOW_ONSET])
        self.assertTrue(old["lines"][0]["review"])
        self.assertTrue(np.isfinite(x).all())

    def test_high_risk_adds_check(self):
        line = dict(sample(),review=False,review_reasons=[])
        got = calibrate(dict(lines=[line]),[.8],.34)
        self.assertEqual(got["lines"][0]["review_reasons"],["HIGH_UNIT_ERROR_RISK"])
        self.assertIn("CHECK",got["ass"])
        with self.assertRaises(ValueError):
            calibrate(dict(lines=[line]),[np.nan],.34)

    def test_model_scores_more_missed_units_as_higher_risk(self):
        x = np.array([[0.],[0.],[1.],[1.]])
        model = fit(x,np.array([1,0,8,9]),np.array([10]*4))
        pred = risk(model,x)
        self.assertLess(pred[0],pred[2])
        self.assertTrue(np.isfinite(pred).all())
