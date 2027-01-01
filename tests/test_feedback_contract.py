"""Synthetic-only tests for the offline feedback record contract."""

import copy
import json
from pathlib import Path
import unittest

from aegisub_ai.feedback.contract import (
    FeedbackValidationError, admission_eligible, canonical_bytes, canonical_digest,
    load_record_json, statistics_projection, validate_record,
)

FIXTURES = Path(__file__).resolve().parents[1] / "examples" / "feedback"


def read_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FeedbackContractTests(unittest.TestCase):
    def setUp(self):
        self.records = read_fixture("v1-valid.json")

    def test_synthetic_matrix_roundtrip(self):
        operations = set()
        for record in self.records:
            with self.subTest(operation=record["operation"]):
                operations.add(record["operation"])
                validated = validate_record(record)
                self.assertEqual(validated, record)
                self.assertIsNot(validated, record)
                self.assertEqual(load_record_json(canonical_bytes(validated)), record)
        self.assertTrue({"timing", "text", "split", "merge", "rest", "status_only",
                         "preference", "unchanged", "style", "assessment"} <= operations)

    def test_invalid_matrix_fails_closed(self):
        for case in read_fixture("v1-invalid.json"):
            with self.subTest(label=case["label"]):
                with self.assertRaises(FeedbackValidationError):
                    validate_record(case["record"])
                self.assertFalse(admission_eligible(case["record"],
                                                   expected_provenance=case["record"]["provenance"],
                                                   withdrawn=False, research_authorized=True))

    def test_canonical_matches_browser_vector(self):
        vector = read_fixture("v1-canonical.json")
        self.assertEqual(canonical_digest(vector),
                         "04436d903a8a20f2df308508d9069aa84d1aa919f5037c46872d76010935968e")
        self.assertEqual(canonical_digest(dict(reversed(list(vector.items())))),
                         canonical_digest(vector))
        for item in [float("nan"), 1.5, float("inf"), 2**53, {"非": 1},
                     {"z": "\ud800"}, object(), {1: 2}]:
            with self.subTest(kind=type(item).__name__):
                with self.assertRaises(FeedbackValidationError):
                    canonical_bytes(item)

    def test_snapshot_payload_digest_matches_browser(self):
        vector = read_fixture("v1-snapshot.json")
        self.assertEqual(canonical_digest(vector["expected_payload"]),
                         vector["expected_digest"])
        self.assertEqual(vector["expected_digest"],
                         "ae26c6cc2e3e73d802fce017938e94acd0c43b5944bd78bdec8861f431008fd2")

    def test_strict_json(self):
        for raw in [b'{"x":1,"x":2}', b'{"x": NaN}', b'{"x":1.0}',
                    b'{"x":"\xff"}', '{"x": "secretexample"}']:
            with self.subTest():
                with self.assertRaises(FeedbackValidationError) as err:
                    load_record_json(raw)
                self.assertNotIn("secretexample", str(err.exception))

    def test_statistics_projection_allowlist_and_no_identifiers(self):
        record = self.records[1]
        projection = statistics_projection(record)
        self.assertEqual(set(projection), {"schema_version", "event_kind", "operation",
                                           "relation_status", "decision", "counts"})
        encoded = canonical_bytes(projection)
        for secret in [record["event_id"], record["idempotency_key"],
                       record["created_at"], record["provenance"]["job_id"],
                       record["provenance"]["recording_family"], "mu na", "mu ne"]:
            self.assertNotIn(secret.encode(), encoded)
        self.assertEqual(set(projection["counts"]),
                         {"before_lines", "after_lines", "before_units", "after_units"})
        record = copy.deepcopy(record)
        record["consent"]["withdrawn_at"] = "2027-01-01T00:00:02.000Z"
        with self.assertRaises(FeedbackValidationError):
            statistics_projection(record)

    def test_scope_and_rights_fail_closed(self):
        record = copy.deepcopy(self.records[0])
        record["consent"]["destination"] = "authorized_share"
        with self.assertRaises(FeedbackValidationError):
            validate_record(record)
        record["consent"]["destination"] = "local_only"
        record["consent"]["purposes"].append("model_research")
        with self.assertRaises(FeedbackValidationError):
            validate_record(record)
        record["consent"]["rights_confirmed"] = True
        self.assertEqual(validate_record(record), record)
        p = record["provenance"]
        self.assertFalse(admission_eligible(record))
        self.assertFalse(admission_eligible(record, expected_provenance=p, withdrawn=False))
        self.assertFalse(admission_eligible(record, expected_provenance=p, research_authorized=True))
        self.assertTrue(admission_eligible(record, expected_provenance=p, withdrawn=False,
                                           research_authorized=True))
        record["consent"]["withdrawn_at"] = "2027-01-01T00:00:02.000Z"
        self.assertFalse(admission_eligible(record, expected_provenance=p, withdrawn=False,
                                            research_authorized=True))

    def test_unpaired_and_nonhuman_eligible_never(self):
        for record in self.records:
            if (record["provenance"]["pairing"] == "unpaired" or
                    record["event_kind"] != "explicit_confirmation" or
                    record["decision"] not in {"corrected_timing", "corrected_text"}):
                self.assertFalse(admission_eligible(record, expected_provenance=record["provenance"],
                                                    withdrawn=False, research_authorized=True))
        unknown = copy.deepcopy(self.records[0])
        unknown["provenance"]["decoder_receipt"] = None
        with self.assertRaises(FeedbackValidationError):
            validate_record(unknown)

    def test_parent_and_source_binding(self):
        parent = copy.deepcopy(self.records[0])
        child = copy.deepcopy(self.records[1])
        child["parent_event_ids"] = [parent["event_id"]]
        child["supersedes_event_id"] = parent["event_id"]
        child["provenance"]["edited_revision"] = "3" * 64
        self.assertEqual(validate_record(child, parent_records={parent["event_id"]: parent}), child)
        with self.assertRaises(FeedbackValidationError):
            validate_record(child, parent_records={})
        with self.assertRaises(FeedbackValidationError):
            validate_record(child, expected_provenance=parent["provenance"])
        bad = copy.deepcopy(parent)
        bad["provenance"]["source_revision"] = "4" * 64
        with self.assertRaises(FeedbackValidationError):
            validate_record(child, parent_records={parent["event_id"]: bad})
        child["consent"]["rights_confirmed"] = True
        child["consent"]["purposes"].append("model_research")
        self.assertFalse(admission_eligible(child, expected_provenance=child["provenance"],
                                            withdrawn=False, research_authorized=True))
        self.assertTrue(admission_eligible(child, expected_provenance=child["provenance"],
                                           parent_records={parent["event_id"]: parent},
                                           withdrawn=False, research_authorized=True))

    def test_correction_must_change_payload_and_ambiguous_never_admits(self):
        r = copy.deepcopy(self.records[0])
        r["payload"]["timing"]["after"] = r["payload"]["timing"]["before"]
        with self.assertRaises(FeedbackValidationError):
            validate_record(r)
        r = copy.deepcopy(self.records[0])
        r["consent"].update(rights_confirmed=True, purposes=["model_research"])
        r["relation_status"] = "ambiguous"
        self.assertFalse(admission_eligible(r, expected_provenance=r["provenance"],
                                            withdrawn=False, research_authorized=True))

    def test_timing_unit_order_and_cross_scope_alignment(self):
        r = copy.deepcopy(self.records[1])
        r["payload"]["timing"]["after"][0]["units"][1]["start_cs"] = 120
        with self.assertRaises(FeedbackValidationError):
            validate_record(r)
        r = copy.deepcopy(self.records[1])
        r["payload"]["text"]["after"][0]["units"] = []
        with self.assertRaises(FeedbackValidationError):
            validate_record(r)

    def test_synthetic_ids_and_time_type(self):
        for key, value in [("event_id", "a" * 32), ("created_at", "2027-01-01"),
                           ("schema_version", True), ("relation_status", "unpaired")]:
            r = copy.deepcopy(self.records[0])
            r[key] = value
            with self.assertRaises(FeedbackValidationError):
                validate_record(r)
