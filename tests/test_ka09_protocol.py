"""Golden mechanical checks for the synthetic KA09 preregistration."""
from copy import deepcopy
import json
import unittest

from aegisub_ai.v2 import ka09_protocol as k


def reference(number, *, family=None):
    offset = 10 * number
    return {
        "recording_id": f"synthetic{number}", "family_id": family or f"family{number}",
        "duration_cs": 220,
        "lines": [{
            "id": "l1", "text": "ta na", "start_cs": offset, "end_cs": 100 + offset,
            "units": [
                {"id": "l1:u1", "text": "ta ", "rest": False,
                 "start_cs": offset, "end_cs": offset+50},
                {"id": "l1:u2", "text": "na", "rest": False,
                 "start_cs": offset+50, "end_cs": offset+100},
            ],
        }],
    }


def prediction(ref, *, delta=0, check=False, fallback=False, runtime_ms=100):
    result = deepcopy(ref)
    result.update(effective_path="default", effective_fusion="fallback" if fallback else "applied",
                  fallback=fallback, runtime_ms=runtime_ms)
    for line in result["lines"]:
        line["review"] = check
        for row in [line, *line["units"]]:
            for side in ("start", "end"):
                row[side+"_cs"] += delta
    return result


def prepared(refs, *, deltas=None, unscorable=0):
    registration = k.register(
        refs, model_receipt="a"*64, normalization_id="ka01-v1", input_receipt="b"*64,
        family_splits={r["family_id"]: "synthetic_development" for r in refs},
        effective_fusion_by_recording={r["recording_id"]: "applied" for r in refs},
        registered_variants={133: "duration_candidate", 134: "onset_candidate"},
        input_audit={"expected":len(refs)+unscorable, "scored_reference_cases":len(refs),
                     "expected_rejected":0, "unscorable_invalid":unscorable, "missing_input":0,
                     "unexpected_rejection":0, "asr_calls":0,
                     "reference_receipt":k.digest(sorted(refs, key=lambda r:r["recording_id"])),
                     "case_manifest_receipt":"b"*64})
    old = {name: {"passed": 2, "total": 2, "suite_receipt": "c"*64} for name in k.OLD_SKILLS}
    base = {"variant": "ka01_default", "role": "comparator",
            "protocol_receipt": registration["protocol_receipt"], "evidence": "synthetic",
            "input_receipt": "b"*64, "source_commit": k.BASE_COMMIT, "model_receipt": "a"*64,
            "uses_reference_timing": False, "asr_calls":0, "old_skill": deepcopy(old),
            "outputs": [prediction(ref, delta=delta)
                        for ref, delta in zip(refs, deltas or [10]*len(refs), strict=True)]}
    candidate = deepcopy(base)
    candidate.update(variant="duration_candidate", role="candidate", issue=133,
                     source_commit="d"*40, outputs=[prediction(ref) for ref in refs])
    return registration, base, candidate


class RecordingGoldenTests(unittest.TestCase):
    def test_inclusive_50_and_100_counts(self):
        ref = reference(1)
        pred = prediction(ref, delta=5)
        # Line starts at +5; line ends at +10; second unit ends +10.
        pred["lines"][0]["end_cs"] += 5
        pred["lines"][0]["units"][1]["end_cs"] += 5
        r = k.score_recording(ref, pred)
        for key, expected in {"start50": 1, "end50": 0, "joint50": 0,
                              "start100": 1, "end100": 1, "joint100": 1}.items():
            self.assertEqual(r["lines"][key], expected)
        for key, expected in {"start50": 2, "end50": 1, "joint50": 1,
                              "start100": 2, "end100": 2, "joint100": 2}.items():
            self.assertEqual(r["units"][key], expected)
        self.assertEqual(r["units"]["absolute_errors_ms"]["end"], {
            "support": 2, "q50": {"exact": "75", "value": 75.0},
            "q90": {"exact": "95", "value": 95.0}})
        self.assertEqual(r["workload"]["unchecked_misses"], 0)
        self.assertEqual(r["problems"], {})

    def test_one_endpoint_beyond_threshold_is_joint_miss(self):
        ref = reference(1)
        pred = prediction(ref, delta=10)
        pred["lines"][0]["end_cs"] += 1
        pred["lines"][0]["units"][1]["end_cs"] += 1
        r = k.score_recording(ref, pred)
        self.assertEqual(r["lines"]["start100"], 1)
        self.assertEqual(r["lines"]["end100"], 0)
        self.assertEqual(r["lines"]["joint100"], 0)
        self.assertEqual(r["units"]["joint100"], 1)
        self.assertEqual(r["workload"]["unchecked_misses"], 1)
        self.assertEqual(r["workload"]["unchecked"], 2)
        self.assertEqual(r["workload"]["severe_unchecked"], 1)

    def test_missing_recording_is_all_misses_not_zero_percent_error(self):
        r = k.score_recording(reference(1), None)
        self.assertEqual(r["lines"]["unmatched_reference"], 1)
        self.assertEqual(r["units"]["unmatched_reference"], 2)
        self.assertEqual(r["units"]["joint100"], 0)
        self.assertEqual(r["units"]["rates"]["joint100"]["percent"]["value"], 0)
        self.assertEqual(r["jobs"]["missing"], 1)
        self.assertIsNone(r["workload"]["check_rate"]["percent"])
        self.assertIsNone(r["workload"]["unchecked_miss_rate"]["percent"])
        self.assertIsNone(r["units"]["absolute_errors_ms"]["start"]["q50"])
        self.assertIsNone(r["jobs"]["average_runtime_ms"])

    def test_empty_ok_response_is_incomplete_not_a_win(self):
        ref = reference(1)
        pred = prediction(ref)
        pred["lines"] = []
        r = k.score_recording(ref, pred)
        self.assertEqual(r["jobs"]["valid"], 1)
        self.assertEqual(r["lines"]["unmatched_reference"], 1)
        self.assertEqual(r["units"]["unmatched_reference"], 2)
        self.assertIn("line_sequence_changed", r["problems"])
        self.assertIsNone(r["workload"]["check_rate"]["percent"])

    def test_wrong_text_same_id_is_miss_and_extra(self):
        ref = reference(1)
        pred = prediction(ref)
        pred["lines"][0]["units"][1]["text"] = "invented"
        r = k.score_recording(ref, pred)
        self.assertEqual(r["units"]["matched"], 1)
        self.assertEqual(r["units"]["extra_predictions"], 1)
        self.assertEqual(r["units"]["unmatched_reference"], 1)
        self.assertEqual(r["workload"]["unchecked_misses"], 1)
        self.assertIn("unit_identity_text_or_rest_changed", r["problems"])

    def test_wrong_line_id_is_no_unit_rematching(self):
        ref = reference(1)
        pred = prediction(ref)
        pred["lines"][0]["id"] = "l2"
        r = k.score_recording(ref, pred)
        self.assertEqual(r["lines"]["matched"], 0)
        self.assertEqual(r["units"]["matched"], 0)
        self.assertEqual(r["units"]["extra_predictions"], 2)

    def test_extra_line_counts_own_denominator(self):
        ref = reference(1)
        pred = prediction(ref, check=True)
        extra = {"id":"l2", "text":"ba", "start_cs":130, "end_cs":140, "review":False,
                 "units":[{"id":"l2:u1", "text":"ba", "rest":False, "start_cs":130, "end_cs":140}]}
        pred["lines"].append(extra)
        r = k.score_recording(ref, pred)
        self.assertEqual(r["workload"]["check_rate"]["numerator"], 1)
        self.assertEqual(r["workload"]["check_rate"]["denominator"], 2)
        self.assertEqual(r["workload"]["check_rate"]["percent"]["value"], 50)
        self.assertEqual(r["lines"]["extra_predictions"], 1)
        self.assertEqual(r["units"]["extra_predictions"], 1)
        self.assertEqual(r["workload"]["review_units"], 2)
        self.assertEqual(r["workload"]["flagged_cs"], 100)
        self.assertEqual(r["workload"]["severe_unchecked"], 1)

    def test_invalid_span_cannot_supply_timing(self):
        ref = reference(1)
        pred = prediction(ref)
        pred["lines"][0]["units"][1]["start_cs"] -= 1
        r = k.score_recording(ref, pred)
        self.assertEqual(r["jobs"]["invalid"], 1)
        self.assertEqual(r["units"]["unmatched_reference"], 2)
        self.assertEqual(r["problems"], {"invalid_unit_span": 1})

    def test_duplicates_cannot_supply_timing(self):
        ref = reference(1)
        pred = prediction(ref)
        pred["lines"][0]["units"][1]["id"] = "l1:u1"
        r = k.score_recording(ref, pred)
        self.assertEqual(r["jobs"]["invalid"], 1)
        self.assertEqual(r["problems"], {"duplicate_unit_id": 1})

    def test_anchors_exact_not_tolerance(self):
        ref = reference(1)
        ref["lines"][0]["locked_start_cs"] = 10
        ref["lines"][0]["units"][0]["locked_end_cs"] = 60
        pred = prediction(ref, delta=1)
        r = k.score_recording(ref, pred)
        self.assertEqual(r["lines"]["joint50"], 1)
        self.assertEqual(r["units"]["joint50"], 2)
        self.assertEqual(r["problems"]["anchor_violation"], 2)

    def test_explicit_rest_and_order_conservation(self):
        ref = reference(1)
        line = ref["lines"][0]
        line["units"][0]["end_cs"] -= 5
        line["units"].insert(1, {"id":"rest1", "text":" ", "rest":True,
                                  "start_cs":55, "end_cs":60, "locked_start_cs":55})
        r = k.score_recording(ref, prediction(ref))
        self.assertEqual(r["units"]["reference"], 3)
        self.assertEqual(r["units"]["joint50"], 3)
        pred = prediction(ref)
        del pred["lines"][0]["units"][1]
        r = k.score_recording(ref, pred)
        self.assertEqual(r["units"]["unmatched_reference"], 1)
        self.assertIn("unit_sequence_changed", r["problems"])

    def test_all_flagged_unchecked_ratio_unavailable(self):
        r = k.score_recording(reference(1), prediction(reference(1), check=True))
        self.assertEqual(r["workload"]["unchecked"], 0)
        self.assertIsNone(r["workload"]["unchecked_miss_rate"]["percent"])

    def test_fallback_off_is_a_distinct_diagnostic_path(self):
        ref = reference(1)
        pred = prediction(ref)
        pred.update(effective_path="fusion_disabled", effective_fusion="off")
        self.assertEqual(k.score_recording(ref, pred)["problems"], {})
        pred.update(effective_path="enhancement_unavailable", effective_fusion="unavailable",
                    fallback=True)
        r = k.score_recording(ref, pred)
        self.assertEqual(r["jobs"]["fallback"], 1)
        self.assertEqual(r["jobs"]["fallback_rate"]["percent"]["value"], 100)
        self.assertEqual(r["problems"], {})


class ComparisonGoldenTests(unittest.TestCase):
    def setUp(self):
        self.refs = [reference(1), reference(2)]
        self.reg, self.base, self.candidate = prepared(self.refs)

    def compare(self):
        return k.compare(self.refs, self.reg, self.base, self.candidate)

    def test_mechanics_only_win_and_deterministic_report(self):
        r = self.compare()
        self.assertEqual(r["status"], "synthetic_mechanics_pass")
        self.assertTrue(r["protocol_pass"])
        self.assertFalse(r["eligible_for_owner_review"])
        self.assertEqual(r["release"], "retain_stable")
        self.assertEqual(r["baseline"]["units"]["joint50"], 0)
        self.assertEqual(r["candidate"]["units"]["joint50"], 4)
        self.assertEqual(r["paired_families"]["units_joint50"]["better"], 2)
        self.assertEqual(r["paired_families"]["units_joint50"]["macro_delta_pp"]["exact"], "100")
        self.assertEqual(r["paired_families"]["units_joint100"]["same"], 2)
        self.assertEqual(r, self.compare())
        self.assertNotIn("ta na", json.dumps(r))
        self.assertNotIn("synthetic1", json.dumps(r))

    def test_same_arm_equality_is_safe_but_not_meaningful(self):
        self.candidate["outputs"] = deepcopy(self.base["outputs"])
        r = self.compare()
        self.assertTrue(all(r["gates"].values()))
        self.assertFalse(any(r["meaningful"].values()))
        self.assertFalse(r["protocol_pass"])

    def test_exact_10_percent_runtime_limit_inclusive(self):
        for out in self.candidate["outputs"]:
            out["runtime_ms"] = 110
        self.assertTrue(self.compare()["gates"]["runtime"])
        self.candidate["outputs"][0]["runtime_ms"] = 111
        r = self.compare()
        self.assertFalse(r["gates"]["runtime"])
        self.assertFalse(r["protocol_pass"])

    def test_misleading_check_rate_suppression(self):
        self.base["outputs"][0] = prediction(self.refs[0], delta=11, check=True)
        self.candidate["outputs"][0] = prediction(self.refs[0], delta=11)
        r = self.compare()
        self.assertTrue(r["meaningful"]["check"])
        self.assertFalse(r["gates"]["severe_unchecked"])
        self.assertFalse(r["gates"]["unchecked_miss_rate"])
        self.assertFalse(r["protocol_pass"])

    def test_changed_count_cannot_reduce_check_denominator(self):
        self.base["outputs"][0]["lines"][0]["review"] = True
        self.candidate["outputs"][0]["lines"].append({
            "id":"l2", "text":"extra", "review":False, "start_cs":130, "end_cs":140, "units":[]})
        r = self.compare()
        self.assertEqual(r["candidate"]["workload"]["predicted_lines"], 3)
        self.assertTrue(r["meaningful"]["check"])
        self.assertFalse(r["gates"]["structural_integrity"])
        self.assertFalse(r["protocol_pass"])

    def test_paired_families_expose_pooled_harm(self):
        self.base["outputs"][0] = prediction(self.refs[0], delta=11)
        self.base["outputs"][1] = prediction(self.refs[1])
        self.candidate["outputs"][1] = prediction(self.refs[1], delta=11)
        r = self.compare()
        self.assertEqual(r["baseline"]["units"]["joint100"], r["candidate"]["units"]["joint100"])
        self.assertEqual(r["paired_families"]["units_joint100"]["worse"], 1)
        self.assertFalse(r["gates"]["units_paired_family_joint100"])
        self.assertFalse(r["protocol_pass"])

    def test_same_family_recordings_not_independent(self):
        refs = [reference(1, family="same"), reference(2, family="same")]
        reg, base, cand = prepared(refs)
        r = k.compare(refs, reg, base, cand)
        self.assertFalse(r["gates"]["minimum_family_support"])
        self.assertFalse(r["protocol_pass"])

    def test_new_fallback_is_not_safe(self):
        self.candidate["outputs"][0].update(fallback=True, effective_fusion="mixed")
        r = self.compare()
        self.assertEqual(r["candidate"]["jobs"]["fallback"], 1)
        self.assertFalse(r["gates"]["fallback"])
        self.assertFalse(r["protocol_pass"])

    def test_default_fusion_lock_rejects_wrong_comparator(self):
        self.base["outputs"][0].update(fallback=True, effective_fusion="fallback")
        r = self.compare()
        self.assertFalse(r["gates"]["structural_integrity"])
        self.assertEqual(r["baseline"]["problems"]["default_fusion_mismatch"], 1)

    def test_missing_runtime_and_old_skill_evidence_block(self):
        self.candidate["outputs"][0].pop("runtime_ms")
        self.candidate["old_skill"].pop("legacy_export")
        r = self.compare()
        self.assertIsNone(r["gates"]["runtime"])
        self.assertIsNone(r["old_skill_gates"]["legacy_export"])
        self.assertFalse(r["protocol_pass"])

    def test_old_skill_suite_and_result_required(self):
        self.candidate["old_skill"]["legacy_reopen"]["suite_receipt"] = "e"*64
        self.candidate["old_skill"]["timing_v2_fallback"]["passed"] = 1
        r = self.compare()
        self.assertFalse(r["old_skill_gates"]["legacy_reopen"])
        self.assertFalse(r["old_skill_gates"]["timing_v2_fallback"])
        self.assertFalse(r["protocol_pass"])

    def test_missing_output_and_unexpected_output(self):
        self.candidate["outputs"].pop()
        self.candidate["outputs"].append(prediction(reference(3)))
        r = self.compare()
        self.assertEqual(r["candidate"]["jobs"]["missing"], 1)
        self.assertEqual(r["candidate"]["jobs"]["unexpected"], 1)
        self.assertEqual(r["candidate"]["units"]["unmatched_reference"], 2)
        self.assertFalse(r["protocol_pass"])

    def test_oracle_or_reference_timing_rejected(self):
        self.candidate["role"] = "oracle"
        self.assertEqual(self.compare()["reason"], "oracle_or_non_candidate")
        self.candidate["role"] = "candidate"
        self.candidate["uses_reference_timing"] = True
        self.assertEqual(self.compare()["reason"], "reference_timing_not_blind")

    def test_unexpected_asr_rejected(self):
        self.candidate["asr_calls"] = 1
        self.assertEqual(self.compare()["reason"], "unexpected_asr_or_missing_receipt")

    def test_non_synthetic_evidence_rejected(self):
        self.candidate["evidence"] = "measured"
        self.assertEqual(self.compare()["reason"], "non_synthetic_evidence_forbidden")

    def test_unregistered_variant_rejected(self):
        self.candidate["variant"] = "unregistered"
        self.assertEqual(self.compare()["reason"], "candidate_not_registered")

    def test_missing_and_changed_receipts_rejected(self):
        self.candidate["input_receipt"] = "f"*64
        self.assertEqual(self.compare()["reason"], "arm_input_mismatch")
        self.candidate["input_receipt"] = "b"*64
        self.refs[0]["lines"][0]["units"][0]["text"] = "changed"
        self.assertEqual(self.compare()["reason"], "input_audit_reference_mismatch")

    def test_changed_gate_with_recomputed_digest_rejected(self):
        self.reg["protocol"]["rules"]["max_timing_loss_pp"] = 5
        self.reg["protocol_receipt"] = k.digest(self.reg["protocol"])
        self.assertEqual(self.compare()["reason"], "registration_changed")

    def test_unscorable_input_audit_blocks_filtered_subset(self):
        reg, base, candidate = prepared(self.refs, unscorable=1)
        r = k.compare(self.refs, reg, base, candidate)
        self.assertFalse(r["gates"]["input_audit_complete"])
        self.assertFalse(r["protocol_pass"])

    def test_exact_meaningful_joint_gain_threshold(self):
        refs = [reference(1), reference(2)]
        for ref in refs:
            ref["duration_cs"] = 6000
            line = ref["lines"][0]
            line["start_cs"] = 10
            line["end_cs"] = 5000
            line["text"] = " ".join(["za"]*250)
            line["units"] = [
                {"id":f"l1:u{i+1}", "text":"za", "rest":False,
                 "start_cs":10 + 20*i, "end_cs":20 + 20*i} for i in range(250)]
        reg, base, candidate = prepared(refs, deltas=[0, 0])
        base["outputs"][0]["lines"][0]["units"][0]["start_cs"] += 6
        r = k.compare(refs, reg, base, candidate)
        self.assertEqual(r["baseline"]["units"]["joint50"], 499)
        self.assertEqual(r["candidate"]["units"]["joint50"], 500)
        self.assertTrue(r["meaningful"]["units_joint50"])
        self.assertTrue(r["protocol_pass"])

    def test_invalid_status_and_incomplete_output_counts(self):
        self.candidate["outputs"][0]["status"] = "invalid"
        r = self.compare()
        self.assertEqual(r["candidate"]["jobs"]["invalid"], 1)
        self.assertFalse(r["candidate"]["jobs"]["output_counts_complete"])
        self.assertEqual(r["candidate"]["units"]["unmatched_reference"], 2)
        self.assertFalse(r["protocol_pass"])

    def test_registration_never_allows_frozen_or_cross_scope(self):
        with self.assertRaisesRegex(ValueError, "non_synthetic_split_forbidden"):
            k.register(self.refs, model_receipt="a"*64, normalization_id="ka01-v1",
                       input_receipt="b"*64, family_splits={"family1":"synthetic_development",
                                                          "family2":"frozen_test"},
                       effective_fusion_by_recording={"synthetic1":"applied","synthetic2":"applied"},
                       registered_variants={133:"duration_candidate"},
                       input_audit=self.reg["protocol"]["input_audit"])

    def test_wrong_default_path_rejected(self):
        self.base["outputs"][0]["effective_path"] = "fusion_disabled"
        self.base["outputs"][0]["effective_fusion"] = "off"
        r = self.compare()
        self.assertIn("effective_path_mismatch", r["baseline"]["problems"])
        self.assertFalse(r["protocol_pass"])

    def test_zero_unchecked_support_blocks_comparison(self):
        for arm in (self.base, self.candidate):
            for out in arm["outputs"]:
                out["lines"][0]["review"] = True
        r = self.compare()
        self.assertIsNone(r["gates"]["unchecked_miss_rate"])
        self.assertFalse(r["protocol_pass"])

    def test_separate_recording_ids_repeat_unit_ids_legally(self):
        r = self.compare()
        self.assertEqual(r["candidate"]["units"]["matched"], 4)

    def test_protocol_order_independent_of_recording_listing(self):
        original = self.reg["protocol_receipt"]
        reg, _, _ = prepared(list(reversed(self.refs)))
        self.assertEqual(reg["protocol_receipt"], original)


class KA01ReceiptTests(unittest.TestCase):
    def make_receipt(self):
        entries = []
        for path, fusion in (("default","applied"), ("fusion_disabled","off"),
                             ("enhancement_unavailable","unavailable")):
            for n in (1, 2):
                ref = reference(n)
                pred = prediction(ref)
                pred.update(effective_path=path, effective_fusion=fusion, fallback=fusion=="unavailable")
                entries.append({"path":path, "recording_id":ref["recording_id"],
                                "requested_mode":"align_romaji", "fixture_only":True,
                                "expected_rejection":None, "asr_calls":0, "status":"valid",
                                "score_eligible":True, "reference":ref, "prediction":pred,
                                "source":{"normalized_input":"ta na"}})
            entries.append({"path":path, "recording_id":"empty",
                            "requested_mode":"align_romaji", "fixture_only":True, "asr_calls":0,
                            "expected_rejection":"empty lyrics", "status":"rejected",
                            "score_eligible":False, "source":{"normalized_input":""}})
            entries.append({"path":path, "recording_id":"unsupported",
                            "requested_mode":"align_romaji", "fixture_only":True, "asr_calls":0,
                            "expected_rejection":None, "status":"invalid",
                            "score_eligible":False, "source":{"normalized_input":"test"}})
        return {"schema":"with-lyrics-baseline-v1", "evidence":"synthetic_only",
                "comparator":{"source_revision":k.BASE_COMMIT,"acoustic_measurement":False},
                "cases":entries}

    def test_audits_unscorable_and_rejected_cases_without_hiding_them(self):
        r = k.score_ka01_receipt(self.make_receipt())
        self.assertEqual(r["status"], "blocked")
        for report in r["paths"].values():
            self.assertEqual(report["input_audit"]["expected"], 4)
            self.assertEqual(report["input_audit"]["scored_reference_cases"], 2)
            self.assertEqual(report["input_audit"]["expected_rejected"], 1)
            self.assertEqual(report["input_audit"]["unscorable_invalid"], 1)
            self.assertEqual(report["scores"]["units"]["joint50"], 4)
            self.assertFalse(report["synthetic_comparator_ready"])
        self.assertFalse(r["eligible_for_owner_review"])

    def test_expected_rejection_only_is_not_invalid(self):
        receipt = self.make_receipt()
        receipt["cases"] = [c for c in receipt["cases"] if c["recording_id"] != "unsupported"]
        r = k.score_ka01_receipt(receipt)
        self.assertEqual(r["status"], "synthetic_comparator_mechanics_ready")
        self.assertFalse(r["eligible_for_owner_review"])

    def test_reference_parity_required(self):
        receipt = self.make_receipt()
        receipt["cases"] = [c for c in receipt["cases"] if c["recording_id"] != "unsupported"]
        changed = next(c for c in receipt["cases"] if c["path"] == "fusion_disabled" and c["score_eligible"])
        changed["reference"]["lines"][0]["start_cs"] += 1
        changed["reference"]["lines"][0]["units"][0]["start_cs"] += 1
        r = k.score_ka01_receipt(receipt)
        self.assertFalse(r["reference_parity"])
        self.assertEqual(r["status"], "blocked")

    def test_missing_path_and_input_drift_fail_closed(self):
        receipt = self.make_receipt()
        receipt["cases"].pop()
        with self.assertRaisesRegex(ValueError,"ka01_path_coverage"):
            k.score_ka01_receipt(receipt)
        receipt = self.make_receipt()
        receipt["cases"][4]["source"]["normalized_input"] = "changed"
        with self.assertRaisesRegex(ValueError,"ka01_input_changed_between_paths"):
            k.score_ka01_receipt(receipt)


if __name__ == "__main__":
    unittest.main()
