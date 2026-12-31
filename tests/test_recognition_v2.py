import copy
import random
import unittest
import numpy as np
import torch

from aegisub_ai.lyrics.recognition_v2 import CONFIGS, apply_proposals, display_units
from aegisub_ai.lyrics.recognition_v2_eval import cer_distance
from aegisub_ai.lyrics.recognition_v2_train import character_cost, crop, spans
from aegisub_ai.lyrics.sequence_train import edit
from aegisub_ai.v2.units import VOWELS, INITIALS


class RecognitionV2Tests(unittest.TestCase):
    def test_exact_cer(self):
        rng=random.Random(4)
        for _ in range(300):
            a="".join(rng.choices("airokan",k=rng.randrange(50)))
            b="".join(rng.choices("airokan",k=rng.randrange(50)))
            self.assertEqual(cer_distance(a,b),edit(a,b))

    def test_character_cost(self):
        c=character_cost(["<other>","ka","ta","n"])
        self.assertTrue((c.diag()==0).all())
        self.assertEqual(c[1,2].item(),.5)
        self.assertEqual(c[1,3].item(),1.)
        self.assertEqual(c[0,1].item(),1.)

    def test_context_jitter_only_in_neighbor_gap(self):
        x=torch.arange(100).reshape(100,1); y=x.clone()
        item=(x,y,[1,2],20,40,15,45)
        for i in range(20):
            a,b,t=crop(item,random.Random(i))
            self.assertGreaterEqual(a[0,0].item(),15)
            self.assertLess(a[-1,0].item(),45)
            self.assertTrue(torch.equal(a,b))
            self.assertEqual(t,[1,2])
        self.assertEqual(crop(item)[0][0,0].item(),14)

    @staticmethod
    def baseline():
        def line(i,st,en,*,recovered=False,confidence=.4):
            return dict(start=st,end=en,text="kana",words=[
                dict(start=st,end=(st+en)//2,text="ka",segment=i,prob=.5),
                dict(start=(st+en)//2,end=en,text="na",segment=i,prob=.5)],
                review=True,review_reasons=["LOW_ASR_CONFIDENCE"],
                source_index=i,recovered=recovered,confidence=confidence)
        return dict(lines=[line(0,20,80),line(1,100,160,recovered=True)],
                    transcript=[dict(start=20,end=80,rows=[0]),dict(start=100,end=160,rows=[1])],
                    duration=200,skipped=0,confidence_model={"status":"applied"},ass="old")

    @staticmethod
    def proposal():
        return dict(units=["ta","na"],delta=.5,prob=.8,edit=.25,ratio=1.,flag=True)

    def test_recovered_unchanged_and_no_timeline_overwrite(self):
        result=self.baseline(); snapshot=copy.deepcopy(result)
        z=np.zeros((100,len(VOWELS)+len(INITIALS)+3))
        updated=apply_proposals(result,z,[self.proposal(),self.proposal()],CONFIGS[0])
        self.assertEqual(updated["recognition_v2"]["corrected_lines"],1)
        self.assertEqual(result,snapshot)
        changed=updated["lines"][0]
        self.assertGreaterEqual(changed["start"],20)
        self.assertLessEqual(changed["end"],80)
        self.assertTrue(changed["review"])
        self.assertIn("LOW_ASR_CONFIDENCE",changed["review_reasons"])
        self.assertEqual(changed["text"],"tana")
        expected=dict(snapshot["lines"][1]);expected.pop("confidence")
        self.assertEqual(updated["lines"][1],expected)
        self.assertEqual(updated["confidence_model"]["status"],"incompatible")

    def test_no_change_retains_confidence(self):
        result=self.baseline()
        z=np.zeros((100,len(VOWELS)+len(INITIALS)+3))
        updated=apply_proposals(result,z,[dict(self.proposal(),delta=.01),None],CONFIGS[0])
        self.assertEqual(updated["lines"],result["lines"])
        self.assertEqual(updated["confidence_model"],result["confidence_model"])

    def test_display_unicode_and_separators(self):
        self.assertEqual(display_units(["ka","na"],[{"text":" ka"},{"text":"nā!"}]),[" ka","na!"])
        self.assertEqual(display_units(["ka"],[{"text":"ka"},{"text":"na"}]),["ka"])


if __name__=="__main__":unittest.main()
