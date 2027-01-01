"""Only synthetic job/ledger fixtures. Never inspect the real workspace store."""
import copy
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import test_feedback_queue as fixture
from aegisub_ai.backend.feedback_storage import (
    Budget, CleanupConflict, FeedbackCapacity, FeedbackFiles,
    RESERVE_PER_RECORD, queue_usage,
)
from aegisub_ai.backend.store import Store

CONFIRM = "DELETE_EXPIRED_ABANDONED_FEEDBACK_FILES"


class QueueBudgetTests(unittest.TestCase):
    setUp = fixture.FeedbackQueueTests.setUp
    tearDown = fixture.FeedbackQueueTests.tearDown
    job = fixture.FeedbackQueueTests.job
    record = fixture.FeedbackQueueTests.record
    url = fixture.FeedbackQueueTests.url
    post = fixture.FeedbackQueueTests.post
    list_receipts = fixture.FeedbackQueueTests.list_receipts

    def usage(self):
        r = self.client.get(f"/api/v1/jobs/{self.job_id}/feedback-usage", headers=fixture.HEADERS)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_aggregate_read_does_not_migrate_and_auth_required(self):
        self.assertEqual(self.client.get(f"/api/v1/jobs/{self.job_id}/feedback-usage").status_code, 401)
        u = self.usage()
        self.assertEqual(u["queue"], {"records": 0, "payload_bytes": 0, "charged_bytes": 0})
        self.assertEqual(u["managed_files"]["entries"], 0)
        self.assertFalse((self.root / "feedback-files").exists())
        with self.store.connect() as con:
            self.assertIsNone(con.execute("SELECT 1 FROM sqlite_master WHERE name='feedback_events'").fetchone())
        self.assertNotIn(str(self.root), json.dumps(u))

    def test_project_limit_idempotency_withdrawal_and_ordinary_export(self):
        with patch.dict(os.environ, {"AEGISUB_FEEDBACK_PROJECT_RECORDS": "1"}):
            a = self.record()
            first = self.post(a)
            self.assertEqual(self.post(a, 200), first)
            self.post(self.record(row=1), 507)
            # Terminal tombstone is intentionally retained; no hidden eviction.
            withdrawn = self.client.post(self.url(tail="/"+a["event_id"]+"/withdraw"),
                                         headers=fixture.HEADERS)
            self.assertEqual(withdrawn.status_code, 200)
            u = self.usage()
            self.assertEqual(u["queue"]["payload_bytes"], 0)
            self.assertEqual(u["project"]["charged_bytes"], RESERVE_PER_RECORD)
            self.assertTrue(u["collection_blocked"])
            self.assertEqual(self.client.get(f"/api/v1/jobs/{self.job_id}/render", headers=fixture.HEADERS).status_code, 200)
            # Another independent project is not blocked by this project cap.
            other = self.job(self.saved)
            self.post(self.record(job=other), job=other)

    def test_byte_capacity_distinct_from_count_and_global_limit(self):
        a = self.record()
        with patch.dict(os.environ, {"AEGISUB_FEEDBACK_PROJECT_BYTES": str(RESERVE_PER_RECORD)}):
            self.post(a, 507)
            # No revision advance or receipt for a refused submission.
            self.assertEqual(self.list_receipts(), {"current_edited_revision": None, "items": []})
        with patch.dict(os.environ, {"AEGISUB_FEEDBACK_QUEUE_RECORDS": "1"}):
            self.post(a)
            other = self.job(self.saved)
            self.post(self.record(job=other), job=other, expected=507)
            self.assertEqual(self.usage()["queue"]["records"], 1)

    def test_disk_reserve_and_bad_config_do_not_break_render(self):
        with patch("aegisub_ai.backend.feedback_storage.shutil.disk_usage",
                   return_value=shutil._ntuple_diskusage(100, 99, 1)):
            r = self.post(self.record(), 507)
            self.assertIn("disk reserve", r["detail"])
        with patch.dict(os.environ, {"AEGISUB_FEEDBACK_QUEUE_BYTES": "invalid"}):
            self.post(self.record(), 503)
            self.assertEqual(self.client.get(f"/api/v1/jobs/{self.job_id}/render", headers=fixture.HEADERS).status_code, 200)

    def test_duplicate_before_full_and_concurrent_edits_exactly_one_winner(self):
        barrier = threading.Barrier(2)
        def submit(record):
            barrier.wait(timeout=5)
            return self.client.post(self.url(), headers=fixture.HEADERS, json=record).status_code
        records = [self.record(row=0), self.record(row=1)]
        with patch.dict(os.environ, {"AEGISUB_FEEDBACK_PROJECT_RECORDS": "1"}):
            with ThreadPoolExecutor(max_workers=2) as pool:
                result = list(pool.map(submit, records))
            self.assertEqual(sorted(result), [201, 507])
            winner = records[result.index(201)]
            self.post(winner, 200)
            duplicate = copy.deepcopy(winner)
            duplicate.update(event_id=fixture.new_id(), idempotency_key=fixture.new_id())
            self.post(duplicate, 409)
            self.assertEqual(self.usage()["project"]["records"], 1)
            with self.store.connect() as con:
                self.assertEqual(con.execute("SELECT count(*) FROM feedback_revisions").fetchone()[0], 1)


class ManagedFileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="feedback-storage-")
        self.root = Path(self.temp.name)
        self.store = Store(self.root / "service")
        self.files = FeedbackFiles(self.store)
        self.files.root.mkdir()
        self.job = self.add_job("succeeded")
        self.active = self.add_job("running")
        self.outside = self.root / "untouchable"
        self.outside.mkdir()
        (self.outside / "source").write_bytes(b"private synthetic source")
        self.now = 1

    def tearDown(self):
        self.temp.cleanup()

    def add_job(self, status):
        job, _ = self.store.allocate()
        self.store.enqueue(job, "subtitles", {})
        with self.store.connect() as con:
            con.execute("UPDATE jobs SET status=? WHERE id=?", (status, job))
        return job

    def managed(self, size=10, job=None, category="staging", state="abandoned", refs=0, expires=1):
        ident = fixture.new_id()
        path = self.files.root / ident
        path.write_bytes(b"x" * size)
        self.files.register(ident, job or self.job, category, state, refs, expires)
        return path

    def test_dry_run_exact_scope_protected_references_and_actual_reclaimed(self):
        take = self.managed(11)
        keep = [
            self.managed(12, state="pending"), self.managed(13, state="transfer"),
            self.managed(14, category="diagnostics", state="retained"),
            self.managed(15, category="temporary_audio", refs=1),
            self.managed(16, category="logs", expires=2**40),
            self.managed(17, job=self.active),
            self.managed(18, job=self.add_job("succeeded")),
        ]
        unknown = self.files.root / "interrupted-unregistered"
        unknown.write_bytes(b"unknown")
        keep.append(unknown)
        before = {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in self.files.root.iterdir()}
        with self.store.connect() as con:
            records_before = con.execute("SELECT count(*) FROM feedback_files_v1").fetchone()[0]
        plan = self.files.plan(self.job)
        self.assertEqual(plan["candidate_count"], 1)
        self.assertEqual(plan["reclaimable_bytes"], 11)
        self.assertEqual(plan["categories"]["logs"]["reclaimable_bytes"], 0)
        self.assertEqual(plan["categories"]["temporary_audio"]["logical_bytes"], 15)
        self.assertEqual(before, {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in self.files.root.iterdir()})
        with self.store.connect() as con:
            self.assertEqual(con.execute("SELECT count(*) FROM feedback_files_v1").fetchone()[0], records_before)
        with self.assertRaises(CleanupConflict):
            self.files.cleanup(self.job, plan["plan_token"])
        result = self.files.cleanup(self.job, plan["plan_token"], confirmed=True)
        self.assertEqual(result["projected_reclaimed_bytes"], 11)
        self.assertEqual(result["actual_unlinked_unique_bytes"], 11)
        self.assertEqual(result["removed_files"], 1)
        self.assertFalse(take.exists())
        self.assertTrue(all(p.exists() for p in keep))
        self.assertTrue((self.outside / "source").exists())
        self.assertNotIn(str(self.root), json.dumps(plan))
        self.assertNotIn(take.name, json.dumps(plan))

    def test_hardlinks_unique_not_reclaimable_and_external_alias_safe(self):
        first = self.managed(21)
        # Link creation changes nlink; stale fingerprint must block deletion.
        second = self.files.root / fixture.new_id()
        os.link(first, second)
        self.files.register(second.name, self.job, "staging", "abandoned", 0, 1)
        os.link(first, self.outside / "alias")
        plan = self.files.plan(self.job)
        self.assertEqual(plan["logical_bytes"], 42)
        self.assertEqual(plan["unique_bytes"], 21)
        self.assertEqual(plan["reclaimable_bytes"], 0)
        self.assertEqual(self.files.cleanup(self.job, plan["plan_token"], confirmed=True)["removed_files"], 0)
        self.assertEqual((self.outside / "alias").read_bytes(), b"x"*21)

    def test_reparse_and_interrupted_directories_are_never_followed(self):
        nested = self.files.root / "nested-interrupted"
        nested.mkdir()
        (nested / "untracked").write_bytes(b"untouchable")
        # Platform-independent guard exercises Windows reparse flag even on Linux.
        from aegisub_ai.backend.feedback_storage import _plain
        self.assertFalse(_plain(type("Info", (), {"st_mode": stat.S_IFDIR,
            "st_file_attributes": getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)})()))
        link = self.files.root / fixture.new_id()
        try:
            link.symlink_to(self.outside, target_is_directory=True)
        except OSError:
            # Windows can lack symlink privileges; create a junction in the synthetic root.
            if os.name != "nt":
                raise
            import subprocess
            result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(self.outside)],
                                    capture_output=True)
            self.assertEqual(result.returncode, 0)
        plan = self.files.plan(self.job)
        self.assertEqual(plan["logical_bytes"], 0)
        self.assertEqual(plan["protected_entries"], 2)
        self.assertEqual(plan["candidate_count"], 0)
        self.files.cleanup(self.job, plan["plan_token"], confirmed=True)
        self.assertTrue((nested / "untracked").exists())
        self.assertTrue((self.outside / "source").exists())
        with self.assertRaises(CleanupConflict):
            self.files.register(link.name, self.job, "staging", "abandoned", 0, 1)
        # A linked root itself must fail closed.
        old = self.files.root
        self.files.root = link
        try:
            with self.assertRaises(CleanupConflict):
                self.files.plan(self.job)
        finally:
            self.files.root = old

    def test_stale_plan_reference_change_and_replacement(self):
        p = self.managed()
        plan = self.files.plan(self.job)
        self.files.register(p.name, self.job, "staging", "transfer", 1, 1)
        with self.assertRaises(CleanupConflict):
            self.files.cleanup(self.job, plan["plan_token"], confirmed=True)
        self.assertTrue(p.exists())
        self.files.register(p.name, self.job, "staging", "abandoned", 0, 1)
        plan = self.files.plan(self.job)
        p.write_bytes(b"changed, longer")
        with self.assertRaises(CleanupConflict):
            self.files.cleanup(self.job, plan["plan_token"], confirmed=True)
        self.assertTrue(p.exists())

    def test_stage_reserves_before_write_and_protects_pending(self):
        ident = fixture.new_id()
        small = FeedbackFiles(self.store, Budget(staging_bytes=8))
        with self.assertRaises(FeedbackCapacity):
            small.stage(ident, self.job, "temporary_audio", b"x" * 9, 1)
        self.assertFalse((self.files.root / ident).exists())
        small.stage(ident, self.job, "temporary_audio", b"x" * 8, 1)
        self.assertEqual(small.plan(self.job)["candidate_count"], 0)
        small.register(ident, self.job, "temporary_audio", "abandoned", 0, 1)
        self.assertEqual(small.plan(self.job)["reclaimable_bytes"], 8)

    def test_capacity_and_missing_registered_file(self):
        p = self.managed(8)
        smaller = FeedbackFiles(self.store, Budget(staging_bytes=4))
        other = self.files.root / fixture.new_id()
        other.write_bytes(b"x")
        with self.assertRaises(FeedbackCapacity):
            smaller.register(other.name, self.job, "staging", "pending", 1, 1)
        p.unlink()
        plan = self.files.plan(self.job)
        self.assertEqual(plan["missing_registered_entries"], 1)
        self.assertEqual(plan["candidate_count"], 0)
        self.assertTrue(other.exists())

    def test_confirmed_endpoint_only_accepts_exact_plan(self):
        from aegisub_ai.backend.api import create_app
        from fastapi.testclient import TestClient
        p = self.managed(7)
        app = create_app(self.store.root, fixture.KEY, start_worker=False)
        url = f"/api/v1/jobs/{self.job}/feedback-cleanup"
        with TestClient(app, base_url="http://localhost") as client:
            self.assertEqual(client.get(url).status_code, 401)
            plan = client.get(url, headers=fixture.HEADERS).json()
            self.assertEqual(plan["candidate_count"], 1)
            headers = {**fixture.HEADERS, "X-Feedback-Cleanup-Plan": plan["plan_token"],
                       "X-Feedback-Cleanup-Confirm": "no"}
            self.assertEqual(client.post(url, headers=headers).status_code, 400)
            self.assertTrue(p.exists())
            headers["X-Feedback-Cleanup-Confirm"] = CONFIRM
            self.assertEqual(client.post(url, headers={**headers,"X-Feedback-Cleanup-Plan":"wrong"}).status_code, 409)
            result = client.post(url, headers=headers)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["actual_unlinked_unique_bytes"], 7)
            self.assertFalse(p.exists())
