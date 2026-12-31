"""Train-only cohort receipts: synthetic checks independent of the private corpus."""
from copy import deepcopy
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aegisub_ai.lyrics import v4_cohort as c
from aegisub_ai.workspace_guard import PROJECT


def h(value):
    return hashlib.sha256(str(value).encode()).hexdigest()


def make_rows(n=6):
    manifest = h("manifest")
    rows, snap = [], {"manifest_sha256": manifest,
                     "splits": {"train": [], "validation": [], "test": []}}
    for i in range(n + 2):
        split = "train" if i < n else "validation" if i == n else "test"
        sid = str(i + 1)
        # First two rows are alternate versions of the same train song.
        group = "duplicate" if i < 2 else "group-" + sid
        row = dict(id=sid, group=group, split=split,
                   sha256=h("audio-" + sid), manifest_sha256=manifest,
                   audio_seconds=10., lag_ms=100 if i == 3 else 0)
        rows.append(row)
        snap["splits"][split].append(dict(id=sid, group=group, audio=row["sha256"],
                                          labels=h("labels-" + sid)))
    weak = dict(id="weak", group="weak-group", split="train", scope=c.WEAK,
                audio_seconds=10., sha256=h("weak audio"), transcript_sha256=h("weak transcript"))
    return rows, snap, weak


def synthetic_labels(row, expected):
    assert row["split"] == "train", "Validation/test labels must not be used to rank cohorts"
    durations = {
        "1": [5] * 60, "2": [10] * 30, "3": [170] * 3,
        "4": [30] * 10, "5": [40] * 2, "6": [45] * 8,
    }.get(row["id"], [20] * 20)
    units, t = [], 0
    for d in durations:
        units.append(dict(kind="text", label="a", start_cs=t, end_cs=t + d))
        t += d
    return [{"start_cs": 0, "end_cs": t, "units": units}]


def weak_clips(row):
    return [{"clip_start_cs": 0, "clip_end_cs": 250, "units": ["a"]},
            {"clip_start_cs": 200, "clip_end_cs": 500, "units": ["b"]}]


class V4CohortTests(unittest.TestCase):
    def setUp(self):
        self.rows, self.snap, self.extra = make_rows()
        self.labels = patch.object(c, "labels", side_effect=synthetic_labels)
        self.weak = patch.object(c, "transcript_clips", side_effect=weak_clips)
        self.labels.start()
        self.weak.start()
        self.addCleanup(self.labels.stop)
        self.addCleanup(self.weak.stop)

    def build(self, kind, **kwargs):
        return c.build_profile(kind, self.rows, self.snap, self.extra, **kwargs)

    def test_profiles_train_only_scopes_and_expected_counts(self):
        profiles = {kind: self.build(kind) for kind in c.KINDS}
        sizes = {kind: p["selected_pair_count"] for kind, p in profiles.items()}
        self.assertEqual(sizes, {"full": 7, "clean-timing": 4, "recognition": 7,
                                 "fast": 2, "sustained": 1, "balanced": 6})
        train = {r["id"] for r in self.rows if r["split"] == "train"} | {"weak"}
        holdout = set()
        for p in profiles.values():
            self.assertLessEqual(set(p["selected_ids"]), train)
            self.assertEqual(p["holdout_pairs"], {"validation": 1, "test": 1})
            self.assertEqual(set(p["selected_ids"]), set(p["timing_ids"]) | set(p["recognition_only_ids"]))
            self.assertTrue(all(e["split"] == "train" for e in p["entries"]))
            holdout.add(p["holdout_sha256"])
        self.assertEqual(len(holdout), 1)
        self.assertEqual(profiles["full"]["recognition_only_ids"], ["weak"])
        self.assertEqual(profiles["clean-timing"]["recognition_only_ids"], [])
        self.assertEqual(profiles["sustained"]["selected_ids"], ["3"])
        self.assertIn("1", profiles["fast"]["selected_ids"])
        self.assertEqual(profiles["balanced"]["counts"]["groups"], 6)
        self.assertEqual(len(profiles["balanced"]["groups"]), len(profiles["balanced"]["selected_ids"]))

    def test_deterministic_when_row_order_changes(self):
        for kind in c.KINDS:
            a = self.build(kind, seed=555)
            b = c.build_profile(kind, list(reversed(self.rows)), self.snap,
                                self.extra, seed=555)
            self.assertEqual(a, b)
            self.assertEqual(c.verify_profile(a, self.rows, self.snap, self.extra), a)

    def test_larger_cap_does_not_invent_data(self):
        p = self.build("full", max_pairs=151)
        self.assertEqual(p["max_pairs"], 151)
        self.assertEqual(p["available_pair_count"], 7)
        self.assertEqual(p["selected_pair_count"], 7)
        self.assertEqual(len(p["entries"]), 7)

    def test_profile_is_count_agnostic_for_expanded_verified_inventory(self):
        rows, snap, extra = make_rows(160)
        p = c.build_profile("full", rows, snap, extra, max_pairs=151)
        self.assertEqual(p["available_pair_count"], 161)
        self.assertEqual(p["selected_pair_count"], 151)
        self.assertEqual(p["counts"]["groups"], 151)
        self.assertNotIn("161", p["selected_ids"])
        self.assertNotIn("162", p["selected_ids"])
        self.assertEqual(len(c.select_rows(rows, p)), len(p["timing_ids"]) + 2)

    def test_group_first_cap_and_holdout_unchanged(self):
        p = self.build("full", max_pairs=4)
        self.assertEqual(len(p["groups"]), 4)
        before = deepcopy(self.rows)
        kept = c.select_rows(self.rows, p)
        self.assertEqual([r for r in kept if r["split"] != "train"],
                         [r for r in before if r["split"] != "train"])
        self.assertEqual(self.rows, before)
        self.assertEqual({r["id"] for r in kept if r["split"] == "train"}, set(p["timing_ids"]))

    def test_reject_heldout_id_even_if_receipt_hash_recomputed(self):
        p = self.build("full")
        p["timing_ids"][0] = "7"  # Validation.
        p["selected_ids"][0] = "7"
        p["entries"][0]["id"] = "7"
        p.pop("selection_sha256")
        p["selection_sha256"] = c.digest(p)
        with self.assertRaisesRegex(ValueError, "verified deterministic"):
            c.verify_profile(p, self.rows, self.snap, self.extra)
        with self.assertRaises(ValueError):
            c.select_rows(self.rows, p)

    def test_holdout_identity_change_rejected(self):
        p = self.build("full")
        altered = deepcopy(self.snap)
        altered["splits"]["test"][0]["labels"] = h("changed test labels")
        with self.assertRaisesRegex(ValueError, "verified deterministic"):
            c.verify_profile(p, self.rows, altered, self.extra)

    def test_source_metadata_and_group_leakage_rejected(self):
        bad = deepcopy(self.rows)
        bad[0]["split"] = "test"
        with self.assertRaises(ValueError):
            c.build_profile("full", bad, self.snap, self.extra)
        leaked = dict(self.extra, group=self.rows[-1]["group"])
        with self.assertRaisesRegex(ValueError, "split leakage"):
            c.build_profile("full", self.rows, self.snap, leaked)

    def test_unverified_receipt_and_invalid_parameters(self):
        p = self.build("recognition")
        p["selected_pair_count"] += 1
        with self.assertRaisesRegex(ValueError, "digest changed"):
            c.verify_profile(p, self.rows, self.snap, self.extra)
        for max_pairs in (0, -1, True):
            with self.assertRaises(ValueError):
                self.build("full", max_pairs=max_pairs)
        with self.assertRaises(ValueError):
            self.build("full", seed=-1)

    def test_immutable_output_and_trainer_api(self):
        with tempfile.TemporaryDirectory(dir=PROJECT) as d:
            base = Path(d)
            with patch.object(c, "OUTPUT", base):
                p = self.build("clean-timing")
                f = c.write_profile(p, base / "profile.json")
                ids, read = c.read_cohort(f, self.rows, self.snap, self.extra)
                self.assertEqual(read, p)
                self.assertEqual(ids, set(p["selected_ids"]))
                with self.assertRaises(FileExistsError):
                    c.write_profile(p, f)
                with self.assertRaises(ValueError):
                    c.write_profile(p, base.parent / "not-allowed.json")


if __name__ == "__main__":
    unittest.main()
