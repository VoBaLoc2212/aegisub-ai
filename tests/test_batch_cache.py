import copy
import hashlib
import json
import multiprocessing
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from aegisub_ai import batch


def recognition(text=" syllable"):
    return {
        "format": "aegisub-words-1",
        "language": "en",
        "duration": 100,
        "words": [
            {
                "text": text,
                "start": 10,
                "end": 80,
                "prob": 0.9,
                "dip": 0.1,
                "segment": 0,
                "plain": False,
            }
        ],
    }


def process_prepare(cache, media, digest, config, barrier, queue, text):
    def recognize_once(*args, **kwargs):
        barrier.wait(timeout=20)
        return recognition(text)

    try:
        with patch.object(batch, "recognize", side_effect=recognize_once):
            data, cached = batch.prepare(media, digest, config, cache)
        queue.put(("ok", data, cached))
    except Exception as exc:
        queue.put(("error", type(exc).__name__, str(exc)))


class RecognitionCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)
        self.media = self.cache / "synthetic.media"
        self.config = {"language": "en"}
        self.digest = hashlib.sha256(b"synthetic-test-identity").hexdigest()
        key = hashlib.sha256(
            json.dumps([self.digest, self.config, "batch-1"], sort_keys=True).encode()
        ).hexdigest()
        self.entry = self.cache / (key + ".words.json")

    def prepare(self):
        return batch.prepare(self.media, self.digest, self.config, self.cache)

    def write(self, payload):
        self.entry.write_text(json.dumps(payload), encoding="utf-8")

    def assert_clean(self):
        self.assertEqual(list(self.cache.glob("*.part")), [])

    def test_valid_hit_and_miss(self):
        data = recognition()
        with patch.object(batch, "recognize", return_value=data) as recognize:
            self.assertEqual(self.prepare(), (data, False))
            self.assertEqual(self.prepare(), (data, True))
        recognize.assert_called_once_with(self.media, **self.config)
        self.assertEqual(json.loads(self.entry.read_text("utf-8")), data)
        self.assert_clean()

    def test_corrupt_json_encoding_and_schema_rebuild_once(self):
        data = recognition()
        variants = [
            b'{"words":', b"\xff", b"null", b"[]", b"{}", b'{"words":[]}',
            b"[" * 2000 + b"]" * 2000,
            json.dumps(data)
            .replace('"duration": 100', '"duration": 0, "duration": 100')
            .encode(),
            json.dumps(data)
            .replace('"language": "en"', '"language": "en", "extra": NaN')
            .encode(),
        ]
        for field, invalid in [
            ("duration", "100"),
            ("duration", True),
            ("duration", 0),
            ("words", {}),
            ("format", "wrong"),
            ("language", 3),
            ("language", "\ud800"),
        ]:
            candidate = copy.deepcopy(data)
            candidate[field] = invalid
            variants.append(json.dumps(candidate).encode("utf-8"))
        for field, invalid in [
            ("start", True),
            ("end", 9),
            ("end", 101),
            ("text", ""),
            ("text", "\ud800"),
            ("prob", float("nan")),
            ("dip", True),
            ("segment", -1),
            ("plain", "false"),
        ]:
            candidate = copy.deepcopy(data)
            candidate["words"][0][field] = invalid
            variants.append(json.dumps(candidate).encode("utf-8"))
        for missing in ("segment", "plain", "prob", "start"):
            candidate = copy.deepcopy(data)
            del candidate["words"][0][missing]
            variants.append(json.dumps(candidate).encode("utf-8"))
        overlapping = copy.deepcopy(data)
        overlapping["words"].append(copy.deepcopy(data["words"][0]))
        variants.append(json.dumps(overlapping).encode("utf-8"))
        for payload in variants:
            with self.subTest(payload=payload):
                self.entry.write_bytes(payload)
                with patch.object(batch, "recognize", return_value=data) as recognize:
                    self.assertEqual(self.prepare(), (data, False))
                    self.assertEqual(self.prepare(), (data, True))
                recognize.assert_called_once()
                self.assert_clean()

    def test_recognition_failure_is_not_retried_or_published(self):
        self.entry.write_bytes(b"truncated")
        error = RuntimeError("synthetic recognition failure")
        with patch.object(batch, "recognize", side_effect=error) as recognize:
            with self.assertRaisesRegex(RuntimeError, "synthetic recognition"):
                self.prepare()
        recognize.assert_called_once()
        self.assertEqual(self.entry.read_bytes(), b"truncated")
        self.assert_clean()

    def test_invalid_recognition_result_is_not_published(self):
        self.entry.write_bytes(b"truncated")
        invalid = recognition()
        del invalid["words"][0]["plain"]
        with patch.object(batch, "recognize", return_value=invalid) as recognize:
            with self.assertRaises(ValueError):
                self.prepare()
        recognize.assert_called_once()
        self.assertEqual(self.entry.read_bytes(), b"truncated")
        self.assert_clean()

    def test_real_read_failure_does_not_trigger_recognition(self):
        with (
            patch.object(Path, "read_text", side_effect=PermissionError("denied")),
            patch.object(batch, "recognize") as recognize,
        ):
            with self.assertRaises(PermissionError):
                self.prepare()
        recognize.assert_not_called()

    def test_existing_directory_is_io_failure_not_corruption(self):
        self.entry.mkdir()
        with patch.object(batch, "recognize") as recognize:
            with self.assertRaises(OSError):
                self.prepare()
        recognize.assert_not_called()
        self.assertTrue(self.entry.is_dir())

    def test_competing_valid_replacement_is_not_removed(self):
        self.entry.write_bytes(b"truncated")
        winner = recognition(" winner")

        def recognize(*args, **kwargs):
            batch.dump(self.entry, winner)
            return recognition(" local")

        with patch.object(batch, "recognize", side_effect=recognize):
            self.assertEqual(self.prepare(), (winner, False))
        self.assertEqual(json.loads(self.entry.read_text("utf-8")), winner)
        self.assert_clean()

    def test_interrupted_write_and_replace_preserve_existing_entry(self):
        self.write(recognition())
        original = self.entry.read_bytes()

        def fail(stream_value, stream, **kwargs):
            stream.write('{"incomplete":')
            raise OSError("simulated write interruption")

        with patch.object(batch.json, "dump", side_effect=fail):
            with self.assertRaisesRegex(OSError, "interruption"):
                batch.dump(self.entry, recognition(" new"))
        self.assertEqual(self.entry.read_bytes(), original)
        self.assert_clean()

        with patch.object(Path, "replace", side_effect=PermissionError("denied")):
            with self.assertRaises(PermissionError):
                batch.dump(self.entry, recognition(" new"))
        self.assertEqual(self.entry.read_bytes(), original)
        self.assert_clean()

    def test_two_concurrent_writers_publish_only_complete_entries(self):
        self.entry.write_bytes(b"truncated")
        recognition_barrier = threading.Barrier(2)
        publication_barrier = threading.Barrier(2)
        seen = []
        original_dump = json.dump

        def recognize_concurrently(*args, **kwargs):
            recognition_barrier.wait(timeout=10)
            return recognition(threading.current_thread().name)

        def write(value, stream, **kwargs):
            seen.append(stream.name)
            publication_barrier.wait(timeout=10)
            return original_dump(value, stream, **kwargs)

        with (
            patch.object(batch, "recognize", side_effect=recognize_concurrently) as recognize_mock,
            patch.object(batch.json, "dump", side_effect=write),
            ThreadPoolExecutor(max_workers=2) as executor,
        ):
            futures = [executor.submit(self.prepare) for _ in range(2)]
            results = [future.result(timeout=20) for future in futures]
        self.assertEqual(recognize_mock.call_count, 2)
        self.assertEqual(len(set(seen)), 2)
        self.assertTrue(all(not cached for _, cached in results))
        final = json.loads(self.entry.read_text("utf-8"))
        self.assertIn(final, [data for data, _ in results])
        with patch.object(batch, "recognize") as recognize_mock:
            self.assertEqual(self.prepare(), (final, True))
        recognize_mock.assert_not_called()
        self.assert_clean()

    def test_compatible_legacy_cache_and_extra_metadata(self):
        legacy = recognition()
        del legacy["language"]
        legacy["source"] = "legacy-cache"
        self.write(legacy)
        with patch.object(batch, "recognize") as recognize:
            self.assertEqual(self.prepare(), (legacy, True))
        recognize.assert_not_called()
        self.assert_clean()

    def test_native_contention_retries_only_publication_and_reports_persistent_error(self):
        self.entry.write_bytes(b"truncated")
        data = recognition()
        error = PermissionError("native Windows contention")
        error.winerror = 5
        with (
            patch.object(Path, "replace", side_effect=error) as replace,
            patch.object(batch.time, "sleep") as sleep,
            patch.object(batch, "recognize", return_value=data) as recognize,
        ):
            with self.assertRaisesRegex(PermissionError, "contention"):
                self.prepare()
        self.assertEqual(replace.call_count, 4)
        self.assertEqual(sleep.call_count, 3)
        recognize.assert_called_once()
        self.assertEqual(self.entry.read_bytes(), b"truncated")
        self.assert_clean()

    def test_two_separate_processes_with_same_cache_key(self):
        self.entry.write_bytes(b"truncated")
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(2)
        queue = context.Queue()
        processes = [
            context.Process(
                target=process_prepare,
                args=(self.cache, self.media, self.digest, self.config, barrier, queue, text),
            )
            for text in (" first", " second")
        ]
        try:
            for process in processes:
                process.start()
            results = [queue.get(timeout=30) for _ in processes]
            for process in processes:
                process.join(timeout=30)
                self.assertEqual(process.exitcode, 0)
            self.assertTrue(all(result[0] == "ok" for result in results), results)
            self.assertTrue(all(not result[2] for result in results))
            final = json.loads(self.entry.read_text("utf-8"))
            self.assertIn(final, [result[1] for result in results])
            with patch.object(batch, "recognize") as recognize:
                self.assertEqual(self.prepare(), (final, True))
            recognize.assert_not_called()
        finally:
            for process in processes:
                if process.pid is not None:
                    if process.is_alive():
                        process.terminate()
                    process.join(timeout=5)
                    process.close()
            queue.close()
            queue.join_thread()
        self.assert_clean()

    def test_failure_preserves_replacement_and_foreign_temporary_file(self):
        self.entry.write_bytes(b"truncated")
        winner = recognition(" winner")
        foreign = self.cache / "unrelated-writer.part"
        foreign.write_bytes(b"private temporary")

        def fail(*args, **kwargs):
            batch.dump(self.entry, winner)
            raise RuntimeError("simulated failed recognition")

        with patch.object(batch, "recognize", side_effect=fail) as recognize:
            with self.assertRaisesRegex(RuntimeError, "failed recognition"):
                self.prepare()
        recognize.assert_called_once()
        self.assertEqual(json.loads(self.entry.read_text("utf-8")), winner)
        self.assertEqual(foreign.read_bytes(), b"private temporary")
        self.assertEqual(list(self.cache.glob("*.part")), [foreign])
