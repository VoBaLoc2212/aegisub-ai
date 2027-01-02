"""WL01 synthetic eligibility tests; no corpus or payload accesses."""
import hashlib
import json
from pathlib import Path
import unittest

from aegisub_ai.v2.wl01_inventory import inventory, TASKS, STATES


def row(i, **overrides):
    r = dict(id=str(i), family=str(i), scope="timing_and_recognition",
             receipts=[hashlib.sha256(f"{i}:{j}".encode()).hexdigest() for j in range(3)],
             paths=[f"{i}/{j}" for j in range(3)], identity_verified=True, artifact_refs=True,
             track_clock_verified=True, permissions={t:"allowed" for t in TASKS},
             new_feedback_verified=False)
    return dict(r, **overrides)


class InventoryTests(unittest.TestCase):
    def test_exact_dispositions_and_order_independent(self):
        rows = [row(1), row(2, family="1", scope="recognition_only"),
                row(3, permissions={"timing_supervision":"conflict"}),
                row(4, artifact_refs=False), row(5, track_clock_verified=False),
                row(6, permissions={})]
        d, a = inventory(rows, expected_slots=6, expected_families=5)
        self.assertEqual((d,a), inventory(rows[::-1], expected_slots=6, expected_families=5))
        self.assertEqual(a["tasks"]["timing_supervision"]["eligible"]["recordings"],1)
        self.assertEqual(a["tasks"]["timing_supervision"]["restricted"]["recordings"],2)
        self.assertEqual(a["tasks"]["timing_supervision"]["missing"]["recordings"],2)
        self.assertEqual(a["tasks"]["timing_supervision"]["quarantined"]["recordings"],1)
        self.assertEqual(a["tasks"]["new_owner_feedback"]["eligible"]["recordings"],0)
        for states in a["tasks"].values():
            self.assertEqual(set(states), set(STATES))
            self.assertEqual(sum(v["recordings"] for v in states.values()),6)

    def test_duplicate_paths_and_receipts_quarantine_both(self):
        a,b,c = row(1),row(2),row(3)
        b["paths"][0] = a["paths"][0].upper().replace("/", "\\")
        c["receipts"][0] = b["receipts"][1]
        _, out = inventory([a,b,c], expected_slots=3, expected_families=3)
        for states in out["tasks"].values():
            self.assertEqual(states["duplicate"]["recordings"],3)
            self.assertEqual(states["eligible"]["recordings"],0)

    def test_missing_receipts_and_weak_gate(self):
        d,a = inventory([row(1, receipts=[]),row(2,scope="recognition_only")],
                        expected_slots=2,expected_families=2)
        self.assertEqual(a["tasks"]["metadata_inventory"]["missing"]["recordings"],1)
        for name in ("reference_extraction","timing_supervision","acoustic_supervision"):
            self.assertEqual(a["tasks"][name]["eligible"]["recordings"],0)
            self.assertEqual(a["tasks"][name]["restricted"]["recordings"],1)

    def test_drift_and_protected_input_fail(self):
        with self.assertRaisesRegex(ValueError, "drift"):
            inventory([row(1)],expected_slots=2,expected_families=1)
        with self.assertRaisesRegex(ValueError, "protected"):
            inventory([row(1,split="test")],expected_slots=1,expected_families=1)

    def test_public_aggregate_reconciles_all_slots_and_owner_scope(self):
        a=json.loads((Path(__file__).resolve().parents[1]/"examples/feedback/"
                      "wl01-historical-inventory-aggregate.json").read_text(encoding="utf-8"))
        self.assertEqual((a["slots"],a["families"],a["timing_pairs"],a["recognition_only_pairs"]),
                         (108,104,107,1))
        self.assertEqual(a["authorized_verification_candidates"]["recordings"],107)
        self.assertEqual(a["authorized_verification_candidates"]["families"],103)
        self.assertEqual((a["validation_pairs"],a["test_pairs"]),(12,12))
        self.assertEqual(a["tasks"]["reference_extraction"]["missing"]["recordings"],107)
        self.assertEqual(a["tasks"]["baseline_measurement"]["eligible"]["recordings"],0)
        self.assertFalse(a["owner_scope"]["fit"])
        self.assertFalse(a["owner_scope"]["frozen_access"])
        self.assertEqual(a["observed_selected_track_clock_receipts"],0)
        for states in a["tasks"].values():
            self.assertEqual(sum(v["recordings"] for v in states.values()),108)
        self.assertEqual((a["media_copies"],a["payload_reads"],a["fits"]),(0,0,0))

    def test_receipt_conflict_and_privacy(self):
        d,a = inventory([row(1,identity_verified=False)], expected_slots=1,expected_families=1)
        self.assertEqual(a["tasks"]["reference_extraction"]["quarantined"]["recordings"],1)
        self.assertNotIn("details",a)
        self.assertNotIn("path",str(a).lower().replace("artifact_receipt",""))
        self.assertEqual((a["media_copies"],a["payload_reads"],a["fits"]),(0,0,0))


if __name__ == "__main__":
    unittest.main()
