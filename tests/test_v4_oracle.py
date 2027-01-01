"""Synthetic-only tests; no media, labels, training, or feature loading."""
import copy
import json

import unittest

from aegisub_ai.lyrics.v4_oracle import aggregate_reports, cer_distance, score_trace


def candidate(cid, text, survived=True, reason=None):
    return dict(candidate_id=cid, text=text, sources=["synthetic"],
                outcome="survived" if survived else "rejected",
                reason=reason if not survived else None)


def phrase(pid, incumbent, candidates=(), skips=()):
    return dict(phrase_id=pid, baseline_text=incumbent,
                candidates=list(candidates), generation_skips=list(skips))


def choice(row, selected=None, final=None, rejected=()):
    records = []
    for rank, c in enumerate(x for x in row["candidates"] if x["outcome"] == "survived"):
        cid = c["candidate_id"]
        outcome = "applied" if cid == selected else "rejected" if cid in rejected else "not_evaluated"
        records.append(dict(candidate_id=cid, rank=rank, outcome=outcome,
                            reason=None if outcome == "applied" else "synthetic_gate"))
    return dict(phrase_id=row["phrase_id"], candidates=records, applied_candidate_id=selected,
                final_text=final if final is not None else row["baseline_text"],
                fallback_reason="synthetic_fallback" if selected is None else None)


def trace(rows, choices=None):
    return dict(schema_version=1, phrases=rows, design_runs=[
        dict(run_index=0, config={}, phrases=choices if choices is not None else [choice(r) for r in rows])])


def score(t, refs, matches=None, **kwargs):
    if matches is None:
        matches = [dict(phrase_id=pid, reference_id=pid) for pid in refs]
    return score_trace(t, split="validation", matches=matches, references=refs, **kwargs)


class V4OracleTests(unittest.TestCase):

    def test_stage_losses_recall_harm_and_reason_counts(self):
        rows = [
            phrase("a", "katu", [candidate("a0", "kaku", False, "edit"), candidate("a1", "kaki")]),
            phrase("b", "katu", [candidate("b0", "kaku"), candidate("b1", "kitu")]),
            phrase("c", "kaku", [candidate("c0", "katu"), candidate("c1", "kaki")]),
            phrase("d", "katu", [candidate("d0", "kaku")]),
            phrase("e", "kaku", skips=[dict(stage="all", reason="recovered")]),
        ]
        chosen = [choice(rows[0], rejected=["a1"]), choice(rows[1], "b1", "kitu", ["b0"]),
                  choice(rows[2], "c0", "katu"), choice(rows[3], "d0", "kaku"), choice(rows[4])]
        raw = trace(rows, chosen)
        snapshot = copy.deepcopy(raw)
        report = score(raw, {r["phrase_id"]: "kaku" for r in rows})
        counts = report["aggregate"]["counts"]
        rates = report["aggregate"]["rates"]
        self.assertEqual(raw, snapshot)
        self.assertEqual(counts["reference_chars"], 20)
        self.assertEqual(counts["incumbent_edits"], 3)
        self.assertEqual(counts["generated_min_edits"], 0)
        self.assertEqual(counts["surviving_min_edits"], 1)
        self.assertEqual(counts["applied_edits"], 4)
        self.assertEqual(counts["generation_filter_loss_edits"], 1)
        self.assertEqual(counts["design_selection_gap_edits"], 3)
        self.assertEqual(counts["generated_candidate_exact_hits"], 3)
        self.assertEqual(counts["surviving_candidate_exact_hits"], 2)
        self.assertEqual(counts["generated_exact_hits"], 5)
        self.assertEqual(counts["surviving_exact_hits"], 4)
        self.assertEqual(counts["harmful_phrases"], 2)
        self.assertEqual(counts["correct_incumbent_harmed_phrases"], 1)
        self.assertEqual(counts["improved_phrases"], 1)
        self.assertEqual(counts["exact_correction_phrases"], 1)
        self.assertEqual(counts["harmful_edits"], 2)
        self.assertEqual(counts["improvement_edits"], 1)
        self.assertEqual(counts["changed_phrases"], 3)
        self.assertEqual(rates["correction_precision"], dict(numerator=1, denominator=3, value=1/3))
        self.assertEqual(rates["correct_incumbent_harm_rate"], dict(numerator=1, denominator=2, value=.5))
        self.assertEqual(rates["generation_filter_loss"]["value"], .05)
        self.assertEqual(rates["design_selection_gap"]["value"], .15)
        self.assertEqual(report["aggregate"]["reasons"], dict(
            generation_rejection={"edit":1}, generation_skip={"all:recovered":1},
            design_rejection={"synthetic_gate":2}, design_not_evaluated={"synthetic_gate":1},
            fallback={"synthetic_fallback":2}))
        self.assertEqual(report["private"]["phrases"][1]["candidates"][0]["design_outcome"], "rejected")
        self.assertEqual(report, json.loads(json.dumps(report, allow_nan=False)))

    def test_duplicate_normalized_proposals_are_distinct_ids_but_not_duplicate_hits(self):
        p = phrase("p", "sora", [candidate("c0", "Hō!"), candidate("c1", "ho"),
                                 candidate("c2", "H O", False, "duplicate")])
        q = score(trace([p], [choice(p, "c0", "HO")]), {"p": "hō"})
        c = q["aggregate"]["counts"]
        self.assertEqual(c["generated_candidates"], 3)
        self.assertEqual(c["generated_distinct_texts"], 1)
        self.assertEqual(c["surviving_candidates"], 2)
        self.assertEqual(c["surviving_distinct_texts"], 1)
        self.assertTrue(c["generated_candidate_exact_hits"] == c["surviving_candidate_exact_hits"] == 1)
        self.assertEqual(c["reference_chars"], 2)
        self.assertEqual(c["applied_edits"], 0)

    def test_no_candidates_no_changes_zero_reference_char_and_empty_match_set(self):
        p = phrase("p", "sora")
        q = score(trace([p]), {"p": ""})
        c, r = q["aggregate"]["counts"], q["aggregate"]["rates"]
        self.assertTrue(c["zero_reference_char_phrases"] == 1 and c["reference_chars"] == 0)
        self.assertTrue(c["incumbent_edits"] == c["generated_min_edits"] == c["surviving_min_edits"] == c["applied_edits"] == 4)
        self.assertTrue(c["generation_filter_loss_edits"] == c["design_selection_gap_edits"] == 0)
        self.assertEqual(r["incumbent_cer"], dict(numerator=4, denominator=0, value=None))
        self.assertIsNone(r["correction_precision"]["value"])
        r = score(trace([p]), {"unmatched": "sora"}, [])
        self.assertEqual(r["aggregate"]["counts"]["matched_phrases"], 0)
        self.assertIsNone(r["aggregate"]["rates"]["generated_candidate_recall"]["value"])
        self.assertEqual(r["private"], dict(phrases=[], unmatched_phrase_ids=["p"], unmatched_reference_ids=["unmatched"]))
        z = score(trace([]), {})
        self.assertIsNone(z["aggregate"]["rates"]["coverage"]["value"])

    def test_correct_incumbent_fallback_not_candidate_recall(self):
        p = phrase("p", "sora")
        c = score(trace([p]), {"p": "sora"})["aggregate"]["counts"]
        self.assertTrue(c["generated_exact_hits"] == c["surviving_exact_hits"] == 1)
        self.assertTrue(c["generated_candidate_exact_hits"] == c["surviving_candidate_exact_hits"] == 0)

    def _bad_fixed_match_fails_before_candidate_access(self, matches):
        p, q = {"phrase_id":"p"}, {"phrase_id":"q"}
        with self.assertRaises(ValueError):
            score(trace([p,q], []), {"r":"aa","s":"bb"}, matches)

    def test_bad_fixed_match_fails_before_candidate_access_1(self):
        self._bad_fixed_match_fails_before_candidate_access([{'phrase_id': 'p', 'reference_id': 'r'}, {'phrase_id': 'p', 'reference_id': 's'}])

    def test_bad_fixed_match_fails_before_candidate_access_2(self):
        self._bad_fixed_match_fails_before_candidate_access([{'phrase_id': 'p', 'reference_id': 'r'}, {'phrase_id': 'q', 'reference_id': 'r'}])

    def test_bad_fixed_match_fails_before_candidate_access_3(self):
        self._bad_fixed_match_fails_before_candidate_access([{'phrase_id': 'missing', 'reference_id': 'r'}])

    def test_bad_fixed_match_fails_before_candidate_access_4(self):
        self._bad_fixed_match_fails_before_candidate_access([{'phrase_id': 'p', 'reference_id': 'missing'}])

    def test_nonvalidation_rejected_before_input_access(self):
        class Forbidden:
            def __getitem__(self, key):
                raise AssertionError("Input accessed")
            def __iter__(self):
                raise AssertionError("Input accessed")
            def items(self):
                raise AssertionError("Input accessed")
        for split in ["test", "train", "val", None]:
            with self.assertRaisesRegex(ValueError, "validation only"):
                score_trace(Forbidden(), split=split, matches=Forbidden(), references=Forbidden())
            with self.assertRaisesRegex(ValueError, "validation only"):
                aggregate_reports(Forbidden(), split=split)

    def test_applied_identity_and_final_text_must_match_trace(self):
        p = phrase("p", "aaa", [candidate("c0", "bbb")])
        with self.assertRaisesRegex(ValueError, "Final text inconsistent"):
            score(trace([p], [choice(p, "c0", "ccc")]), {"p":"bbb"})
        bad = choice(p, "c0", "bbb")
        bad["candidates"] = []
        with self.assertRaisesRegex(ValueError, "candidate IDs"):
            score(trace([p], [bad]), {"p":"bbb"})
        p["candidates"].append(candidate("c0", "ddd"))
        with self.assertRaisesRegex(ValueError, "Duplicate candidate_id"):
            score(trace([p]), {"p":"bbb"})

    def test_aggregate_sums_integer_edits_before_rates_and_keeps_rows_private(self):
        a=score(trace([phrase("same", "b")]), {"same":"a"})
        b=score(trace([phrase("same", "abcdefghi")]), {"same":"abcdefghi"})
        combined=aggregate_reports([a,b], split="validation")
        self.assertEqual(combined["aggregate"]["rates"]["incumbent_cer"], dict(numerator=1, denominator=10, value=.1))
        self.assertTrue("private" not in combined)
        self.assertEqual(combined["design_config"], {})
        b["design_config"] = {"mode":"different"}
        with self.assertRaisesRegex(ValueError, "Different design configs"):
            aggregate_reports([a,b],split="validation")
        self.assertEqual(combined["aggregate"]["counts"]["matched_phrases"], 2)
        self.assertEqual(combined["aggregate"]["reasons"]["fallback"], {"synthetic_fallback":2})
        self.assertIsNone(aggregate_reports([],split="validation")["aggregate"]["rates"]["incumbent_cer"]["value"])

    def _exact_edit_distance(self, a,b,edits):
        self.assertTrue(cer_distance(a,b) == cer_distance(b,a) == edits)

    def test_exact_edit_distance_1(self):
        self._exact_edit_distance('', '', 0)

    def test_exact_edit_distance_2(self):
        self._exact_edit_distance('abc', '', 3)

    def test_exact_edit_distance_3(self):
        self._exact_edit_distance('', 'xyz', 3)

    def test_exact_edit_distance_4(self):
        self._exact_edit_distance('kitten', 'sitting', 3)

    def test_exact_edit_distance_5(self):
        self._exact_edit_distance('aab', 'ab', 1)

    def test_exact_edit_distance_6(self):
        self._exact_edit_distance('abc', 'xyz', 3)

    def test_exact_edit_distance_7(self):
        self._exact_edit_distance('aa', 'aaa', 1)

    def test_phrase_edits_differ_from_concatenated_cer_and_do_not_rematch(self):
        # The hypothesis sequence concatenates to the reference sequence, but one
        # character is assigned to the wrong fixed phrase boundary.
        rows=[phrase("p","ab"),phrase("q","c")]
        refs={"x":"a","y":"bc"}
        fixed=[dict(phrase_id="p",reference_id="x"),dict(phrase_id="q",reference_id="y")]
        result=score(trace(rows),refs,fixed)
        self.assertEqual(result["aggregate"]["counts"]["applied_edits"], 2)
        self.assertEqual(cer_distance("abc","abc"), 0)

    def test_neutral_normalized_change_is_not_an_improvement(self):
        p = phrase("p", "aa", [candidate("c0", "cc")])
        result = score(trace([p], [choice(p, "c0", "cc")]), {"p": "bb"})
        counts = result["aggregate"]["counts"]
        self.assertTrue(counts["changed_phrases"] == counts["neutral_changed_phrases"] == 1)
        self.assertTrue(counts["improved_phrases"] == counts["harmful_phrases"] == 0)
        self.assertEqual(result["aggregate"]["rates"]["correction_precision"]["value"], 0)

    def test_reduce_rejects_inconsistent_stage_counts(self):
        r = score(trace([phrase("p","aa")]), {"p":"bb"})
        r["aggregate"]["counts"]["design_selection_gap_edits"] += 1
        with self.assertRaisesRegex(ValueError, "Inconsistent oracle aggregate counts"):
            aggregate_reports([r], split="validation")
