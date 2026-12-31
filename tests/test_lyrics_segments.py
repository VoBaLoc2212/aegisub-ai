"""Offline invariants for the research candidate. No private data is required."""
from copy import deepcopy
import unittest

import numpy as np

from aegisub_ai.lyrics.segment import regroup
from aegisub_ai.lyrics.segment_eval import count_matches, passed
from aegisub_ai.lyrics.segment_train import targets


CFG = dict(vad=.2, peak=.6, join=.25, split=.7)


def line(i, start, reason="ASR", n=2):
    words = [dict(start=start+20*k, end=start+20*k+12, plain=False,
                  segment=i, text="ka") for k in range(n)]
    return dict(words=words, source_index=i, text="ka"*n, start=start, end=words[-1]["end"],
                review=bool(reason), review_reasons=[reason] if reason else [])


def timeline(*lines):
    return dict(lines=list(lines), transcript=[dict(rows=[i]) for i in range(len(lines))])


class SegmentTests(unittest.TestCase):
    def setUp(self):
        self.edges = np.zeros((2, 400))

    def test_merge_retains_all_reasons_pointers_and_times(self):
        r = timeline(line(0, 0), line(1, 40, "DRIFT"))
        before = deepcopy(r)
        got = regroup(r, self.edges, [(1,1)]*2, CFG, "kf")
        self.assertEqual(r, before)
        self.assertEqual(len(got["lines"]), 1)
        self.assertEqual(got["lines"][0]["review_reasons"], ["ASR", "DRIFT"])
        self.assertEqual(got["transcript"][1]["rows"], [0])
        self.assertEqual([w["start"] for w in got["lines"][0]["words"]], [0,20,40,60])
        self.assertEqual(got["ass"].count("Dialogue:"), 1)

    def test_boundary_and_review_change_prevent_merge(self):
        r = timeline(line(0, 0), line(1, 40), line(2, 80, ""))
        self.edges[0,20] = .95
        got = regroup(r, self.edges, [(1,1)]*3, CFG)
        self.assertEqual(len(got["lines"]), 3)

    def test_split_requires_acoustic_evidence_and_preserves_units(self):
        r = timeline(line(0, 0, n=20))
        self.edges[:, 98] = .93
        got = regroup(r, self.edges, [(1,1)], CFG)
        self.assertEqual(len(got["lines"]), 2)
        self.assertEqual(got["transcript"][0]["rows"], [0,1])
        self.assertEqual(sum(len(l["words"]) for l in got["lines"]), 20)
        self.assertTrue(all(l["review"] for l in got["lines"]))

    def test_filter_retains_exclusions_without_crossing_removed_row(self):
        r = timeline(line(0, 0), line(1, 35), line(2, 70))
        got = regroup(r, self.edges, [(.1,.9),(.1,.1),(.7,.1)], CFG)
        self.assertEqual(len(got["lines"]), 2)
        self.assertEqual(got["excluded_fragments"][0]["line"], r["lines"][1])
        self.assertEqual(got["transcript"][1]["rows"], [])
        self.assertEqual(got["lines"][1]["words"][0]["segment"], 1)

    def test_protected_and_all_rejected_fallback(self):
        r = timeline(line(0, 0))
        self.assertEqual(regroup(r, self.edges, [(0,0)], CFG), r)
        r = timeline(line(0, 0), line(1, 100, ""))
        r["lines"][0]["recovered"] = True
        self.assertEqual(len(regroup(r, self.edges, [(0,0)]*2, CFG)["lines"]), 2)
        with self.assertRaises(ValueError):
            regroup(r, self.edges, [], CFG)

    def test_targets_ignore_decorations(self):
        y = targets([{"units":[{"kind":"gap"}, {"kind":"text","start_cs":40,"end_cs":100}]}], 60)
        self.assertEqual(y.argmax(dim=1).tolist(), [20, 50])

    def test_match_once_and_reject_timing_regression(self):
        self.assertEqual(count_matches([98, 99], [100]), 1)
        base = dict(check=5, lines=10, errors=20, hit100=18, review_units=40,
                    starts=7, ends=6, reference_lines=9)
        new = dict(base, check=3, errors=16, lines=9, review_units=31)
        self.assertTrue(passed(base, new))
        self.assertFalse(passed(base, dict(new, hit100=17)))
        self.assertFalse(passed(base, dict(new, review_units=40)))
