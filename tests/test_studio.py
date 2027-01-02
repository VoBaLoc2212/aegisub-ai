"""Same-origin Studio shell, key bootstrap and safe upload labels."""
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from aegisub_ai.backend.api import create_app
from aegisub_ai.backend.studio import install_studio, LOCALE_IDS

KEY="studio-local-test-key-not-production-123456"


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.model=self.root/"timing.pt";self.model.write_bytes(b"fixture")
        self.patcher=patch.dict("aegisub_ai.backend.catalog.BUILTIN_MODELS",
                                 {"timing-default":("timing_v2",self.model)},clear=True)
        self.patcher.start();self.addCleanup(self.patcher.stop)
        self.app=create_app(self.root/"service",KEY,start_worker=False)

    def client(self,host="127.0.0.1"):
        return TestClient(self.app,base_url="http://localhost",client=(host,51000))

    def test_shell_and_assets(self):
        with self.client() as c:
            r=c.get("/",follow_redirects=False)
            self.assertEqual(r.status_code,307)
            self.assertEqual(r.headers["location"],"/studio")
            page=c.get("/studio")
            self.assertEqual(page.status_code,200)
            self.assertIn(KEY,page.text)
            self.assertIn("Auto Subtitle Timing Studio",page.text)
            self.assertIn("frame-ancestors 'none'",page.headers["content-security-policy"])
            self.assertEqual(page.headers["cache-control"],"no-store")
            self.assertLess(page.text.index("feedback_contract.js"),page.text.index("feedback_snapshot.js"))
            self.assertLess(page.text.index("feedback_snapshot.js"),page.text.index("feedback_diff.js"))
            self.assertLess(page.text.index("feedback_diff.js"),page.text.index("feedback_ui.js"))
            self.assertLess(page.text.index("feedback_ui.js"),page.text.index("feedback_drafts.js"))
            self.assertLess(page.text.index("feedback_drafts.js"),page.text.index("studio.js"))
            self.assertLess(page.text.index("history_privacy.js"),page.text.index("studio.js"))
            self.assertLess(page.text.index("review_activity.js"),page.text.index("studio.js"))
            self.assertLess(page.text.index("learning_status.js"),page.text.index("studio.js"))
            for name in ("studio.js","studio.css","i18n.js","feedback_contract.js","feedback_snapshot.js","feedback_diff.js","feedback_ui.js","ass_tracks.js","ass_track_preview.js","personal_profile.js","personal_profile_ui.js","feedback_drafts.js","history_privacy.js","review_activity.js","learning_status.js"):
                asset=c.get("/studio/assets/"+name)
                self.assertEqual(asset.status_code,200)
                self.assertNotIn(KEY,asset.text)
            self.assertEqual(c.get("/studio/assets/index.html").status_code,404)
            self.assertEqual(c.get("/api/v1/jobs").status_code,401)

    def test_local_workspace_receipt_isolated_without_new_files(self):
        pattern = r'<meta name="aegisub-feedback-workspace" content="([^"]*)"'
        before = set(p.name for p in self.app.state.store.root.iterdir())
        with self.client() as c:
            local = re.search(pattern, c.get("/studio").text).group(1)
            self.assertRegex(local, r"^[0-9a-f]{64}$")
            self.assertEqual(re.search(pattern, c.get("/studio").text).group(1), local)
        self.assertEqual(set(p.name for p in self.app.state.store.root.iterdir()), before)
        with self.client("192.0.2.1") as c:
            self.assertEqual(re.search(pattern, c.get("/studio").text).group(1), "")
        other = create_app(self.root/"other-service", KEY, start_worker=False)
        with TestClient(other,base_url="http://localhost",client=("127.0.0.1",51000)) as c:
            self.assertNotEqual(re.search(pattern, c.get("/studio").text).group(1), local)

    def test_exact_locale_assets_are_static_and_do_not_grant_api_access(self):
        # Locale catalogs are public source UI text, never authenticated data.
        # Direct loopback and unauthenticated remote clients receive only the
        # same source bytes; API access still requires its independent key.
        for host in ("127.0.0.1","192.0.2.1"):
            with self.client(host) as c:
                self.assertEqual(len(LOCALE_IDS),35)
                for locale in sorted(LOCALE_IDS):
                    asset=c.get(f"/studio/assets/locales/{locale}.json")
                    self.assertEqual(asset.status_code,200,locale)
                    self.assertTrue(asset.headers["content-type"].startswith("application/json"))
                    self.assertEqual(asset.headers["cache-control"],"no-store")
                    self.assertEqual(asset.headers["cross-origin-resource-policy"],"same-origin")
                    self.assertEqual(asset.headers["x-content-type-options"],"nosniff")
                    self.assertNotIn(KEY,asset.text)
                    self.assertEqual(len(asset.json()),292,locale)
                self.assertEqual(c.get("/api/v1/jobs").status_code,401)
                for name in ("missing.json","zh-cn.json","en.JSON","en.json.bak",
                             "index.html","%2e%2e%2findex.html","nested%2fen.json",
                             "%2e%2e%252findex.html"):
                    self.assertEqual(c.get("/studio/assets/locales/"+name).status_code,404,name)
        with self.client() as c:
            self.assertEqual(c.get("/studio/assets/locales/en.json",
                                   headers={"Host":"evil.example"}).status_code,400)

    def test_locale_allowlist_does_not_serve_extra_files_or_private_paths(self):
        # Isolated source fixture; no actual frontend files are modified.
        directory=self.root/"source";directory.mkdir()
        locales=directory/"locales";locales.mkdir()
        (locales/"en.json").write_text('{"ok":"fixture"}',encoding="utf8")
        (locales/"private.json").write_text(KEY,encoding="utf8")
        (directory/"private.txt").write_text(KEY,encoding="utf8")
        (directory/"index.html").write_text("__STUDIO_API_KEY__",encoding="utf8")
        (locales/"nested").mkdir()
        (locales/"nested"/"en.json").write_text(KEY,encoding="utf8")
        app=FastAPI();install_studio(app,KEY,directory=directory)
        with TestClient(app) as c:
            self.assertEqual(c.get("/studio/assets/locales/en.json").json(),{"ok":"fixture"})
            for url in ("/studio/assets/locales/private.json",
                        "/studio/assets/locales/nested/en.json",
                        "/studio/assets/locales/../private.txt",
                        "/studio/assets/locales/%2e%2e%2fprivate.txt",
                        "/studio/assets/locales/index.html",
                        "/studio/assets/private.txt",
                        "/studio/assets/locales/"):
                r=c.get(url,follow_redirects=False)
                self.assertEqual(r.status_code,404,url)
                self.assertNotIn(KEY,r.text)

    def test_locale_assets_reject_symlinked_file_and_directory(self):
        directory=self.root/"symlink_source";directory.mkdir()
        locales=directory/"locales";locales.mkdir()
        private=self.root/"private.json";private.write_text(KEY,encoding="utf8")
        try:
            (locales/"en.json").symlink_to(private)
        except (OSError,NotImplementedError):
            self.skipTest("symlinks unavailable in this Windows execution context")
        app=FastAPI();install_studio(app,KEY,directory=directory)
        with TestClient(app) as c:
            self.assertEqual(c.get("/studio/assets/locales/en.json").status_code,404)
        # The locales directory itself must not resolve to another directory.
        (locales/"en.json").unlink()
        locales.rmdir()
        external=self.root/"elsewhere";external.mkdir()
        (external/"en.json").write_text(KEY,encoding="utf8")
        try:
            locales.symlink_to(external,target_is_directory=True)
        except (OSError,NotImplementedError):
            self.skipTest("directory symlinks unavailable")
        with TestClient(app) as c:
            self.assertEqual(c.get("/studio/assets/locales/en.json").status_code,404)

    def test_remote_cannot_read_key(self):
        with patch.dict(os.environ,{"AEGISUB_STUDIO_CONTAINER":"0"}):
            with self.client("192.0.2.1") as c:
                self.assertNotIn(KEY,c.get("/studio").text)
        with self.client() as c:
            self.assertEqual(c.get("/studio",headers={"Host":"evil.example"}).status_code,400)

    def test_explicit_container_bootstrap_only_private_bridge(self):
        with patch.dict(os.environ,{"AEGISUB_STUDIO_CONTAINER":"1"}):
            with self.client("172.18.0.1") as c:
                self.assertIn(KEY,c.get("/studio").text)
            with self.client("8.8.8.8") as c:
                self.assertNotIn(KEY,c.get("/studio").text)

    def test_upload_preserves_display_filename_only(self):
        with self.client() as c:
            r=c.post("/api/v1/subtitles/jobs",headers={"X-Aegisub-Key":KEY},
                     files={"media":("example video.mp4",b"video"),
                            "lyrics_file":("lyrics.txt",b"ka|na")},
                     data={"mode":"align_romaji","lyrics_format":"romaji"})
            self.assertEqual(r.status_code,202,r.text)
            job=r.json()
            self.assertEqual(job["params"]["original_filename"],"example video.mp4")
            self.assertEqual(job["params"]["media_file"],"media.mp4")
            self.assertEqual(job["params"]["media_size_bytes"],5)
            self.assertFalse(job["params"]["karaoke"])
            self.assertNotIn("ka|na",r.text)
            path=self.app.state.store.directory(job["id"])
            self.assertEqual((path/"inputs"/"media.mp4").read_bytes(),b"video")
            self.assertEqual((path/"inputs"/"lyrics.txt").read_text(),"ka|na")
            self.assertFalse((path/"inputs"/"example video.mp4").exists())


if __name__=="__main__":
    unittest.main()
