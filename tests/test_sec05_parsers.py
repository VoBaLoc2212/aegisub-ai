"""Synthetic regressions for SEC05: untrusted parser complexity and compatibility."""

import sys
import unittest

from aegisub_ai.ass import read_time, references, timestamp
from aegisub_ai.v2.units import _romaji_starts, tokenize


class IndexedRow(str):
    """Count character reads to bound scan work independently of timing."""

    def __new__(cls, value):
        row = super().__new__(cls, value)
        row.reads = 0
        return row

    def __getitem__(self, index):
        self.reads += 1
        return super().__getitem__(index)


class AssTimestampTests(unittest.TestCase):
    def test_valid_shape_and_unicode_decimal_compatibility(self):
        cases = {
            "0:00:00.00": 0,
            "1:02:03.04": 372304,
            "123:59:59.99": 44639999,
            " \t0001:02:03.04\n": 372304,
            "\u0661:0\u0662:0\u0663.\u0966\u096a": 372304,
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(read_time(value), expected)
                self.assertEqual(read_time(timestamp(expected)), expected)

    def test_malformed_shapes_reject_without_semantic_relaxation(self):
        for value in (
            "", ":00:00.00", "1:2:03.04", "1:02:3.04", "1:02:03.4",
            "1:60:00.00", "1:00:60.00", "1:02:03.040", "1:02:03:04",
            "-1:02:03.04", "+1:02:03.04", "1:02:03.04x",
            "1:\u0660\u0662:03.04", "1:02:\u0660\u0663.04",
            "\u00b2:02:03.04", "1:02:03.\u00b204", "1 :02:03.04",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                read_time(value)

    def test_bounded_hour_conversion_and_long_malformed_input(self):
        cap = min(4300, sys.get_int_max_str_digits() or 4300)
        self.assertEqual(read_time("0" * cap + ":00:00.00"), 0)
        for value in (
            "9" * 200_000,
            "0" * 4301 + ":00:00.00",
            "1:02:03." + "0" * 200_000,
            "0" * 200_000 + ":60:59.99",
        ):
            with self.assertRaises(ValueError) as result:
                read_time(value)
            self.assertLess(len(str(result.exception)), 160)

    def test_reference_consumer_uses_same_integer_centisecond_ranges(self):
        ass = (
            "Dialogue: 0,0:00:01.00,0:00:02.03,Test,,0,0,0,,ka\n"
            "Dialogue: 0,0:00:02.03,0:00:04.00,Test,,0,0,0,,na\n"
        )
        self.assertEqual(references(ass), [(100, 203), (203, 400)])
        with self.assertRaises(ValueError):
            references(ass.replace("0:00:02.03", "0:00:60.00"))


class RomajiTokenTests(unittest.TestCase):
    def test_auto_split_greedy_prefix_n_lookahead_and_unmatched_text(self):
        cases = (
            ("Karaoke!", ["Ka", "ra", "o", "ke!"]),
            ("kanpai", ["kan", "pa", "i"]),
            ("nanya", ["na", "nya"]),
            ("KANyA", ["KA", "NyA"]),
            ("kan-na", ["kan-", "na"]),
            ("kai n", ["ka", "i ", "n"]),
            ("aN!", ["aN!"]),
            ("anY", ["a", "nY"]),
            ("  !ka  ra?", ["!ka  ", "ra?"]),
            ("123ka", ["123ka"]),
            ("ka123", ["ka123"]),
            ("shsh", ["shsh"]),
            ("k-n", ["k-", "n"]),
        )
        for row, expected in cases:
            with self.subTest(row=row):
                self.assertEqual(tokenize(row), [expected])

    def test_legacy_unicode_case_classes_and_normalized_latin_validation(self):
        cases = (
            ("k\u0101ra", ["k\u0101", "ra"]),
            ("b\u0100b\u0112b\u012ab\u014cb\u016a",
             ["b\u0100", "b\u0112", "b\u012a", "b\u014c", "b\u016a"]),
            ("\u017f\u212aA", ["\u017f\u212aA"]),
            ("\u212ak", ["\u212ak"]),
            ("k\u0130n", ["k\u0130n"]),
            ("an\u0130", ["a", "n\u0130"]),
            ("an\u0101", ["a", "n\u0101"]),
            ("ka\u0304", ["ka\u0304"]),
        )
        for row, expected in cases:
            with self.subTest(row=row):
                self.assertEqual(tokenize(row), [expected])
        # Dotless i is a match start but not a valid standalone Latin unit
        # after the unchanged normalization/validation step.
        with self.assertRaises(ValueError):
            tokenize("\u0131ka")

    def test_pipe_overrides_and_invalid_units_unchanged(self):
        self.assertEqual(tokenize("Ka|ra o|ke!\n na"), [["Ka", "ra o", "ke!"], ["na"]])
        self.assertEqual(tokenize("ka| na!"), [["ka", " na!"]])
        for row in ("", "\n ", "//", "123", "ka||na", "ka| |na", "|ka", "na|"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                tokenize(row)

    def test_long_inputs_and_forward_scan_operation_bound(self):
        large = "k" * 200_000
        self.assertEqual(tokenize(large + "!na"), [[large + "!", "na"]])
        with self.assertRaises(ValueError):
            tokenize("!" * 200_000)
        for raw in (large, large + "!", "!" * 200_000,
                    "anY" * 50_000, ("k" * 50_000 + "a!") * 3):
            row = IndexedRow(raw)
            list(_romaji_starts(row))
            self.assertLessEqual(row.reads, 5 * len(row) + 4)


if __name__ == "__main__":
    unittest.main()
