import importlib.util
import json
import sys
import time
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from aegisub_ai.backend.api import create_app
from aegisub_ai.backend.dataset_upload import safe_relative, unpack_dataset
from aegisub_ai.backend.manager import Manager, WorkerLock, COMPUTE_LOCK
from aegisub_ai.backend.store import Store
from aegisub_ai.backend.worker import normalize_lyrics

KEY = "test-key-012345678901234567890123456"
HEADERS = {"X-Aegisub-Key": KEY}


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.model = self.root / "timing.pt"
        self.model.write_bytes(b"test")
        self.lyrics_model = self.root / "lyrics.pt"
        self.lyrics_model.write_bytes(b"test")
        self.data = self.root / "dataset"
        self.data.mkdir()
        (self.data / "manifest.json").write_text(
            json.dumps([{"split": "train", "audio_seconds": 12}, {"split": "validation", "audio_seconds": 11}]),
            encoding="utf-8",
        )
        self.patch_models = patch.dict("aegisub_ai.backend.catalog.BUILTIN_MODELS", {
            "timing-default": ("timing_v2", self.model),
            "lyrics-default": ("lyrics_ctc", self.lyrics_model),
        }, clear=True)
        self.patch_data = patch.dict("aegisub_ai.backend.catalog.BUILTIN_DATASETS",
                                     {"expanded": self.data}, clear=True)
        self.patch_models.start()
        self.patch_data.start()
        self.app = create_app(self.root / "service", KEY, start_worker=False)
        self.client = TestClient(self.app, base_url="http://localhost")

    def tearDown(self):
        self.client.close()
        self.patch_data.stop()
        self.patch_models.stop()
        self.temp.cleanup()

    def test_auth_and_health(self):
        self.assertEqual(self.client.get("/health").json()["status"], "ok")
        self.assertEqual(self.client.get("/api/v1/jobs").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/jobs", headers=HEADERS).status_code, 200)
        self.assertEqual(self.client.get("/health", headers={"Host": "evil.example"}).status_code, 400)
        self.assertIn("securitySchemes", self.client.get("/openapi.json").json()["components"])

    def test_karaoke_input_and_cancel(self):
        r = self.client.post("/api/v1/karaoke/jobs", headers=HEADERS,
            files={"media": ("song.wav", b"media"), "lyrics_file": ("words.txt", "ka|na".encode())},
            data={"tag":"kf"})
        self.assertEqual(r.status_code, 202, r.text)
        job = r.json()
        self.assertEqual(job["params"]["mode"], "align_romaji")
        self.assertEqual(job["status"], "queued")
        path = self.app.state.store.directory(job["id"])
        self.assertEqual((path / "inputs" / "lyrics.txt").read_text("utf-8"), "ka|na")
        self.assertNotIn("ka|na", r.text)
        self.assertEqual(self.client.post(f"/api/v1/jobs/{job['id']}/cancel", headers=HEADERS).json()["status"], "cancelled")
        self.assertEqual(self.client.get(f"/api/v1/jobs/{job['id']}/artifacts", headers=HEADERS).status_code, 409)

    def test_subtitle_jobs_default_plain_and_explicit_karaoke(self):
        common = {"media": ("song.wav", b"media")}
        r = self.client.post("/api/v1/subtitles/jobs", headers=HEADERS, files=common,
                             data={"lyrics":"ka|na"})
        self.assertEqual(r.status_code, 202, r.text)
        self.assertEqual(r.json()["kind"], "subtitles")
        self.assertFalse(r.json()["params"]["karaoke"])
        self.assertEqual(r.json()["params"]["tag"], "off")
        enabled = self.client.post("/api/v1/subtitles/jobs", headers=HEADERS, files=common,
                                   data={"lyrics":"ka|na","karaoke":"true","tag":"kf"}).json()
        self.assertTrue(enabled["params"]["karaoke"])
        self.assertEqual(enabled["params"]["tag"], "kf")
        legacy = self.client.post("/api/v1/karaoke/jobs", headers=HEADERS, files=common,
                                  data={"lyrics":"ka|na"}).json()
        self.assertTrue(legacy["params"]["karaoke"])
        off = self.client.post("/api/v1/karaoke/jobs", headers=HEADERS, files=common,
                               data={"lyrics":"ka|na","tag":"off"}).json()
        self.assertFalse(off["params"]["karaoke"])

    def test_render_completed_timing_without_new_job(self):
        from aegisub_ai.ass import references
        store = self.app.state.store
        jid, path = store.allocate()
        store.enqueue(jid, "subtitles", {})
        store.claim()
        self.assertEqual(self.client.get(f"/api/v1/jobs/{jid}/render", headers=HEADERS).status_code,409)
        line = {"start":10,"end":60,"text":"kana","review":True,"words":[
            {"start":10,"end":30,"text":"ka","plain":False},
            {"start":30,"end":60,"text":"na","plain":False}]}
        (path/"artifacts"/"result.json").write_text(json.dumps({"lines":[line]}),encoding="utf-8")
        (path/"result_manifest.json").write_text(json.dumps({"artifacts":[
            {"name":"result.json","media_type":"application/json","size_bytes":1}]}),encoding="utf-8")
        store.finish(jid,"succeeded")
        a = self.client.get(f"/api/v1/jobs/{jid}/render", headers=HEADERS)
        b = self.client.get(f"/api/v1/jobs/{jid}/render?karaoke=true&tag=kf", headers=HEADERS)
        self.assertEqual(a.status_code,200);self.assertEqual(b.status_code,200)
        self.assertNotIn(r"\k",a.text)
        self.assertIn(r"{\kf20}ka",b.text)
        self.assertEqual(references(a.text),references(b.text))
        self.assertIn("CHECK",a.text);self.assertIn("CHECK",b.text)
        self.assertEqual(len(store.list()),1)
        self.assertEqual(sorted(p.name for p in (path/"artifacts").iterdir()),["result.json"])

    def test_karaoke_validation(self):
        p = "/api/v1/karaoke/jobs"
        self.assertEqual(self.client.post(p, headers=HEADERS, files={"media":("bad.exe",b"x")}).status_code, 422)
        self.assertEqual(self.client.post(p, headers=HEADERS, files={"media":("song.wav",b"x")}, data={"mode":"align_romaji"}).status_code,422)
        self.assertEqual(self.client.post(p, headers=HEADERS, files={"media":("song.wav",b"x")}, data={"mode":"auto_romaji","lyrics":"ka"}).status_code,422)
        self.assertEqual(self.client.post(p, headers=HEADERS, files={"media":("song.wav",b"x")}, data={"timing_model":"missing"}).status_code,422)
        self.assertEqual(self.client.post(p, headers=HEADERS, files={"media":("song.wav",b"x"),"lyrics_file":("a.txt",b"\xff")}).status_code,422)

    def test_training_catalog(self):
        p = "/api/v1/training/jobs"
        self.assertEqual(self.client.get("/api/v1/datasets/expanded", headers=HEADERS).json()["splits"],
                         {"train":1,"validation":1})
        r = self.client.post(p, headers=HEADERS, json={"dataset":"expanded","kind":"lyrics_ctc","device":"cpu","epochs":1})
        self.assertEqual(r.status_code, 202, r.text)
        self.assertEqual(r.json()["params"]["source_model"], "lyrics-default")
        self.assertEqual(self.client.post(p, headers=HEADERS, json={"dataset":"expanded","kind":"lyrics_ctc","source_model":"timing-default"}).status_code,422)
        self.assertEqual(self.client.post(p, headers=HEADERS, json={"dataset":"missing"}).status_code,422)
        self.assertEqual(self.client.post(p, headers=HEADERS, json={"dataset":"expanded","epochs":0}).status_code,422)

    def test_persistence_and_recovery(self):
        store = self.app.state.store
        jid, path = store.allocate()
        store.enqueue(jid, "train", {})
        self.assertEqual(store.claim()["id"], jid)
        other = Store(store.root)
        self.assertEqual(other.get(jid)["status"], "running")
        other.recover()
        self.assertEqual(store.get(jid)["status"], "failed")
        self.assertIsNone(store.claim())

    def test_archive_traversal_rejected(self):
        for name in ("../x", "/root/x", "a/../../x", "C:/x", "a\\x", "NUL", "x. "):
            with self.subTest(name=name), self.assertRaises(ValueError):
                safe_relative(name)
        a = self.root / "bad.zip"
        with zipfile.ZipFile(a, "w") as z:
            z.writestr("../escape.wav", "bad")
        with self.assertRaises(ValueError):
            unpack_dataset(a, self.root / "extract")
        self.assertFalse((self.root / "escape.wav").exists())

    def test_lyrics_preserve_lines(self):
        self.assertEqual(normalize_lyrics("ka|ra|o|ke\n\nmi|ra|i", "auto"), "ka|ra|o|ke\nmi|ra|i")
        self.assertEqual(normalize_lyrics("0:00:01.00 --> 0:00:03.00 ka|na", "romaji"),
                         "0:00:01.00 --> 0:00:03.00 ka|na")


    @unittest.skipUnless(importlib.util.find_spec("sudachipy"), "requires Japanese dictionary")
    def test_japanese_to_romaji_preserves_phrase_count(self):
        result = normalize_lyrics("今日は雨です。\n学校へ行こう", "japanese")
        self.assertEqual(len(result.splitlines()), 2)
        self.assertEqual(result.replace("|","").replace("\n",""), "kyou wa ame desu" + "gakkou e ikou")


class WorkerLifecycleTests(unittest.TestCase):
    def test_worker_success_and_download(self):
        script = """
import json,sys,pathlib
p=pathlib.Path(sys.argv[1]);a=p/'artifacts'/'test.txt'
a.write_text('finished',encoding='utf-8')
(p/'result_manifest.json').write_text(json.dumps({'artifacts':[{'name':'test.txt','media_type':'text/plain','size_bytes':8}]}),encoding='utf-8')
print('completed',flush=True)
"""
        with TemporaryDirectory() as d:
            root = Path(d)
            store=Store(root)
            manager=Manager(store,command=lambda p:[sys.executable,"-X","utf8","-c",script,str(p)])
            app=create_app(root,KEY,start_worker=True,manager=manager)
            jid,path=store.allocate()
            store.enqueue(jid,"karaoke",{})
            with TestClient(app, base_url="http://localhost") as client:
                deadline=time.monotonic()+15
                while time.monotonic()<deadline:
                    data=client.get(f"/api/v1/jobs/{jid}",headers=HEADERS).json()
                    if data["status"] in ("succeeded","failed"):break
                    time.sleep(.15)
                self.assertEqual(data["status"],"succeeded",data)
                response=client.get(f"/api/v1/jobs/{jid}/artifacts/test.txt",headers=HEADERS)
                self.assertEqual(response.text,"finished")
                self.assertEqual(client.get(f"/api/v1/jobs/{jid}/artifacts/config.json",headers=HEADERS).status_code,404)
                self.assertIn("completed",client.get(f"/api/v1/jobs/{jid}/log",headers=HEADERS).text)


    def test_waiting_compute_can_be_cancelled(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            store = Store(root)
            lock = WorkerLock(COMPUTE_LOCK)
            lock.acquire()
            manager = Manager(store, command=lambda p: [sys.executable, "-c", "raise SystemExit(1)"])
            jid, path = store.allocate()
            store.enqueue(jid, "train", {})
            try:
                manager.start()
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    data = store.metadata(store.get(jid))
                    if data["progress"]["stage"] == "waiting_compute":
                        break
                    time.sleep(.1)
                self.assertEqual(data["progress"]["stage"], "waiting_compute")
                store.cancel(jid)
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and store.get(jid)["status"] != "cancelled":
                    time.sleep(.1)
                self.assertEqual(store.get(jid)["status"], "cancelled")
                self.assertFalse((path / "worker.log").exists())
            finally:
                manager.stop()
                lock.release()

    def test_running_worker_cancel_has_no_partial_download(self):
        script = "import time,sys,pathlib; p=pathlib.Path(sys.argv[1]); (p/'artifacts'/'partial.ass').write_text('partial'); time.sleep(60)"
        with TemporaryDirectory() as d:
            store = Store(Path(d))
            manager = Manager(store, command=lambda p: [sys.executable,"-c",script,str(p)])
            app = create_app(store.root, KEY, manager=manager)
            jid, path = store.allocate()
            store.enqueue(jid, "karaoke", {})
            with TestClient(app, base_url="http://localhost") as client:
                deadline=time.monotonic()+10
                while time.monotonic()<deadline and not (path/"artifacts"/"partial.ass").exists():
                    time.sleep(.1)
                self.assertTrue((path/"artifacts"/"partial.ass").exists())
                self.assertEqual(client.post(f"/api/v1/jobs/{jid}/cancel",headers=HEADERS).status_code,202)
                deadline=time.monotonic()+12
                while time.monotonic()<deadline and store.get(jid)["status"]!="cancelled":
                    time.sleep(.1)
                self.assertEqual(store.get(jid)["status"],"cancelled")
                self.assertEqual(client.get(f"/api/v1/jobs/{jid}/artifacts/partial.ass",headers=HEADERS).status_code,409)
