"""History deletion contract, tested only against isolated synthetic stores."""
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from aegisub_ai.backend.api import create_app
from aegisub_ai.backend.store import HistoryConflict, Store


KEY = "test-history-key-0123456789-abcdef"
HEADERS = {"X-Aegisub-Key": KEY}


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.app = create_app(self.root / "service", KEY, start_worker=False)
        self.store = self.app.state.store
        self.client = TestClient(self.app, base_url="http://localhost")

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def add(self, kind="subtitles", status="succeeded", params=None):
        job, path = self.store.allocate()
        self.store.enqueue(job, kind, params or {})
        (path / "artifacts" / "synthetic.txt").write_text("synthetic", encoding="utf-8")
        if status != "queued":
            # This fixture intentionally manipulates only the synthetic store.
            with self.store.connect() as con:
                con.execute("UPDATE jobs SET status=? WHERE id=?", (status, job))
        return job, path

    def delete(self, job):
        return self.client.delete("/api/v1/jobs/" + job, headers=HEADERS)

    def preview(self):
        return self.client.get("/api/v1/studio/history", headers=HEADERS)

    def clear(self, ids=None):
        # For tests using the complete preview, preserve read-only skipped
        # evidence while DELETE reports only requested IDs at execution.
        if ids is None:
            snap = self.preview().json()
            response = self.client.request("DELETE", "/api/v1/studio/history",
                                           headers=HEADERS, json={"ids": snap["ids"]})
            return response
        return self.client.request("DELETE", "/api/v1/studio/history",
                                   headers=HEADERS, json={"ids": ids})

    def test_single_delete_auth_and_scope(self):
        job, path = self.add(params={"temporary_video": True, "media_file": "media.mp4"})
        (path / "inputs" / "media.mp4").write_bytes(b"synthetic")
        training, training_path = self.add("train")
        dataset, dataset_path = self.add("prepare_dataset")
        sibling = self.root / "source.txt"
        sibling.write_text("keep", encoding="utf-8")
        self.assertEqual(self.client.delete("/api/v1/jobs/" + job).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/studio/history").status_code, 401)
        self.assertEqual(self.client.request("DELETE", "/api/v1/studio/history",
                                             json={"ids": [job]}).status_code, 401)
        self.assertEqual(self.client.delete("/api/v1/studio/history",
                                            headers=HEADERS).status_code, 422)
        self.assertEqual(self.delete("../oops").status_code, 404)
        self.assertEqual(self.delete("invalid").status_code, 404)
        self.assertEqual(self.delete(training).status_code, 409)
        self.assertEqual(self.delete(dataset).status_code, 409)
        result = self.delete(job)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json(), {"deleted": [job], "skipped": [], "cleanup_pending": []})
        self.assertIsNone(self.store.get(job))
        self.assertFalse(path.exists())
        self.assertTrue(training_path.exists() and dataset_path.exists())
        self.assertEqual(sibling.read_text(), "keep")
        self.assertEqual(self.delete(job).status_code, 404)
        with self.store.connect() as con:
            self.assertIsNone(con.execute(
                "SELECT 1 FROM temporary_videos WHERE job_id=?", (job,)).fetchone())

    def test_clear_only_studio_terminal_including_retry_chains(self):
        base, base_path = self.add()
        retry, retry_path = self.add("retry_check", params={"source_job_id": base, "media_source_id": base})
        revision, revision_path = self.add(params={"source_job_id": base, "media_source_id": base,
                                                    "retry_job_id": retry})
        running, running_path = self.add(status="running")
        queued, queued_path = self.add(status="queued")
        training, training_path = self.add("train")
        dataset, dataset_path = self.add("prepare_dataset")
        standalone, standalone_path = self.add("karaoke", "failed")
        self.assertEqual(self.delete(base).status_code, 409)
        self.assertEqual(self.delete(retry).status_code, 409)
        self.assertEqual(self.delete(running).status_code, 409)
        self.assertEqual(self.delete(queued).status_code, 409)
        snap = self.preview().json()
        self.assertEqual(set(snap["ids"]), {base, retry, revision, standalone})
        self.assertEqual({x["id"]: x["reason"] for x in snap["skipped"]},
                         {running: "active", queued: "active"})
        r = self.clear(snap["ids"])
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual(set(d["deleted"]), {base, retry, revision, standalone})
        self.assertEqual(d["skipped"], [])
        self.assertEqual(d["cleanup_pending"], [])
        for path in (base_path, retry_path, revision_path, standalone_path):
            self.assertFalse(path.exists())
        for path in (running_path, queued_path, training_path, dataset_path):
            self.assertTrue(path.exists())
        self.assertEqual(set(row["id"] for row in self.store.list()), {running, queued, training, dataset})

    def test_active_retry_protects_transitive_sources(self):
        base, base_path = self.add()
        retry, retry_path = self.add("retry_check", params={"source_job_id": base})
        revision, revision_path = self.add(status="queued", params={"retry_job_id": retry})
        unused, _ = self.add()
        snap = self.preview().json()
        self.assertEqual(snap["ids"], [unused])
        r = self.clear(snap["ids"]).json()
        self.assertEqual(r["deleted"], [unused])
        self.assertEqual({x["id"]: x["reason"] for x in snap["skipped"]},
                         {revision: "active", retry: "dependency", base: "dependency"})
        self.assertTrue(base_path.exists() and retry_path.exists() and revision_path.exists())
        self.assertEqual(self.delete(base).status_code, 409)

    def test_confirmed_snapshot_never_expands_and_revalidates(self):
        eligible, _ = self.add()
        stale, _ = self.add()
        later, later_path = self.add(status="queued")
        snap = self.preview().json()
        self.assertEqual(set(snap["ids"]), {eligible, stale})
        # After confirmation opens, a new terminal job appears, a queued
        # job finishes, and a new retry now protects a previously eligible job.
        new, new_path = self.add()
        with self.store.connect() as con:
            con.execute("UPDATE jobs SET status='succeeded' WHERE id=?", (later,))
        self.assertEqual(self.delete(stale).status_code, 200)
        retry, retry_path = self.add("retry_check", status="queued",
                                     params={"source_job_id": eligible})
        r = self.clear(snap["ids"])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["deleted"], [])
        self.assertEqual({x["id"]: x["reason"] for x in r.json()["skipped"]},
                         {eligible: "dependency", stale: "missing"})
        self.assertTrue(new_path.exists() and later_path.exists() and retry_path.exists())
        self.assertIsNotNone(self.store.get(new))
        self.assertIsNotNone(self.store.get(later))
        self.assertEqual(self.clear([eligible, eligible]).status_code, 409)
        self.assertEqual(self.clear(["../escape"]).status_code, 409)

    def test_enqueue_rechecks_dependency_after_delete(self):
        base, _ = self.add()
        allocated, _ = self.store.allocate()
        self.assertEqual(self.delete(base).status_code, 200)
        with self.assertRaises(HistoryConflict):
            self.store.enqueue(allocated, "retry_check", {"source_job_id": base})
        self.assertIsNone(self.store.get(allocated))

    def test_move_failure_rolls_back_entire_eligible_batch(self):
        left, left_path = self.add()
        right, right_path = self.add()
        last = sorted((left, right))[1]
        original_replace = os.replace
        def move(source, target):
            if source.name == last and target.name.startswith(".deleted-"):
                raise PermissionError("synthetic lock")
            return original_replace(source, target)
        with patch("aegisub_ai.backend.store.os.replace", side_effect=move):
            r = self.clear()
        self.assertEqual(r.status_code, 409, r.text)
        self.assertTrue(left_path.exists() and right_path.exists())
        self.assertIsNotNone(self.store.get(left))
        self.assertIsNotNone(self.store.get(right))
        self.assertFalse(list(self.store.jobs.glob(".deleted-*")))

    def test_database_failure_rolls_back_move(self):
        job, path = self.add()
        with self.store.connect() as con:
            con.execute("CREATE TRIGGER fail_delete BEFORE DELETE ON jobs "
                        "BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END;")
        r = self.delete(job)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIsNotNone(self.store.get(job))
        self.assertTrue(path.exists())
        self.assertFalse(self.store._quarantine(job).exists())

    def test_committed_cleanup_failure_is_reported_and_recovered(self):
        job, path = self.add()
        with patch("aegisub_ai.backend.store.shutil.rmtree", side_effect=PermissionError("locked")):
            r = self.delete(job)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["deleted"], [job])
        self.assertEqual(r.json()["cleanup_pending"], [job])
        self.assertIsNone(self.store.get(job))
        self.assertFalse(path.exists())
        self.assertTrue(self.store._quarantine(job).is_dir())
        Store(self.store.root)  # recover committed tombstone
        self.assertFalse(self.store._quarantine(job).exists())
        with self.store.connect() as con:
            self.assertEqual(con.execute("SELECT count(*) FROM history_gc").fetchone()[0], 0)

    def test_uncommitted_quarantine_recovery_and_unknown_paths_not_purged(self):
        job, path = self.add()
        self.store._quarantine(job).parent.mkdir(exist_ok=True)
        os.replace(path, self.store._quarantine(job))
        unknown = self.store.jobs / (".deleted-" + "a" * 32)
        unknown.mkdir()
        (unknown / "keep.txt").write_text("keep", encoding="utf-8")
        other = Store(self.store.root)
        self.assertIsNotNone(other.get(job))
        self.assertTrue(path.exists())
        self.assertFalse(other._quarantine(job).exists())
        self.assertEqual((unknown / "keep.txt").read_text(), "keep")

    @unittest.skipUnless(os.name == "nt", "Windows junction test")
    def test_windows_junction_is_never_traversed(self):
        job, path = self.add()
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "protected.txt").write_text("preserve", encoding="utf-8")
        link = path / "inputs" / "junction"
        result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J",
                                 str(link), str(outside)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode != 0:
            self.skipTest("Windows junction creation unavailable")
        try:
            self.assertEqual(self.delete(job).status_code, 409)
            self.assertEqual(self.preview().json()["skipped"],
                             [{"id": job, "reason": "unsafe_or_unavailable"}])
            self.assertEqual((outside / "protected.txt").read_text(), "preserve")
        finally:
            link.rmdir()  # remove only the synthetic junction, not its target

    def test_reparse_point_guard_is_fail_closed(self):
        job, path = self.add()
        nested = path / "artifacts" / "synthetic.txt"
        with patch("aegisub_ai.backend.store.is_link",
                   side_effect=lambda p: p == nested):
            self.assertEqual(self.delete(job).status_code, 409)
            self.assertEqual(self.clear().json()["deleted"], [])
        self.assertTrue(nested.exists())

    def test_unsafe_symlink_job_and_nested_symlink_are_not_followed(self):
        first, first_path = self.add()
        second, second_path = self.add()
        protected = self.root / "outside"
        protected.mkdir()
        (protected / "keep.txt").write_text("keep", encoding="utf-8")
        try:
            # On Windows symlink creation may require Developer Mode/admin.
            link = second_path / "inputs" / "escape"
            link.symlink_to(protected, target_is_directory=True)
            first_path.rename(self.root / "temporary-original")
            first_path.symlink_to(protected, target_is_directory=True)
        except OSError:
            self.skipTest("Symlink creation unavailable on this host")
        self.assertEqual(self.delete(first).status_code, 409)
        self.assertEqual(self.delete(second).status_code, 409)
        snap = self.preview().json()
        self.assertEqual(snap["ids"], [])
        self.assertEqual({x["reason"] for x in snap["skipped"]}, {"unsafe_or_unavailable"})
        self.assertEqual((protected / "keep.txt").read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
