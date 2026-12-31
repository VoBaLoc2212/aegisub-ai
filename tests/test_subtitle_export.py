import re
import unittest

from aegisub_ai.ass import references
from aegisub_ai.subtitle_export import render_ass, variants


def timed_lines():
    return [
        {"start": 20, "end": 110, "text": "kana", "review": True,
         "words": [{"start": 25, "end": 55, "text": "ka", "plain": False},
                   {"start": 65, "end": 100, "text": "na", "plain": False}]}
    ]


class SubtitleExportTests(unittest.TestCase):
    def test_plain_variants_are_not_karaoke(self):
        lines = timed_lines()
        files, info = variants(lines, karaoke=False, tag="kf")
        self.assertEqual(set(files), {"subtitles.ass", "lines.ass"})
        self.assertFalse(info["karaoke_enabled"])
        self.assertIsNone(info["karaoke_tag"])
        self.assertEqual(info["primary_artifact"], "subtitles.ass")
        self.assertEqual(references(files["subtitles.ass"]), [(20, 110)])
        self.assertNotIn(r"\k", files["subtitles.ass"])
        self.assertIn(",,kana", files["subtitles.ass"])
        self.assertIn("CHECK", files["subtitles.ass"])

    def test_karaoke_is_optional_render_from_same_timing(self):
        lines = timed_lines()
        plain = render_ass(lines)
        files, info = variants(lines, karaoke=True, tag="kf")
        self.assertTrue(info["karaoke_enabled"])
        self.assertEqual(info["primary_artifact"], "karaoke.ass")
        self.assertEqual(files["subtitles.ass"], plain)
        self.assertEqual(files["karaoke.ass"], files["karaoke-kf.ass"])
        for tag in ("k","kf"):
            result = files[f"karaoke-{tag}.ass"]
            self.assertIn(chr(92)+tag, result)
            self.assertEqual(references(result), references(plain))
            self.assertEqual(sum(map(int,re.findall(r"\\kf?(\d+)",result))),90)
        self.assertEqual(variants(lines,karaoke=True,tag="off")[1]["primary_artifact"],"subtitles.ass")
