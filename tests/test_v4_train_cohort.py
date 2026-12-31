"""Synthetic train-only cohort filtering and exposure/optimization separation."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import torch

from aegisub_ai.lyrics.v4_train import (
    Clip, collect, cohort_selection, cohort_optimization, clips_for_stage,
)


def row(i,split):
    return dict(id=i,split=split,group="g"+i,sha256="audio-"+i,audio_seconds=.4)


def fixtures():
    rows=[row("a","train"),row("b","train"),row("v","validation"),row("t","test")]
    snapshot={"manifest_sha256":"source"}
    extra=dict(id="w",group="gw",wav="outputs/weak.wav",transcripts="outputs/weak.jsonl",
               audio_seconds=.4,split="train")
    return rows,snapshot,extra


def profile(selected):
    timed=[i for i in selected if i!="w"]
    weak=["w"] if "w" in selected else []
    return dict(profile="full",selected_ids=list(selected),timing_ids=timed,
                recognition_only_ids=weak,source_manifest_sha256="source",
                selection_sha256="profile-hash")


def source_labels(r,digest):
    return [dict(start_cs=4,end_cs=30,units=[dict(kind="text",label="ab",start_cs=4,end_cs=30)])]


def cache(r,view):
    return torch.zeros(20,768),str(view)+"-"+r["id"]


def weak_json(*args,**kwargs):
    return json.dumps(dict(clip_start_cs=4,clip_end_cs=30,units=["ab"]))


class V4TrainCohortTests(unittest.TestCase):
    def _collect(self,cohort_selected=None):
        rows,snapshot,extra=fixtures()
        with patch("aegisub_ai.lyrics.v4_train.load_corpus",return_value=(rows,snapshot,extra)),              patch("aegisub_ai.lyrics.v4_train.cache_view",side_effect=cache) as cached,              patch("aegisub_ai.lyrics.v4_train.labels",side_effect=source_labels) as label,              patch("aegisub_ai.lyrics.v4_train.label_digest",return_value="labels"),              patch("aegisub_ai.lyrics.v4_train.timing_weight",return_value=1.),              patch("aegisub_ai.lyrics.v4_train.sha256",side_effect=lambda p:Path(p).name),              patch("pathlib.Path.read_text",side_effect=weak_json) as read:
            if cohort_selected is None:
                got=collect({})
            else:
                with patch("aegisub_ai.lyrics.v4_cohort.read_cohort",
                           return_value=(set(cohort_selected),profile(cohort_selected))):
                    got=collect({},Path("outputs/profile.json"))
            cached_ids=[c.args[0]["id"] for c in cached.call_args_list]
            labelled=[c.args[0]["id"] for c in label.call_args_list]
            return got,cached_ids,labelled,read.call_count

    def test_filtered_cohort_preserves_full_dev_hashes_and_validation(self):
        baseline,original_cache,_,_=self._collect()
        subset,cached,labelled,read=self._collect(["a"])
        self.assertEqual(len(baseline),7)
        self.assertEqual(len(subset),8)
        self.assertEqual({p.row for p in baseline[0]["train"]},{"a","b","w"})
        self.assertEqual([p.row for p in subset[0]["train"]],["a","a"])
        self.assertEqual([p.row for p in subset[0]["validation"]],
                         [p.row for p in baseline[0]["validation"]])
        self.assertEqual(subset[1:5],baseline[1:5])
        self.assertEqual(cached,original_cache)
        self.assertNotIn("t",cached)
        self.assertEqual(labelled,["a","v"])
        self.assertEqual(read,0)
        self.assertEqual(subset[6],0)
        self.assertEqual(baseline[6],2)
        self.assertEqual(subset[7]["full_source_train_ids"],["a","b","w"])
        self.assertEqual(subset[7]["excluded_train_ids"],["b","w"])

    def test_weak_clip_uses_recognition_only_and_actual_metadata(self):
        collected,_,_,read=self._collect(["a","w"])
        parts,rows,_,extra,_,_,n_extra,info=collected
        self.assertEqual(n_extra,2)
        self.assertEqual(read,1)
        weak=[p for p in parts["train"] if p.row=="w"]
        self.assertEqual(len(weak),2)
        self.assertTrue(all(p.y is None for p in weak))
        opt=cohort_optimization(parts,rows,extra,info,[("A",1,.1),("B",1,.1),("C",1,.1)])
        self.assertEqual(opt["train_ids"],["a","w"])
        self.assertEqual(opt["train_pairs"],2)
        self.assertEqual(opt["stages"]["A"]["train_ids"],["a","w"])
        self.assertEqual(opt["stages"]["B"]["train_ids"],["a"])
        self.assertEqual(opt["stages"]["C"]["clips"],4)
        self.assertEqual(opt["source_identities"][1]["supervision"],"recognition_only")
        self.assertIn("not-unseen",opt["exposure_policy"])

    def test_reject_holdouts_and_profile_inconsistency(self):
        rows,snapshot,extra=fixtures()
        for selected in (["v"],["t"],["not-found"]):
            with self.subTest(selected=selected):
                with patch("aegisub_ai.lyrics.v4_cohort.read_cohort",
                           return_value=(set(selected),profile(selected))):
                    with self.assertRaisesRegex(ValueError,"held-out"):
                        cohort_selection(rows,snapshot,extra,Path("outputs/profile.json"))
        p=profile(["a"])
        p["source_manifest_sha256"]="changed"
        with patch("aegisub_ai.lyrics.v4_cohort.read_cohort",return_value=({"a"},p)):
            with self.assertRaisesRegex(ValueError,"identity mismatch"):
                cohort_selection(rows,snapshot,extra,Path("outputs/profile.json"))

    def test_stage_gates_and_selected_optimization_mismatch(self):
        collected,_,_,_=self._collect(["w"])
        parts,rows,_,extra,_,_,_,info=collected
        self.assertEqual(len(clips_for_stage(parts["train"],"B")),0)
        with self.assertRaisesRegex(ValueError,"no optimization clips"):
            cohort_optimization(parts,rows,extra,info,[("B",1,.1)])
        opt=cohort_optimization(parts,rows,extra,info,[("C",1,.1)])
        self.assertEqual(opt["train_ids"],["w"])
        with self.assertRaisesRegex(ValueError,"do not match"):
            cohort_optimization(parts,rows,extra,profile(["a"]),[("C",1,.1)])


if __name__=="__main__":
    unittest.main()
