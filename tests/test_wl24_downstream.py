"""WL24 synthetic linked membership/proposal invalidation; no actual execution."""
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aegisub_ai.feedback import wl18_admission as admission
from aegisub_ai.feedback import dry_run_proposals as proposals
from aegisub_ai.feedback.contract import canonical_digest
from tests.test_wl18_admission import fixture as one_member
from test_feedback_admission import context, withdraw, sha
from test_dry_run_proposals import prepare
if find_spec("aegisub_ai.feedback.wl19_fit_gate") is not None:
    from aegisub_ai.feedback import wl19_fit_gate as gate
    from tests.test_wl19_fit_gate import fixture as gate_fixture
else:  # #194 deliberately lands after #212 downstream.
    gate = gate_fixture = None


def cohort():
    observations, confirmations, submissions, authority = [], {}, [], context()
    for n in range(1, 21):
        obs, conf, sub, auth = one_member(n=n)
        row = next(iter(conf.values()))
        row["split"] = "fit" if n <= 12 else "development" if n <= 16 else "evaluation"
        observations.extend(obs)
        confirmations.update(conf)
        submissions.extend(sub)
        authority["events"].update(auth["events"])
        authority["family_splits"].update(auth["family_splits"])
    return observations, confirmations, submissions, authority


def pins(args, now=2):
    snapshot = admission.build_manifest(*args, now)
    _, conf, submissions, authority = args
    legacy = prepare(submissions, authority)
    plan = legacy[3]
    for m in snapshot["private_manifest"]["members"]:
        if m["task"] == "timing_only":
            plan["assignments"][m["target"]] = m["split"]
            plan["contributors"][m["target"]] = m["contributor"]
    plan["contributor_authority"] = canonical_digest(plan["contributors"])
    plan["split_receipt"] = canonical_digest(plan["assignments"])
    bound = dict(previous=snapshot, observations=args[0], confirmations=conf)
    return snapshot, legacy, bound


def gate_options(snapshot, args, now=2):
    _, options = gate_fixture()
    options["now"] = now
    receipt = snapshot["receipt"]["receipt_digest"]
    options["current_recheck"] = admission.recheck_before_use(snapshot, *args, now)
    options["dependencies"]["downstream"]["membership_receipt"] = receipt
    options["authorization"]["membership_receipt"] = receipt
    return options


class DownstreamCheck(unittest.TestCase):
    def setUp(self):
        # Synthetic SQLite stays in the isolated worktree, not the OS temp dir.
        outputs = Path(__file__).resolve().parents[1] / "outputs"
        outputs.mkdir(exist_ok=True)
        root = TemporaryDirectory(dir=outputs)
        self.addCleanup(root.cleanup)
        self.ledger = proposals.DryRunLedger(Path(root.name) / "ledger", synthetic=True)

    def test_positive_linked_mock_only_then_revoke_and_replay(self):
        args = cohort()
        snapshot, legacy, binding = pins(args)
        self.assertEqual(len(snapshot["private_manifest"]["members"]), 20)
        proposed = self.ledger.consider(*legacy, 2, wl18=binding)
        self.assertEqual(proposed["state"], "proposed")
        self.assertEqual(proposed["proposal"]["wl18_receipt"], snapshot["receipt"]["receipt_digest"])
        # Independent WL18 revocation, not the same as legacy F5 withdrawal.
        target = next(iter(args[1]))
        args[1][target]["revoked"] = True
        new = admission.build_manifest(*args, 3)
        self.assertEqual(len(new["private_manifest"]["members"]), 19)
        self.assertNotIn(target, {m["candidate_digest"] for m in new["private_manifest"]["members"]})
        stale = admission.recheck_before_use(snapshot, *args, 3)
        self.assertTrue(stale["stale"])
        with patch.object(proposals.MockExecutor, "review", side_effect=AssertionError("stale execution")):
            result = self.ledger.review(proposed["key"], *legacy, 3, wl18=binding, executor=proposals.MockExecutor())
        self.assertEqual(result["state"], "canceled")
        self.assertEqual(result["mock_review_count"], 0)
        self.assertFalse(result["actual_fit_allowed"])
        # Even after re-consent-like restoration of synthetic confirmation,
        # canceled proposal cannot resurrect via legacy or bound replay.
        args[1][target]["revoked"] = False
        for kwargs in ({}, {"wl18": binding}):
            self.assertEqual(self.ledger.consider(*legacy, 4, **kwargs)["state"], "canceled")
        self.assertTrue(all(r["state"] != "proposed" for r in self.ledger.history()))

    def test_expiry_cancels_without_legacy_authority_change(self):
        args = cohort()
        snap, legacy, binding = pins(args)
        p = self.ledger.consider(*legacy, 2, wl18=binding)
        self.assertEqual(p["state"], "proposed")
        expired = admission.build_manifest(*args, 50)
        self.assertEqual(expired["private_manifest"]["members"], [])
        self.assertEqual(expired["receipt"]["permitted_tasks"], [])
        check = admission.recheck_before_use(snap, *args, 50)
        self.assertTrue(check["stale"])
        with patch.object(proposals.MockExecutor, "review", side_effect=AssertionError("expired execution")):
            result = self.ledger.review(p["key"], *legacy, 50, wl18=binding, executor=proposals.MockExecutor())
        self.assertEqual(result["state"], "canceled")
        self.assertEqual(result["mock_review_count"], 0)

    def test_withdrawn_authority_cannot_restore_by_replaying_confirmation(self):
        args = one_member(acoustic="features")
        snapshot = admission.build_manifest(*args, 2)
        self.assertEqual(len(snapshot["private_manifest"]["members"]), 2)
        withdraw(args[3], args[2][0])
        for now in (3, 4):
            rebuilt = admission.build_manifest(*args, now)
            self.assertEqual(rebuilt["private_manifest"]["members"], [])
            self.assertTrue(admission.recheck_before_use(snapshot, *args, now)["stale"])
            self.assertEqual(rebuilt["aggregate"]["actual_real_labels"], 0)

    def test_corrupt_snapshot_rejects_bound_proposal(self):
        args = cohort()
        snap, legacy, binding = pins(args)
        old = deepcopy(snap)
        old["private_manifest"]["members"][0]["label"] = sha(12345)
        check = admission.recheck_before_use(old, *args, 2)
        self.assertTrue(check["stale"])
        p = self.ledger.consider(*legacy, 2, wl18=binding)
        self.assertEqual(p["state"], "proposed")
        binding["previous"] = old
        r = self.ledger.review(p["key"], *legacy, 3, wl18=binding, executor=proposals.MockExecutor())
        self.assertEqual(r["state"], "canceled")
        self.assertEqual(r["mock_review_count"], 0)

    def test_omitted_binding_and_mismatched_plan_cannot_bypass(self):
        args = cohort()
        snap, legacy, binding = pins(args)
        # Same member count, wrong contributor mapping is not equivalent.
        altered = deepcopy(legacy)
        target = next(iter(altered[3]["contributors"]))
        altered[3]["contributors"][target] = sha(55555)
        altered[3]["contributor_authority"] = canonical_digest(altered[3]["contributors"])
        self.assertEqual(self.ledger.consider(*altered, 2, wl18=binding)["state"], "blocked")
        # Correct exact pin allows synthetic proposal, but omitting it cancels.
        p = self.ledger.consider(*legacy, 2, wl18=binding)
        self.assertEqual(p["state"], "proposed")
        with patch.object(proposals.MockExecutor, "review", side_effect=AssertionError("unbound execution")):
            result = self.ledger.review(p["key"], *legacy, 3, executor=proposals.MockExecutor())
        self.assertEqual(result["state"], "canceled")
        self.assertEqual(result["mock_review_count"], 0)

    def test_reviewed_history_is_canceled_on_later_revocation(self):
        args = cohort()
        snap, legacy, binding = pins(args)
        p = self.ledger.consider(*legacy, 2, wl18=binding)
        self.assertEqual(p["state"], "proposed")
        reviewed = self.ledger.review(p["key"], *legacy, 3, wl18=binding,
                                      executor=proposals.MockExecutor())
        self.assertEqual(reviewed["state"], "reviewed")
        self.assertEqual(reviewed["mock_review_count"], 1)
        self.assertFalse(reviewed["actual_fit_allowed"])
        next(iter(args[1].values()))["revoked"] = True
        canceled = self.ledger.consider(*legacy, 4, wl18=binding)
        self.assertEqual(canceled["state"], "canceled")
        self.assertEqual(canceled["mock_review_count"], 1)  # historical evidence, never executable
        self.assertFalse(canceled["actual_fit_allowed"])
        self.assertEqual(canceled["work_scheduled"], 0)

    def test_withdrawal_during_mock_review_discards_receipt(self):
        args = cohort()
        snap, legacy, binding = pins(args)
        p = self.ledger.consider(*legacy, 2, wl18=binding)
        self.assertEqual(p["state"], "proposed")
        original = proposals.MockExecutor.review
        def revoke_during(self, proposal, boundary):
            result = original(self, proposal, boundary)
            next(iter(args[1].values()))["revoked"] = True
            return result
        with patch.object(proposals.MockExecutor, "review", revoke_during):
            result = self.ledger.review(p["key"], *legacy, 3, wl18=binding, executor=proposals.MockExecutor())
        self.assertEqual(result["state"], "canceled")
        self.assertEqual(result["mock_review_count"], 0)
        self.assertEqual(result["work_scheduled"], 0)
        self.assertEqual(result["optimizer_calls"], 0)

@unittest.skipUnless(gate is not None and gate_fixture is not None,
                     "#194 gate not integrated yet; repeat cross-check after #194")
class GateCrossCheck(unittest.TestCase):
    def assert_blocked(self, snapshot, options, reason):
        blocked = gate.fixture_gate(snapshot, **options)
        self.assertIn(reason, blocked["reasons"])
        self.assertFalse(blocked["training_allowed"])
        self.assertEqual(gate.mock_checkpoint(blocked)["mock_checkpoints"], 0)

    def test_exact_admitted_snapshot_and_revocation(self):
        args = cohort()
        snapshot, _, _ = pins(args)
        options = gate_options(snapshot, args)
        self.assertTrue(gate.fixture_gate(snapshot, **options)["fixture_mock_eligible"])
        next(iter(args[1].values()))["revoked"] = True
        check = admission.recheck_before_use(snapshot, *args, 3)
        self.assert_blocked(snapshot, {**options,"now":3,"current_recheck":check},
                            "stale_or_revoked_snapshot")

    def test_expiry_and_corruption_or_current_receipt_mismatch(self):
        args = cohort()
        snapshot, _, _ = pins(args)
        options = gate_options(snapshot, args)
        check = admission.recheck_before_use(snapshot, *args, 50)
        self.assert_blocked(snapshot, {**options,"now":50,"current_recheck":check},"expired_membership")
        old = deepcopy(snapshot)
        old["private_manifest"]["members"][0]["label"] = sha(12345)
        self.assert_blocked(old, options, "membership_digest_mismatch")
        changed = deepcopy(options["current_recheck"])
        changed["current_receipt"]["receipt_digest"] = sha(555)
        self.assert_blocked(snapshot, {**options,"current_recheck":changed}, "stale_or_revoked_snapshot")


if __name__ == "__main__":
    unittest.main()
