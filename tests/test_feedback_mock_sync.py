"""F4b isolated client/service integration tests, no real network."""
from contextlib import closing
import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4
from types import SimpleNamespace

from aegisub_ai.feedback.ingestion import LocalMockIngestion, MockAuthenticator
from aegisub_ai.feedback import mock_sync as s
from mock_sync_fixture import local_review, TEXT_CANARY, FILENAME_CANARY, MEDIA_CANARY

NOW=1798761605


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="synthetic-mock-sync-")
        self.addCleanup(self.temp.cleanup)
        # Windows CI may expose TEMP through a DOS short name or ancestor
        # junction. Canonicalize our trusted freshly-created fixture directory,
        # not caller-supplied paths in the mock queue's fail-closed guard.
        self.root=Path(self.temp.name).resolve(strict=True)
        self.auth=MockAuthenticator({"injected-test-credential":uuid4().hex})
        self.service=LocalMockIngestion(self.root/"server",self.auth)
        self.transport=s.MockTransport(self.service,"injected-test-credential")
        self.authority=s.SyntheticAuthority()
        self.record=local_review()
        self.local=self.record["event_id"]
        self.project=self.record["provenance"]["job_id"]
        self.authority.seed_review(self.record)
        self.client=self.reopen()

    def reopen(self,**kwargs):
        return s.MockSyncClient(self.root/"client",self.authority,self.transport,synthetic=True,**kwargs)

    def preview(self,**kwargs):
        opts=dict(scopes=["timing"],purposes=["model_research"],now=NOW)
        opts.update(kwargs)
        return self.client.preview(self.local,**opts)

    def queue(self,**kwargs):
        p=self.preview(**kwargs)
        return self.client.confirm(p,NOW+1,explicit=True,rights=True)

    def row(self,event=None):
        rows=self.client.history()["records"]
        return next(r for r in rows if r["event"]==event) if event else rows[0]

    def counts(self):
        with closing(sqlite3.connect(self.service.db)) as con:
            return tuple(con.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("submissions","staging","accepted"))

    def test_off_and_save_never_dispatch(self):
        self.assertFalse(s.PRODUCTION_SYNC_ENABLED)
        with patch.object(self.transport,"create",side_effect=AssertionError("unexpected transfer")):
            self.authority.save_revision(self.project,"d"*64)
            self.client.tick(NOW,online=True)
            self.assertEqual(self.client.history()["records"],[])
        self.assertEqual(self.counts(),(0,0,0))
        with self.assertRaises(s.SyncError):
            s.MockSyncClient(self.root/"denied",self.authority,self.transport)

    def test_noncanonical_queue_path_rejected(self):
        # A real noncanonical path without relying on administrator symlink
        # privileges on Windows: parent traversal to an existing directory.
        target=self.root/"alias-target"
        target.mkdir()
        alias=self.root/"client"/".."/"alias-target"
        self.assertNotEqual(alias,alias.resolve(strict=True))
        with self.assertRaisesRegex(s.SyncError,"Mock queue unavailable"):
            s.MockSyncClient(alias,self.authority,self.transport,synthetic=True)
        self.assertFalse((target/"mock_sync.sqlite3").exists())

    def test_preview_confirmation_exact_and_scope(self):
        p=self.preview()
        self.assertEqual(p["destination"],s.DESTINATION)
        self.assertEqual(p["fields"],["timing"])
        self.assertGreater(p["estimated_bytes"],0)
        self.assertEqual(p["retention_seconds"],s.RETENTION_SECONDS)
        self.assertEqual(p["consent_version"],1)
        self.assertEqual(self.client.history()["records"],[])
        for field,value in (("estimated_bytes",1),("revision","d"*64),("policy","new"),
                            ("destination","live"),("scopes",["text"]),("retention_seconds",999)):
            changed={**p,field:value}
            with self.assertRaises(s.SyncError):
                self.client.confirm(changed,NOW+1,explicit=True,rights=True)
        with self.assertRaises(s.SyncError):
            self.client.confirm(p,NOW+1,explicit=True)
        with self.assertRaises(s.SyncError):
            self.client.confirm(p,NOW+1,rights=True)
        event=self.client.confirm(p,NOW+1,explicit=True,rights=True)
        self.assertEqual(self.client.confirm(p,NOW+1,explicit=True,rights=True),event)
        self.assertEqual(len(self.client.history()["records"]),1)
        self.assertEqual(self.counts(),(0,0,0))

    def test_unselected_text_media_names_not_sent(self):
        event=self.queue()
        self.client.pause(False)
        seen=[]
        original=self.transport.create
        def capture(manifest,body):
            seen.append((manifest,body))
            return original(manifest,body)
        with patch.object(self.transport,"create",side_effect=capture),patch("socket.socket",side_effect=AssertionError("network forbidden")):
            self.client.tick(NOW+2,online=True)
        self.assertEqual(self.row(event)["state"],"acknowledged")
        self.assertEqual(len(seen),1)
        manifest,body=seen[0]
        obj=json.loads(body)
        self.assertEqual(set(obj["payload"]),{"timing"})
        self.assertEqual(obj["consent"]["destination"],"authorized_share")
        self.assertNotEqual(obj["event_id"],self.local)
        self.assertEqual(self.record["consent"]["destination"],"local_only")
        for canary in (TEXT_CANARY,FILENAME_CANARY,MEDIA_CANARY,"injected-test-credential"):
            self.assertNotIn(canary,body.decode()+json.dumps(manifest)+json.dumps(self.client.history()))
        self.assertNotIn("body",self.row(event))
        with closing(sqlite3.connect(self.client.db)) as con:
            self.assertIsNone(con.execute("SELECT body FROM queue").fetchone()[0])
        # Unknown extra file field is rejected, not stripped into a share.
        bad=copy.deepcopy(self.record);bad["filename"]=FILENAME_CANARY
        with self.assertRaises(s.SyncError):
            self.authority.seed_review(bad)

    def test_explicit_text_scope_only_and_no_audio(self):
        for scopes in ([],["audio"],["features"],["timing","timing"],["text"]):
            with self.assertRaises(s.SyncError):
                self.preview(scopes=scopes)
        # Corrected timing cannot drop timing, but separate text+timing allowed.
        event=self.queue(scopes=["timing","text"])
        self.client.pause(False);self.client.tick(NOW+2,online=True)
        with closing(sqlite3.connect(self.service.db)) as con:
            body=con.execute("SELECT body FROM accepted").fetchone()[0]
        self.assertIn(TEXT_CANARY,body.decode())
        self.assertEqual(self.row(event)["state"],"acknowledged")

    def test_offline_restart_pause_and_ack(self):
        event=self.queue()
        self.client.tick(NOW+2,online=False)
        self.client=self.reopen()
        self.client.tick(NOW+3,online=True)
        self.assertEqual(self.row(event)["state"],"queued")
        self.assertEqual(self.counts(),(0,0,0))
        self.client.pause(False)
        self.client.tick(NOW+4,online=True)
        receipt=self.row(event)["ack"]
        self.client=self.reopen()
        self.client.tick(NOW+5,online=True)
        self.assertEqual(self.row(event)["ack"],receipt)
        self.assertEqual(self.counts(),(1,0,1))

    def test_timeout_after_acceptance_restart_status_idempotent(self):
        event=self.queue();self.client.pause(False)
        original=self.transport.create
        def lost(manifest,body):
            original(manifest,body)
            raise TimeoutError()
        with patch.object(self.transport,"create",side_effect=lost):
            self.client.tick(NOW+2,online=True)
        self.assertEqual(self.row(event)["state"],"retry")
        self.assertEqual(self.counts(),(1,0,1))
        self.client=self.reopen()
        self.client.tick(NOW+3,online=True)
        self.assertEqual(self.row(event)["state"],"retry")
        with patch.object(self.transport,"create",side_effect=AssertionError("duplicate transfer")):
            self.client.tick(NOW+4,online=True)
        self.assertEqual(self.row(event)["state"],"acknowledged")
        self.assertEqual(self.counts(),(1,0,1))
        self.assertEqual(self.row(event)["ack"],self.transport.status(event)["acknowledgement_id"])

    def test_partial_transfer_resume(self):
        event=self.queue();self.client.pause(False)
        def partial(manifest,body):
            self.service.begin(self.transport.credential,manifest)
            self.service.append(self.transport.credential,event,0,body[:10])
            raise TimeoutError()
        with patch.object(self.transport,"create",side_effect=partial):
            self.client.tick(NOW+2,online=True)
        self.assertEqual(self.counts(),(1,1,0))
        self.client=self.reopen();self.client.tick(NOW+4,online=True)
        self.assertEqual(self.row(event)["state"],"acknowledged")
        self.assertEqual(self.counts(),(1,0,1))

    def test_revoke_during_retry_never_resend(self):
        event=self.queue();self.client.pause(False)
        original=self.transport.create
        def lost(manifest,body):
            original(manifest,body);raise TimeoutError()
        with patch.object(self.transport,"create",side_effect=lost):
            self.client.tick(NOW+2,online=True)
        self.authority.revoke(self.local)
        self.client.tick(NOW+3,online=False)
        self.assertEqual(self.row(event)["state"],"pending_deletion")
        self.assertEqual(self.counts(),(1,0,1))
        with patch.object(self.transport,"create",side_effect=AssertionError("stale transfer")):
            self.client.tick(NOW+4,online=True)
        self.assertEqual(self.row(event)["state"],"deleted_verified")
        self.assertTrue(self.row(event)["removal"])
        self.assertEqual(self.counts(),(1,0,0))

    def test_revoke_during_acceptance_schedules_deletion(self):
        event=self.queue();self.client.pause(False)
        original=self.transport.create
        def revoke(manifest,body):
            receipt=original(manifest,body);self.authority.revoke(self.local);return receipt
        with patch.object(self.transport,"create",side_effect=revoke):
            self.client.tick(NOW+2,online=True)
        self.assertEqual(self.row(event)["state"],"pending_deletion")
        self.assertTrue(self.row(event)["ack"])
        self.client.tick(NOW+3,online=True)
        self.assertEqual(self.row(event)["state"],"deleted_verified")

    def test_project_delete_unsent_vs_acknowledged(self):
        first=self.queue()
        self.client.delete_project(self.project,NOW+2)
        self.assertEqual(self.row(first)["state"],"cancelled_unsent")
        self.assertEqual(self.counts(),(0,0,0))
        self.record=local_review();self.authority.seed_review(self.record)
        self.local=self.record["event_id"];self.project=self.record["provenance"]["job_id"]
        p=self.preview(now=NOW+3)
        second=self.client.confirm(p,NOW+4,explicit=True,rights=True)
        self.client.pause(False);self.client.tick(NOW+5,online=True)
        self.client.delete_project(self.project,NOW+6);self.client.pause(True)
        self.client=self.reopen();self.client.tick(NOW+7,online=False)
        self.assertEqual(self.row(second)["state"],"pending_deletion")
        self.client.tick(NOW+8,online=True)
        self.assertEqual(self.row(second)["state"],"deleted_verified")
        self.assertEqual(self.counts(),(1,0,0))

    def test_stale_revision_and_new_policy_require_reconfirm(self):
        p=self.preview()
        self.authority.save_revision(self.project,"d"*64)
        with self.assertRaises(s.SyncError):
            self.client.confirm(p,NOW+1,explicit=True,rights=True)
        self.authority.seed_review(self.record)
        event=self.queue()
        self.authority.save_revision(self.project,"e"*64)
        self.client.pause(False);self.client.tick(NOW+2,online=True)
        self.assertEqual(self.row(event)["state"],"cancelled_unsent")
        self.assertEqual(self.counts(),(0,0,0))
        for opts in (dict(destination="live"),dict(policy="new"),dict(consent_version=2),dict(retention=s.RETENTION_SECONDS+1)):
            with self.assertRaises(s.SyncError):
                self.preview(**opts)

    def test_queue_low_disk_save_independent(self):
        self.client=self.reopen(max_bytes=1)
        p=self.preview()
        with self.assertRaises(s.SyncError):
            self.client.confirm(p,NOW+1,explicit=True,rights=True)
        self.assertEqual(self.client.history()["records"],[])
        self.client=self.reopen()
        with patch("aegisub_ai.feedback.mock_sync.shutil.disk_usage",return_value=SimpleNamespace(free=1)):
            p=self.preview()
            with self.assertRaises(s.SyncError):
                self.client.confirm(p,NOW+1,explicit=True,rights=True)
        self.authority.save_revision(self.project,"d"*64)
        self.assertIsNone(self.authority.current(self.local))
        self.assertEqual(self.counts(),(0,0,0))

    def test_bounded_retry_explicit_recovery_and_no_false_deletion(self):
        event=self.queue();self.client.pause(False)
        with patch.object(self.transport,"create",side_effect=TimeoutError()):
            now=NOW+2
            for n in range(s.MAX_ATTEMPTS):
                self.client.tick(now,online=True)
                now=self.row(event)["next_time"]
            self.assertEqual(self.row(event)["state"],"blocked")
            self.client.tick(now,online=True)
            self.assertEqual(self.row(event)["attempts"],s.MAX_ATTEMPTS)
        self.client.withdraw(event,now)
        self.client.tick(now+1,online=True)
        self.assertEqual(self.row(event)["state"],"remote_absent")
        self.assertIsNone(self.row(event)["removal"])

    def test_malformed_ack_never_counts_as_accepted(self):
        event=self.queue();self.client.pause(False)
        with patch.object(self.transport,"create",return_value=[]):
            self.client.tick(NOW+2,online=True)
        self.assertEqual(self.row(event)["state"],"retry")
        self.assertIsNone(self.row(event)["ack"])
        self.assertEqual(self.counts(),(0,0,0))
        self.client.tick(NOW+4,online=True)
        self.assertEqual(self.row(event)["state"],"acknowledged")

    def test_restart_after_crash_lease_status_reconciliation(self):
        event=self.queue();self.client.pause(False)
        # Inject an interruption after durable attempt marker and service
        # acceptance, before local acknowledgement commit; fixture DB only.
        with closing(sqlite3.connect(self.client.db)) as con:
            manifest,body=con.execute("SELECT manifest,body FROM queue").fetchone()
            con.execute("UPDATE queue SET attempted=1,attempts=1,claim=?,claim_until=? WHERE event=?",
                        (uuid4().hex,NOW+2+s.CLAIM_SECONDS,event))
            con.commit()
        receipt=self.transport.create(json.loads(manifest),body)
        self.client=self.reopen()
        self.client.tick(NOW+3,online=True)
        self.assertEqual(self.row(event)["state"],"queued")
        with patch.object(self.transport,"create",side_effect=AssertionError("duplicate transfer")):
            self.client.tick(NOW+2+s.CLAIM_SECONDS,online=True)
        self.assertEqual(self.row(event)["ack"],receipt["acknowledgement_id"])
        self.assertEqual(self.counts(),(1,0,1))

    def test_deletion_blocked_keeps_receipt_and_explicit_retry(self):
        event=self.queue();self.client.pause(False);self.client.tick(NOW+2,online=True)
        ack=self.row(event)["ack"]
        self.client.withdraw(event,NOW+3)
        now=NOW+3
        with patch.object(self.transport,"withdraw",side_effect=TimeoutError()):
            for _ in range(s.MAX_ATTEMPTS):
                self.client.tick(now,online=True)
                now=self.row(event)["next_time"]
        self.assertEqual(self.row(event)["state"],"deletion_blocked")
        self.assertEqual(self.row(event)["ack"],ack)
        self.assertIsNone(self.row(event)["removal"])
        self.client=self.reopen()
        self.assertTrue(self.client.retry(event,now))
        self.client.tick(now,online=True)
        self.assertEqual(self.row(event)["state"],"deleted_verified")
        self.assertEqual(self.row(event)["ack"],ack)

    def test_expiry_revokes_ack_and_deletion_receipt_retry(self):
        event=self.queue(retention=4);self.client.pause(False)
        self.client.tick(NOW+2,online=True)
        self.client.tick(NOW+5,online=False)
        self.assertEqual(self.row(event)["state"],"pending_deletion")
        original=self.transport.withdraw
        def lost(key):
            original(key);raise TimeoutError()
        with patch.object(self.transport,"withdraw",side_effect=lost):
            self.client.tick(NOW+6,online=True)
        self.assertEqual(self.row(event)["state"],"pending_deletion")
        self.client=self.reopen();self.client.tick(NOW+8,online=True)
        self.assertEqual(self.row(event)["state"],"deleted_verified")
        self.assertEqual(self.row(event)["removal"],self.transport.status(event)["removal_id"])
        self.assertEqual(self.counts(),(1,0,0))


if __name__=="__main__":
    unittest.main()
