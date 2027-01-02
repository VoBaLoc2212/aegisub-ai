"""Synthetic regressions for shared ASS karaoke interval validation."""
import re
import unittest
from copy import deepcopy

from aegisub_ai.ass import read_time, render, safe, timestamp
from aegisub_ai.subtitle_export import render_ass, variants


def word(start, end, text, plain=False):
    return {"start": start, "end": end, "text": text, "plain": plain}


def line(start, end, words, text=None):
    return {"start": start, "end": end, "words": words, "review": False,
            "text": "".join(w["text"] for w in words) if text is None else text}


def dialogue(ass):
    row = next(r for r in ass.splitlines() if r.startswith("Dialogue:"))
    return row.split(",", 9)


class KaraokeBoundsTests(unittest.TestCase):
    def assert_karaoke(self, item, tag, expected, texts):
        before = deepcopy(item)
        fields = dialogue(render_ass([item], karaoke=True, tag=tag))
        a, b = map(read_time, fields[1:3])
        self.assertEqual((a, b), (item["start"], item["end"]))
        # Durations and their following literal text (including empty rests).
        tags = re.findall(r"\{\\(kf?)(-?\d+)\}([^{]*)", fields[9])
        self.assertEqual([(t, int(n)) for t, n, _ in tags], expected)
        self.assertEqual([s for _, _, s in tags], texts)
        self.assertTrue(all(int(n) >= 0 for _, n, _ in tags))
        self.assertEqual(sum(int(n) for _, n, _ in tags), b-a)
        self.assertEqual(item, before)

    def test_reject_contained_previous_end_150_next_end_140(self):
        invalid = line(100, 200, [word(100, 150, "ta"), word(130, 140, "na")])
        for tag in ("k", "kf"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                render_ass([invalid], karaoke=True, tag=tag)

    def test_reject_invalid_word_intervals(self):
        candidates = (
            [word(110, 100, "ta")],                 # reversed
            [word(99, 99, "ta")],                   # zero before line
            [word(201, 201, "ta")],                 # zero after line
            [word(80, 100, "ta")],                  # before/touching
            [word(200, 230, "ta")],                 # after/touching
            [word(100, 150, "ta"), word(140, 180, "na")],  # overlap
            [word(100, 150, "ta"), word(140, 140, "na")],  # zero inside prior unit
            [word(160, 170, "ta"), word(100, 130, "na")],  # out of order
            [word(-1, 120, "ta")],                  # negative
            [word(101.25, 120, "ta")],              # fractional
            [word(True, 120, "ta")],                # bool is not a time
            [word(100, 210, "ta"), word(211, 220, "na")],  # crosses end
        )
        for words in candidates:
            for tag in ("k", "kf"):
                with self.subTest(words=words, tag=tag), self.assertRaises(ValueError):
                    render([line(100, 200, words)], tag)

    def test_legacy_outer_edge_profile_trim_only(self):
        # timing.group keeps raw word timings but can shorten the first and
        # last word at the dialogue edges using a learned head/tail offset.
        item = line(100, 200, [word(97, 150, "ta"), word(160, 206, " na")])
        for tag in ("k", "kf"):
            self.assert_karaoke(item, tag, [(tag, 50), ("k", 10), (tag, 40)],
                                ["ta", "", " na"])
        single = line(100, 200, [word(90, 220, "ta")])
        for tag in ("k", "kf"):
            self.assert_karaoke(single, tag, [(tag, 100)], ["ta"])

    def test_adjacent_and_explicit_empty_and_whitespace_rests(self):
        item = line(10, 100, [word(15, 25, "ta"), word(25, 30, ""),
                             word(30, 40, " "), word(45, 95, "na")])
        for tag in ("k", "kf"):
            self.assert_karaoke(item, tag,
                                [("k", 5), (tag, 10), (tag, 5), (tag, 10),
                                 ("k", 5), (tag, 50), ("k", 5)],
                                ["", "ta", "", " ", "", "na", ""])
            authored_leading = line(10, 30, [word(10, 15, " "), word(15, 30, "ta")])
            self.assert_karaoke(authored_leading, tag, [(tag, 5), (tag, 15)], [" ", "ta"])
            adjacent = line(10, 30, [word(10, 20, "ta"), word(20, 30, "na")])
            self.assert_karaoke(adjacent, tag, [(tag, 10), (tag, 10)], ["ta", "na"])

    def test_explicit_zero_units_at_ordered_in_line_positions(self):
        for tag in ("k", "kf"):
            item = line(10, 100, [word(10, 10, "X"), word(10, 40, "ta"),
                                  word(60, 60, "!"), word(70, 100, "na"),
                                  word(100, 100, "?")])
            self.assert_karaoke(item, tag,
                                [(tag, 0), (tag, 30), ("k", 20), (tag, 0),
                                 ("k", 10), (tag, 30), (tag, 0)],
                                ["X", "ta", "", "!", "", "na", "?"])

    def test_authored_leading_text_vs_legacy_recognition_padding(self):
        for tag in ("k", "kf"):
            authored = line(10, 30, [word(10, 30, " ta")])
            self.assert_karaoke(authored, tag, [(tag, 20)], [" ta"])
            legacy = line(10, 30, [word(10, 30, " ta")], text="ta")
            self.assert_karaoke(legacy, tag, [(tag, 20)], ["ta"])

    def test_plain_only_and_unaligned_lines_preserve_text(self):
        # Plain export intentionally does not depend on individual timings.
        unsafe_text = "a{b}\\c"
        item = line(20, 30, [], unsafe_text)
        unaligned = line(20, 30, [word(20, 30, unsafe_text, plain=True)])
        for entry in (item, unaligned):
            for tag in ("off", "k", "kf"):
                self.assertEqual(dialogue(render([entry], tag))[9], safe(unsafe_text))
        plain = render_ass([item])
        files, _ = variants([item], karaoke=True, tag="kf")
        self.assertEqual(files["subtitles.ass"], plain)
        self.assertEqual(files["karaoke-kf.ass"], plain)

    def test_reject_invalid_dialogue_timestamps_even_without_karaoke(self):
        for start, end in ((-1, 30), (30, 30), (40, 30), (0, 1.5), (False, 30)):
            for tag in ("off", "k", "kf"):
                with self.subTest(start=start, end=end, tag=tag), self.assertRaises(ValueError):
                    render([line(start, end, [], "ta")], tag)
        for value in (-1, 0.5, True, "1"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                timestamp(value)
        self.assertEqual(read_time(timestamp(360000+5999)), 365999)
