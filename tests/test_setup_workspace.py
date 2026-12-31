"""Offline unit tests for fresh-clone setup, immutable bundles and host safety."""
import hashlib
import json
import tempfile
import unittest
import urllib.request
import zipfile
from pathlib import Path
from unittest.mock import patch

from aegisub_ai.setup_workspace import (
    SafeRedirect, inside, install_models, model_status, setup_env,
    sha, valid, validate_lock, whisper_status, ROOT,
)


def info(data):
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.lock = {"release": {"tag": "models-v1.0.0"},
                     "models": {"a.pt": info(b"weights"), "b.json": info(b"profile")}}

    def bundle(self, *, wrong=False, extra=False):
        path = self.root / "bundle.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("manifest.json", json.dumps({"version":"models-v1.0.0","files":self.lock["models"]}))
            archive.writestr("models/a.pt", b"changed" if wrong else b"weights")
            archive.writestr("models/b.json", b"profile")
            if extra:
                archive.writestr("../escape.txt", b"unexpected")
        self.lock["release"].update(info(path.read_bytes()))
        return path

    def test_checked_in_lock_valid(self):
        lock=json.loads((ROOT/"setup-assets.json").read_text())
        validate_lock(lock)
        self.assertEqual(len(lock["models"]),9)
        self.assertEqual(len(lock["whisper"]),3)
        lock["release"]["repo"]="other/public"
        with self.assertRaises(ValueError):
            validate_lock(lock)

    def test_bundle_install_and_idempotent(self):
        path=self.bundle()
        self.assertEqual(len(model_status(self.root,self.lock)),2)
        install_models(self.root,self.lock,path)
        self.assertEqual(model_status(self.root,self.lock),[])
        self.assertEqual((self.root/"models/a.pt").read_bytes(),b"weights")
        install_models(self.root,self.lock,path)
        (self.root/"models/a.pt").write_bytes(b"local replacement")
        with self.assertRaises(ValueError):
            install_models(self.root,self.lock,path)
        self.assertEqual((self.root/"models/a.pt").read_bytes(),b"local replacement")

    def test_bundle_rejects_bad_entry_or_escape_before_any_install(self):
        for opts in ({"wrong":True},{"extra":True}):
            with self.subTest(opts=opts),self.assertRaises(ValueError):
                install_models(self.root,self.lock,self.bundle(**opts))
            self.assertFalse((self.root/"models/a.pt").exists())
        self.assertFalse((self.root/"escape.txt").exists())

    def test_bundle_sha_rejects_modified_archive(self):
        path=self.bundle()
        path.write_bytes(path.read_bytes()+b"tamper")
        with self.assertRaises(ValueError):
            install_models(self.root,self.lock,path)

    def test_paths_and_env_are_local(self):
        with self.assertRaises(ValueError):inside(self.root,"../outside")
        env=setup_env(self.root,offline=True)
        self.assertEqual(env["HF_HUB_OFFLINE"],"1")
        for var in ("TEMP","TMP","PIP_CACHE_DIR","HF_HOME","HF_XET_CACHE","TORCH_HOME","PYTHONPYCACHEPREFIX"):
            self.assertTrue(Path(env[var]).resolve().is_relative_to(self.root))

    def test_whisper_pinned_ref_and_corruption(self):
        lock={"whisper":[{"repo":"Systran/faster-whisper-base","revision":"a"*40,
                            "files":{"config.json":info(b"config")}}]}
        cache=self.root/"outputs/workspace-cache/huggingface/hub/models--Systran--faster-whisper-base"
        self.assertEqual(len(whisper_status(self.root,lock)),1)
        path=cache/"snapshots"/("a"*40)/"config.json"
        path.parent.mkdir(parents=True);path.write_bytes(b"config")
        self.assertEqual(len(whisper_status(self.root,lock)),1)
        self.assertEqual(whisper_status(self.root,lock,fix_refs=True),[])
        self.assertEqual((cache/"refs/main").read_text(),"a"*40)
        (cache/"refs/main").write_text("b"*40)
        with self.assertRaises(ValueError):whisper_status(self.root,lock,fix_refs=True)

    def test_cross_host_redirect_strips_private_token(self):
        redirect=SafeRedirect()
        request=urllib.request.Request("https://api.github.com/repos/a/b/releases/assets/1",headers={"Authorization":"Bearer test"})
        new=redirect.redirect_request(request,None,302,"",{},"https://release-assets.githubusercontent.com/example")
        self.assertFalse(new.has_header("Authorization"))
        with self.assertRaises(ValueError):
            redirect.redirect_request(request,None,302,"",{},"https://example.com/exfiltrate")


if __name__=="__main__":
    unittest.main()
