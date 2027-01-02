"""WL18 admission fixtures; no actual inbox, training, media or frozen inputs."""
import copy
import unittest
from aegisub_ai.feedback import wl18_admission as w
from aegisub_ai.feedback.contract import canonical_digest
from tests.test_feedback_admission import context, bind, record, sha, withdraw


def fixture(kind="timing", acoustic=None, n=1):
    auth = context()
    auth["family_splits"][sha(n)] = "train"
    submission = bind(auth, record(n, family=n, job=n, kind=kind, acoustic=acoustic), acoustic=acoustic)
    state = auth["events"][submission["event_id"]]
    p, b = state["record"]["provenance"], state["binding"]
    track = sha(13)
    scope = canonical_digest([p["recording_family"], track, p["source_revision"], b["span_start"], b["span_end"]])
    target = [100, 110, [[0, 50, 0], [50, 110, 0]]]
    candidate = {"schema": "wl23-review-candidate-v1", "observation": sha(10000+n),
                 "task": "line-timing", "scope_receipt": scope, "target_receipt": canonical_digest(target),
                 "judgment": "missing", "admission": "not-evaluated"}
    evidence = {"candidate_digest": canonical_digest(candidate),
                "input_id": submission["input_id"], "body_receipt": state["body_receipt"],
                "source_revision": p["source_revision"], "edited_revision": p["edited_revision"],
                "family": p["recording_family"], "track": p["audio_track"],
                "screen_track": track, "screen_target": target,
                "clock": canonical_digest(b["source_clock"]),
                "contributor": sha(14000+n), "recording": b["source_clock"]["recording_receipt"],
                "split": "fit", "purpose": "model_research", "issued_at": 1, "expires_at": 50,
                "revoked": False, "tasks": list(w.TASKS),
                "lyric_reference": b["family_lyric_receipt"],
                "acoustic_receipt": b["acoustic"]["receipt"] if acoustic else None}
    return [{"source": "screened_inbox", "candidate": candidate}], {evidence["candidate_digest"]: evidence}, [submission], auth


class WL18Tests(unittest.TestCase):
    def test_positive_timing_and_acoustic_distinct(self):
        args = fixture(acoustic="features")
        result = w.build_manifest(*args, 2)
        self.assertEqual(result["receipt"]["permitted_tasks"], ["acoustic_timing", "timing_only"])
        self.assertEqual(result["aggregate"]["actual_real_labels"], 0)
        self.assertFalse(result["receipt"]["training_allowed"])
        for task, row in result["aggregate"]["tasks"].items():
            self.assertTrue(row["reconciles"])
            self.assertEqual(row["decision"], "blocked")
            self.assertEqual(row["required_groups"], 40 if task.startswith("acoustic") else 20)
        self.assertEqual(result, w.build_manifest(*args, 2))
        self.assertFalse(w.recheck_before_use(result, *args, 2)["stale"])

    def test_distinct_text_reference_required(self):
        args = fixture(kind="text", acoustic="features")
        self.assertEqual(w.build_manifest(*args, 2)["receipt"]["permitted_tasks"], ["acoustic_text", "text_only"])
        next(iter(args[1].values()))["lyric_reference"] = None
        self.assertEqual(w.build_manifest(*args, 2)["receipt"]["permitted_tasks"], [])

    def test_revoke_expire_withdraw_and_protected(self):
        original = fixture(acoustic="features")
        prior = w.build_manifest(*original, 2)
        for mutation in ("revoked", "expired", "authority_withdrawn", "protected", "revision", "clock", "scope", "screen_scope", "screen_target"):
            args = copy.deepcopy(original)
            evidence = next(iter(args[1].values()))
            clock = 2
            if mutation == "revoked": evidence["revoked"] = True
            if mutation == "expired": clock = 50
            if mutation == "authority_withdrawn": withdraw(args[3], args[2][0])
            if mutation == "protected": args[3]["family_splits"][evidence["family"]] = "frozen_test"
            if mutation == "revision": evidence["source_revision"] = sha(123)
            if mutation == "clock": evidence["clock"] = sha(123)
            if mutation == "scope": evidence["purpose"] = "unknown"
            if mutation == "screen_scope": evidence["screen_track"] = sha(123)
            if mutation == "screen_target": evidence["screen_target"] = [100, 20, []]
            result = w.build_manifest(*args, clock)
            self.assertEqual(result["private_manifest"]["members"], [], mutation)
            self.assertTrue(w.recheck_before_use(prior, *args, clock)["stale"], mutation)

    def test_duplicate_and_unscreened(self):
        args = fixture()
        args[0].append(copy.deepcopy(args[0][0]))
        args[0].extend({"source": s} for s in w.SOURCES if s != "screened_inbox")
        result = w.build_manifest(*args, 2)
        self.assertEqual(len(result["private_manifest"]["members"]), 1)
        self.assertEqual(result["aggregate"]["tasks"]["timing_only"]["dispositions"]["duplicate"], 1)
        args[0].reverse()
        self.assertEqual(result, w.build_manifest(*args, 2))

    def test_receiver_ack_not_confirmation(self):
        args = fixture()
        args[1].clear()
        self.assertEqual(w.build_manifest(*args, 2)["receipt"]["permitted_tasks"], [])

    def test_membership_changed_same_count(self):
        args = fixture()
        prior = w.build_manifest(*args, 2)
        next(iter(args[1].values()))["contributor"] = sha(15)
        self.assertTrue(w.recheck_before_use(prior, *args, 2)["stale"])

    def test_task_readiness_requires_split_floors_and_contributor_isolation(self):
        observations, confirmations, submissions, authority = [], {}, [], context()
        for n in range(1, 41):
            obs, conf, sub, auth = fixture(acoustic="features", n=n)
            e = next(iter(conf.values()))
            # 24/8/8 satisfies acoustic support, while never training.
            e["split"] = "fit" if n <= 24 else "development" if n <= 32 else "evaluation"
            observations.extend(obs)
            confirmations.update(conf)
            submissions.extend(sub)
            authority["events"].update(auth["events"])
            authority["family_splits"].update(auth["family_splits"])
        args = observations, confirmations, submissions, authority
        report = w.build_manifest(*args, 2)["aggregate"]
        self.assertTrue(report["tasks"]["acoustic_timing"]["fixture_support_ready"])
        self.assertEqual(report["tasks"]["acoustic_timing"]["actual_verified_groups"], 0)
        self.assertEqual(report["tasks"]["acoustic_timing"]["decision"], "blocked")
        for evidence in confirmations.values():
            evidence["contributor"] = sha(9)
        report = w.build_manifest(*args, 2)["aggregate"]
        self.assertFalse(report["tasks"]["acoustic_timing"]["contributor_isolation"])
        self.assertFalse(report["tasks"]["acoustic_timing"]["fixture_support_ready"])

    def test_acoustic_evidence_not_delta(self):
        args = fixture(acoustic="features")
        next(iter(args[1].values()))["acoustic_receipt"] = None
        self.assertEqual(w.build_manifest(*args, 2)["receipt"]["permitted_tasks"], ["timing_only"])


if __name__ == "__main__":
    unittest.main()
