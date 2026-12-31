"""Synthetic tests for the offline singing candidate. No user corpus required."""
from copy import deepcopy
import unittest

import numpy as np
import torch

from aegisub_ai.lyrics.foreground import separate
from aegisub_ai.lyrics.singing import (align_votes, combine, loop_replacement, personal,
                                       propose, repair, repeats)
from aegisub_ai.lyrics.singing_eval import acceptable
from aegisub_ai.v2.review import LOW_ASR, LOW_ONSET, UNCERTAIN_READING


def line(start, items, flags=()):
    words = [dict(text=token, start=start+12*i, end=start+12*i+12, prob=.9,
                  plain=False, segment=0) for i,token in enumerate(items)]
    return dict(start=start, end=words[-1]["end"], text="".join(items), words=words,
                review=bool(flags), review_reasons=list(flags), source_index=0)


LEX = {"units":{"ka":12, "na":7, "ta":60, "tta":2}, "pairs":{}}


class SingingTests(unittest.TestCase):
    def test_foreground_duration_and_finite(self):
        rng = np.random.default_rng(81)
        x = rng.normal(0,.02, 65031).astype("f")
        y = separate(x)
        self.assertEqual(x.shape, y.shape)
        self.assertTrue(np.isfinite(y).all())
        self.assertFalse(np.allclose(x,y))
        self.assertFalse(separate(np.zeros(66000,dtype="f")).any())
        with self.assertRaises(ValueError):
            separate(np.array([np.nan]))

    def test_short_tracks_are_preserved(self):
        x = np.arange(3100, dtype="f")
        np.testing.assert_array_equal(separate(x), x)

    def test_personal_pronunciation_requires_corroboration(self):
        self.assertEqual(personal("tta", LEX), "ta")
        self.assertEqual(personal("kka", {"units":{}}), "kka")
        info = dict(votes=[["ta"],[None],["tta"],["tta"]])
        self.assertEqual(propose(["tta"], info, LEX, 1), ["tta"])
        info["votes"][3] = ["ta"]
        self.assertEqual(propose(["tta"], info, LEX, 1), ["ta"])

    def test_chorus_does_not_overrule_local_voice(self):
        info = dict(votes=[["na"],["na"],["ka"],["ka"]])
        self.assertEqual(propose(["ka"], info, LEX, 1), ["ka"])
        info["votes"][2] = ["na"]
        self.assertEqual(propose(["ka"], info, LEX, 1), ["na"])
        self.assertEqual(align_votes(["ka","ta"],[]), [None,None])

    def test_repetitions_must_be_distant_and_acoustically_supported(self):
        x = torch.randn(1500,16,generator=torch.Generator().manual_seed(9))
        x[1000:1030] = x[:30]
        words = ["ka","te","na","ni","ku"]
        ls = [line(i, words) for i in [0,100,2000]]
        self.assertEqual(repeats(ls,x), {0:2,2:0})
        ls[2]["recovered"] = True
        self.assertEqual(repeats(ls,x), {})

    def test_protect_real_refrain(self):
        l = line(0, ["la"]*12, [LOW_ASR])
        info = dict(agreement=[1.,1.,.9,.9])
        self.assertIsNone(loop_replacement(l, info, None, None, 200, 0))
        info.update(agreement=[0.]*4,ctc=[["ka","ta"],["mi","na"]])
        self.assertIsNone(loop_replacement(l, info, None, None, 200, 0))

    def test_weak_onset_moves_to_strong_neighbor(self):
        l = line(0, ["ka","na"], [LOW_ONSET])
        l["words"][1]["prob"] = .15
        scores = np.full((20,3), -6.)
        scores[5,-2] = 1
        repair(l, scores, 3)
        self.assertEqual(l["words"][0]["end"], 10)
        self.assertEqual(l["words"][1]["start"], 10)

    def test_independent_warnings_survive(self):
        old = dict(lines=[line(0, ["ka"]*5, [LOW_ASR, UNCERTAIN_READING])], duration=100)
        before = deepcopy(old)
        info = dict(votes=[["ka"]*5]*4, agreement=[1.,0.,.9,.9],
                    clean_asr=True, clean_repeat=False, repeat=None)
        cfg = dict(mode=1, radius=0, agreement=.6)
        got = combine(old,[info],None,LEX,cfg,None)
        self.assertEqual(old, before)
        self.assertEqual(got["lines"][0]["review_reasons"], [UNCERTAIN_READING])
        self.assertIn("CHECK", got["ass"])

    def test_selection_rejects_worse_unchecked_precision(self):
        old = dict(errors=20, check=10, hit100=60, review_units=45, unchecked=50, unchecked_misses=5)
        new = dict(old, errors=16, check=8, hit100=63, review_units=40, unchecked=55)
        self.assertTrue(acceptable(old,new))
        self.assertFalse(acceptable(old,dict(new,unchecked_misses=10)))
