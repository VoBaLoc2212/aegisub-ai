"""KA08 synthetic-only actual #106 comparator plus locked KA09 diagnostics."""
import json
from pathlib import Path
import subprocess
import unittest
from copy import deepcopy

from aegisub_ai.v2 import ka08_evaluate as e
from aegisub_ai.v2.ka08_fixtures import confirmed_examples,evaluation_fixtures


class PersonalAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fit=confirmed_examples();cls.refs,cls.bases=evaluation_fixtures()
        source=subprocess.run(["git","rev-parse","HEAD"],cwd=e.ROOT,capture_output=True,text=True,check=True).stdout.strip()
        cls.report=e.report(source)

    def test_actual_admission_excludes_shared_and_history(self):
        f=self.fit
        self.assertEqual((f["input_count"],f["personal_count"],f["ka02_excluded_personal"]),(21,18,18))
        self.assertEqual(f["shared_examples"],0)
        self.assertEqual(f["history_draft_ai_excluded"],3)
        self.assertEqual((len(f["unit_confirmations"]),len(f["line_snapshots"])),(12,6))
        self.assertTrue(all(c["classification"]=="personal_style" and not c["profile_generated"] for c in f["unit_confirmations"]))

    def test_split_and_no_target_times_cross_runner(self):
        req=e.request_for(self.fit,self.bases)
        self.assertNotIn("references",req);self.assertNotIn("targets",req)
        self.assertFalse(set(self.fit["fit_families"])&{r["family_id"] for r in self.refs})
        overlapping=deepcopy(self.bases);overlapping[0]["family_id"]=self.fit["fit_families"][0]
        with self.assertRaisesRegex(ValueError,"family_overlap"):
            e.request_for(self.fit,overlapping)
        with self.assertRaisesRegex(RuntimeError,"synthetic_node_harness_failed"):
            e.run_node({**req,"references":self.refs})

    def test_actual_line_profile_and_unit_support(self):
        r=self.report
        self.assertEqual(r["fit_families"],6);self.assertEqual(r["evaluation_families"],4)
        self.assertEqual(r["line_summary"]["start_cs"],-10);self.assertEqual(r["line_summary"]["end_cs"],10)
        t=r["unit_summary"]["table"]
        self.assertEqual((t["short-long"]["offset_cs"],t["long-short"]["offset_cs"]),(6,-6))
        self.assertEqual(t["short-long"]["families"],6);self.assertEqual(t["short-long"]["agreement"],5)
        self.assertEqual(t["balanced"]["reason"],"insufficient")

    def test_measured_synthetic_workload_and_nonregression_rejection(self):
        r=self.report
        self.assertEqual([r["residuals"][x]["aggregate"]["total"] for x in ("none","line","unit")],[40,8,2])
        self.assertEqual(r["residuals"]["unit"]["families"][3]["total"],2)
        gate=r["paired_106_vs_unit"]["gates"]
        self.assertTrue(gate["minimum_residual_reduction"])
        self.assertFalse(gate["units_paired_family_joint100"])
        self.assertFalse(gate["unchecked_miss_rate"]);self.assertFalse(gate["severe_unchecked"])
        self.assertEqual(r["ka09_registered_toy_default_vs_unit"]["status"],"blocked")
        self.assertEqual(r["recommendation"],"retain_simpler_106")
        self.assertFalse(r["production_eligible"]);self.assertEqual(r["release"],"retain_stable")

    def test_structural_integrity_and_storage_budget(self):
        r=self.report
        self.assertEqual(r["target_times_sent_to_node"],0);self.assertTrue(r["declared_runtime_only"])
        self.assertLess(r["storage_bytes"]["unit_table"],r["lock"]["max_bytes"])
        self.assertEqual(r["unit_counts"]["changed_boundaries"],8)
        self.assertEqual(r["unit_counts"]["check_lines"],4)
        self.assertEqual(r["unit_counts"]["locked_or_rest"],4)
        self.assertEqual(r["unit_counts"]["unsupported_context"],4)
        self.assertEqual(r["unit_counts"]["unsafe_lines"],0)
        for arm in r["arm_summaries"].values():
            self.assertEqual(arm["problems"],{})
            self.assertEqual(arm["units"]["unmatched_reference"],0)
            self.assertEqual(arm["units"]["extra_predictions"],0)

    def test_residual_counts_contiguous_cut_once(self):
        self.assertEqual(e.residual(self.refs[0],self.bases[0]),{"line_edges":8,"unit_edges":2,"total":10})


if __name__=="__main__":
    unittest.main()
