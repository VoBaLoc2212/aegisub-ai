"""Synthetic coverage and reference-window diagnostic tests; no model or media."""
import itertools
import unittest
from dataclasses import replace
from collections.abc import Mapping

from aegisub_ai.lyrics.v4_coverage import (
    PhraseWindow as W, classify_coverage, paired_boundary_diagnostic, cer_distance,
)


class CoverageTests(unittest.TestCase):
    def test_mixed_components_reconcile_and_ties_preserved(self):
        refs = [
            W("r1", 10, 20), W("r2", 30, 50), W("r3", 60, 70),
            W("r4", 70, 80), W("r5", 90, 100), W("r6", 100, 120),
            W("r7", 160, 180),
        ]
        preds = [
            W("p1", 11, 19), W("p2", 30, 40), W("p3", 40, 50),
            W("p4", 60, 80), W("p5", 91, 102), W("p6", 105, 119),
            W("p7", 180, 190), W("p8", 0, 10),
        ]
        report = classify_coverage(refs, preds)
        self.assertEqual(report.aggregate(), {
            "matched": 1, "uncovered": 1, "split": 1, "merged": 2,
            "ambiguous": 2, "reference_total": 7, "prediction_total": 8,
            "unmatched_predictions": 2, "overlapping_predictions": 6,
        })
        rows = {r.reference.phrase_id: r for r in report.references}
        self.assertEqual(rows["r2"].prediction_ids, ("p2", "p3"))
        self.assertEqual(rows["r3"].reference_ids, ("r3", "r4"))
        # r5 only directly overlaps p5, but p5 also overlaps r6 and
        # r6 overlaps p6: whole connected component is ambiguous.
        self.assertEqual(rows["r5"].category, "ambiguous")
        self.assertEqual(rows["r5"].prediction_ids, ("p5", "p6"))
        self.assertEqual(rows["r7"].category, "uncovered")
        self.assertEqual(report.unmatched_prediction_ids, ("p7", "p8"))
        self.assertEqual(report.matched_pairs(), (dict(phrase_id="p1", reference_id="r1"),))
        self.assertEqual(classify_coverage(reversed(refs), reversed(preds)), report)

    def test_zero_overlap_and_empty_sets(self):
        report = classify_coverage([W("r", 5, 10)], [W("p", 10, 20)])
        self.assertEqual(report.aggregate()["uncovered"], 1)
        self.assertEqual(report.aggregate()["unmatched_predictions"], 1)
        self.assertEqual(classify_coverage([], []).aggregate()["reference_total"], 0)
        self.assertEqual(classify_coverage([], [W("p", 1, 2)]).unmatched_prediction_ids, ("p",))
        self.assertEqual(classify_coverage([W("r", 1, 2)], []).aggregate()["uncovered"], 1)

    def test_permutations_equal_overlap_and_namespaces(self):
        refs = [W("same", 0, 10), W("next", 10, 20)]
        preds = [W("same", 5, 15), W("other", 5, 15)]
        expected = classify_coverage(refs, preds)
        self.assertEqual(expected.aggregate()["ambiguous"], 2)
        for r, p in itertools.product(itertools.permutations(refs), itertools.permutations(preds)):
            self.assertEqual(classify_coverage(r, p), expected)

    def test_duplicates_invalid_intervals_and_nonwindows_fail(self):
        for args in [("", 0, 1), ("x", -1, 1), ("x", 10, 10),
                     ("x", 20, 10), ("x", True, 1), ("x", 0.0, 1)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                W(*args)
        duplicate = [W("x", 0, 1), W("x", 2, 3)]
        for r, p in [(duplicate, []), ([], duplicate), ([{}], [])]:
            with self.assertRaises(ValueError):
                classify_coverage(r, p)


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.coverage = classify_coverage(
            [W("r1", 10, 21), W("r2", 30, 41), W("r3", 50, 61), W("r4", 70, 81)],
            [W("p1", 10, 18), W("p2", 30, 38), W("p3", 50, 58), W("p4", 70, 78)],
        )
        self.calls = []
        self.reference_text = {"r1": "KA ma", "r2": "tā", "r3": "sa", "r4": "nana"}
        self.outputs = {
            ("p1", 10, 18): ["kamaaa", "kamae"],
            ("p1", 10, 21): ["Kāma"],
            ("p2", 30, 38): ["ka"],
            ("p2", 30, 41): ["na"],
            ("p3", 50, 58): ["ka"],
            ("p3", 50, 61): ["xxy"],
            ("p4", 70, 78): [],
            ("p4", 70, 81): ["na"],
        }

    def search(self, pid, start, end):
        self.calls.append((pid, start, end))
        return iter(self.outputs[(pid, start, end)])

    def paired(self, **overrides):
        options = dict(split="validation", coverage=self.coverage,
                       reference_text=self.reference_text, search=self.search,
                       unresolved_reference_ids=["r4", "r2", "r1", "r3"])
        options.update(overrides)
        return paired_boundary_diagnostic(**options)

    def test_paired_reconciliation_and_private_rows(self):
        result = self.paired()
        self.assertEqual(result.aggregate(), dict(
            pairs=4, chars=12, live_edits=7, reference_edits=6,
            live_exact=0, reference_exact=1,
            recovered=2, unchanged=1, worsened=1, exact_recovered=1, exact_lost=0))
        self.assertEqual([r.outcome for r in result.rows],
                         ["recovered", "unchanged", "worsened", "recovered"])
        self.assertEqual(self.calls, list(self.outputs))
        self.assertEqual(result.rows[0].reference.phrase_id, "r1")
        self.assertEqual(result.rows[0].prediction.phrase_id, "p1")

    def test_guards_precede_callback(self):
        split = classify_coverage([W("r", 0, 10)], [W("a", 0, 5), W("b", 5, 10)])
        for overrides in [
            {"split": "test"}, {"split": "train"},
            {"unresolved_reference_ids": ["r1", "r1"]},
            {"unresolved_reference_ids": ["missing"]},
            {"reference_text": {}},
            {"coverage": split, "unresolved_reference_ids": ["r"]},
            {"coverage": replace(self.coverage, unmatched_prediction_ids=("p1",))},
        ]:
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                self.paired(**overrides)
            self.assertEqual(self.calls, [])

    def test_reference_values_not_accessed_until_generations_complete(self):
        calls = self.calls

        class Guarded(Mapping):
            def __init__(self, data):
                self.data = data
            def __len__(self):
                return len(self.data)
            def __iter__(self):
                return iter(self.data)
            def __getitem__(self, key):
                if len(calls) != 8:
                    raise AssertionError("Reference text accessed before generation finished")
                return self.data[key]

        self.paired(reference_text=Guarded(self.reference_text))
        self.assertEqual(len(calls), 8)

    def test_incumbent_fallback_is_same_and_not_optional_for_upstream(self):
        # A miss stays a miss when an alternate candidate worsens but frozen
        # incumbent is available in both lists. No hidden fallback invented.
        def frozen_search(pid, start, end):
            self.calls.append((pid, start, end))
            return ["ka", "k" if end == 58 else "xxxx"]
        result = self.paired(search=frozen_search, unresolved_reference_ids=["r3"])
        self.assertEqual(result.aggregate()["unchanged"], 1)
        self.assertEqual(self.calls, [("p3", 50, 58), ("p3", 50, 61)])

    def test_no_live_exact_nonlatin_or_scalar_candidates(self):
        for ref, search in [
            ("Kama", lambda *a: ["kama"]),
            ("", lambda *a: ["ka"]),
            ("123", lambda *a: ["ka"]),
            ("ka", lambda *a: "k"),
        ]:
            with self.assertRaises(ValueError):
                self.paired(reference_text={"r1": ref}, search=search,
                            unresolved_reference_ids=["r1"])

    def test_empty_subset_and_distance(self):
        result = self.paired(unresolved_reference_ids=[])
        self.assertEqual(result.aggregate(), {k: 0 for k in result.aggregate()})
        self.assertEqual(self.calls, [])
        self.assertEqual(cer_distance("abcd", "azd"), 2)
        self.assertEqual(cer_distance("", "abc"), 3)
        self.assertEqual(cer_distance("abc", ""), 3)


if __name__ == "__main__":
    unittest.main()
