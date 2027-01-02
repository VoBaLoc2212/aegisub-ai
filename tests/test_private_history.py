"""CL02 integration against isolated synthetic jobs, never user history."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from aegisub_ai.backend.api import create_app
from aegisub_ai.backend.store import atomic_json
from aegisub_ai.backend import history_private as hp
from aegisub_ai.backend.worker import write_subtitles

KEY="history-private-synthetic-key-12345678"
HEAD={"X-Aegisub-Key":KEY}
API="/api/v1"
STATS=API+"/studio/local-statistics"
PERSON="IDENTIFYING_PERSON_CANARY"
TITLE="PERSONAL_SONG_CANARY"
FILE="PRIVATE_ASS_CANARY"
DIRECTORY="PRIVATE_DIRECTORY_CANARY"
TAG="PRIVATE_TAG_CANARY"
HASH="1"*64


class PrivateHistoryTests(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[1]/"outputs";root.mkdir(exist_ok=True)
        self.temp=TemporaryDirectory(prefix=".cl02-synthetic-",dir=root)
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name).resolve()/DIRECTORY
        self.directory.mkdir()
        timing=self.directory/"synthetic-timing.bin";timing.write_bytes(b"fixture")
        self.patcher=patch.dict("aegisub_ai.backend.catalog.BUILTIN_MODELS",
                                {"timing-default":("timing_v2",timing)},clear=True)
        self.patcher.start();self.addCleanup(self.patcher.stop)
        self.app=create_app(self.directory/"service",KEY,start_worker=False)
        self.store=self.app.state.store
        self.client=TestClient(self.app,base_url="http://localhost")
        self.addCleanup(self.client.close)

    def stats(self):
        r=self.client.get(STATS,headers=HEAD);self.assertEqual(r.status_code,200)
        return r.json()

    def enable(self,on=True):
        r=self.client.post(STATS,headers=HEAD,json={"enabled":on});self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def submit(self, *, capture=True, video=False, kind="align_romaji", suffix="", extra=None):
        data={"mode":kind,"karaoke":"false","studio_statistics":str(capture).lower(),**(extra or {})}
        if kind=="align_romaji":
            data["lyrics"]="ka|na"
        media=f"{PERSON}{suffix}."+("mp4" if video else "wav")
        response=self.client.post(API+"/subtitles/jobs",headers=HEAD,files={"media":(DIRECTORY+"/"+media,b"dummy-media")},data=data)
        self.assertEqual(response.status_code,202,response.text)
        return response.json()

    def finish(self,job, *, status="succeeded", manifest_patch=None, fusion=None):
        self.assertEqual(self.store.claim()["id"],job["id"])
        path=self.store.directory(job["id"])
        line={"start":20,"end":100,"text":"kana","review":True,"review_reasons":["UNIT_DURATION"],"words":[
              {"start":20,"end":60,"text":"ka","plain":False},
              {"start":60,"end":100,"text":"na","plain":False}]}
        result={"lines":[line],"duration":110,"manual_fusion":fusion or {"status":"off"}}
        data={"format":"aegisub-words-1","words":line["words"],"duration":110}
        summary=write_subtitles(path,job["params"],result,data,{"timing":{"id":"timing-default","sha256":HASH}})
        summary.update({"diagnostic_source_path":DIRECTORY,"tag":TAG,"account_id":PERSON,"raw_hash":HASH,**(manifest_patch or {})})
        atomic_json(path/"result_manifest.json",summary)
        self.store.finish(job["id"],status)
        return path,result

    def display(self,job):
        return API+"/jobs/"+job["id"]+"/history-display"

    def aliases(self,job,song=TITLE,base=FILE,rev=None):
        return self.client.post(self.display(job),headers=HEAD,json={"song_title":song,"ass_basename":base,"expected_revision":rev})

    def assert_no_canaries(self,data):
        blob=json.dumps(data)
        for text in (PERSON,TITLE,FILE,DIRECTORY,TAG,HASH):
            self.assertNotIn(text,blob)

    def has_table(self,table):
        with self.store.connect() as con:
            return con.execute("SELECT 1 FROM sqlite_master WHERE name=?",(table,)).fetchone() is not None

    def test_default_off_and_no_lazy_migration(self):
        self.assertFalse(self.stats()["enabled"])
        self.assertEqual(self.client.get(STATS).status_code,401)
        self.assertEqual(self.client.post(STATS,json={"enabled":True}).status_code,401)
        job=self.submit()
        path,_=self.finish(job)
        self.assertEqual(self.stats(),{"enabled":False,"limit":200,"retained":0,"pending":0,"records":[]})
        for table in (hp.SETTINGS,hp.DISPLAY,hp.COUNTERS,hp.PENDING,"feedback_schema"):
            self.assertFalse(self.has_table(table))
        preview=self.client.get(self.display(job),headers=HEAD).json()
        self.assertEqual(preview["neutral_title"],"Project "+job["id"][:10])
        self.assertIn(PERSON,preview["legacy_operational_name"])
        self.assertTrue(preview["operational_name_retained"])
        self.assertFalse(self.has_table(hp.DISPLAY))
        self.assertEqual(len(list((path/"inputs").glob("*.wav"))),1)

    def test_minimized_counts_only_new_opted_in_generate(self):
        old=self.submit();self.finish(old)
        self.assertEqual(self.enable()["retained"],0)
        api_only=self.submit(capture=False);self.finish(api_only)
        legacy=self.submit(kind="auto_romaji");self.finish(legacy)
        job=self.submit(video=True)
        self.assertEqual(self.stats()["pending"],1)
        path,_=self.finish(job,fusion={"status":"applied","version":"manual-acoustic-fusion-1","extra":TAG})
        self.assertFalse((path/"inputs"/"media.mp4").exists())
        stats=self.stats()
        self.assertEqual(stats["retained"],1);self.assertEqual(stats["pending"],0)
        item=stats["records"][0]
        self.assertEqual(set(item),{"project_key","model_version","line_count","check_count"})
        self.assertEqual(item["model_version"],"timing-v2-default+manual-acoustic-fusion-1")
        self.assertEqual((item["line_count"],item["check_count"]),(1,1))
        self.assertEqual(uuid.UUID(item["project_key"]).version,4)
        self.assertNotEqual(item["project_key"],job["id"])
        self.assert_no_canaries(stats)
        usage=self.client.get(API+"/jobs/"+job["id"]+"/feedback-usage",headers=HEAD)
        self.assertEqual(usage.status_code,200)
        self.assert_no_canaries(usage.json())
        self.assert_no_canaries(self.client.get("/health").json())
        for value in (old,api_only,legacy,job):
            self.assertNotIn(value["id"],json.dumps(stats))
        self.assertFalse(self.has_table("feedback_schema"))
        # Reopen/export and repeated finish never increment counts.
        self.store.finish(job["id"],"succeeded")
        for tag in ("k","kf"):
            export=self.client.get(API+"/jobs/"+job["id"]+"/render?karaoke=true&tag="+tag,headers=HEAD)
            self.assertEqual(export.status_code,200)
            self.assert_no_canaries(export.content.decode("utf-8-sig"))
        self.assertEqual(self.stats(),stats)

    def test_duplicate_local_names_neutral_default_preview_cas_and_operational_identity(self):
        a=self.submit(suffix="A");self.finish(a)
        b=self.submit(suffix="B");self.finish(b)
        self.assertNotEqual(a["id"],b["id"])
        for job in (a,b):
            response=self.aliases(job)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()["song_title"],TITLE)
            self.assertEqual(response.json()["ass_basename"],FILE)
        before=self.client.get(self.display(a),headers=HEAD).json()
        self.assertIsNotNone(before["current"]["revision"])
        old=before["current"]["revision"]
        changed=self.aliases(a,song=TITLE+" changed",base="safe.ass",rev=old)
        self.assertEqual(changed.json()["ass_basename"],"safe")
        self.assertEqual(self.client.post(self.display(a)+"/redact",headers=HEAD,
                                         json={"confirm":"REDACT_DISPLAY_ALIASES","expected_revision":old}).status_code,409)
        self.assertEqual(self.aliases(a,base="C:\\private\\hidden.ass",rev=changed.json()["revision"]).status_code,409)
        self.assertEqual(self.aliases(a,base="CON.ass",rev=changed.json()["revision"]).status_code,409)
        cleared=self.client.post(self.display(a)+"/redact",headers=HEAD,
                                 json={"confirm":"REDACT_DISPLAY_ALIASES","expected_revision":changed.json()["revision"]})
        self.assertEqual(cleared.status_code,200)
        self.assertEqual(cleared.json(),{"song_title":"","ass_basename":"","revision":None})
        meta=self.client.get(API+"/jobs/"+a["id"],headers=HEAD).json()
        self.assertIn(PERSON,meta["params"]["original_filename"])
        self.assertEqual(meta["status"],"succeeded")
        self.assertEqual(meta["studio_display"],cleared.json())
        self.assertEqual(self.client.get(API+"/jobs/"+b["id"],headers=HEAD).json()["studio_display"]["song_title"],TITLE)
        self.assert_no_canaries(self.stats())

    def test_pause_epoch_clear_and_failed_cancelled_invalid_jobs(self):
        self.enable()
        pending=self.submit();self.assertEqual(self.stats()["pending"],1)
        self.enable(False);self.enable(True)
        self.finish(pending);self.assertEqual(self.stats()["retained"],0)
        cancelled=self.submit();self.assertEqual(self.stats()["pending"],1)
        result=self.client.post(API+"/jobs/"+cancelled["id"]+"/cancel",headers=HEAD)
        self.assertEqual(result.status_code,202);self.assertEqual(self.stats()["pending"],0)
        failed=self.submit();self.finish(failed,status="failed")
        malformed=self.submit();self.finish(malformed,manifest_patch={"lines":True})
        self.assertEqual(self.stats()["retained"],0)
        first=self.submit();self.finish(first)
        second=self.submit()
        self.assertEqual(self.stats()["pending"],1)
        response=self.client.post(STATS+"/clear",headers=HEAD,json={"confirm":"ERASE_LOCAL_STATISTICS"})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()["retained"],0)
        self.finish(second);self.assertEqual(self.stats()["retained"],0)
        self.assertEqual(self.store.get(first["id"])["status"],"succeeded")
        self.assertEqual(self.store.get(second["id"])["status"],"succeeded")

    def test_cap_never_blocks_save_export_or_existing_history(self):
        with patch.object(hp,"LIMIT",2),patch.object(hp,"DISPLAY_LIMIT",1):
            self.enable()
            a=self.submit();b=self.submit();c=self.submit()
            self.assertEqual(self.stats()["pending"],2)
            for job in (a,b,c):
                self.finish(job)
                self.assertEqual(self.store.get(job["id"])["status"],"succeeded")
                self.assertEqual(self.client.get(API+"/jobs/"+job["id"]+"/render",headers=HEAD).status_code,200)
            self.assertEqual(self.stats()["retained"],2)
            self.assertEqual(self.aliases(a).status_code,200)
            self.assertEqual(self.aliases(b).status_code,409)
            self.assertEqual(self.client.delete(API+"/jobs/"+a["id"],headers=HEAD).status_code,200)
            self.assertEqual(self.stats()["retained"],1)
            d=self.submit();self.finish(d);self.assertEqual(self.stats()["retained"],2)
            self.assertEqual(self.aliases(b).status_code,200)

    def test_delete_statistics_and_preserve_withdrawal_receipt(self):
        from aegisub_ai.backend.feedback_queue import source_payload,model_receipt
        from aegisub_ai.feedback.contract import canonical_digest
        self.enable();j=self.submit();path,_=self.finish(j)
        saved=json.loads((path/"artifacts"/"result.json").read_text(encoding="utf8"))
        before=source_payload(saved)["lines"][0]
        b={"start_cs":before["start_cs"],"end_cs":before["end_cs"],
           "units":[{k:u[k] for k in ("start_cs","end_cs","rest")} for u in before["units"]]}
        after=copy.deepcopy(b);after["end_cs"]+=10;after["units"][-1]["end_cs"]+=10
        eid=uuid.uuid4().hex
        event={"schema_version":1,"event_id":eid,"idempotency_key":uuid.uuid4().hex,
               "created_at":"2027-01-01T00:00:01.000Z","parent_event_ids":[],"supersedes_event_id":None,
               "provenance":{"pairing":"unpaired","job_id":j["id"],"retry_parent_job_id":None,
                "recording_family":None,"audio_track":0,"time_base":"cs","model_receipt":model_receipt(saved),
                "decoder_receipt":None,"source_revision":canonical_digest(source_payload(saved)),"edited_revision":"e"*64},
               "event_kind":"explicit_confirmation","operation":"timing","decision":"corrected_timing","relation_status":"unpaired",
               "consent":{"version":1,"destination":"local_only","scopes":["timing"],"purposes":["local_review"],
                          "granted_at":"2027-01-01T00:00:01.000Z","withdrawn_at":None,"rights_confirmed":False},
               "payload":{"timing":{"before":[b],"after":[after]}}}
        base=API+"/jobs/"+j["id"]+"/feedback"
        self.assertEqual(self.client.post(base,headers=HEAD,json=event).status_code,201)
        self.assertEqual(self.client.post(base+"/"+eid+"/withdraw",headers=HEAD).status_code,200)
        self.assertEqual(self.aliases(j).status_code,200)
        self.assertEqual(self.client.delete(API+"/jobs/"+j["id"],headers=HEAD).status_code,200)
        self.assertEqual(self.stats()["retained"],0)
        with self.store.connect() as con:
            receipt=con.execute("SELECT state,body FROM feedback_events WHERE event_id=?",(eid,)).fetchone()
            self.assertEqual(tuple(receipt),("deleted",None))
            states=[row[0] for row in con.execute("SELECT state FROM feedback_lifecycle WHERE event_id=? ORDER BY ordinal",(eid,))]
            self.assertIn("withdrawn",states)
            self.assertEqual(states[-1],"deleted")
            self.assertEqual(con.execute(f"SELECT COUNT(*) FROM {hp.DISPLAY}").fetchone()[0],0)
            self.assertEqual(con.execute(f"SELECT COUNT(*) FROM {hp.LINKS}").fetchone()[0],0)
        self.assertFalse(path.exists())

    def test_corrupt_statistics_fails_closed_without_serializing_canary(self):
        self.enable();j=self.submit();self.finish(j)
        with self.store.connect() as con:
            con.execute(f"UPDATE {hp.COUNTERS} SET model_version=?",(TAG,))
        response=self.client.get(STATS,headers=HEAD)
        self.assertEqual(response.status_code,409)
        self.assertNotIn(TAG,response.text)
        # Corrupt statistics must not permit new capture; ordinary work remains.
        next_job=self.submit();self.finish(next_job)
        with self.store.connect() as con:
            self.assertEqual(con.execute(f"SELECT COUNT(*) FROM {hp.COUNTERS}").fetchone()[0],1)
        self.assertEqual(self.client.get(API+"/jobs/"+j["id"]+"/render",headers=HEAD).status_code,200)
        # Explicit opt-out commits even if the old corrupt projection cannot be shown.
        self.assertEqual(self.client.post(STATS,headers=HEAD,json={"enabled":False}).status_code,409)
        with self.store.connect() as con:
            self.assertFalse(hp._settings(con)[0])
        cleared=self.client.post(STATS+"/clear",headers=HEAD,json={"confirm":"ERASE_LOCAL_STATISTICS"})
        self.assertEqual(cleared.status_code,200)
        self.assertFalse(cleared.json()["enabled"]);self.assertEqual(cleared.json()["retained"],0)


if __name__=="__main__":
    unittest.main()
