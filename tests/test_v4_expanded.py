"""Synthetic full-size source verification; no user audio or ASS fixtures."""
import csv
import json
from pathlib import Path
import struct
import tempfile
import unittest
import wave

import numpy as np
import torch
from unittest.mock import patch

from aegisub_ai.checkpoints import sha256, provenance, check_source
from aegisub_ai.v2.features import inventory
from aegisub_ai.workspace_guard import PROJECT
from aegisub_ai.lyrics.v4_expanded import verify_expanded, verify_feature_index, preflight
from aegisub_ai.lyrics import encoder, foreground, v4_train


class Fixture:
    def __init__(self, root):
        self.root = root
        self.timed = []
        self.weak = []
        self.pairs = []
        (root / "dataset-timing").mkdir(parents=True)
        (root / "recognition-only").mkdir()

    def add(self, i, split="train", weak=False, group=None):
        group = group or "g" + str(i)
        scope = "recognition_only" if weak else "timing_and_recognition"
        folder = self.root / ("recognition-only" if weak else "dataset-timing")
        w = folder / f"{i}.wav"
        with wave.open(str(w), "wb") as f:
            f.setparams((1, 2, 16000, 1600, "NONE", "not compressed"))
            f.writeframes(struct.pack("<h", i) * 1600)
        lp = w.with_suffix(".labels.jsonl")
        line = dict(song_id=i, group=group, split=split)
        if weak:
            line.update(clip_start_cs=0, clip_end_cs=10, units=["a"])
        else:
            line.update(start_cs=0, end_cs=10, units=[
                dict(kind="text", label="a", start_cs=0, end_cs=10)])
        lp.write_text(json.dumps(line)+"\n", encoding="utf8")
        ass = folder / f"{i}.ass"
        ass.write_text(f"synthetic {i}", encoding="utf8")
        row = dict(id=i, group=group, split=split, scope=scope,
                   wav=str(w) if weak else w.name, sha256=sha256(w),
                   audio_seconds=.1, media=f"{i}.mp4", ass_source=ass.name,
                   ass_sha256=sha256(ass), lag_ms=0)
        if weak:
            row.update(transcripts=str(lp), transcript_sha256=sha256(lp))
            self.weak.append(row)
        else:
            self.timed.append(row)
        self.pairs.append(dict(id=i, group=group, split=split, scope=scope,
                               wav=str(w), wav_sha256=sha256(w),
                               label_file=str(lp), label_sha256=sha256(lp),
                               ass_source=str(ass), ass_sha256=sha256(ass),
                               amv_basename=row["media"], lines=1, units=1))
        return row

    def write(self, legacy=False):
        (self.root/"dataset-timing/manifest.json").write_text(json.dumps(self.timed), encoding="utf8")
        (self.root/"recognition-only/manifest.json").write_text(
            json.dumps(self.weak[0] if legacy else self.weak), encoding="utf8")
        with (self.root/"pairs-verified.csv").open("w", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=self.pairs[0].keys())
            writer.writeheader()
            writer.writerows(self.pairs)

    @classmethod
    def make(cls, root, count, legacy=False):
        fx = cls(root)
        for i in range(1, count + 1):
            fx.add(i, weak=(i == 100 or i > 100 and i % 13 == 0))
        for i in range(201, 213):
            fx.add(i, split="validation")
        for i in range(301, 313):
            fx.add(i, split="test")
        fx.write(legacy=legacy)
        return fx


class ExpandedTests(unittest.TestCase):
    def setUp(self):
        # Fixtures are ephemeral and confined to the ignored outputs tree.
        output = PROJECT/"outputs"
        output.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=output)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.old = Fixture.make(self.base/"legacy", 100, legacy=True)

    def test_sizes_frozen_holdouts_and_strict_resume(self):
        for count in (100, 151, 199):
            fx = Fixture.make(self.base/f"c{count}", count)
            rows, snapshot, weak, lineage = verify_expanded(fx.root, legacy_root=self.old.root)
            self.assertEqual(len([r for r in rows if r["split"]=="train"])+len(weak), count)
            self.assertEqual(len(snapshot["splits"]["validation"]), 12)
            self.assertEqual(len(snapshot["splits"]["test"]), 12)
            self.assertEqual(lineage["legacy_snapshot"]["splits"]["validation"], snapshot["splits"]["validation"])
            self.assertTrue(all(r["scope"]=="recognition_only" and r["split"]=="train" for r in weak))
            self.assertEqual(len(weak)>1, count>100)
            if count>100:
                with self.assertRaisesRegex(ValueError, "provenance differs"):
                    check_source({"provenance":lineage["legacy_snapshot"]}, rows, snapshot)

    def test_reject_changed_legacy_ass(self):
        fx = Fixture.make(self.base/"candidate", 100)
        ass = Path(fx.pairs[10]["ass_source"])
        ass.write_bytes(b"changed")
        fx.pairs[10]["ass_sha256"] = fx.timed[10]["ass_sha256"] = sha256(ass)
        fx.write()
        with self.assertRaisesRegex(ValueError, "Legacy or held-out"):
            verify_expanded(fx.root, legacy_root=self.old.root)

    def test_reject_bad_weak_digest_and_heldout_collision(self):
        fx = Fixture.make(self.base/"candidate", 151)
        fx.weak[-1]["transcript_sha256"] = "f"*64
        fx.write()
        with self.assertRaisesRegex(ValueError, "digest changed"):
            verify_expanded(fx.root, legacy_root=self.old.root)
        fx.weak[-1]["transcript_sha256"] = sha256(fx.weak[-1]["transcripts"])
        fx.weak[-1]["group"] = "g201"
        fx.write()
        with self.assertRaisesRegex(ValueError, "leakage"):
            verify_expanded(fx.root, legacy_root=self.old.root)

    def test_reject_modified_test_bytes_even_when_rehashed(self):
        fx = Fixture.make(self.base/"candidate", 100)
        p = fx.pairs[-1]
        lp = Path(p["label_file"])
        lp.write_bytes(lp.read_bytes()+b"\n")
        p["label_sha256"] = sha256(lp)
        fx.write()
        with self.assertRaisesRegex(ValueError, "Frozen holdout"):
            verify_expanded(fx.root, legacy_root=self.old.root)

    def test_duplicate_pcm_header_variant(self):
        fx = Fixture.make(self.base/"candidate", 151)
        p, original = fx.pairs[100], fx.pairs[0]
        wav = Path(p["wav"])
        wav.write_bytes(Path(original["wav"]).read_bytes()+b"trailing-container-bytes")
        r = next(r for r in fx.timed if str(r["id"])==str(p["id"]))
        p["wav_sha256"] = r["sha256"] = sha256(wav)
        fx.write()
        with self.assertRaisesRegex(ValueError, "Duplicate PCM"):
            verify_expanded(fx.root, legacy_root=self.old.root)

    def test_parent_lineage_and_feature_clip_preflight(self):
        old_rows = inventory(self.old.root/"dataset-timing")
        w = self.old.weak[0]
        parent = self.base/"parent.pt"
        meta = dict(provenance=provenance(old_rows), recognition_only={
            "audio":w["sha256"], "group":str(w["group"]), "transcript":w["transcript_sha256"]})
        torch.save(meta,parent)
        fx = Fixture.make(self.base/"candidate", 151)
        rows, _, weak, lineage = verify_expanded(fx.root,parent,legacy_root=self.old.root)
        self.assertEqual(lineage["parent_sha256"],sha256(parent))
        mixed, fg = self.base/"mix", self.base/"fg"
        mixed.mkdir()
        fg.mkdir()
        feature_entries=[]
        for r in [*rows, *weak]:
            if r["split"]=="test":
                continue
            files = [d/(r["sha256"]+".npy") for d in (mixed, fg)]
            for p in files:
                np.save(p,np.zeros((5,encoder.DIM),dtype=np.float16))
            feature_entries.append(dict(id=str(r["id"]),audio=r["sha256"],
                mixed=sha256(files[0]),foreground=sha256(files[1])))
        idx = self.base/"features.json"
        idx.write_text(json.dumps(feature_entries),encoding="utf8")
        def staged_verify(root, given_parent):
            return verify_expanded(root,given_parent,legacy_root=self.old.root)
        with patch("aegisub_ai.lyrics.v4_expanded.verify_expanded",side_effect=staged_verify), \
                patch.object(encoder,"CACHE",mixed), patch.object(foreground,"CACHE",fg), \
                patch.object(v4_train,"CACHE",mixed), patch.object(v4_train,"FOREGROUND",fg):
            report=preflight(fx.root,parent,idx)
            self.assertEqual(report["train_pairs"],151)
            self.assertEqual(report["selected_pairs"],151)
            self.assertEqual(report["transcript_only_clips"],2*len(weak))
            self.assertEqual(report["clip_counts"]["validation"],24)
            self.assertFalse(report["training_started"])
            result, _ = v4_train.collect_expanded(parent,fx.root,idx)
            weak_ids={str(r["id"]) for r in weak}
            self.assertTrue(all(p.y is None for p in result[0]["train"] if p.row in weak_ids))
            self.assertFalse(any(p.row in {str(r["id"]) for r in rows if r["split"]=="test"}
                                 for p in result[0]["train"]+result[0]["validation"]))
            feature_entries[0]["mixed"]="0"*64
            idx.write_text(json.dumps(feature_entries),encoding="utf8")
            with self.assertRaisesRegex(ValueError,"Feature file digest mismatch"):
                verify_feature_index(rows,weak,idx)
        meta["provenance"]["manifest_sha256"]="bad"
        torch.save(meta,parent)
        with self.assertRaisesRegex(ValueError,"provenance differs"):
            verify_expanded(fx.root,parent,legacy_root=self.old.root)

    def test_weak_same_train_group_allowed_not_heldout(self):
        fx=Fixture.make(self.base/"candidate",151)
        weak=fx.weak[-1]
        weak["group"]="g1"
        lp=Path(weak["transcripts"])
        obj=json.loads(lp.read_text(encoding="utf8"))
        obj["group"]="g1"
        lp.write_text(json.dumps(obj)+"\n",encoding="utf8")
        weak["transcript_sha256"]=sha256(lp)
        pair=next(p for p in fx.pairs if p["id"]==weak["id"])
        pair.update(group="g1",label_sha256=sha256(lp))
        fx.write()
        self.assertEqual(len(verify_expanded(fx.root,legacy_root=self.old.root)[2]),len(fx.weak))

    def test_missing_feature_index_entry(self):
        fx = Fixture.make(self.base/"candidate", 100)
        rows, _, weak, _ = verify_expanded(fx.root, legacy_root=self.old.root)
        path = self.base/"feature-index.json"
        path.write_text("[]", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Feature index incomplete"):
            verify_feature_index(rows, weak, path)


if __name__ == "__main__":
    unittest.main()
