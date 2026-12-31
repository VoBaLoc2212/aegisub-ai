import importlib.util
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

import app
from aegisub_ai.ass import references
from aegisub_ai.v2.automatic import automatic_project, run_auto
from aegisub_ai.v2.japanese import kana_units, phrases
from aegisub_ai.v2.units import INITIALS, VOWELS


def segment(text, a, b, prob=0.95):
    return SimpleNamespace(
        start=a,
        end=b,
        text=text,
        words=[SimpleNamespace(probability=prob)],
        avg_logprob=-0.35,
        no_speech_prob=0.05,
    )


def scores():
    z = np.zeros((600, len(VOWELS) + len(INITIALS) + 3), dtype=np.float32)
    z[:, -3:] = -5
    for a in [20, 40, 60, 80, 100, 360, 380, 400, 420, 440]:
        z[a : a + 20, -3] = 3
        z[a, -2] = 4
        z[a + 20, -1] = 4
    return z


class AutoTests(unittest.TestCase):
    def test_kana(self):
        self.assertEqual(kana_units("キョウ"), (["kyo", "u"], False))
        self.assertEqual(kana_units("ガッコウ"), (["ga", "kko", "u"], False))
        self.assertEqual(kana_units("スーパー"), (["su", "u", "pa", "a"], False))
        self.assertEqual(kana_units("ファンタジー"), (["fan", "ta", "ji", "i"], False))
        self.assertEqual(kana_units("シンヨウ")[0], ["shin'", "yo", "u"])
        self.assertTrue(kana_units("ッ")[1])

    def test_dictionary(self):
        self.assertEqual("".join(phrases("今日は雨です。")[0][0]), "kyou wa ame desu")
        self.assertEqual("".join(phrases("学校へ行こう")[0][0]), "gakkou e ikou")
        self.assertEqual("".join(phrases("歌を歌って")[0][0]), "uta wo utatte")
        self.assertTrue(phrases("hello")[1])
        self.assertEqual(phrases("。")[0], [])

    def test_repeated_phrases_and_pauses(self):
        result = automatic_project(
            scores(),
            [segment("あいうえお", 0.4, 2.4), segment("あいうえお", 7.2, 9.2, 0.1)],
            1200,
            "kf",
        )
        a, b = result["lines"]
        self.assertEqual(a["text"], b["text"])
        self.assertLess(a["end"], b["start"])
        self.assertTrue(b["review"])
        self.assertEqual(result["transcript"][1]["rows"], [1])
        self.assertEqual(b["words"][0]["segment"], 1)
        events = [s for s in result["ass"].splitlines() if s.startswith("Dialogue:")]
        for (start, end), line in zip(references(result["ass"]), events, strict=True):
            self.assertIn(r"\kf", line)
            self.assertEqual(
                sum(map(int, re.findall(r"\\kf?(\d+)", line))), end - start
            )

    def test_no_vocals(self):
        self.assertRaises(
            ValueError, automatic_project, scores(), [segment("あいうえお", 4, 5)], 1200
        )
        self.assertRaises(ValueError, automatic_project, scores(), [], 1200)

    def test_endpoint_without_lyrics(self):
        client = TestClient(app.app, base_url="http://localhost")
        with patch(
            "aegisub_ai.v2.automatic.run_auto",
            return_value=automatic_project(
                scores(), [segment("あいうえお", 0.4, 2.4)], 1200
            ),
        ) as backend:
            res = client.post(
                "/v2/auto",
                headers={"X-Aegisub": app.TOKEN},
                files={"media": ("file.wav", b"test")},
                data={"track": "2", "size": "base", "vocals": "true"},
            )
            self.assertEqual(res.status_code, 200, res.text[:200])
            self.assertFalse(backend.call_args.args[0].exists())
            self.assertEqual(
                backend.call_args.kwargs,
                {"track": 2, "size": "base", "device": "cpu", "vocals": True, "refine": True},
            )
            self.assertEqual(set(res.json()["versions"]), {"k", "kf", "off"})

    def test_timing_only_then_render_karaoke_without_recognition(self):
        client = TestClient(app.app, base_url="http://localhost")
        header = {"X-Aegisub": app.TOKEN}
        original = automatic_project(scores(), [segment("あいうえお",0.4,2.4)],1200,"off")
        with patch("aegisub_ai.v2.automatic.run_auto",return_value=original) as backend:
            response = client.post("/v2/auto",headers=header,files={"media":("file.wav",b"test")},
                                   data={"timing_only":"true"})
            self.assertEqual(response.status_code,200,response.text[:200])
            saved=response.json()
            self.assertEqual(set(saved["versions"]),{"off"})
            self.assertEqual(backend.call_args.kwargs["tag"],"off")
            self.assertNotIn(r"\k",saved["versions"]["off"])
            rendered = client.post("/render/ass",headers=header,
                                   json={"lines":saved["lines"],"karaoke":True,"tag":"kf"})
            self.assertEqual(rendered.status_code,200,rendered.text[:200])
            self.assertIn(r"\kf",rendered.json()["ass"])
            self.assertEqual(references(saved["versions"]["off"]),references(rendered.json()["ass"]))
            self.assertEqual(backend.call_count,1)

    @unittest.skipUnless(importlib.util.find_spec("torch"), "requires v2")
    def test_vocals_for_asr_only(self):
        mix = np.ones(192000, dtype="f")
        separated = mix * 0.2
        with (
            patch("aegisub_ai.v2.automatic.decode", side_effect=[mix, separated]),
            patch(
                "aegisub_ai.v2.automatic.features", return_value=np.zeros((600, 592))
            ) as encoder,
            patch("aegisub_ai.v2.network.load_model", return_value=(None, {})),
            patch("aegisub_ai.v2.network.predict", return_value=scores()),
            patch("aegisub_ai.v2.automatic.transcriber") as factory,
        ):
            factory.return_value.transcribe.return_value = (
                [segment("あいうえお", 0.4, 2.4)],
                None,
            )
            out = run_auto(Path("media"), vocals=True)
            self.assertIs(encoder.call_args.args[0], mix)
            call = factory.return_value.transcribe.call_args
            self.assertIs(call.args[0], separated)
            self.assertEqual(call.kwargs["language"], "ja")
            self.assertEqual(len(out["lines"]), 1)
