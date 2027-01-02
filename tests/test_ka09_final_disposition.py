"""Archive-only consistency tests: no candidate reruns or actual data."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from aegisub_ai.v2.ka09_final_disposition import DispositionError, validate_disposition
from aegisub_ai.v2.ka09_protocol import digest,rules

FIXTURE=Path(__file__).resolve().parents[1]/"examples"/"feedback"/"ka09-final-synthetic-dispositions.json"


def archive():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def by_issue(record,issue):
    return next(c for c in record["candidates"] if c["issue"]==issue)


class FinalDispositionTests(unittest.TestCase):
    def test_checked_in_archive_conserves_all_six_candidates_and_lock(self):
        record=archive(); r=validate_disposition(record)
        self.assertEqual(record["protocol"]["rules_digest"],digest(rules()))
        self.assertEqual((r["candidates"],r["blocked"],r["deferred"],r["promotion_eligible"]),(6,5,1,0))
        self.assertEqual(r["decision"],"retain_stable")
        self.assertTrue(r["issue_close_ready"])
        self.assertEqual(r["integration_status"],"complete")
        self.assertEqual(record["receipts"]["ka06"]["merge_commit"],record["review_base"])
        self.assertFalse(r["actual_release_authorized"])
        self.assertFalse(r["actual_fit_authorized"])
        self.assertEqual(r,validate_disposition(deepcopy(record)))

    def test_actual_comparator_failed_cases_not_filtered(self):
        record=archive();base=record["baseline"]
        self.assertEqual((base["attempted"],base["valid"],base["invalid"],base["expected_rejected"]),(36,21,3,12))
        for path in base["paths"].values():
            self.assertEqual((path["lines"]["reference"],path["all_predicted_lines"]),(9,10))
            self.assertEqual((path["units"]["reference"],path["all_predicted_units"]),(21,25))
            self.assertEqual(path["units"]["absolute_error_ms"]["start_q50_q90"],[None,None])
        self.assertEqual(record["protocol"]["actual_comparator_status"],"blocked")

    def test_negative_findings_are_not_hidden_by_aggregate_gains(self):
        r=archive()
        self.assertEqual(by_issue(r,134)["specific_findings"]["applied_without_movement"],3)
        self.assertEqual(by_issue(r,133)["specific_findings"]["held_final_duration_q50_ms"],[150,450,210])
        self.assertEqual(by_issue(r,138)["paired_unit_joint100"]["worse"],1)
        self.assertEqual(by_issue(r,136)["arms"]["candidate"]["workload"]["check"],7)
        split=by_issue(r,135)["arms"]["candidate"]["units"]
        self.assertEqual((split["reference"],split["matched"],split["unmatched_reference"],split["extra_predictions"]),(31,20,11,7))
        self.assertEqual(split["hits100"][2],20)
        self.assertEqual(split["absolute_error_ms"]["support"],20)
        self.assertEqual(split["absolute_error_ms"]["end_q50_q90"],[None,None])
        personal=by_issue(r,137)
        self.assertEqual(personal["specific_findings"]["residual_edits"],[40,8,2])
        self.assertEqual(personal["arms"]["candidate"]["workload"]["severe_unchecked"],2)

    def test_public_workload_table_uses_each_arms_predicted_denominators(self):
        report=(FIXTURE.parents[2]/"docs"/"KA09_FINAL_DECISION.md").read_text(encoding="utf-8")
        section=report.split("### Workload and unchecked safety",1)[1].split("\n\n",2)[1]
        rows=[[cell.strip() for cell in line.strip("|").split("|")]
              for line in section.splitlines() if line.startswith("|")]
        self.assertEqual(rows[0], ["KA / arm", "CHECK / predicted lines",
                                 "review / predicted units", "flagged cs", "severe",
                                 "unchecked misses / unchecked predicted units"])
        expected={
            "03 all": (134, ("default","fusion_off","candidate")),
            "04 current/context": (133, ("current","candidate")),
            "04 uniform": (133, ("uniform",)),
            "05 current": (138, ("current",)),
            "05 candidate": (138, ("candidate",)),
            "06 current/no-new": (136, ("current",)),
            "06 candidate": (136, ("candidate",)),
            "07 current": (135, ("current",)),
            "07 candidate": (135, ("candidate",)),
            "08 none/#106": (137, ("none","line_profile")),
            "08 candidate": (137, ("candidate",)),
        }
        self.assertEqual(len(rows[2:]),len(expected))
        self.assertEqual({row[0] for row in rows[2:]},set(expected))
        record=archive()
        for label,*values in rows[2:]:
            issue, arms=expected[label]
            for arm in arms:
                with self.subTest(label=label,arm=arm):
                    w=by_issue(record,issue)["arms"][arm]["workload"]
                    self.assertEqual(values,[
                        f'{w["check"]}/{w["predicted_lines"]}',
                        f'{w["review_units"]}/{w["predicted_units"]}',
                        "unknown" if w["flagged_cs"] is None else str(w["flagged_cs"]),
                        str(w["severe_unchecked"]),
                        f'{w["unchecked_misses"]}/{w["unchecked"]}',
                    ])

    def test_changed_reference_denominator_rejected_even_if_hit_conservation_matches(self):
        r=archive();u=by_issue(r,135)["arms"]["candidate"]["units"]
        u["reference"]=20;u["unmatched_reference"]=0
        with self.assertRaisesRegex(DispositionError,"changed_reference_denominator"):
            validate_disposition(r)

    def test_invalid_workload_denominator_and_quantile_support_fail(self):
        r=archive();by_issue(r,136)["arms"]["candidate"]["workload"]["unchecked"]=35
        with self.assertRaisesRegex(DispositionError,"workload_conservation"):
            validate_disposition(r)
        r=archive();by_issue(r,135)["arms"]["candidate"]["units"]["absolute_error_ms"]["support"]=31
        with self.assertRaisesRegex(DispositionError,"quantile_support"):
            validate_disposition(r)

    def test_receipt_never_authorizes_measured_training_or_promotion(self):
        r=archive();by_issue(r,133)["promotion_eligible"]=True
        with self.assertRaisesRegex(DispositionError,"candidate_not_authorized"):
            validate_disposition(r)
        r=archive();r["summary"]["actual_fit_performed"]=True
        with self.assertRaisesRegex(DispositionError,"release_not_authorized"):
            validate_disposition(r)
        r=archive();r["protocol"]["rules_digest"]="f"*64
        with self.assertRaisesRegex(DispositionError,"locked_protocol_mismatch"):
            validate_disposition(r)

    def test_missing_candidate_cannot_be_silently_ignored(self):
        r=archive();r["candidates"].pop()
        with self.assertRaisesRegex(DispositionError,"candidate_coverage"):
            validate_disposition(r)

    def test_pending_ka06_is_conditional_not_final(self):
        r=archive();p=r["receipts"]["ka06"]
        p.update(integration="pending",merge_commit=None,completion_comment=None,local_integrated="pending")
        p["ci_jobs"]["windows"]="in_progress"
        r["summary"].update(integration_status="conditional_pending_ka06",issue_close_ready=False)
        result=validate_disposition(r)
        self.assertFalse(result["issue_close_ready"])
        self.assertEqual(result["integration_status"],"conditional_pending_ka06")
        self.assertFalse(result["actual_release_authorized"])
        r["summary"]["issue_close_ready"]=True
        with self.assertRaisesRegex(DispositionError,"summary_conservation"):
            validate_disposition(r)

    def test_final_integration_requires_exact_success_receipt_but_not_release(self):
        r=archive();p=r["receipts"]["ka06"]
        # Invented receipt mechanics only, not a claim that #157 merged.
        p.update(integration="merged",merge_commit="a"*40,completion_comment=1,local_integrated="success")
        p["ci_jobs"]={"windows":"in_progress","ubuntu":"success","adr":"success"}
        r["summary"].update(integration_status="complete",issue_close_ready=True)
        with self.assertRaisesRegex(DispositionError,"merged_without_exact_checks"):
            validate_disposition(r)
        p["ci_jobs"]["windows"]="success"
        result=validate_disposition(r)
        self.assertTrue(result["issue_close_ready"])
        self.assertEqual(result["decision"],"retain_stable")
        self.assertFalse(result["actual_release_authorized"])
        self.assertFalse(result["actual_fit_authorized"])


if __name__=="__main__":
    unittest.main()
