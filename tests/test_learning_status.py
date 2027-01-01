"""Synthetic service proof for the aggregate CL13 read."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from fastapi.testclient import TestClient
from aegisub_ai.backend.api import create_app
import test_feedback_queue as fixture

URL="/api/v1/studio/learning-status"


class LearningStatusTests(unittest.TestCase):
    def setUp(self):
        outputs=Path(__file__).resolve().parents[1]/"outputs"
        outputs.mkdir(exist_ok=True)
        self.temp=TemporaryDirectory(dir=outputs)
        self.root=Path(self.temp.name)/"service"
        self.app=create_app(self.root,fixture.KEY,start_worker=False)
        self.client=TestClient(self.app,base_url="http://localhost")
        self.store=self.app.state.store
        self.fx=fixture.FeedbackQueueTests()
        self.fx.store=self.store
        self.fx.client=self.client
        self.fx.saved=fixture.sample_source()
        self.fx.job_id=self.fx.job(self.fx.saved)

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def get(self):
        r=self.client.get(URL,headers=fixture.HEADERS)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def schemas(self):
        with self.store.connect() as con:
            return tuple(r[0] for r in con.execute("SELECT name FROM sqlite_master ORDER BY name"))

    def test_empty_generate_only_auth_and_no_schema_creation(self):
        before=self.schemas()
        self.assertIn(self.client.get(URL).status_code,(401,403))
        data=self.get()
        self.assertEqual(self.schemas(),before)
        q=data["queue"]
        self.assertEqual(q["active_local_records"],0)
        self.assertEqual(q["active_local_revisions"],0)
        self.assertEqual(data["history"]["projects"],0)
        self.assertFalse(data["real_admission"]["available"])
        for key in ("approved_examples","verified_references","community_contributions","trained_receipt","release_receipt","proposal_receipt"):
            self.assertIsNone(data["real_admission"][key])
        self.assertNotIn(self.fx.job_id,json.dumps(data))
        self.assertNotIn("synthetic",json.dumps(data))

    def test_exact_retry_scope_and_unique_revision_table(self):
        f=self.fx
        first=f.record()
        f.post(first)
        f.post(first,expected=200)
        second=f.record(row=1)
        second["consent"]["scopes"].append("statistics")
        n=len(second["payload"]["timing"]["before"][0]["units"])
        second["payload"]["statistics"]={"before_lines":1,"after_lines":1,"before_units":n,"after_units":n}
        from aegisub_ai.feedback.contract import validate_record
        validate_record(second)
        f.post(second)
        q=self.get()["queue"]
        self.assertEqual((q["active_local_records"],q["active_local_revisions"]),(2,1))
        self.assertEqual(q["active_scopes"]["timing"],{"records":2,"revisions":1})
        self.assertEqual(q["active_scopes"]["statistics"],{"records":1,"revisions":1})
        job2=f.job(f.saved)
        third=f.record(job=job2)
        f.post(third,job=job2)
        q=self.get()["queue"]
        self.assertEqual((q["active_local_records"],q["active_local_revisions"]),(3,2))
        # same exact revision digest across different jobs must not collapse.
        # Failed CAS is not a receipt or learned example.
        f.post(f.record(row=1,job=job2,revision="f"*64),expected=409,job=job2)
        self.assertEqual(self.get()["queue"]["usage"]["records"],3)

    def test_supersession_withdrawal_quarantine_and_source_preservation(self):
        f=self.fx
        first=f.record();f.post(first)
        child=f.record(revision="f"*64)
        child["parent_event_ids"]=[first["event_id"]]
        child["supersedes_event_id"]=first["event_id"]
        child["payload"]["timing"]["after"][0]["end_cs"]+=2
        child["payload"]["timing"]["after"][0]["units"][-1]["end_cs"]+=2
        f.post(child,previous="e"*64)
        q=self.get()["queue"]
        self.assertEqual((q["active_local_records"],q["active_local_revisions"],q["superseded_records"]),(1,1,1))
        result_path=self.root/"jobs"/f.job_id/"artifacts"/"result.json"
        # The fixture store's existing artifact remains byte-identical.
        if not result_path.exists():
            result_path=next(self.root.glob("**/result.json"))
        original=result_path.read_bytes()
        r=self.client.post(f.url(tail="/"+first["event_id"]+"/withdraw"),headers=fixture.HEADERS)
        self.assertEqual(r.status_code,200)
        q=self.get()["queue"]
        self.assertEqual((q["active_local_records"],q["active_local_revisions"]),(0,0))
        self.assertEqual((q["states"]["withdrawn"],q["states"]["quarantined"]),(1,1))
        self.assertEqual(result_path.read_bytes(),original)
        self.assertEqual(self.client.delete(f.url(tail="/"+child["event_id"]),headers=fixture.HEADERS).status_code,200)
        q=self.get()["queue"]
        self.assertEqual((q["states"]["withdrawn"],q["states"]["deleted"]),(1,1))
        self.assertEqual(result_path.read_bytes(),original)

    def test_unknown_schema_and_history_opt_out(self):
        f=self.fx
        f.post(f.record())
        with self.store.connect() as con:
            con.execute("UPDATE feedback_schema SET version=99")
        status=self.get()
        self.assertIsNone(status["queue"])
        self.assertEqual(status["history"]["projects"],0)
        stats="/api/v1/studio/local-statistics"
        self.assertEqual(self.client.post(stats,headers=fixture.HEADERS,json={"enabled":True}).status_code,200)
        self.assertTrue(self.get()["history"]["enabled"])
        self.assertEqual(self.client.post(stats,headers=fixture.HEADERS,json={"enabled":False}).status_code,200)
        self.assertFalse(self.get()["history"]["enabled"])
        self.assertEqual(self.client.post(stats+"/clear",headers=fixture.HEADERS,json={"confirm":"ERASE_LOCAL_STATISTICS"}).status_code,200)
        self.assertFalse(self.get()["history"]["enabled"])


if __name__=="__main__":
    unittest.main()
