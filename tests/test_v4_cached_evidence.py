"""Synthetic-only regression tests for cached V4 release evidence."""
from contextlib import redirect_stdout
import io
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from aegisub_ai.lyrics import v4_pipeline as p
from aegisub_ai.lyrics import v4_eval as ev


class V4CachedEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.run = self.root / "candidate"
        self.run.mkdir()
        (self.run / "model.pt").write_bytes(b"synthetic candidate")
        self.args = SimpleNamespace(diagnostic_failed_validation=False)
        self.hashes = {
            "model": p.sha256(self.run / "model.pt"),
            **{name: "a" * 64 for name in (
                "decode", "evaluator", "v4_model", "baseline_model",
                "baseline_lock", "baseline_validation", "singing", "lexicon", "manifest",
            )},
        }
        for name, value in (("ROOT", self.root), ("current_source_hashes", lambda run: self.hashes)):
            patcher = patch.object(p, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(p, "call")
        self.call = patcher.start()
        self.addCleanup(patcher.stop)

    def validation(self, eligible=True, diagnostic=False):
        selection = {"eligible": eligible, "config": {"mode": "none"}}
        calibrator = {"center": [0.0], "scale": [1.0], "weights": [0.0, 0.0]}
        report = dict(split="validation", hashes=self.hashes, manifest=self.hashes["manifest"],
                      selection=selection, eligible=eligible, diagnostic=diagnostic,
                      calibrator=calibrator)
        p.atomic_json(self.run / "validation.json", report)
        lock = dict(schema=1, selected_on="validation", eligible=eligible, diagnostic=diagnostic,
                    selection=selection, model=calibrator, hashes=self.hashes,
                    validation=p.sha256(self.run / "validation.json"))
        p.atomic_json(self.run / "locked.json", lock)
        return lock

    def write_test_report(self, eligible=True, name="test.json"):
        baseline = dict(errors=20, chars=100, check=30, lines=100, hit100=75, units=100,
                        unchecked_misses=10, unchecked=70, severe_unchecked=20)
        v4 = dict(baseline, errors=10, check=10, hit100=90, unchecked_misses=2,
                  unchecked=90, severe_unchecked=4)
        gates, relative = ev.eligibility(baseline, v4)
        goals = ev.aspirations(v4)
        report = dict(split="test", lock=p.sha256(self.run / "locked.json"),
                      validation_eligible=eligible, diagnostic_only=not eligible,
                      release_eligible=eligible and relative and all(goals.values()),
                      relative_gate=relative, gates=gates, aspirations=goals,
                      totals={"baseline": baseline, "v4": v4},
                      metrics={"baseline": ev.metrics(baseline), "v4": ev.metrics(v4)})
        p.atomic_json(self.run / name, report)
        return report

    def state(self):
        return p.read(p.registry_path(self.run))

    def assert_rejected(self, exc=ValueError):
        with self.assertRaises(exc):
            p.evaluate(self.run, self.args)
        self.call.assert_not_called()
        self.assertIs(self.state()["release_eligible"], False)
        self.assertEqual(self.state()["stage"], "failed")

    def test_valid_reuse_and_recorded_identities(self):
        self.validation()
        self.write_test_report()
        p.evaluate(self.run, self.args)
        self.call.assert_not_called()
        state = self.state()
        self.assertIs(state["release_eligible"], True)
        self.assertEqual(state["artifacts"]["test.json"]["sha256"], p.sha256(self.run / "test.json"))
        p.evaluate(self.run, self.args)
        self.assertTrue(self.state()["release_eligible"])

    def test_replaced_lock_cannot_keep_release_eligibility(self):
        lock = self.validation()
        self.write_test_report()
        p.evaluate(self.run, self.args)
        # Same evidence semantics, changed serialized digest: this was
        # accepted before #244, including after a positive registry flag.
        lock["extra"] = "replacement"
        p.atomic_json(self.run / "locked.json", lock)
        self.assert_rejected()

    def test_stale_report_link_rejected_on_first_adoption(self):
        lock = self.validation()
        self.write_test_report()
        lock["extra"] = "replacement"
        p.atomic_json(self.run / "locked.json", lock)
        self.assert_rejected()

    def test_changed_model_clears_registry_release_eligibility(self):
        self.validation()
        self.write_test_report()
        p.evaluate(self.run, self.args)
        (self.run / "model.pt").write_bytes(b"different candidate")
        self.assert_rejected()

    def test_missing_model_clears_registry_release_eligibility(self):
        self.validation()
        self.write_test_report()
        p.evaluate(self.run, self.args)
        (self.run / "model.pt").unlink()
        self.assert_rejected()

    def test_source_context_drift_rejected(self):
        self.validation()
        self.write_test_report()
        p.evaluate(self.run, self.args)
        self.hashes = dict(self.hashes, manifest="b" * 64)
        self.assert_rejected()

    def test_validation_changed_rejected(self):
        self.validation()
        self.write_test_report()
        validation = p.read(self.run / "validation.json")
        p.atomic_json(self.run / "validation.json", dict(validation, extra="changed"))
        self.assert_rejected()

    def test_legacy_summary_without_proof_rejected(self):
        self.validation()
        p.atomic_json(self.run / "test-summary.json", {"release_eligible": True})
        self.assert_rejected()

    def test_legacy_filename_with_full_proof_accepted(self):
        self.validation()
        self.write_test_report(name="test-summary.json")
        p.evaluate(self.run, self.args)
        self.call.assert_not_called()
        self.assertTrue(self.state()["release_eligible"])

    def test_conflicting_reports_rejected(self):
        self.validation()
        report = self.write_test_report()
        p.atomic_json(self.run / "test-summary.json", dict(report, different="other evidence"))
        self.assert_rejected()

    def test_duplicate_reports_with_identical_proof_accepted(self):
        self.validation()
        report = self.write_test_report()
        p.atomic_json(self.run / "test-summary.json", report)
        p.evaluate(self.run, self.args)
        self.call.assert_not_called()
        self.assertTrue(self.state()["release_eligible"])

    def test_malformed_json_rejected(self):
        self.validation()
        (self.run / "test.json").write_text('{"split": "test",', encoding="utf8")
        self.assert_rejected()

    def test_duplicate_json_key_rejected(self):
        self.validation()
        report = self.write_test_report()
        (self.run / "test.json").write_text(
            json.dumps(report)[:-1] + ', "release_eligible": true}', encoding="utf8")
        self.assert_rejected()

    def test_truthy_release_flag_rejected(self):
        self.validation()
        report = self.write_test_report()
        p.atomic_json(self.run / "test.json", dict(report, release_eligible="true"))
        self.assert_rejected()

    def test_inconsistent_gate_rejected(self):
        self.validation()
        report = self.write_test_report()
        report["gates"]["meaningful"] = False
        p.atomic_json(self.run / "test.json", report)
        self.assert_rejected()

    def test_recorded_report_replacement_rejected(self):
        self.validation()
        report = self.write_test_report()
        p.evaluate(self.run, self.args)
        p.atomic_json(self.run / "test.json", dict(report, extra="changed"))
        self.assert_rejected()

    def test_missing_report_existing_lock_does_not_trigger_test(self):
        self.validation()
        self.assert_rejected()

    def test_missing_recorded_report_does_not_trigger_test(self):
        self.validation()
        self.write_test_report()
        p.evaluate(self.run, self.args)
        (self.run / "test.json").unlink()
        self.assert_rejected()

    def test_missing_lock_after_prior_test_does_not_trigger_validation(self):
        self.validation()
        self.write_test_report()
        p.evaluate(self.run, self.args)
        (self.run / "locked.json").unlink()
        self.assert_rejected()

    def test_diagnostic_only_requires_option_and_never_releases(self):
        self.validation(eligible=False, diagnostic=True)
        self.write_test_report(eligible=False)
        p.evaluate(self.run,self.args)
        self.assertEqual(self.state()["stage"],"validation_rejected")
        self.assertFalse(self.state()["release_eligible"])
        self.args.diagnostic_failed_validation = True
        p.evaluate(self.run,self.args)
        self.assertEqual(self.state()["stage"],"evaluated")
        self.assertTrue(self.state()["diagnostic_only"])
        self.assertFalse(self.state()["release_eligible"])
        self.call.assert_not_called()

    def test_explicit_dataset_context_is_still_disabled(self):
        lock = self.validation()
        p.atomic_json(self.run / "locked.json", dict(lock, dataset_context={"schema": 1}))
        self.assert_rejected()

    def test_fresh_validation_preserves_first_test_flow(self):
        def simulate(module, args):
            if args[0] == "validation":
                self.validation()
            else:
                self.assertEqual(args[0], "test")
                self.write_test_report()
        self.call.side_effect = simulate
        p.evaluate(self.run, self.args)
        self.assertEqual([call.args[1][0] for call in self.call.call_args_list], ["validation", "test"])
        self.assertTrue(self.state()["release_eligible"])

    def test_first_test_failure_is_not_automatically_retried(self):
        def simulate(module, args):
            if args[0] == "validation":
                self.validation()
            else:
                raise RuntimeError("synthetic interruption")
        self.call.side_effect = simulate
        with self.assertRaises(RuntimeError):
            p.evaluate(self.run, self.args)
        self.assertFalse(self.state()["release_eligible"])
        self.call.reset_mock(side_effect=True)
        self.assert_rejected()

    def test_nonfinite_exponent_rejected(self):
        self.validation()
        report = self.write_test_report()
        (self.run / "test.json").write_text(
            json.dumps(report)[:-1] + ', "extra": 1e999}', encoding="utf8")
        self.assert_rejected()

    def test_invalid_aggregate_count_rejected(self):
        self.validation()
        report = self.write_test_report()
        report["totals"]["v4"]["hit100"] = 101
        p.atomic_json(self.run / "test.json", report)
        self.assert_rejected()

    def test_unverified_prior_positive_registry_cannot_trigger_test(self):
        p.atomic_json(p.registry_path(self.run), {"release_eligible": True, "events": []})
        self.assert_rejected()

    def test_recorded_model_identity_conflict_rejected(self):
        self.validation()
        self.write_test_report()
        p.evaluate(self.run, self.args)
        state = self.state()
        state["artifacts"]["model.pt"]["bytes"] += 1
        p.atomic_json(p.registry_path(self.run), state)
        self.assert_rejected()
    def test_actual_source_fingerprints_use_only_metadata_and_artifacts(self):
        baseline = self.root / "baseline"
        singing = self.root / "singing"
        dataset = self.root / "dataset"
        for folder, names in ((baseline, ("timing.pt", "locked.json", "validation.json")),
                              (singing, ("locked.json", "readings.json")),
                              (dataset, ("manifest.json",))):
            folder.mkdir()
            for name in names:
                (folder / name).write_bytes(("synthetic " + name).encode("utf8"))
        with (patch.object(ev, "V3", baseline),
              patch.object(ev, "SINGING", singing),
              patch.object(ev, "DATA", dataset),
              patch.object(ev, "inventory") as inventory,
              patch.object(ev, "evaluation_context") as context,
              patch.object(ev, "load") as load,
              patch.object(p, "current_source_hashes", ev.source_hashes)):
            self.hashes = ev.source_hashes(self.run)
            self.validation()
            self.write_test_report()
            p.evaluate(self.run, self.args)
            self.assertTrue(self.state()["release_eligible"])
            (dataset / "manifest.json").write_bytes(b"changed synthetic manifest")
            self.assert_rejected()
            for forbidden in (inventory, context, load):
                forbidden.assert_not_called()
    def test_evaluate_cli_reports_verified_registry_without_subprocess(self):
        self.validation()
        report = self.write_test_report()
        args = ["evaluate", "--run", str(self.run)]
        with patch.object(p, "PROJECT", self.root), redirect_stdout(io.StringIO()) as out:
            p.main(args)
            result = json.loads(out.getvalue())
            self.assertTrue(result["registry"]["release_eligible"])
            report["lock"] = "0" * 64
            p.atomic_json(self.run / "test.json", report)
            with self.assertRaises(ValueError):
                p.main(args)
        self.call.assert_not_called()
        self.assertFalse(self.state()["release_eligible"])
    def test_new_missing_model_does_not_reserve_run_name(self):
        (self.run / "model.pt").unlink()
        with self.assertRaises(ValueError):
            p.evaluate(self.run, self.args)
        self.assertFalse(p.registry_path(self.run).exists())
        self.call.assert_not_called()