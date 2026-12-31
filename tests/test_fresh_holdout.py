"""Blind holdout safety tests. All temporary fixtures stay in the workspace."""
import tempfile
import unittest
import json
from unittest.mock import patch
from pathlib import Path

import numpy as np

from aegisub_ai.v2.fresh_holdout import (
    WORKSPACE, OUT, local_path, parse_audited_ass, lyric_signature, overlap,
    candidate_status, acoustic_signature, acoustic_similarity, verify_blind, digest
)


class FreshHoldoutTests(unittest.TestCase):
    def setUp(self):
        parent=WORKSPACE/OUT/"tmp"
        parent.mkdir(parents=True,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=parent)
        self.root=Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_path_escape_rejected(self):
        self.assertEqual(local_path(self.root,"x"),self.root/"x")
        with self.assertRaises(ValueError):
            local_path(self.root,"../outside.wav")

    def make_ass(self, duplicate=False, conflict=False):
        # Invented short phoneme sequence; not an existing musical work.
        line="Dialogue: 0,0:00:01.00,0:00:02.00,Romaji,,0,0,0,,{\\k50}la{\\k50}na"
        other="Dialogue: 0,0:00:01.00,0:00:02.00,Romaji,,0,0,0,,{\\k50}ma{\\k50}na"
        p=self.root/"fixture.ass"
        p.write_text(line+("\n"+(line if duplicate else other) if duplicate or conflict else ""),encoding="utf-8")
        c={"start":"0:00:01.00","end":"0:00:02.00","style":"Romaji","text_units":"2"}
        rows=[dict(c,ass_line="1")]
        if duplicate or conflict:
            rows.append(dict(c,ass_line="2"))
        return p,rows

    def test_parse_exact_units_no_overlap_merging(self):
        p,c=self.make_ass(duplicate=True)
        lines=parse_audited_ass(p,c,"900","900")
        self.assertEqual(len(lines),1)
        self.assertEqual(lines[0]["units"][0]["start_cs"],100)
        self.assertEqual(lines[0]["units"][-1]["end_cs"],200)
        self.assertEqual(lines[0]["split"],"test")

    def test_parse_conflicting_overlap_rejected(self):
        p,c=self.make_ass(conflict=True)
        with self.assertRaisesRegex(ValueError,"overlapping"):
            parse_audited_ass(p,c,"900","900")

    def test_parse_stale_index_rejected(self):
        p,c=self.make_ass()
        c[0]["end"]="0:00:03.00"
        with self.assertRaisesRegex(ValueError,"Stale"):
            parse_audited_ass(p,c,"900","900")

    def test_duplicate_text_robust_to_unit_boundaries(self):
        # Invented non-musical text for the duplicate detector.
        syllables=["lo","mi","za","ru","te","fi","ba","ko","sa","ne"]
        rng=np.random.default_rng(13)
        seq=[syllables[i] for i in rng.integers(0,len(syllables),350)]
        def lines(items):
            return [{"units":[{"label":x,"kind":"text"} for x in items[i:i+10]]}
                    for i in range(0,len(items),10)]
        a=lyric_signature(lines(seq))
        b=lyric_signature(lines(["".join(seq[i:i+2]) for i in range(0,len(seq),2)]))
        self.assertGreater(overlap(a,b),.95)
        status,prior,similar=candidate_status({"group":"990"},lines(seq),{"1":a},{})
        self.assertEqual(status,"POSSIBLE_PREVIOUS_LYRIC_DUPLICATE")
        self.assertEqual(prior,"1")
        self.assertGreater(similar,.95)

    def test_prior_screened_candidate_is_quarantined(self):
        p,c=self.make_ass()
        lines=parse_audited_ass(p,c,"145","145")
        status,reason,_=candidate_status({"group":"145"},lines,{},{"145":"sync_review"})
        self.assertEqual(status,"PREVIOUSLY_SCREENED_OR_REJECTED")
        self.assertEqual(reason,"sync_review")

    def test_frozen_verify_rejects_tampered_labels_and_leakage(self):
        folder=self.root/"frozen"
        folder.mkdir()
        wav=folder/"candidate.wav"
        lab=folder/"candidate.labels.jsonl"
        wav.write_bytes(b"fixture audio identity")
        lab.write_bytes(b"fixture label identity")
        manifest=folder/"manifest.json"
        manifest.write_text(json.dumps([{"group":"900","split":"test","wav":wav.name,
            "sha256":digest(wav),"label_sha256":digest(lab)}]),encoding="utf-8")
        (folder/"blind-policy.json").write_text(json.dumps({"evaluation_only":True,
            "manifest_sha256":digest(manifest),"included_groups":["900"]}),encoding="utf-8")
        with patch("aegisub_ai.v2.fresh_holdout.dataset_history",side_effect=lambda *a, **k: (set(),set(),[],{})):
            with patch("aegisub_ai.v2.fresh_holdout.checkpoint_history",return_value=(set(),set(),[])):
                self.assertEqual(verify_blind(self.root,folder)["verified_blind_songs"],1)
            with patch("aegisub_ai.v2.fresh_holdout.checkpoint_history",return_value=({"900"},set(),[])):
                with self.assertRaisesRegex(ValueError,"leaked"):
                    verify_blind(self.root,folder)
            lab.write_bytes(b"changed")
            with patch("aegisub_ai.v2.fresh_holdout.checkpoint_history",return_value=(set(),set(),[])):
                with self.assertRaisesRegex(ValueError,"changed"):
                    verify_blind(self.root,folder)

    def test_acoustic_match_gain_and_offset(self):
        # Seeded synthetic noise is purely an input validation fixture.
        rng=np.random.default_rng(42)
        x=rng.normal(0,.05,16000*24).astype("f")
        a=acoustic_signature(x)
        b=acoustic_signature(np.concatenate([np.zeros(4000,dtype="f"),x*.3]))
        self.assertGreater(acoustic_similarity(a,b),.98)
        unrelated=acoustic_signature(rng.normal(0,.05,len(x)).astype("f"))
        self.assertLess(acoustic_similarity(a,unrelated),.80)


if __name__=="__main__":
    unittest.main()
