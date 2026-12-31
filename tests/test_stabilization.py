"""Regression cases for the six findings at 946cefd."""
import hashlib
import importlib.util
import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

from aegisub_ai.backend.api import create_app
from aegisub_ai.backend.manager import Manager
from aegisub_ai.backend.store import Store
from aegisub_ai.backend.worker import generate_subtitles, normalize_lyrics
from aegisub_ai.checkpoints import candidate_path, check_source, provenance, validate_candidate
from aegisub_ai.v2.features import EXPANDED, MODEL, inventory
from aegisub_ai.v2.review import TIMING_DRIFT, UNCERTAIN_READING, LOW_ASR
from aegisub_ai.v2.automatic import automatic_project
from test_auto import scores, segment

TORCH = importlib.util.find_spec("torch") is not None


def fixture(root):
    """Synthetic features/labels only, with three isolated groups."""
    manifest = []
    for index, split in enumerate(("train", "validation", "test"), start=1):
        p = root / f"{index}.wav"
        p.write_bytes(bytes([index]))
        label = {"song_id": index, "split": split, "group": str(index),
                 "start_cs": 20, "end_cs": 120,
                 "units": [{"start_cs": 20, "end_cs": 70, "kind": "text", "label": "ka"},
                           {"start_cs": 70, "end_cs": 120, "kind": "text", "label": "na"}]}
        p.with_suffix(".labels.jsonl").write_text(json.dumps(label)+"\n", encoding="utf-8")
        manifest.append({"id": index, "group": str(index), "split": split, "wav": p.name,
                         "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "audio_seconds": 12})
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return manifest


class CheckpointTests(unittest.TestCase):
    def test_protect_production_and_existing_candidate(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "candidate.pt"
            p.write_bytes(b"original")
            with self.assertRaises(FileExistsError):
                validate_candidate(p)
            self.assertEqual(p.read_bytes(), b"original")
            with self.assertRaises(ValueError):
                validate_candidate(MODEL)
            self.assertNotEqual(candidate_path(), candidate_path())

    @unittest.skipUnless(TORCH, "requires v2")
    def test_cli_defaults_are_candidate_and_expanded(self):
        from aegisub_ai.v2.__main__ import main
        with patch("sys.argv", ["v2", "train"]), patch("aegisub_ai.v2.network.train") as call:
            main()
            self.assertEqual(call.call_args.args[:2], (EXPANDED, None))
        from aegisub_ai.v2.network import train
        with patch("aegisub_ai.v2.network.prepare") as prepare:
            with self.assertRaises(ValueError):
                train(output=MODEL)
            prepare.assert_not_called()

    def test_split_and_label_fingerprints(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            manifest = fixture(root)
            rows = inventory(root)
            original = provenance(rows)
            check_source({"provenance": original}, rows, original)
            # Same union of train/validation audio, but swapped partitions.
            swapped = [dict(r, split={"train":"validation","validation":"train"}.get(r["split"],r["split"])) for r in rows]
            with self.assertRaisesRegex(ValueError, "provenance differs"):
                check_source({"provenance": original}, swapped, provenance(swapped))
            labels = root / "1.labels.jsonl"
            content = labels.read_bytes()
            labels.write_bytes(content+b"\n")
            with self.assertRaisesRegex(ValueError, "provenance differs"):
                check_source({"provenance": original}, rows, provenance(rows))
            labels.write_bytes(content)
            # Even a changed manifest with otherwise equal labels/partitions is rejected.
            (root/"manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            changed = inventory(root)
            with self.assertRaisesRegex(ValueError, "provenance differs"):
                check_source({"provenance": original}, changed, provenance(changed))

    def test_legacy_requires_explicit_matching_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            manifest = fixture(root)
            rows = inventory(root)
            snapshot = provenance(rows)
            meta = {"manifest": snapshot["manifest_sha256"],
                    "used": [r["sha256"] for r in rows if r["split"]!="test"],
                    "groups": [str(r["group"]) for r in rows if r["split"]!="test"]}
            with self.assertRaisesRegex(ValueError, "Legacy checkpoint"):
                check_source(meta, rows, snapshot)
            check_source(meta, rows, snapshot, allow_legacy=True)
            manifest[0]["split"], manifest[1]["split"] = manifest[1]["split"], manifest[0]["split"]
            (root/"manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            swapped = inventory(root)
            with self.assertRaisesRegex(ValueError, "no matching original manifest"):
                check_source(meta, swapped, provenance(swapped), allow_legacy=True)
            with self.assertRaises(ValueError):
                check_source({**meta, "manifest": None}, rows, snapshot, allow_legacy=True)

    @unittest.skipUnless(TORCH, "requires v2")
    def test_training_candidate_and_strict_weight_continuation(self):
        import torch
        from aegisub_ai.v2.network import fit
        from aegisub_ai.v2.features import WIDTH
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            fixture(root)
            rows = inventory(root)
            rng = np.random.default_rng(17)
            for r in rows:
                r["cache"] = root/f"{r['id']}.npy"
                np.save(r["cache"], rng.normal(size=(600,WIDTH)).astype("float16"))
            out = root/"first.pt"
            fit(rows, out, 1, 73)
            original = out.read_bytes()
            meta = torch.load(out, weights_only=True, map_location="cpu")
            self.assertEqual(meta["provenance"], provenance(rows))
            second = root/"second.pt"
            fit(rows, second, 1, 73, source=out)
            self.assertEqual(out.read_bytes(), original)
            self.assertEqual(torch.load(second, weights_only=True)["parent_epoch"], 1)
            with self.assertRaises(FileExistsError):
                fit(rows, out, 1, 73)
            p = root/"1.labels.jsonl"
            p.write_bytes(p.read_bytes()+b"\n")
            with self.assertRaisesRegex(ValueError, "provenance differs"):
                fit(rows, root/"rejected.pt", 1, 73, source=out)
            self.assertFalse((root/"rejected.pt").exists())

    @unittest.skipUnless(TORCH, "requires v2")
    def test_ctc_rejects_changed_split_before_feature_loading(self):
        import torch
        from aegisub_ai.lyrics.sequence_train import train, SequenceRecognizer, VERSION
        from aegisub_ai.lyrics.encoder import REVISION
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            manifest = fixture(root)
            rows = inventory(root)
            source = root/"source.pt"
            torch.save({"version": VERSION, "base": REVISION, "state": SequenceRecognizer(3).state_dict(),
                        "epoch": 1, "vocab": ["<other>", "ka", "na"],
                        "provenance": provenance(rows)}, source)
            manifest[0]["split"], manifest[1]["split"] = manifest[1]["split"], manifest[0]["split"]
            (root/"manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with patch("aegisub_ai.lyrics.sequence_train.np.load") as load:
                with self.assertRaisesRegex(ValueError, "provenance differs"):
                    train(1, root=root, source=source, dest=root/"new.pt", device="cpu")
                load.assert_not_called()
            self.assertFalse((root/"new.pt").exists())

    @unittest.skipUnless(TORCH, "requires v2")
    def test_ctc_writes_provenance_and_preserves_source(self):
        import torch
        from aegisub_ai.lyrics.sequence_train import train, SequenceRecognizer, VERSION
        from aegisub_ai.lyrics.encoder import REVISION, cache_path
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            fixture(root)
            rows = inventory(root)
            snapshot = provenance(rows)
            for r in rows:
                np.save(cache_path(r,root), np.zeros((600,768),dtype="float16"))
            source=root/"source.pt"
            torch.save({"version":VERSION,"base":REVISION,"state":SequenceRecognizer(3).state_dict(),
                        "epoch":1,"vocab":["<other>","ka","na"],"provenance":snapshot},source)
            digest=hashlib.sha256(source.read_bytes()).hexdigest()
            dest=root/"next.pt"
            train(1,root=root,source=source,dest=dest,cache_dir=root,device="cpu")
            meta=torch.load(dest,map_location="cpu",weights_only=True)
            self.assertEqual(meta["provenance"],snapshot)
            self.assertEqual(meta["parent_epoch"],1)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),digest)
            self.assertFalse(meta["legacy_label_provenance_unverified"])

    @unittest.skipUnless(TORCH, "requires v2")
    def test_acoustic_candidate_contains_exact_provenance(self):
        import torch
        from aegisub_ai.lyrics.train import train
        from aegisub_ai.lyrics.model import Recognizer
        from aegisub_ai.lyrics.encoder import cache_path
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            fixture(root)
            rows = inventory(root)
            for r in rows:
                np.save(cache_path(r,root), np.zeros((600,768),dtype="float16"))
            out = root/"acoustic.pt"
            # Offline test: use randomly initialized encoder weights only.
            with patch.object(Recognizer,"initialize",lambda self:self):
                train(1,root=root,dest=out,cache_dir=root,device="cpu")
            meta=torch.load(out,map_location="cpu",weights_only=True)
            self.assertEqual(meta["provenance"],provenance(rows))
            self.assertEqual(meta["manifest"],meta["provenance"]["manifest_sha256"])

    @unittest.skipUnless(TORCH and importlib.util.find_spec("safetensors"), "requires v2 safetensors")
    def test_encoder_safetensors_load_without_network(self):
        import torch
        from safetensors.torch import save_file
        from aegisub_ai.lyrics.encoder import pretrained
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/"test.safetensors")
            module=torch.nn.Linear(2,2)
            weights={"weight":torch.ones(2,2),"bias":torch.zeros(2)}
            save_file({"model.encoder.synthetic."+k:v for k,v in weights.items()},path)
            with patch("huggingface_hub.hf_hub_download",return_value=path):
                pretrained(module,"synthetic.")
            self.assertTrue(torch.equal(module.weight,weights["weight"]))

    def test_dependency_is_declared(self):
        requirements = (Path(__file__).resolve().parents[1]/"requirements-v2.txt").read_text()
        self.assertIn("safetensors", requirements)


class ReviewTests(unittest.TestCase):
    @unittest.skipUnless(TORCH, "requires v2")
    def test_ctc_retains_drift_after_realign(self):
        from aegisub_ai.lyrics.refine import refine_result
        z = scores()
        segs = [segment("\u3042\u3044\u3046\u3048\u304a", 1.44, 2.4)]
        original = automatic_project(z, segs, 1200)
        first = original["lines"][0]
        self.assertIn(TIMING_DRIFT, first["review_reasons"])
        self.assertTrue(first["review"])
        e = {"units":["a","i","u","e","ka"],"delta":0.3,"prob":0.6,"edit":0.2,"ratio":1.0,"flag":True}
        with patch("aegisub_ai.lyrics.refine.evidence", return_value=e):
            new = refine_result(original, z, segs, None, None, ["a"], "kf")
        line = new["lines"][0]
        self.assertTrue(line["review"])
        self.assertIn(TIMING_DRIFT, line["review_reasons"])
        self.assertIn("CHECK", new["ass"])

    def test_backend_uncertain_japanese_reading_preserved_in_artifacts(self):
        from aegisub_ai.v2.align import project
        z = scores()
        with tempfile.TemporaryDirectory() as d:
            store = Store(Path(d))
            _, job = store.allocate()
            timing = job/"fake.pt"
            timing.write_bytes(b"model")
            (job/"inputs"/"lyrics.txt").write_text("hello\n\u3042", encoding="utf-8")
            result = project(z, [["hello"],["a"]], 1200, "off")
            for line in result["lines"]:
                line["review"] = False
                line["review_reasons"] = []
            params = {"media_file":"media.wav","mode":"align_romaji","tag":"off","karaoke":False,
                      "timing_model":"timing-default","track":0,"lyrics_format":"japanese"}
            with patch("aegisub_ai.backend.worker.model_path", return_value=({},timing)), patch("aegisub_ai.v2.align.run",return_value=result):
                generate_subtitles(job,params,store)
            lines = json.loads((job/"artifacts"/"result.json").read_text(encoding="utf-8"))["lines"]
            self.assertEqual(lines[0]["review_reasons"], [UNCERTAIN_READING])
            self.assertTrue(lines[0]["review"])
            self.assertFalse(lines[1]["review"])
            self.assertIn("CHECK",(job/"artifacts"/"subtitles.ass").read_text(encoding="utf-8-sig"))
            self.assertEqual(normalize_lyrics("\nhello\n\u3042","japanese",return_review=True)[1],[True,False])


class WorkerRecoveryTests(unittest.TestCase):
    def test_claim_lock_retries_and_health_recovers(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            store = Store(root)
            manager = Manager(store, command=lambda p: [sys.executable, "-c",
                "import pathlib,sys; (pathlib.Path(sys.argv[1])/'result_manifest.json').write_text('{}')", str(p)])
            app = create_app(root,"test-key-long-enough-123456789",manager=manager)
            # API constructed its own Store; both point to same database.
            original = store.claim
            release = threading.Event()
            def claim():
                if not release.is_set():
                    raise sqlite3.OperationalError("database is locked")
                return original()
            with patch.object(store,"claim",side_effect=claim), TestClient(app,base_url="http://localhost") as client:
                deadline = time.monotonic()+5
                while manager.last_error is None and time.monotonic()<deadline:
                    time.sleep(.02)
                self.assertEqual(client.get("/health").status_code,503)
                self.assertEqual(client.get("/ready").status_code,503)
                self.assertTrue(manager.thread.is_alive())
                jid,_ = store.allocate()
                store.enqueue(jid,"train",{})
                release.set()
                deadline = time.monotonic()+10
                while store.get(jid)["status"]!="succeeded" and time.monotonic()<deadline:
                    time.sleep(.05)
                self.assertEqual(store.get(jid)["status"],"succeeded")
                self.assertEqual(client.get("/ready").status_code,200)
                self.assertEqual(client.get("/health").status_code,200)

    def test_dead_worker_is_not_healthy(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            store = Store(root)
            manager = Manager(store)
            app = create_app(root,"test-key-long-enough-123456789",manager=manager)
            with patch.object(store,"claim",side_effect=RuntimeError("unexpected")), TestClient(app,base_url="http://localhost") as client:
                manager.thread.join(3)
                self.assertFalse(manager.thread.is_alive())
                self.assertEqual(client.get("/health").status_code,503)
                self.assertEqual(client.get("/ready").status_code,503)


if __name__ == "__main__":
    unittest.main()
