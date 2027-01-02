"""CHECK-only retry lifecycle, bounds and immutable revision behavior."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from aegisub_ai.backend.api import create_app
from aegisub_ai.backend.check_retry import (
    apply_candidates, bounds, finalize_candidate, merge_recognition, selected_checks,
    RETRY_CHANGED, RETRY_UNCERTAIN,
)
from aegisub_ai.backend.store import atomic_json
from aegisub_ai.backend.worker import artifact, digest, execute
from aegisub_ai.v2.review import LOW_ONSET, LOW_ASR, UNIT_DURATION

KEY = "studio-check-retry-test-key-123456789"


def line(a,b,text,review=False,codes=()):
    return {"start":a,"end":b,"text":text,"review":review,"review_reasons":list(codes),
            "words":[{"start":a,"end":b,"text":text,"plain":False,"prob":.9,"dip":0.0,"segment":0}]}


def result():
    return {"duration":900,"lines":[line(20,100,"ka"),line(250,400,"na",True,[LOW_ONSET]),
            line(460,600,"ta",True,[LOW_ASR,UNIT_DURATION]),line(700,800,"ma")],
            "confidence_model":{"status":"applied"}}


class CheckRetryPureTests(unittest.TestCase):
    def test_selection_is_check_only(self):
        self.assertEqual(selected_checks(result(),None),[1,2])
        self.assertEqual(selected_checks(result(),[2]),[2])
        for invalid in ([0],[1,1],[],[-1],[True],[4]):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                selected_checks(result(),invalid)

    def test_windows_disjoint_even_for_adjacent_checks(self):
        lines=result()["lines"]
        self.assertEqual(bounds(lines,1,900),(175,430))
        self.assertEqual(bounds(lines,2,900),(430,650))
        self.assertEqual(bounds(lines,0,900),(0,175))
        bad=copy.deepcopy(lines);bad[2]["start"]=300
        with self.assertRaises(ValueError):bounds(bad,1,900)

    def test_realign_only_clears_resolved_timing_codes(self):
        old=result()["lines"][2]
        new=finalize_candidate(old,line(10,90,"ta"),"realign",2,430,650)
        self.assertEqual(new["review_reasons"],[LOW_ASR])
        self.assertEqual(new["text"],old["text"])
        self.assertEqual(new["words"][0]["segment"],2)
        self.assertEqual((new["start"],new["end"]),(440,520))
        self.assertNotIn("confidence",new)
        with self.assertRaises(ValueError):
            finalize_candidate(old,line(10,250,"ta"),"realign",2,430,650)

    def test_recognition_change_keeps_check_and_combines_local_splits(self):
        merged=merge_recognition([line(10,60,"ku"),line(70,120,"ra")])
        self.assertEqual(merged["text"],"ku ra")
        new=finalize_candidate(result()["lines"][1],merged,"recognize",1,175,430)
        self.assertTrue(new["review"])
        self.assertIn(RETRY_CHANGED,new["review_reasons"])
        self.assertIn(RETRY_UNCERTAIN,new["review_reasons"])


class CheckRetryApiTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        checkpoint=self.root/"model.pt";checkpoint.write_bytes(b"fixture")
        patcher=patch.dict("aegisub_ai.backend.catalog.BUILTIN_MODELS",{"timing-default":("timing_v2",checkpoint)},clear=True)
        patcher.start();self.addCleanup(patcher.stop)
        app=create_app(self.root/"backend",KEY,start_worker=False)
        self.store=app.state.store
        self.client=TestClient(app,base_url="http://localhost",headers={"X-Aegisub-Key":KEY})
        self.addCleanup(self.client.close)
        self.source,self.source_dir=self.store.allocate()
        media=self.source_dir/"inputs"/"media.wav";media.write_bytes(b"fixture")
        params={"media_file":"media.wav","original_filename":"sample.wav","media_size_bytes":7,
                "mode":"align_romaji","timing_model":"timing-default","track":0,"tag":"off","karaoke":False,
                "size":"small","device":"cpu"}
        self.store.enqueue(self.source,"subtitles",params);self.store.claim()
        self.original=result();self.original["lines"][0]["confidence"]=.8
        path=self.source_dir/"artifacts"/"result.json";atomic_json(path,self.original)
        atomic_json(self.source_dir/"result_manifest.json",{"artifacts":[artifact(path,"application/json")]})
        self.store.finish(self.source,"succeeded")
        self.original_hash=digest(path)

    def video_job(self):
        response = self.client.post("/api/v1/subtitles/jobs", data={"lyrics":"ka|na"},
                                    files={"media":("demo.mp4", b"fixture", "video/mp4")})
        self.assertEqual(response.status_code, 202, response.text)
        job_id = response.json()["id"]
        return job_id, self.store.directory(job_id)/"inputs"/"media.mp4"

    def test_temporary_video_and_retry(self):
        job_id, video = self.video_job()
        self.store.claim()
        self.assertTrue(video.is_file())
        folder = video.parent.parent
        path = folder/"artifacts"/"result.json"
        atomic_json(path, self.original)
        atomic_json(folder/"result_manifest.json", {"artifacts":[artifact(path,"application/json")]})
        self.store.finish(job_id, "succeeded")
        self.assertFalse(video.exists())
        self.assertTrue(path.exists())
        self.assertEqual(self.store.get(job_id)["status"], "succeeded")
        url = f"/api/v1/jobs/{job_id}/retry-check-video"
        def retry(blob):
            return self.client.post(url, data={"spec":json.dumps({"indices":[1]})},
                                    files={"media":("demo.mp4", blob, "video/mp4")})
        self.assertEqual(retry(b"changed").status_code, 422)
        response = retry(b"fixture")
        self.assertEqual(response.status_code, 202, response.text)
        retry_id = response.json()["id"]
        tmp = self.store.directory(retry_id)/"inputs"/"media.mp4"
        self.assertTrue(tmp.exists())
        self.store.claim()
        self.store.finish(retry_id, "failed")
        self.assertFalse(tmp.exists())
        self.assertTrue((self.source_dir/"inputs"/"media.wav").is_file())

    def test_cancel_and_recover_video(self):
        job_id, video = self.video_job()
        self.store.cancel(job_id)
        self.assertFalse(video.exists())
        job_id, video = self.video_job()
        self.store.claim()
        self.store.cancel(job_id)
        self.assertTrue(video.exists())
        self.store.recover()
        self.assertFalse(video.exists())

    def test_locked_video_cleanup_retries(self):
        job_id, video = self.video_job()
        self.store.claim()
        with patch.object(Path, "unlink", side_effect=PermissionError):
            self.store.finish(job_id, "succeeded")
        self.assertTrue(video.exists())
        self.assertEqual(self.store.get(job_id)["status"], "succeeded")
        self.store.cleanup_videos()
        self.assertFalse(video.exists())

    def req(self,body,source=None):
        return self.client.post(f"/api/v1/jobs/{source or self.source}/retry-check",json=body)

    def seed_retry(self):
        response=self.req({"indices":None});self.assertEqual(response.status_code,202,response.text)
        retry=response.json();self.store.claim()
        window=bounds(self.original["lines"],1,900)
        candidate=finalize_candidate(self.original["lines"][1],line(15,95,"na"),"realign",1,*window)
        path=self.store.directory(retry["id"])/"artifacts"/"retry.json"
        comparison={"source_job_id":self.source,"source_sha256":self.original_hash,
                    "strategy":"realign","timing_checkpoint":{"id":"timing-default","sha256":"fixture"},
                    "candidates":[{"index":1,"original":self.original["lines"][1],"candidate":candidate,"window":list(window)},
                                  {"index":2,"original":self.original["lines"][2],"candidate":None}]}
        atomic_json(path,comparison)
        atomic_json(path.parent.parent/"result_manifest.json",{"artifacts":[artifact(path,"application/json")]})
        self.store.finish(retry["id"],"succeeded")
        return retry,comparison

    def test_invalid_indices_and_strategy_rejected(self):
        for body in ({"indices":[0]},{"indices":[1,1]},{"indices":[True]},{"indices":[]},
                     {"indices":[1],"strategy":"recognize"}):
            with self.subTest(body=body):
                self.assertEqual(self.req(body).status_code,422)
        self.assertEqual(self.client.post(f"/api/v1/jobs/{self.source}/retry-check",json={},headers={"X-Aegisub-Key":"invalid"}).status_code,401)
        self.assertEqual(len(self.store.list()),1)

    def test_all_and_single_enqueue_without_new_media_upload(self):
        r=self.req({"indices":[2]});self.assertEqual(r.status_code,202,r.text)
        job=r.json();self.assertEqual(job["kind"],"retry_check")
        self.assertEqual(job["params"]["indices"],[2])
        self.assertEqual(job["params"]["media_source_id"],self.source)
        self.assertEqual(list((self.store.directory(job["id"])/"inputs").iterdir()),[])
        all_job=self.req({}).json()
        self.assertEqual(all_job["params"]["indices"],[1,2])

    def test_apply_creates_new_exportable_revision_and_preserves_original(self):
        retry,comparison=self.seed_retry()
        endpoint=f"/api/v1/jobs/{retry['id']}/apply-retry"
        for bad in ([2],[0],[1,1],[True]):
            self.assertEqual(self.client.post(endpoint,json={"indices":bad}).status_code,422)
        response=self.client.post(endpoint,json={"indices":[1]})
        self.assertEqual(response.status_code,202,response.text)
        new=response.json();self.assertEqual(new["kind"],"subtitles")
        self.assertEqual(new["params"]["operation"],"apply_retry")
        self.store.claim();execute(self.store.directory(new["id"]));self.store.finish(new["id"],"succeeded")
        saved=self.client.get(f"/api/v1/jobs/{new['id']}/artifacts/result.json").json()
        self.assertEqual(saved["lines"][0],self.original["lines"][0])
        self.assertEqual(saved["lines"][2:],self.original["lines"][2:])
        self.assertEqual(saved["lines"][1],comparison["candidates"][0]["candidate"])
        self.assertEqual(saved["confidence_model"]["status"],"mixed")
        self.assertEqual(digest(self.source_dir/"artifacts"/"result.json"),self.original_hash)
        plain=self.client.get(f"/api/v1/jobs/{new['id']}/render")
        kara=self.client.get(f"/api/v1/jobs/{new['id']}/render?karaoke=true&tag=kf")
        self.assertEqual(plain.status_code,200);self.assertEqual(kara.status_code,200)
        self.assertNotIn(r"\kf",plain.text);self.assertIn(r"\kf",kara.text)
        retry_again=self.req({},new["id"])
        self.assertEqual(retry_again.status_code,202,retry_again.text)
        self.assertEqual(retry_again.json()["params"]["indices"],[2])
        self.assertEqual(retry_again.json()["params"]["media_source_id"],self.source)

    def test_stale_comparison_cannot_apply(self):
        retry,_=self.seed_retry()
        original_path=self.source_dir/"artifacts"/"result.json"
        changed=copy.deepcopy(self.original);changed["duration"]+=1;atomic_json(original_path,changed)
        r=self.client.post(f"/api/v1/jobs/{retry['id']}/apply-retry",json={"indices":[1]})
        self.assertEqual(r.status_code,422)
        self.assertIn("snapshot changed",r.json()["detail"])


if __name__=="__main__":
    unittest.main()
