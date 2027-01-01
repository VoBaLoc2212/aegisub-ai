"""Synthetic F1b projection vectors, validated against the authoritative F0 contract."""
import json
from pathlib import Path
import unittest

from aegisub_ai.feedback.contract import (
    admission_eligible, canonical_digest, validate_record, statistics_projection,
)


ROOT = Path(__file__).resolve().parents[1] / "examples" / "feedback"
FIXTURES = {x["name"]: x for x in json.loads((ROOT / "v1-diff.json").read_text("utf-8"))}
PROJECTIONS = json.loads((ROOT / "v1-diff-projections.json").read_text("utf-8"))


class FeedbackDiffContractTests(unittest.TestCase):
    def test_cross_language_projection_records(self):
        for case in PROJECTIONS:
            with self.subTest(fixture=case["fixture"], decision=case["decision"]):
                record = validate_record(case["record"])
                f = FIXTURES[case["fixture"]]
                self.assertEqual(record["provenance"]["source_revision"], canonical_digest(f["source"]))
                self.assertEqual(record["provenance"]["edited_revision"], canonical_digest(f["edited"]))
                self.assertEqual(record["relation_status"], "unpaired")
                self.assertEqual(set(record["payload"]), set(case["scopes"]))
                self.assertFalse(admission_eligible(record))
                self.assertFalse(admission_eligible(record, expected_provenance=record["provenance"],
                                                    withdrawn=False, research_authorized=True))

    def test_exact_contiguous_before_projection_and_scope_minimization(self):
        def project(row, scope):
            if scope == "text":
                return {"text": row["text"], "units": [
                    {"text": unit["text"], "rest": unit["rest"]} for unit in row["units"]
                ]}
            return {"start_cs": row["start_cs"], "end_cs": row["end_cs"], "units": [
                {"start_cs": u["start_cs"], "end_cs": u["end_cs"], "rest": u["rest"]}
                for u in row["units"]
            ]}

        for case in PROJECTIONS:
            record = case["record"]
            source = FIXTURES[case["fixture"]]["source"]["lines"]
            edited = FIXTURES[case["fixture"]]["edited"]["lines"]
            for side, rows in (("before", source), ("after", edited)):
                applicable = [scope for scope in ("text", "timing") if scope in record["payload"]]
                if not applicable:
                    continue
                count = len(record["payload"][applicable[0]][side])
                self.assertTrue(any(
                    all([project(row, scope) for row in rows[i:i + count]] ==
                        record["payload"][scope][side] for scope in applicable)
                    for i in range(len(rows) - count + 1)
                ), case["fixture"])
            if "timing" in record["payload"]:
                self.assertNotIn("text", json.dumps(record["payload"]["timing"]))
            if "text" in record["payload"]:
                self.assertNotIn("start_cs", json.dumps(record["payload"]["text"]))
                self.assertNotIn("end_cs", json.dumps(record["payload"]["text"]))
            if "statistics" in record["payload"]:
                stats = statistics_projection(record)
                self.assertEqual(set(stats["counts"]), {"before_lines", "after_lines", "before_units", "after_units"})
                self.assertNotIn("provenance", stats)


if __name__ == "__main__":
    unittest.main()
