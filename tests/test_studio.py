"""Same-origin Studio shell, key bootstrap and safe upload labels."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from aegisub_ai.backend.api import create_app

KEY="studio-local-test-key-not-production-123456"


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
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
            for name in ("studio.js","studio.css"):
                asset=c.get("/studio/assets/"+name)
                self.assertEqual(asset.status_code,200)
                self.assertNotIn(KEY,asset.text)
            self.assertEqual(c.get("/studio/assets/index.html").status_code,404)
            self.assertEqual(c.get("/api/v1/jobs").status_code,401)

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
