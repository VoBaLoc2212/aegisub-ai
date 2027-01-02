"""SEC03 support: bounded synthetic SQLite sidecar transition regression."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from aegisub_ai.backend.path_boundary import PathBoundaryError, owned_path, sqlite_sidecar
from aegisub_ai.backend.store import Store
from tests.test_sec03_path_boundaries import fake_reparse

NAMES = ("jobs.sqlite3-wal", "jobs.sqlite3-shm", "jobs.sqlite3-journal")


class SidecarRaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_missing_sidecar_never_resolves_absent_leaf(self):
        # Reproduce the observed old exception: non-strict canonicalization
        # of a transient, absent leaf produces an inconsistent spelling.
        original = Path.resolve
        calls = []

        def transient(path, *args, **kwargs):
            if path.parent == self.root and path.name in NAMES:
                calls.append(path)
                return path.with_name(path.name.upper())
            return original(path, *args, **kwargs)

        with patch.object(Path, "resolve", transient):
            # Demonstrate the previous Store.connect call fails in this
            # exact schedule, rather than testing only the replacement.
            with self.assertRaisesRegex(PathBoundaryError, "Noncanonical path"):
                owned_path(self.root, NAMES[0], kind="file", missing_ok=True)
            calls.clear()
            for name in NAMES:
                self.assertEqual(sqlite_sidecar(self.root, name), self.root / name)
        self.assertEqual(calls, [])

    def test_existing_sidecar_disappears_during_strict_resolve(self):
        leaf = self.root / NAMES[0]
        leaf.write_bytes(b"synthetic")
        original = Path.resolve
        calls = []

        def transient(path, *args, **kwargs):
            if path == leaf:
                self.assertTrue(kwargs.get("strict"))
                calls.append(path)
                leaf.unlink()
            return original(path, *args, **kwargs)

        with patch.object(Path, "resolve", transient):
            self.assertEqual(sqlite_sidecar(self.root, leaf.name), leaf)
        self.assertEqual(calls, [leaf])
        self.assertFalse(leaf.exists())

    def test_sidecar_disappears_after_resolve_and_stale_spelling_not_used(self):
        leaf = self.root / NAMES[1]
        leaf.write_bytes(b"synthetic")
        original = Path.resolve

        def transient(path, *args, **kwargs):
            if path == leaf:
                leaf.unlink()
                return path.with_name(path.name.upper())
            return original(path, *args, **kwargs)

        with patch.object(Path, "resolve", transient):
            self.assertEqual(sqlite_sidecar(self.root, leaf.name), leaf)
        self.assertFalse(leaf.exists())

    def test_sidecar_appears_before_missing_confirmation(self):
        leaf = self.root / NAMES[2]
        original = Path.lstat
        calls = []

        def transient(path):
            if path == leaf:
                calls.append(path)
                if len(calls) == 1:
                    leaf.write_bytes(b"synthetic")
                    raise FileNotFoundError()
            return original(path)

        with patch.object(Path, "lstat", transient):
            self.assertEqual(sqlite_sidecar(self.root, leaf.name), leaf)
        self.assertGreaterEqual(len(calls), 4)

    def test_stable_alias_and_unstable_leaf_fail_closed(self):
        leaf = self.root / NAMES[0]
        leaf.write_bytes(b"synthetic")
        original = Path.resolve

        def alias(path, *args, **kwargs):
            if path == leaf:
                return path.with_name(path.name.upper())
            return original(path, *args, **kwargs)

        with patch.object(Path, "resolve", alias), self.assertRaises(PathBoundaryError):
            sqlite_sidecar(self.root, leaf.name)

        calls = []

        def unresolved(path, *args, **kwargs):
            if path == leaf:
                calls.append(path)
                raise FileNotFoundError()
            return original(path, *args, **kwargs)

        with patch.object(Path, "resolve", unresolved), self.assertRaises(PathBoundaryError):
            sqlite_sidecar(self.root, leaf.name)
        self.assertEqual(len(calls), 4)

    def test_forbidden_name_type_reparse_and_root(self):
        for name in ("jobs.sqlite3", "../escape", "jobs.sqlite3-WAL", "other"):
            with self.subTest(name=name), self.assertRaises(PathBoundaryError):
                sqlite_sidecar(self.root, name)
        leaf = self.root / NAMES[0]
        leaf.mkdir()
        with self.assertRaises(PathBoundaryError):
            sqlite_sidecar(self.root, leaf.name)
        leaf.rmdir()
        leaf.write_bytes(b"synthetic")
        with fake_reparse(leaf), self.assertRaises(PathBoundaryError):
            sqlite_sidecar(self.root, leaf.name)
        with fake_reparse(self.root), self.assertRaises(PathBoundaryError):
            sqlite_sidecar(self.root, leaf.name)

    def test_sidecar_hardlink_rejected(self):
        original = self.root / "other"
        original.write_bytes(b"synthetic")
        leaf = self.root / NAMES[1]
        try:
            os.link(original, leaf)
        except OSError:
            self.skipTest("Hardlinks unavailable on this host")
        with self.assertRaises(PathBoundaryError):
            sqlite_sidecar(self.root, leaf.name)
        self.assertEqual(original.read_bytes(), b"synthetic")

    def test_store_connect_ignores_only_absent_sidecar_realpath(self):
        store = Store(self.root / "service")
        original = Path.resolve

        def transient(path, *args, **kwargs):
            if path.parent == store.root and path.name in NAMES and not path.exists():
                return path.with_name(path.name.upper())
            return original(path, *args, **kwargs)

        with patch.object(Path, "resolve", transient):
            with store.connect() as con:
                self.assertEqual(con.execute("SELECT count(*) FROM jobs").fetchone()[0], 0)

    @staticmethod
    def native_denial(code):
        exc = PermissionError(13, "synthetic sidecar contention")
        exc.winerror = code
        return exc

    def test_native_resolve_contention_retries_then_verifies(self):
        leaf = self.root / NAMES[1]
        leaf.write_bytes(b"synthetic")
        original = Path.resolve
        for code in (5, 32, 33):
            with self.subTest(code=code):
                calls = []

                def transient(path, *args, **kwargs):
                    if path == leaf:
                        self.assertTrue(kwargs.get("strict"))
                        calls.append(path)
                        if len(calls) == 1:
                            raise self.native_denial(code)
                    return original(path, *args, **kwargs)

                with patch.object(Path, "resolve", transient):
                    self.assertEqual(sqlite_sidecar(self.root, leaf.name), leaf)
                self.assertEqual(len(calls), 2)

    def test_native_resolve_persistent_or_other_denial_fails_closed(self):
        leaf = self.root / NAMES[1]
        leaf.write_bytes(b"synthetic")
        original = Path.resolve
        for code, attempts in ((5, 4), (32, 4), (33, 4), (123, 1), (None, 1)):
            with self.subTest(code=code):
                calls = []

                def denied(path, *args, **kwargs):
                    if path == leaf:
                        calls.append(path)
                        if code is None:
                            raise PermissionError(13, "generic denial")
                        raise self.native_denial(code)
                    return original(path, *args, **kwargs)

                with patch.object(Path, "resolve", denied), self.assertRaises(PermissionError):
                    sqlite_sidecar(self.root, leaf.name)
                self.assertEqual(len(calls), attempts)

    def test_native_resolve_retry_rejects_alias_and_replaced_leaf(self):
        leaf = self.root / NAMES[1]
        leaf.write_bytes(b"synthetic")
        original = Path.resolve
        calls = []

        def alias(path, *args, **kwargs):
            if path == leaf:
                calls.append(path)
                if len(calls) == 1:
                    raise self.native_denial(5)
                return path.with_name(path.name.upper())
            return original(path, *args, **kwargs)

        with patch.object(Path, "resolve", alias), self.assertRaises(PathBoundaryError):
            sqlite_sidecar(self.root, leaf.name)
        self.assertEqual(len(calls), 2)

        def replace_with_directory(path, *args, **kwargs):
            if path == leaf:
                leaf.unlink()
                leaf.mkdir()
                raise self.native_denial(5)
            return original(path, *args, **kwargs)

        with patch.object(Path, "resolve", replace_with_directory), self.assertRaises(PathBoundaryError):
            sqlite_sidecar(self.root, leaf.name)

    def test_native_resolve_retry_rechecks_root_and_leaf_reparse(self):
        leaf = self.root / NAMES[1]
        leaf.write_bytes(b"synthetic")
        original_resolve = Path.resolve
        original_lstat = Path.lstat
        for target in (self.root, leaf):
            with self.subTest(target=target.name):
                denied = False

                def transient(path, *args, **kwargs):
                    nonlocal denied
                    if path == leaf and not denied:
                        denied = True
                        raise self.native_denial(5)
                    return original_resolve(path, *args, **kwargs)

                def redirected(path):
                    info = original_lstat(path)
                    if denied and path == target:
                        return SimpleNamespace(
                            st_mode=info.st_mode, st_nlink=info.st_nlink,
                            st_file_attributes=0x400,
                        )
                    return info

                with patch.object(Path, "resolve", transient), patch.object(
                        Path, "lstat", redirected), self.assertRaises(PathBoundaryError):
                    sqlite_sidecar(self.root, leaf.name)
                self.assertTrue(denied)
