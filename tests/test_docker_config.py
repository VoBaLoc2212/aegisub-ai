"""Static Compose safety checks; no daemon access or image build is required."""

import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class DockerConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
        cls.service = cls.compose["services"]["studio"]

    def test_host_port_is_loopback_and_local_image_only(self):
        self.assertEqual(list(self.compose["services"]), ["studio"])
        self.assertEqual(self.service["ports"], ["127.0.0.1:${AEGISUB_PORT:-8765}:8765"])
        self.assertEqual(self.service["pull_policy"], "never")
        self.assertTrue(self.compose["networks"]["studio-private"]["internal"])
        self.assertEqual(self.service["networks"], ["studio-private"])

    def test_only_workspace_bind_mounts_and_no_root_writes(self):
        expected = {
            "/workspace/models": ("./models", True),
            "/workspace/dataset": ("./dataset", True),
            "/workspace/outputs": ("./outputs", False),
        }
        self.assertEqual(len(self.service["volumes"]), len(expected))
        for mount in self.service["volumes"]:
            source, read_only = expected[mount["target"]]
            self.assertEqual(mount["type"], "bind")
            self.assertEqual(mount["source"], source)
            self.assertEqual(mount.get("read_only", False), read_only)
            self.assertFalse(mount["bind"]["create_host_path"])
        self.assertTrue(self.service["read_only"])
        self.assertEqual(self.service["cap_drop"], ["ALL"])
        self.assertIn("no-new-privileges:true", self.service["security_opt"])
        self.assertNotIn("privileged", self.service)

    def test_offline_cache_and_separate_queue(self):
        env = self.service["environment"]
        for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "PIP_NO_INDEX"):
            self.assertEqual(env[key], "1")
        for key in (
            "HOME", "HF_HOME", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE",
            "TRANSFORMERS_CACHE", "TORCH_HOME", "XDG_CACHE_HOME",
            "PIP_CACHE_DIR", "TEMP", "TMP", "TMPDIR",
        ):
            self.assertTrue(env[key].startswith("/workspace/outputs/"), key)
        self.assertIn("--root /workspace/outputs/docker-backend", self.service["command"][-1])
        self.assertIn("--host 0.0.0.0 --port 8765", self.service["command"][-1])

    def test_narrow_source_context_and_cpu_runtime(self):
        docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        rules = (ROOT / ".dockerignore").read_text(encoding="utf-8")
        self.assertIn("https://download.pytorch.org/whl/cpu", docker)
        self.assertIn("COPY frontend ./frontend", docker)
        self.assertNotIn("COPY . .", docker)
        self.assertIn("USER studio", docker)
        active = [line for line in rules.splitlines() if line and not line.startswith("#")]
        self.assertEqual(active[0], "**")
        for private in ("outputs", "models", "dataset", ".git", ".venv"):
            self.assertNotIn("!" + private + "/**", active)


if __name__ == "__main__":
    unittest.main()
