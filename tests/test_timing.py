import json
import random
import re
import subprocess
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from aegisub_ai.ass import references, render, timestamp
from aegisub_ai.learn import evaluate, train
from aegisub_ai.recognize import decode, extract, recognize
from aegisub_ai.timing import group

BASE = Path(__file__).resolve().parents[1] / "examples"


class Tests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((BASE / "demo.words.json").read_text("utf-8"))
        self.ass = (BASE / "demo.ass").read_text("utf-8-sig")
        self.pairs = [("demo", self.data, self.ass)]

    def test_hours_and_rounding(self):
        self.assertEqual(timestamp(360000 + 59 * 100 + 45), "1:00:59.45")

    def test_karaoke(self):
        for tag in ["k", "kf"]:
            lines = group(self.data, train(self.pairs))
            ass = render(lines, tag)
            self.assertEqual(references(ass), references(self.ass))
            rows = [s for s in ass.splitlines() if s.startswith("Dialogue:")]
            for line, row in zip(lines, rows):
                ts = list(map(int, re.findall(r"\{\\kf?(\d+)\}", row)))
                self.assertTrue(all(t > 0 for t in ts))
                self.assertEqual(sum(ts), line["end"] - line["start"])
            self.assertEqual(ass.count(",CHECK,"), 1)
        self.assertNotIn("{\\k", render(lines, "off"))

    def test_training(self):
        profile = train(self.pairs)
        self.assertEqual(profile["head"], -5)
        self.assertEqual(profile["tail"], 8)
        self.assertEqual(profile["stats"]["breaks"], 7)
        self.assertEqual(evaluate(self.pairs, profile, 0)["matches"], 8)
        self.assertEqual(evaluate(self.pairs, None, 0)["matches"], 0)
        with self.assertRaises(ValueError):
            train([])

    def test_injection(self):
        self.data["words"][0]["text"] = "{\\pos(0,0)}\nDialogue: bad"
        out = render(group(self.data))
        self.assertNotIn("\\pos", out)
        self.assertNotIn("\nDialogue: bad", out)

    def test_unaligned(self):
        seg = SimpleNamespace(words=[], start=0.0, end=1.5, text="Câu chưa rõ")
        self.data["words"] = extract([seg], np.ones(150))
        lines = group(self.data)
        self.assertTrue(lines[0]["review"])
        self.assertNotIn("{\\k", render(lines))

    def test_bad_timestamps(self):
        self.data["words"][1]["start"] = 0
        with self.assertRaises(ValueError):
            group(self.data)
        with self.assertRaises(ValueError):
            references(self.ass + "\n" + self.ass)

    def test_random_durations(self):
        rng = random.Random(5)
        profile = train(self.pairs)
        for _ in range(100):
            t = 0
            for w in self.data["words"]:
                w["start"] = t
                t += rng.randrange(1, 190)
                w["end"] = t
                t += rng.randrange(0, 90)
            self.data["duration"] = t
            profile.update(head=rng.randrange(-35, 21), tail=rng.randrange(-20, 36))
            lines = group(self.data, profile)
            self.assertEqual(
                sum(len(l["words"]) for l in lines), len(self.data["words"])
            )
            rows = render(lines)
            self.assertEqual(len(references(rows)), len(lines))
            for row, line in zip(rows.split("Dialogue: ")[1:], lines):
                tags = [int(x) for x in re.findall(r"\{\\kf?(\d+)\}", row)]
                self.assertGreater(min(tags), 0)
                self.assertEqual(sum(tags), line["end"] - line["start"])

    def test_media(self):
        import imageio_ffmpeg

        with TemporaryDirectory() as f:
            audio = Path(f) / "im lặng.wav"
            with wave.open(str(audio), "wb") as wav:
                wav.setparams((1, 2, 16000, 0, "NONE", ""))
                wav.writeframes(bytes(32000))
            with self.assertRaisesRegex(ValueError, "im lặng"):
                recognize(audio)
            with self.assertRaises(ValueError):
                decode(audio, 1)
            with patch("aegisub_ai.recognize.shutil.which", return_value=None):
                self.assertEqual(len(decode(audio)), 16000)
            video = Path(f) / "clip.mkv"
            subprocess.run(
                [
                    imageio_ffmpeg.get_ffmpeg_exe(),
                    "-loglevel",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=s=80x60:d=2",
                    "-itsoffset",
                    "0.5",
                    "-i",
                    str(audio),
                    "-c:v",
                    "mpeg4",
                    "-c:a",
                    "pcm_s16le",
                    str(video),
                ],
                check=True,
            )
            self.assertAlmostEqual(len(decode(video)) / 16000, 1.5, places=2)


if __name__ == "__main__":
    unittest.main()
