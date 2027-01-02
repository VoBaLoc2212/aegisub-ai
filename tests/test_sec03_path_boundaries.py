"""SEC03: portable path boundaries using only disposable synthetic files."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from aegisub_ai.backend.api import create_app
from aegisub_ai.backend.catalog import dataset_path, model_path
from aegisub_ai.backend.path_boundary import PathBoundaryError, component, owned_path
from aegisub_ai.backend.store import Store, atomic_json
from aegisub_ai.backend.studio import install_studio
from aegisub_ai.backend.worker import execute

KEY = "synthetic-sec03-backend-fixture-key"
HEADERS = {"X-Aegisub-Key": KEY}


def fake_reparse(target):
    """Exercise a Windows reparse attribute even where creation is denied."""
    original = Path.lstat
    def guarded(path):
        info = original(path)
        if path == target:
            return SimpleNamespace(st_mode=info.st_mode, st_nlink=info.st_nlink,
                                   st_file_attributes=0x400)
        return info
    return patch.object(Path, "lstat", guarded)


class PathBoundaryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_portable_path_components(self):
        for item in ("", ".", "..", "../x", "..\\x", "a/b", "a\\b",
                     "/tmp/escape", "C:\\escape", "C:relative", "\\\\server\\share",
                     "x:stream", "a\x00b", "a\x1fb", "x.", "x ", "CON", "NUL.txt",
                     "COM1.json", "LPT9", "a?b"):
            with self.subTest(item=repr(item)), self.assertRaises(PathBoundaryError):
                component(item)
        self.assertEqual(component("karaoke-kf.ass"), "karaoke-kf.ass")
        self.assertEqual(component("日本語.txt"), "日本語.txt")
        target = self.root / "good.txt"
        target.write_bytes(b"fixture")
        self.assertEqual(owned_path(self.root, "good.txt", kind="file"), target)
        with self.assertRaises(OSError):
            owned_path(self.root, "GOOD.TXT", kind="file")
        with self.assertRaises(PathBoundaryError):
            owned_path(self.root, "good.txt", "nested", missing_ok=True)
        with self.assertRaises(PathBoundaryError):
            owned_path(self.root, "..", "outside")

    def test_existing_reparse_and_missing_write_parent(self):
        folder = self.root / "dir"
        folder.mkdir()
        with fake_reparse(folder):
            with self.assertRaises(PathBoundaryError):
                owned_path(self.root, "dir", "new.txt", kind="file", missing_ok=True)
        self.assertFalse((folder / "new.txt").exists())

    def test_configured_root_and_job_ids(self):
        store = Store(self.root / "service")
        job, directory = store.allocate()
        self.assertEqual(store.directory(job), directory)
        for item in (job.upper(), "../other", "C:other", "a" * 31, "a" * 33, ""):
            with self.subTest(item=item), self.assertRaises(KeyError):
                store.directory(item)
        with fake_reparse(directory):
            with self.assertRaises(PathBoundaryError):
                store.job_path(job, "config.json", kind="file", missing_ok=True)
        with fake_reparse(store.jobs):
            with self.assertRaises(PathBoundaryError):
                store.directory(job)
        self.assertIsNone(store.get("../other"))

    def test_catalog_configured_external_to_service_and_forbidden_arbitrary_path(self):
        service = Store(self.root / "service")
        configured = self.root / "authorized"
        configured.mkdir()
        (configured / "manifest.json").write_text("[]", encoding="utf8")
        model = self.root / "configured.pt"
        model.write_bytes(b"synthetic")
        with patch.dict("aegisub_ai.backend.catalog.BUILTIN_MODELS",
                        {"fixture": ("timing_v2", model)}, clear=True), patch.dict(
                "aegisub_ai.backend.catalog.BUILTIN_DATASETS", {"fixture": configured}, clear=True):
            self.assertEqual(model_path(service, "fixture"), ("timing_v2", model))
            self.assertEqual(dataset_path(service, "fixture"), configured)
            for name in (str(model), str(configured), "../authorized", "C:authorized"):
                with self.subTest(name=name), self.assertRaises(KeyError):
                    model_path(service, name)
                with self.assertRaises(KeyError):
                    dataset_path(service, name)
            with fake_reparse(configured / "manifest.json"):
                with self.assertRaises(KeyError):
                    dataset_path(service, "fixture")
            with fake_reparse(model):
                with self.assertRaises(KeyError):
                    model_path(service, "fixture")

    @unittest.skipUnless(os.name == "nt", "Windows spelling alias regression")
    def test_catalog_registered_root_with_alternate_ancestor_spelling(self):
        # Hosted Windows TEMP can be reported using a different physical
        # spelling (including 8.3 aliases). Register only its resolved root,
        # just as production PROJECT is resolved before building the maps.
        configured = self.root / "Sec03-Configured"
        configured.mkdir()
        manifest = configured / "manifest.json"
        manifest.write_text("[]", encoding="utf8")
        model = configured / "fixture.pt"
        model.write_bytes(b"synthetic")
        alternate = configured.with_name(configured.name.upper())
        self.assertTrue(alternate.is_dir())
        self.assertNotEqual(str(alternate.resolve()), str(alternate))
        service = Store(self.root / "service")
        with patch.dict("aegisub_ai.backend.catalog.BUILTIN_MODELS",
                        {"fixture": ("timing_v2", alternate / "fixture.pt")}, clear=True), patch.dict(
                "aegisub_ai.backend.catalog.BUILTIN_DATASETS", {"fixture": alternate}, clear=True):
            with self.assertRaises(KeyError):
                model_path(service, "fixture")
            with self.assertRaises(KeyError):
                dataset_path(service, "fixture")
        trusted_root = alternate.resolve()
        with patch.dict("aegisub_ai.backend.catalog.BUILTIN_MODELS",
                        {"fixture": ("timing_v2", trusted_root / "fixture.pt")}, clear=True), patch.dict(
                "aegisub_ai.backend.catalog.BUILTIN_DATASETS", {"fixture": trusted_root}, clear=True):
            self.assertEqual(model_path(service, "fixture"), ("timing_v2", model))
            self.assertEqual(dataset_path(service, "fixture"), configured)
            with fake_reparse(configured):
                with self.assertRaises(KeyError):
                    model_path(service, "fixture")
                with self.assertRaises(KeyError):
                    dataset_path(service, "fixture")

    def test_configured_hardlink_inventory_remains_readable(self):
        store = Store(self.root / "service")
        configured = self.root / "authorized"
        configured.mkdir()
        manifest = configured / "manifest.json"
        manifest.write_text("[]", encoding="utf8")
        model = self.root / "configured.pt"
        model.write_bytes(b"synthetic")
        try:
            os.link(manifest, self.root / "manifest-link.json")
            os.link(model, self.root / "model-link.pt")
        except OSError:
            self.skipTest("Hardlinks unavailable on this host")
        with patch.dict("aegisub_ai.backend.catalog.BUILTIN_MODELS",
                        {"fixture": ("timing_v2", model)}, clear=True), patch.dict(
                "aegisub_ai.backend.catalog.BUILTIN_DATASETS", {"fixture": configured}, clear=True):
            self.assertEqual(dataset_path(store, "fixture"), configured)
            self.assertEqual(model_path(store, "fixture"), ("timing_v2", model))

    def test_worker_cannot_initialize_foreign_queue_or_use_mismatched_config(self):
        foreign = self.root / "foreign"
        folder = foreign / "jobs" / ("a" * 32)
        folder.mkdir(parents=True)
        with self.assertRaises(FileNotFoundError):
            execute(folder)
        self.assertFalse((foreign / "jobs.sqlite3").exists())
        store = Store(self.root / "service")
        job, directory = store.allocate()
        store.enqueue(job, "retry_check", {})
        store.claim()
        atomic_json(directory / "config.json", {"id": job, "kind": "subtitles", "params": {}})
        with self.assertRaises(ValueError):
            execute(directory)
        self.assertFalse((directory / "progress.json").exists())

    def test_atomic_json_does_not_overwrite_existing_tmp_alias(self):
        marker = self.root / "marker"
        marker.write_text("keep", encoding="utf8")
        target = self.root / "result.json"
        alias = target.with_suffix(".json.tmp")
        try:
            os.link(marker, alias)
        except OSError:
            self.skipTest("Hardlinks unavailable on this host")
        atomic_json(target, {"ok": True})
        self.assertEqual(json.loads(target.read_text("utf8")), {"ok": True})
        self.assertEqual(marker.read_text("utf8"), "keep")
        self.assertEqual(alias.read_text("utf8"), "keep")


class PathBoundaryApiTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        app = create_app(self.root / "service", KEY, start_worker=False)
        self.store = app.state.store
        self.client = TestClient(app, base_url="http://localhost", headers=HEADERS)
        self.addCleanup(self.client.close)

    def seed(self, label):
        job, directory = self.store.allocate()
        self.store.enqueue(job, "subtitles", {})
        self.store.claim()
        (directory/"artifacts"/"safe.txt").write_text(label, encoding="utf8")
        (directory/"worker.log").write_text(label, encoding="utf8")
        atomic_json(directory/"artifacts"/"result.json", {"lines": []})
        atomic_json(directory/"result_manifest.json", {"artifacts": [
            {"name": "safe.txt", "media_type": "text/plain", "size_bytes": len(label)},
            {"name": "result.json", "media_type": "application/json", "size_bytes": 9}]})
        self.store.finish(job, "succeeded")
        return job, directory

    def request(self, job, suffix):
        return self.client.get(f"/api/v1/jobs/{job}/{suffix}")

    def test_valid_manifest_leaf_and_invalid_path_rejected(self):
        job, folder = self.seed("synthetic")
        self.assertEqual(self.request(job, "artifacts/safe.txt").text, "synthetic")
        self.assertEqual(self.request(job, "log").text, "synthetic")
        # Manifest membership alone must not authorize an unsafe spelling.
        atomic_json(folder/"result_manifest.json", {"artifacts": [
            {"name": "safe.txt", "media_type": "text/plain"},
            {"name": "safe.txt:stream", "media_type": "text/plain"},
            {"name": "..", "media_type": "text/plain"},
            {"name": "C:config.json", "media_type": "text/plain"}]})
        for leaf in ("config.json", "SAFE.TXT", "safe.txt:stream", "C:config.json",
                     "%2e%2e%2fconfig.json", "..%5cconfig.json", "%2fconfig.json"):
            self.assertEqual(self.request(job, f"artifacts/{leaf}").status_code, 404, leaf)

    def test_reparse_job_directory_and_leaf_read_denied(self):
        job, folder = self.seed("fixture")
        with fake_reparse(folder/"artifacts"):
            self.assertEqual(self.request(job, "artifacts/safe.txt").status_code, 404)
            self.assertEqual(self.request(job, "render").status_code, 409)
        with fake_reparse(folder/"worker.log"):
            self.assertEqual(self.request(job, "log").status_code, 404)
        with fake_reparse(folder/"result_manifest.json"):
            self.assertIsNone(self.client.get(f"/api/v1/jobs/{job}").json()["result"])
            self.assertEqual(self.request(job, "artifacts").status_code, 409)

    def test_cross_job_hardlink_is_not_read_or_written(self):
        first, a = self.seed("first")
        second, b = self.seed("second")
        a_file = a/"artifacts"/"safe.txt"
        b_file = b/"artifacts"/"safe.txt"
        a_file.unlink()
        try:
            os.link(b_file, a_file)
        except OSError:
            self.skipTest("Hardlinks unavailable on this host")
        try:
            response = self.request(first, "artifacts/safe.txt")
            self.assertEqual(response.status_code, 404)
            self.assertNotIn("second", response.text)
            with self.assertRaises(PathBoundaryError):
                self.store.job_path(first, "artifacts", "safe.txt", kind="file")
        finally:
            a_file.unlink()
        self.assertEqual(self.request(second, "artifacts/safe.txt").text, "second")
        (a/"worker.log").unlink()
        os.link(b/"worker.log", a/"worker.log")
        try:
            self.assertEqual(self.request(first, "log").status_code, 404)
        finally:
            (a/"worker.log").unlink()
        self.assertEqual(self.request(second, "log").text, "second")

    def test_redirected_jobs_root_blocks_upload_without_write(self):
        with fake_reparse(self.store.jobs):
            response = self.client.post("/api/v1/subtitles/jobs",
                                       files={"media": ("fixture.wav", b"synthetic")},
                                       data={"mode": "multilingual"})
            self.assertEqual(response.status_code, 409)
        self.assertEqual(self.store.list(), [])
        self.assertEqual(list(self.store.jobs.iterdir()), [])

    def test_cross_job_symlink_artifact_directory_is_not_followed(self):
        first, a = self.seed("first")
        second, b = self.seed("second")
        old = a/"old-artifacts"
        (a/"artifacts").rename(old)
        try:
            (a/"artifacts").symlink_to(b/"artifacts", target_is_directory=True)
        except (OSError, NotImplementedError):
            old.rename(a/"artifacts")
            self.skipTest("Directory symlinks unavailable on this host")
        try:
            self.assertEqual(self.request(first, "artifacts/safe.txt").status_code, 404)
            self.assertEqual(self.request(first, "render").status_code, 409)
            self.assertEqual(self.request(second, "artifacts/safe.txt").text, "second")
        finally:
            (a/"artifacts").unlink()
            old.rename(a/"artifacts")

    def test_catalog_job_manifest_model_links_rejected(self):
        dataset, d = self.store.allocate()
        self.store.enqueue(dataset, "prepare_dataset", {})
        self.store.claim()
        (d/"dataset").mkdir()
        (d/"dataset"/"manifest.json").write_text("[]", encoding="utf8")
        self.store.finish(dataset, "succeeded")
        model, m = self.store.allocate()
        self.store.enqueue(model, "train", {"kind": "timing_v2"})
        self.store.claim()
        (m/"artifacts"/"model.pt").write_bytes(b"fixture")
        self.store.finish(model, "succeeded")
        self.assertEqual(dataset_path(self.store, dataset), d/"dataset")
        self.assertEqual(model_path(self.store, model), ("timing_v2", m/"artifacts"/"model.pt"))
        with fake_reparse(d/"dataset"):
            with self.assertRaises(KeyError):
                dataset_path(self.store, dataset)
            self.assertEqual(self.client.get(f"/api/v1/datasets/{dataset}").status_code, 422)
        with fake_reparse(m/"artifacts"/"model.pt"):
            with self.assertRaises(KeyError):
                model_path(self.store, model)

    def test_studio_index_and_allowlist_path_boundaries(self):
        frontend = self.root/"frontend"
        frontend.mkdir()
        (frontend/"index.html").write_text("synthetic", encoding="utf8")
        (frontend/"studio.js").write_text("fixture", encoding="utf8")
        app = FastAPI()
        install_studio(app, KEY, directory=frontend)
        with TestClient(app) as client:
            self.assertEqual(client.get("/studio").status_code, 200)
            self.assertEqual(client.get("/studio/assets/studio.js").status_code, 200)
            with fake_reparse(frontend/"index.html"):
                self.assertEqual(client.get("/studio").status_code, 404)
            with fake_reparse(frontend/"studio.js"):
                self.assertEqual(client.get("/studio/assets/studio.js").status_code, 404)


if __name__ == "__main__":
    unittest.main()
