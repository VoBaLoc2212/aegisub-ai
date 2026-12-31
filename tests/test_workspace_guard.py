"""Workspace guard path validation does not touch external files."""
import unittest
from pathlib import Path
from aegisub_ai.workspace_guard import inside,check_arguments,PROJECT


class WorkspaceGuardTests(unittest.TestCase):
    def test_in_workspace(self):
        self.assertTrue(inside(PROJECT,"outputs").is_relative_to(PROJECT))
        check_arguments(PROJECT,["-m","unittest","discover","-s","tests","--root=outputs/sample"])

    def test_reject_escape_and_url(self):
        for arg in ("../outside","--model=../external.pt","https://example.invalid/file"):
            with self.subTest(arg=arg),self.assertRaises(ValueError):
                check_arguments(PROJECT,[arg])
