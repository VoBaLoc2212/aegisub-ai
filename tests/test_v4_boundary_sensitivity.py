"""Synthetic deterministic validation sensitivity tests (no private inputs)."""
from dataclasses import asdict
from fractions import Fraction
import itertools
import json
import unittest
from unittest.mock import patch

from aegisub_ai.lyrics import v4_boundary_sensitivity as audit
from aegisub_ai.lyrics.v4_coverage import PhraseWindow as W, classify_coverage


class SensitivityTests(unittest.TestCase):
    def test_touching_and_inclusive_minimum_intersection(self):
        ref = [W("r", 10, 30)]
        for intr in (0, 1, 2, 5, 10):
            pred = [W("p", 30-intr, 40)]
            for threshold in (1, 2, 5, 10):
                self.assertEqual(bool(audit.overlap_edges(ref, pred, min_cs=threshold)), intr >= threshold)

    def test_inclusive_exact_iou(self):
        ref = [W("r", 0, 20)]
        for n, fraction in ((5, Fraction(1, 4)), (10, Fraction(1, 2)), (15, Fraction(3, 4))):
            pred = [W("p", 0, n)]
            self.assertEqual(audit.iou(ref[0], pred[0]), fraction)
            self.assertTrue(audit.overlap_edges(ref, pred, min_iou=fraction))
            self.assertFalse(audit.overlap_edges(ref, pred, min_iou=fraction+Fraction(1, 20)))

    def test_one_cs_bridge_chain_and_threshold_losses(self):
        refs = [W("r1", 0, 10), W("r2", 10, 20), W("r3", 50, 60), W("r4", 70, 80)]
        preds = [W("p1", 0, 11), W("p2", 11, 20), W("p3", 60, 70), W("p4", 79, 90)]
        song = audit.SongWindows(tuple(refs), tuple(preds), {"r4": 3})
        report, per_song = audit.analyze([song], split="validation", total_reference_chars=12)
        b0, b1 = (report["variants"][v] for v in ("B0", "B1"))
        self.assertEqual(b0["counts"]["ambiguous"], 2)
        self.assertEqual(b0["counts"]["uncovered"], 1)
        self.assertEqual(b0["counts"]["matched"], 1)
        self.assertEqual(b0["counts"]["zero_overlap_predictions"], 1)
        self.assertEqual(b0["counts"]["predictions_outside_one_to_one"], 3)
        self.assertEqual(b1["counts"]["matched"], 2)
        self.assertEqual(b1["counts"]["uncovered"], 2)
        self.assertEqual(b1["counts"]["zero_overlap_references"], 1)
        self.assertEqual(b1["counts"]["references_lost_to_threshold"], 1)
        self.assertEqual(b1["counts"]["predictions_without_qualifying_edge"], 2)
        self.assertEqual(b1["transitions"]["ambiguous"]["matched"], 2)
        self.assertEqual(b1["transitions"]["matched"]["uncovered"], 1)
        self.assertEqual(b0["character_coverage"]["matched_chars"], 3)
        self.assertEqual(b0["character_coverage"]["ratio"], .25)
        self.assertIsNone(b1["character_coverage"]["matched_chars"])
        self.assertEqual(b0["short_reference_sensitivity"]["le200ms"]["total"], 4)
        self.assertEqual(b1["song_matched_change"]["increased"], 1)
        self.assertEqual(per_song[0]["variants"]["B1"]["matched_change"], 1)

    def test_split_merge_and_component_sizes(self):
        refs = [W("r1", 0, 20), W("r2", 30, 40), W("r3", 40, 50)]
        preds = [W("p1", 0, 10), W("p2", 10, 20), W("p3", 30, 50)]
        report, _ = audit.analyze([audit.SongWindows(tuple(refs), tuple(preds), {})], split="validation")
        b0 = report["variants"]["B0"]
        self.assertEqual(b0["counts"]["split"], 1)
        self.assertEqual(b0["counts"]["merged"], 2)
        self.assertEqual(b0["component_sizes"], [
            {"references": 1, "predictions": 2, "components": 1},
            {"references": 2, "predictions": 1, "components": 1},
        ])
        self.assertEqual(report["assignment"]["matched"], 2)
        for variant in report["variants"].values():
            self.assertEqual(sum(variant["counts"][c] for c in audit.CATEGORIES), 3)

    def test_assignment_cardinality_precedes_iou_and_ties(self):
        left, right = ["a", "b"], ["x", "y"]
        costs = {("a", "x"): -Fraction(1), ("a", "y"): -Fraction(1, 5), ("b", "x"): -Fraction(1, 5)}
        self.assertEqual(audit.optimal_assignment(left, right, costs), (("a", "y"), ("b", "x")))
        equal = {(a, b): -Fraction(1, 2) for a in left for b in right}
        baseline = audit.optimal_assignment(left, right, equal)
        self.assertEqual(baseline, audit.optimal_assignment(left[::-1], right[::-1], dict(reversed(list(equal.items())))))
        self.assertEqual(len(baseline), 2)

    def test_exhaustive_assignment_optimality_small_graphs(self):
        left, right = ("a", "b", "c"), ("x", "y")
        universe = list(itertools.product(left, right))
        for mask in range(1 << len(universe)):
            costs = {pair: Fraction((i % 3)-1, i+1) for i, pair in enumerate(universe) if mask & (1 << i)}
            got = audit.optimal_assignment(left, right, costs)
            alternatives = []
            for n in range(3):
                for ex in itertools.combinations(costs, n):
                    if len({r for r,p in ex}) == n == len({p for r,p in ex}):
                        alternatives.append((n, -sum(costs[x] for x in ex)))
            self.assertEqual((len(got), -sum(costs[x] for x in got)), max(alternatives))

    def test_independent_endpoint_matching_inclusive_and_errors(self):
        refs = [W("a", 10, 20), W("b", 30, 40)]
        preds = [W("x", 15, 30), W("y", 20, 45), W("z", 100, 110)]
        s = audit.SongWindows(tuple(refs), tuple(preds), {})
        report, _ = audit.analyze([s], split="validation")
        e = report["endpoint_events"]
        self.assertEqual((e["start_cs_50ms"]["tp"], e["start_cs_50ms"]["fp"], e["start_cs_50ms"]["fn"]), (1, 2, 1))
        self.assertEqual(e["start_cs_50ms"]["signed_error_ms"]["mean"], 50)
        self.assertEqual(e["start_cs_100ms"]["tp"], 2)
        self.assertEqual(e["start_cs_100ms"]["absolute_error_ms"]["mean"], 75)
        self.assertEqual(e["end_cs_50ms"]["tp"], 1)
        self.assertEqual(e["end_cs_100ms"]["tp"], 2)
        self.assertAlmostEqual(e["end_cs_100ms"]["precision"], 2/3)
        self.assertEqual(e["end_cs_100ms"]["recall"], 1)
        self.assertEqual(e["end_cs_100ms"]["f1"], .8)

    def test_empty_and_cross_song_and_split_guard(self):
        r, _ = audit.analyze([], split="validation")
        self.assertEqual(r["variants"]["B0"]["counts"]["matched"], 0)
        self.assertIsNone(r["assignment"]["matched_reference_ratio"])
        self.assertIsNone(r["endpoint_events"]["start_cs_100ms"]["f1"])
        songs = [audit.SongWindows((W("r", 0, 10),), (), {}),
                 audit.SongWindows((), (W("p", 0, 10),), {})]
        r, _ = audit.analyze(songs, split="validation")
        self.assertEqual(r["assignment"]["matched"], 0)
        self.assertEqual(r["endpoint_events"]["start_cs_100ms"]["tp"], 0)
        with self.assertRaises(ValueError):
            audit.analyze(None, split="test")
        with self.assertRaises(ValueError):
            audit.overlap_edges([W("a", 0, 1), W("a", 1, 2)], [])

    def test_determinism_and_source_projection_no_trace_access(self):
        refs, preds = (W("r1", 0, 10),), (W("p1", 0, 10),)
        class Forbidden(dict):
            def __getitem__(self, key):
                if key in ("trace", "boundary"):
                    raise AssertionError("Unnecessary field accessed")
                return super().__getitem__(key)
        fixture = Forbidden(song_id="anonymous", trace="forbidden", boundary="forbidden",
                            coverage=asdict(classify_coverage(refs, preds)),
                            score_reports=[{"split":"validation", "run_index":0,
                                "private":{"phrases":[{"phrase_id":"p1", "reference_id":"r1", "reference_chars":5}]}}])
        windows = audit._project_private([fixture])
        self.assertEqual(windows["anonymous"], audit.SongWindows(refs, preds, {"r1":5}))
        self.assertEqual(json.dumps(audit.analyze(windows.values(), split="validation"), sort_keys=True),
                         json.dumps(audit.analyze(windows.values(), split="validation"), sort_keys=True))
        fixture["score_reports"][0]["split"] = "test"
        with self.assertRaises(ValueError):
            audit._project_private([fixture])

    def test_reject_incompatible_frozen_receipt_before_loading_private(self):
        with patch.object(audit, "_load", return_value=({}, "bad")) as load:
            with self.assertRaises(ValueError):
                audit.verified_input()
            self.assertEqual(load.call_count, 1)


if __name__ == "__main__":
    unittest.main()
