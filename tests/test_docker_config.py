"""Static two-container safety checks; no daemon access, pull or image build."""
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


class DockerConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
        cls.front = cls.compose["services"]["frontend"]
        cls.back = cls.compose["services"]["backend"]
        cls.docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        cls.proxy = (ROOT / "docker/nginx.conf").read_text(encoding="utf-8")

    def test_only_frontend_publishes_loopback_port(self):
        self.assertEqual(set(self.compose["services"]), {"frontend", "backend"})
        self.assertEqual(self.front["ports"], ["127.0.0.1:${AEGISUB_PORT:-8765}:8080"])
        self.assertNotIn("ports", self.back)
        self.assertEqual(self.back["expose"], ["8765"])
        self.assertEqual(self.front["depends_on"], {"backend": {"condition": "service_healthy"}})
        self.assertTrue(self.compose["networks"]["studio-private"]["internal"])
        for name, svc in self.compose["services"].items():
            self.assertEqual(svc["networks"], ["studio-private"])
            self.assertEqual(svc["pull_policy"], "never")
            self.assertEqual(svc["build"]["target"], name)
            self.assertEqual(svc["image"], "aegisub-ai-" + name + ":local")
            self.assertIn("/ready", " ".join(svc["healthcheck"]["test"]))
            self.assertNotIn("network_mode", svc)

    def test_both_services_unprivileged_read_only_and_frontend_no_data(self):
        for svc in (self.front, self.back):
            self.assertTrue(svc["read_only"])
            self.assertTrue(svc["init"])
            self.assertEqual(svc["cap_drop"], ["ALL"])
            self.assertIn("no-new-privileges:true", svc["security_opt"])
            self.assertNotIn("privileged", svc)
            self.assertFalse(svc["user"].startswith("0"))
        self.assertEqual(self.front["user"], "101:101")
        self.assertEqual(self.back["user"], "1000:1000")
        self.assertNotIn("volumes", self.front)
        self.assertEqual(self.front["tmpfs"],
                         ["/tmp/nginx:rw,noexec,nosuid,nodev,size=64m,uid=101,gid=101,mode=0700"])
        self.assertNotIn("environment", self.front)
        self.assertNotIn("tmpfs", self.back)

    def test_only_backend_mounts_workspaces(self):
        expected = {
            "/workspace/models": ("./models", True),
            "/workspace/dataset": ("./dataset", True),
            "/workspace/outputs": ("./outputs", False),
        }
        self.assertEqual(len(self.back["volumes"]), len(expected))
        for mount in self.back["volumes"]:
            source, read_only = expected[mount["target"]]
            self.assertEqual(mount["type"], "bind")
            self.assertEqual(mount["source"], source)
            self.assertEqual(mount.get("read_only", False), read_only)
            self.assertFalse(mount["bind"]["create_host_path"])

    def test_offline_cache_and_separate_queue(self):
        env = self.back["environment"]
        for key in ("AEGISUB_STUDIO_CONTAINER", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "PIP_NO_INDEX"):
            self.assertEqual(env[key], "1")
        for key in (
            "HOME", "HF_HOME", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE",
            "TRANSFORMERS_CACHE", "TORCH_HOME", "XDG_CACHE_HOME",
            "PIP_CACHE_DIR", "TEMP", "TMP", "TMPDIR",
        ):
            self.assertTrue(env[key].startswith("/workspace/outputs/"), key)
        self.assertIn("--root /workspace/outputs/docker-backend", self.back["command"][-1])
        self.assertIn("--host 0.0.0.0 --port 8765", self.back["command"][-1])

    def test_narrow_context_and_independent_images(self):
        rules = (ROOT / ".dockerignore").read_text(encoding="utf-8")
        stages = re.split(r"(?m)^FROM .+ AS (frontend|backend)\s*\n", self.docker)
        targets = dict(zip(stages[1::2], stages[2::2]))
        self.assertEqual(set(targets), {"frontend", "backend"})
        front, back = targets["frontend"], targets["backend"]
        self.assertIn("COPY docker/nginx.conf", front)
        self.assertIn("frontend/studio.css frontend/studio.js", front)
        self.assertNotIn("frontend/index.html", front)
        self.assertNotIn("pip install", front)
        self.assertNotIn("COPY aegisub_ai", front)
        self.assertIn("USER 101:101", front)
        self.assertIn("https://download.pytorch.org/whl/cpu", back)
        self.assertIn("COPY frontend/index.html ./frontend/index.html", back)
        self.assertIn("USER studio", back)
        self.assertNotIn("COPY . .", self.docker)
        active = [line for line in rules.splitlines() if line and not line.startswith("#")]
        self.assertEqual(active[0], "**")
        self.assertIn("!docker/nginx.conf", active)
        for private in ("outputs", "models", "dataset", ".git", ".venv"):
            self.assertNotIn("!" + private + "/**", active)

    def test_proxy_keeps_bootstrap_same_origin_and_blocks_spoofed_hosts(self):
        proxy = self.proxy
        self.assertIn("map $http_host $studio_host_allowed", proxy)
        self.assertIn(r"~*^(127\.0\.0\.1|localhost)(:[0-9]+)?$ 1;", proxy)
        self.assertIn("if ($studio_host_allowed = 0) { return 400; }", proxy)
        self.assertIn("proxy_set_header Host $http_host;", proxy)
        self.assertIn("set $studio_backend http://backend:8765;", proxy)
        self.assertIn("proxy_pass $studio_backend;", proxy)
        self.assertIn("resolver 127.0.0.11 ipv6=off valid=10s;", proxy)
        for name in ("Forwarded", "X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-IP"):
            self.assertIn(f'proxy_set_header {name} "";', proxy)
        self.assertNotIn("proxy_set_header X-Aegisub-Key", proxy)
        self.assertNotIn("proxy_hide_header Content-Security-Policy", proxy)

    def test_exact_locale_assets_in_frontend_image_and_proxy(self):
        expected={p.stem for p in (ROOT/"frontend/locales").glob("*.json")}
        self.assertEqual(len(expected),35)
        # COPY lists exactly the 35 source catalogs, no wildcard or unrelated file.
        front=self.docker.split("FROM python:")[0]
        copied=set(re.findall(r"frontend/locales/([A-Za-z-]+)\.json",front))
        self.assertEqual(copied,expected)
        self.assertIn("frontend/i18n.js",front)
        self.assertIn("frontend/feedback_contract.js",front)
        self.assertIn("frontend/feedback_snapshot.js",front)
        self.assertIn("frontend/feedback_diff.js",front)
        self.assertIn("frontend/feedback_drafts.js",front)
        self.assertIn("frontend/history_privacy.js",front)
        self.assertIn("frontend/review_activity.js",front)
        self.assertIn("frontend/learning_status.js",front)
        self.assertNotIn("frontend/locales/*",front)
        match=re.search(r"location ~ \^/studio/assets/locales/\(([^)]+)\)\\.json\$",self.proxy)
        self.assertIsNotNone(match)
        self.assertEqual(set(match.group(1).split("|")),expected)
        self.assertIn("alias /srv/studio/locales/$1.json;",self.proxy)
        self.assertIn("default_type application/json;",self.proxy)
        self.assertIn("location /studio/assets/ { return 404; }",self.proxy)
        self.assertNotIn("location ^~ /studio/assets/",self.proxy)

    def test_proxy_serves_exact_assets_and_streams_uploads(self):
        for name in ("studio.css", "studio.js", "i18n.js", "feedback_contract.js", "feedback_snapshot.js", "feedback_diff.js", "feedback_ui.js","ass_tracks.js","ass_track_preview.js","personal_profile.js","personal_profile_ui.js","feedback_drafts.js","history_privacy.js","review_activity.js","learning_status.js"):
            self.assertIn(f"location = /studio/assets/{name}", self.proxy)
            self.assertIn(f"alias /srv/studio/{name};", self.proxy)
        self.assertIn("location /studio/assets/ { return 404; }", self.proxy)
        self.assertIn('add_header Cache-Control "no-store" always;', self.proxy)
        self.assertIn('add_header X-Content-Type-Options "nosniff" always;', self.proxy)
        self.assertIn("client_max_body_size 8200m;", self.proxy)
        self.assertIn("proxy_http_version 1.1;", self.proxy)
        self.assertIn("proxy_request_buffering off;", self.proxy)
        self.assertIn("proxy_buffering off;", self.proxy)
        self.assertIn("proxy_max_temp_file_size 0;", self.proxy)
        self.assertIn("access_log off;", self.proxy)


if __name__ == "__main__":
    unittest.main()
