"""SEC02 synthetic stream-selector boundaries; no real media or ASR model."""
import io
import os
import sys
import unittest
import wave
from enum import IntEnum
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace, ModuleType
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from aegisub_ai import recognize as rec
from aegisub_ai import __main__ as cli

ROOT = Path(__file__).resolve().parents[1]


def silent_wav():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", ""))
        out.writeframes(bytes(3200))
    return buffer.getvalue()


class PoisonInt(int):
    def __format__(self, fmt):
        raise AssertionError("caller formatting must not run")

    def __str__(self):
        raise AssertionError("caller conversion must not run")


class SelectEnum(IntEnum):
    TRACK = 1


class SEC02Tests(unittest.TestCase):
    def setUp(self):
        outputs = ROOT / "outputs"
        outputs.mkdir(exist_ok=True)
        tmp = TemporaryDirectory(prefix="sec02-synthetic-", dir=outputs)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.media = self.folder / "clip \u0111 \u97f3 & -test (synthetic).wav"
        self.media.write_bytes(silent_wav())

    def test_reject_invalid_types_and_range_before_path_or_spawn(self):
        values = (False, True, None, 1.0, "1", "0:a:1", "0 -map 1", "-1",
                  "0&echo invalid", [], {}, b"0", -1, 101, 2**100,
                  PoisonInt(1), SelectEnum.TRACK, np.int64(1))
        with patch.object(rec, "ffmpeg_executable") as ff, patch.object(rec.subprocess, "run") as spawn:
            for value in values:
                with self.subTest(value_type=type(value).__name__):
                    with self.assertRaisesRegex(ValueError, "Audio track"):
                        rec.decode(self.folder / "absent.wav", value)
            ff.assert_not_called()
            spawn.assert_not_called()

    def test_every_valid_index_is_server_owned_exact_selector(self):
        for selector in range(rec.MAX_AUDIO_TRACK + 1):
            self.assertEqual(rec.audio_stream_selector(selector), f"0:a:{selector}")

    def test_separate_fixed_arguments_and_vocals_modes(self):
        executable = self.folder / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        executable.touch()
        completed = SimpleNamespace(returncode=0, stdout=np.zeros(8, dtype="<f4").tobytes(), stderr=b"")
        with patch.object(rec.shutil, "which", return_value=str(executable)),                 patch.object(rec.subprocess, "run", return_value=completed) as spawn:
            self.assertEqual(rec.decode(self.media, 100).size, 8)
            args, kwargs = spawn.call_args
            self.assertEqual(args[0], [
                str(executable.resolve()), "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
                "-i", str(self.media.resolve()), "-map", "0:a:100", "-vn", "-sn", "-dn",
                "-af", "aresample=16000:async=1:first_pts=0", "-ac", "1", "-ar", "16000",
                "-f", "f32le", "pipe:1"])
            self.assertEqual(kwargs, dict(capture_output=True, check=False, shell=False))
            with patch("aegisub_ai.vocals.isolate", return_value=np.zeros(4)) as isolate:
                self.assertEqual(rec.decode(self.media, 0, True).size, 4)
                args, kwargs = spawn.call_args
                self.assertEqual(args[0][args[0].index("-map") + 1], "0:a:0")
                self.assertEqual(args[0][args[0].index("-ac") + 1], "2")
                self.assertEqual(args[0][args[0].index("-ar") + 1], "44100")
                self.assertFalse(kwargs["shell"])
                isolate.assert_called_once()

    def test_windows_batch_binary_and_unavailable_binary_rejected(self):
        missing = str(self.folder / "missing.exe")
        with patch.object(rec.shutil, "which", return_value=missing),                 patch.object(rec.subprocess, "run") as spawn:
            with self.assertRaisesRegex(ValueError, "unavailable"):
                rec.decode(self.media, 0)
            spawn.assert_not_called()
        if os.name == "nt":
            binary = self.folder / "ffmpeg.cmd"
            binary.write_text("@rem synthetic placeholder", encoding="utf-8")
            with patch.object(rec.shutil, "which", return_value=str(binary)),                     patch.object(rec.subprocess, "run") as spawn:
                with self.assertRaisesRegex(ValueError, "invalid"):
                    rec.decode(self.media, 0)
                spawn.assert_not_called()

    def test_cli_invalid_selector_fails_before_recognition_or_output(self):
        dest = self.folder / "output.ass"
        for track in ("-1", "101", "0:a:0", "0 -map 1"):
            argv = ["aegisub_ai", "time", str(self.media), "--track=" + track, "-o", str(dest)]
            with patch.object(sys, "argv", argv), patch.object(cli, "recognize") as recognize,                     patch("sys.stderr", io.StringIO()):
                with self.assertRaises(SystemExit) as result:
                    cli.main()
                self.assertEqual(result.exception.code, 2)
                recognize.assert_not_called()
                self.assertFalse(dest.exists())

    def test_v2_cli_invalid_selector_fails_at_parser(self):
        from aegisub_ai.v2 import __main__ as v2
        dest = self.folder / "output.ass"
        for selector in ("-1", "101", "0:a:0", "0 -map 1"):
            argv = ["aegisub_ai.v2", "auto", str(self.media), "--track=" + selector, "-o", str(dest)]
            with patch.object(sys, "argv", argv), patch("sys.stderr", io.StringIO()):
                with self.assertRaises(SystemExit) as result:
                    v2.main()
                self.assertEqual(result.exception.code, 2)
                self.assertFalse(dest.exists())

    def test_authenticated_legacy_http_routes_reject_selector_before_handlers(self):
        import app as legacy
        fake_auto = ModuleType("aegisub_ai.v2.automatic")
        fake_align = ModuleType("aegisub_ai.v2.align")
        def no_model(*args, **kwargs):
            raise AssertionError("invalid request must not reach model")
        fake_auto.run_auto = fake_align.run = no_model
        with patch.object(legacy, "recognize", side_effect=no_model) as recognize,                 patch.dict(sys.modules, {"aegisub_ai.v2.automatic": fake_auto,
                                         "aegisub_ai.v2.align": fake_align}):
            with TestClient(legacy.app, base_url="http://localhost") as client:
                for path in ("/read", "/v2/auto", "/v2/align"):
                    for selector in ("-1", "101", "0:a:0", "0&echo invalid", "true"):
                        response = client.post(path, headers={"x-aegisub": legacy.TOKEN},
                                               data={"track":selector, "lyrics":"synthetic"},
                                               files={"media":("synthetic.wav",silent_wav(),"audio/wav")})
                        self.assertEqual(response.status_code, 422, (path, selector))
                recognize.assert_not_called()

    def test_persistent_authenticated_job_api_rejects_before_queue(self):
        from aegisub_ai.backend.api import create_app
        key = "synthetic-sec02-key-012345678901234567"
        app = create_app(self.folder / "service", key, start_worker=False)
        headers = {"X-Aegisub-Key": key}
        with TestClient(app, base_url="http://localhost") as client:
            initial = client.get("/api/v1/jobs", headers=headers).json()
            for selector in ("-1", "101", "0:a:0", "0&echo invalid", "true"):
                response = client.post("/api/v1/subtitles/jobs", headers=headers,
                                       data={"track":selector, "mode":"recognize"},
                                       files={"media":("synthetic.wav",silent_wav(),"audio/wav")})
                self.assertEqual(response.status_code, 422)
            self.assertEqual(client.get("/api/v1/jobs", headers=headers).json(), initial)

    def test_real_decode_and_http_silence_preserve_path_and_no_model(self):
        # Real FFmpeg, non-musical synthetic silence, never load model weights.
        decoded = rec.decode(self.media, 0)
        self.assertEqual(decoded.size, 1600)
        self.assertFalse(np.any(decoded))
        # Real stereo/rate decode; substitute only the optional model stage.
        with patch("aegisub_ai.vocals.isolate", return_value=np.zeros(1600)) as isolate:
            self.assertEqual(rec.decode(self.media, 0, True).size, 1600)
            raw, executable = isolate.call_args.args
            self.assertEqual(raw.size, 8820)
            self.assertFalse(np.any(raw))
            self.assertTrue(Path(executable).is_absolute())
        import app as legacy
        with patch.object(rec, "engine", side_effect=AssertionError("model must not load")) as engine:
            with TestClient(legacy.app, base_url="http://localhost") as client:
                response = client.post("/read", headers={"x-aegisub":legacy.TOKEN},
                                       data={"track":"0"},
                                       files={"media":("synthetic.wav",silent_wav(),"audio/wav")})
                self.assertEqual(response.status_code, 400)
                self.assertIn("im lặng", response.json()["error"])
                engine.assert_not_called()


if __name__ == "__main__":
    unittest.main()
