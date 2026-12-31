import random
import unittest
from pathlib import Path

import numpy as np
import torch

from aegisub_ai.checkpoints import PROJECT
from aegisub_ai.lyrics.recognition_v2_char import (prefix_beam,segment_units,
    viterbi_probability,proposal_from_logits)
from aegisub_ai.lyrics.recognition_v2_char_train import (ALPHABET,BLANK,INDEX,
    CharacterRecognizer,minimum_frames,development_rows,local_path)
from aegisub_ai.lyrics.recognition_v2_char_eval import edit_breakdown
from aegisub_ai.lyrics.recognition_v2_eval import cer_distance
from aegisub_ai.lyrics.sequence_train import SequenceRecognizer


def logits(sequence):
    z=torch.full((len(sequence),BLANK+1),-15.)
    for i,c in enumerate(sequence):z[i,BLANK if c=="_" else INDEX[c]]=8.
    return z.log_softmax(-1)


class CharacterCTCTests(unittest.TestCase):
    def test_repeat_requires_blank(self):
        self.assertEqual(minimum_frames([0,0,1]),4)
        p=logits("aa_aa")
        self.assertEqual(prefix_beam(p,0.),[INDEX["a"],INDEX["a"]])
        self.assertEqual(prefix_beam(logits("aaaa"),0.),[INDEX["a"]])

    def test_insertion_penalty(self):
        z=torch.full((3,BLANK+1),-15.)
        z[0,INDEX["k"]]=10.;z[1,BLANK]=10.
        z[2,INDEX["a"]]=.5;z[2,BLANK]=0.
        z=z.log_softmax(-1)
        self.assertEqual(prefix_beam(z,0.),[INDEX["k"],INDEX["a"]])
        self.assertEqual(prefix_beam(z,2.),[INDEX["k"]])

    def test_viterbi_confidence(self):
        p=logits("k_aa")
        self.assertGreater(viterbi_probability(p.numpy(),[INDEX["k"],INDEX["a"]]),.99)
        self.assertEqual(viterbi_probability(np.zeros((1,27)),[0,0]),0.)

    def test_segmentation_without_vocabulary(self):
        self.assertEqual("".join(segment_units("kyanpa",{"kya":3,"n":2,"pa":2})),"kyanpa")
        self.assertEqual("".join(segment_units("xyz",{})),"xyz")
        self.assertNotIn("<other>",segment_units("zho",{}))

    def test_character_model_shape(self):
        parent=SequenceRecognizer(3);parent._character_vocab=["<other>","ka","ku"]
        net=CharacterRecognizer(parent)
        output=net(torch.zeros((1,10,768)))
        self.assertEqual(tuple(output.shape),(1,10,len(ALPHABET)+1))
        self.assertTrue(torch.isfinite(output).all())

    def test_edit_breakdown_exact(self):
        rng=random.Random(1)
        for _ in range(100):
            a="".join(rng.choices("ka",k=rng.randrange(20)))
            b="".join(rng.choices("ka",k=rng.randrange(20)))
            d=edit_breakdown(a,b)
            self.assertEqual(d["errors"],cer_distance(a,b))
            self.assertEqual(d["errors"],d["substitutions"]+d["deletions"]+d["insertions"])
            self.assertEqual(len(b)-len(a),d["insertions"]-d["deletions"])

    def test_test_partition_rejected_before_access(self):
        with self.assertRaises(ValueError):
            list(development_rows(Path("missing"),{},"test"))
        with self.assertRaises(ValueError):
            local_path(PROJECT.parent/"outside")

    def test_insertion_guard(self):
        line={"words":[{"text":"ka"},{"text":"na"}],"review":True}
        self.assertIsNone(proposal_from_logits(logits("kananakana"),line,{},0.))

    def test_sparse_character_mapping_no_insertion(self):
        from aegisub_ai.lyrics.recognition_v2_char_sparse import pinned_mapping,unit_mapping
        self.assertEqual("".join(c for c in pinned_mapping("kanaka","kaka") if c),"kaka")
        self.assertEqual(unit_mapping(["ka","na","ka"],"kaka",{"ka":2}),["ka","","ka"])
        self.assertIsNone(unit_mapping(["ka","ka"],"ka",{"ka":2}))
        self.assertIsNone(pinned_mapping("ka","kana"))

    def test_sparse_retains_word_times_and_check(self):
        import copy
        from aegisub_ai.lyrics.recognition_v2_char_sparse import apply_sparse
        line={"source_index":0,"review":True,"review_reasons":["LOW_ASR_CONFIDENCE"],
              "start":20,"end":80,"text":"kanaka","words":[
                  {"start":20,"end":40,"text":"ka","segment":0,"prob":.8},
                  {"start":40,"end":60,"text":"na","segment":0,"prob":.8},
                  {"start":60,"end":80,"text":"ka","segment":0,"prob":.8}]}
        source={"lines":[line],"transcript":[{"start":20,"end":80,"rows":[0]}],
                "duration":100,"skipped":0,"confidence_model":{"status":"applied"},"ass":"old"}
        unchanged=copy.deepcopy(source)
        e={"units":["ka","ka"],"delta":.8,"prob":.9,"edit":.333,"ratio":.8,"flag":True}
        out=apply_sparse(source,[e],{"ka":2})
        self.assertEqual(source,unchanged)
        self.assertEqual(out["recognition_v2"]["corrected_lines"],1)
        self.assertEqual(out["lines"][0]["words"],[line["words"][0],line["words"][2]])
        self.assertTrue(out["lines"][0]["review"])
        self.assertEqual(out["confidence_model"]["status"],"incompatible")


if __name__=="__main__":unittest.main()
