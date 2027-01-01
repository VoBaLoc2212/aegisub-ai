"""Synthetic fixed-line KA04 allocation and synthetic fixture protocol tests."""
from copy import deepcopy
import json
import re
import unittest

from aegisub_ai.v2 import ka04_duration as d
from aegisub_ai.v2 import ka04_experiment as e


def case(name):
    return next(c for c in e.challenge_cases() if c["scenario"]==name)


def line(name):
    return case(name)["source"]["lines"][0]


def durations(row):
    return [u["end_cs"]-u["start_cs"] for u in row["units"]]


class AllocationTests(unittest.TestCase):
    def test_disabled_by_default_exact_and_current_control(self):
        source=line("held_final")
        original=deepcopy(source)
        self.assertEqual(d.allocate_line(source)["status"],"disabled")
        self.assertEqual(d.allocate_line(source)["line"],original)
        self.assertEqual(d.allocate_line(source,mode="current")["status"],"control")
        self.assertEqual(source,original)

    def test_uniform_exact_largest_remainder_tie(self):
        source=line("rounding_tie")
        r=d.allocate_line(source,mode="uniform")
        self.assertEqual(r["status"],"applied")
        self.assertEqual(durations(r["line"]),[9,8,8])
        self.assertEqual(sum(durations(r["line"])),25)
        self.assertEqual(durations(source),[8,9,8])

    def test_capacity_constrained_exact_rounding(self):
        self.assertEqual(d._apportion(11,[1,1,1],[5,9,9],[100,1,1]),[5,3,3])
        self.assertEqual(d._apportion(25,[8,8,8],[25,25,25],[1,1,1]),[9,8,8])
        with self.assertRaisesRegex(d.DurationConstraintError,"bounded_budget_infeasible"):
            d._apportion(5,[3,3],[10,10],[1,1])

    def test_context_bounded_feasible_and_preserves_all_metadata(self):
        for c in e.challenge_cases():
            source=c["source"]["lines"][0]
            source["review_reasons"]=["SYNTHETIC_EXISTING"]
            source["confidence"]=None
            original=deepcopy(source)
            result=d.allocate_line(source,mode="context")
            self.assertEqual(source,original)
            out=result["line"]
            self.assertEqual(out["review"],source["review"])
            self.assertEqual(out["review_reasons"],source["review_reasons"])
            if result["status"]=="abstained":
                self.assertEqual(out,source)
                continue
            d._verify_output(source,out,mode="context")
            for before,after in zip(source["units"],out["units"],strict=True):
                if not before["rest"]:
                    self.assertGreaterEqual(d._duration(after),d.MIN_SUNG_CS)
                    self.assertGreaterEqual(d._duration(after),max(8,d._duration(before)-d.context_delta_bound(before)))
                    self.assertLessEqual(d._duration(after),max(8,d._duration(before)+d.context_delta_bound(before)))

    def test_explicit_rest_reserved_exact_first(self):
        source=line("explicit_silence")
        for mode in ("uniform","context"):
            r=d.allocate_line(source,mode=mode)
            self.assertIn(r["status"],("applied","unchanged"))
            self.assertEqual(r["line"]["units"][1],source["units"][1])
            self.assertEqual(d._rest_spans(r["line"]),d._rest_spans(source))
            self.assertEqual(sum(durations(r["line"])),200)

    def test_implicit_gaps_reserved_leading_internal_trailing(self):
        source=line("implicit_silence")
        self.assertEqual(d.gap_spans(source),[(5,10),(75,130),(185,190)])
        for mode in ("uniform","context"):
            r=d.allocate_line(source,mode=mode)
            self.assertEqual(d.gap_spans(r["line"]),d.gap_spans(source))
            self.assertEqual(sum(durations(r["line"]))+65,185)

    def test_locked_boundaries_partition_runs(self):
        source=line("locked")
        for mode in ("uniform","context"):
            r=d.allocate_line(source,mode=mode)
            out=r["line"]
            self.assertEqual(r["runs"],2)
            self.assertEqual((out["start_cs"],out["end_cs"]),(10,100))
            self.assertEqual((out["units"][1]["end_cs"],out["units"][2]["start_cs"]),(55,55))
            self.assertEqual(out["units"][1]["locked_end_cs"],55)
            self.assertEqual(out["units"][2]["locked_start_cs"],55)
            self.assertEqual((out["locked_start_cs"],out["locked_end_cs"]),(10,100))

    def test_infeasible_minimum_keeps_source(self):
        source=line("short_infeasible")
        for mode in ("uniform","context"):
            r=d.allocate_line(source,mode=mode)
            self.assertEqual(r["status"],"abstained")
            self.assertEqual(r["reason"],"minimum_budget_infeasible")
            self.assertEqual(r["line"],source)
            self.assertTrue(r["line"]["review"])

    def test_context_bound_infeasible_even_when_uniform_feasible(self):
        source=line("bounded_infeasible")
        uniform=d.allocate_line(source,mode="uniform")
        self.assertEqual(durations(uniform["line"]),[8,8])
        context=d.allocate_line(source,mode="context")
        self.assertEqual(context["status"],"abstained")
        self.assertEqual(context["reason"],"bounded_budget_infeasible")
        self.assertEqual(context["line"],source)

    def test_locked_short_run_cannot_borrow_from_next_run(self):
        source=line("locked_short")
        for mode in ("uniform","context"):
            r=d.allocate_line(source,mode=mode)
            self.assertEqual(r["status"],"abstained")
            self.assertEqual(r["reason"],"minimum_budget_infeasible")
            self.assertEqual(r["line"],source)

    def test_whole_line_atomic_when_later_run_impossible(self):
        source=e._line(["ka","na","","i"],(0,40),[(0,12),(12,30),(30,35),(35,40)])
        for mode in ("uniform","context"):
            r=d.allocate_line(source,mode=mode)
            self.assertEqual(r["status"],"abstained")
            self.assertEqual(r["line"],source)

    def test_single_fixed_unit_has_no_move(self):
        source=line("single")
        for mode in ("uniform","context"):
            r=d.allocate_line(source,mode=mode)
            self.assertEqual(r["status"],"unchanged")
            self.assertEqual(r["line"],source)
            self.assertEqual(r["moved_units"],0)

    def test_tempo_median_clamped_source_only_and_signed_strength(self):
        self.assertEqual(d._source_tempo(line("fast")),9)
        self.assertEqual(d._source_tempo(line("held_final")),80)
        self.assertEqual(d._scaled_adjust(12,15),6)
        self.assertEqual(d._scaled_adjust(-12,15),-6)
        self.assertEqual(d._scaled_adjust(12,30),12)
        self.assertEqual(d._scaled_adjust(12,80),9)

    def test_text_classes_do_not_claim_sustained_notes(self):
        self.assertEqual(d.unit_class("ka"),"consonant_vowel")
        self.assertEqual(d.unit_class("a"),"vowel_initial")
        self.assertEqual(d.unit_class("aa"),"vowel_initial")
        self.assertEqual(d.unit_class("ā"),"vowel_initial")
        self.assertEqual(d.unit_class("n"),"nasal")
        self.assertEqual(d.unit_class("?" ),"unknown")

    def test_invalid_source_or_tempo_abstains_unchanged(self):
        source=line("fast")
        for value in (0,121,True,1.5,"10"):
            r=d.allocate_line(source,mode="context",tempo_cs=value)
            self.assertEqual(r["status"],"abstained")
            self.assertEqual(r["line"],source)
        self.assertEqual(d.allocate_line(source,mode="unexpected")["reason"],"unknown_mode")
        broken=deepcopy(source)
        broken["units"][1]["start_cs"]-=1
        self.assertEqual(d.allocate_line(broken,mode="uniform")["reason"],"invalid_unit_span")
        self.assertEqual(d.allocate_line(broken,mode="uniform")["line"],broken)

    def test_invalid_identity_text_rest_anchor_and_boolean_times(self):
        source=line("fast")
        changes=[
            lambda l:l["units"][1].update(id=l["units"][0]["id"]),
            lambda l:l.update(text="different"),
            lambda l:l["units"][0].update(rest=True),
            lambda l:l["units"][0].update(locked_start_cs=21),
            lambda l:l["units"][0].update(start_cs=True),
            lambda l:l["units"][0].update(end_cs=l["units"][0]["start_cs"]),
        ]
        for change in changes:
            invalid=deepcopy(source);change(invalid)
            result=d.allocate_line(invalid,mode="context")
            self.assertEqual(result["status"],"abstained")
            self.assertEqual(result["line"],invalid)

    def test_repeated_units_keep_ids_text_and_order(self):
        source=line("repeated")
        for mode in ("uniform","context"):
            out=d.allocate_line(source,mode=mode)["line"]
            self.assertEqual([u["id"] for u in out["units"]],[u["id"] for u in source["units"]])
            self.assertEqual([u["text"] for u in out["units"]],["ka","ka","ka"])

    def test_existing_prior_source_constants_inventory(self):
        from aegisub_ai.v2.duration import MIN_FRAMES, PLATEAU, VERSION, Prior
        from aegisub_ai.v2.manual_fusion import DEPLOYED_CONFIG
        self.assertEqual((MIN_FRAMES*2, PLATEAU*2, VERSION),(8,20,"duration-1"))
        self.assertEqual(DEPLOYED_CONFIG,(0.75,1.6,4.0,0.0))
        # Toy penalty table only; do not open installed weights.
        prior=Prior({"version":VERSION,"table":{"0":[-1.0]*6,"1":[-0.5]*6}},4.0)
        self.assertEqual(prior.penalties("ka",False).tolist(),[-4.0]*6)
        self.assertEqual(prior.penalties("a",True).tolist(),[-2.0]*6)


class ExportTests(unittest.TestCase):
    def test_golden_k_and_kf_with_gap_and_rest(self):
        source=e._line(["ka","","na"],(10,100),[(15,35),(35,55),(55,85)],review=True)
        # Both spoken runs have one unit, so their intervals remain exact.
        out=d.allocate_line(source,mode="context")["line"]
        rows=[next(row for row in d.render_line(out,tag).splitlines() if row.startswith("Dialogue:"))
              for tag in ("k","kf")]
        prefix="Dialogue: 0,0:00:00.10,0:00:01.00,Lyrics,CHECK,0,0,0,,"
        self.assertEqual(rows,[prefix+r"{\k5}{\k20}ka{\k20}{\k30}na{\k15}",
                               prefix+r"{\k5}{\kf20}ka{\kf20}{\kf30}na{\k15}"])
        for row in rows:
            self.assertEqual(sum(map(int,re.findall(r"\{\\k(?:f)?(\d+)\}",row))),90)

    def test_whitespace_rest_export_preserves_space_and_time(self):
        source=line("whitespace_rest")
        out=d.allocate_line(source,mode="uniform")["line"]
        self.assertIn(r"{\kf25} ",d.render_line(out,"kf"))
        self.assertEqual(e._check_export(out),2)

    def test_all_fixture_output_tags_positive_and_conserved(self):
        for c in e.challenge_cases():
            for mode in ("current","uniform","context"):
                result=d.allocate_line(c["source"]["lines"][0],mode=mode)
                self.assertEqual(e._check_export(result["line"]),2)


class ExperimentTests(unittest.TestCase):
    def test_actual_ka02_task_view_rechecked_and_fixed(self):
        cases,audit=e.ka02_cases()
        self.assertEqual(audit["examples"],6)
        self.assertEqual(audit["recordings"],5)
        self.assertGreater(audit["other_inputs_not_scored"],0)
        self.assertEqual(sum(len(c["source"]["lines"]) for c in cases),6)
        for c in cases:
            self.assertEqual(c["cohort"],"ka02")
            for source,ref in zip(c["source"]["lines"],c["reference"]["lines"],strict=True):
                self.assertEqual((source["start_cs"],source["end_cs"]),(ref["start_cs"],ref["end_cs"]))
                self.assertEqual([u["id"] for u in source["units"]],[u["id"] for u in ref["units"]])
                self.assertEqual(source["text"],ref["text"])

    def test_reference_mutation_does_not_change_allocator_output(self):
        cases=[case("held_final")]
        before,report=e._run_arm(cases,"context")
        other=deepcopy(cases)
        other[0]["reference"]["lines"][0]["units"][0]["end_cs"]+=1
        other[0]["reference"]["lines"][0]["units"][1]["start_cs"]+=1
        after,other_report=e._run_arm(other,"context")
        self.assertEqual(before,after)
        self.assertNotEqual(report["by_scenario"],other_report["by_scenario"])

    def test_deterministic_full_arm_report_and_all_abstentions_counted(self):
        result=e.run_experiment(candidate_commit="a"*40)
        self.assertEqual(result,e.run_experiment(candidate_commit="a"*40))
        self.assertEqual(result["recordings"],17)
        self.assertEqual(result["families"],17)
        self.assertEqual(result["lines"],18)
        self.assertEqual(result["arms"]["current"]["status"],{"control":18})
        self.assertEqual(result["arms"]["uniform"]["status"]["abstained"],2)
        self.assertEqual(result["arms"]["context"]["status"]["abstained"],3)
        for arm in result["arms"].values():
            self.assertEqual(sum(arm["status"].values()),18)
            self.assertEqual(arm["counts"]["lines"]["reference"],18)
            self.assertEqual(arm["counts"]["units"]["reference"],result["units"])
            self.assertEqual(arm["counts"]["units"]["unmatched_reference"],0)
            self.assertEqual(arm["counts"]["units"]["extra_predictions"],0)
            self.assertEqual(arm["export_checks"],36)
            self.assertEqual(arm["counts"]["workload"]["check"],4)
            self.assertEqual(sum(x["support"] for x in arm["by_class"].values()),result["units"])
            self.assertEqual(arm["overall"]["support"],47)
            self.assertEqual(arm["spoken_only"]["support"],45)
            self.assertEqual(arm["by_class"]["unknown"]["support"],0)
            self.assertIsNone(arm["by_class"]["unknown"]["duration"]["median_ms"])
        self.assertFalse(result["training_allowed"])
        self.assertFalse(result["production_change"])
        self.assertEqual(result["release"],"retain_stable")

    def test_ka09_comparison_fail_closed_on_missing_measured_evidence(self):
        result=e.run_experiment(candidate_commit="b"*40)
        compare=result["ka09_toy_comparison"]
        self.assertFalse(compare["protocol_pass"])
        self.assertFalse(compare["eligible_for_owner_review"])
        self.assertIsNone(compare["gates"]["runtime"])
        self.assertTrue(all(v is None for v in compare["old_skill_gates"].values()))
        self.assertEqual(result["comparison_limitations"]["actual_ka01_comparator"],"blocked")
        self.assertEqual(compare["arms"]["candidate"]["issue"],133)
        self.assertEqual(compare["arms"]["candidate"]["source_commit"],"b"*40)
        self.assertEqual(compare["baseline"],result["arms"]["current"]["counts"])
        self.assertEqual(compare["candidate"],result["arms"]["context"]["counts"])

    def test_per_class_duration_error_distinct_from_boundary_error(self):
        result=e.run_experiment(candidate_commit="a"*40)
        held=result["arms"]["current"]["by_scenario"]["held_final"]
        self.assertEqual(held["support"],2)
        self.assertEqual(held["duration"]["median_ms"]["exact"],"150")
        self.assertEqual(held["onset"]["median_ms"]["exact"],"75")
        self.assertEqual(held["end"]["median_ms"]["exact"],"75")
        self.assertEqual(held["joint100"],0)

    def test_no_raw_source_text_or_fixture_ids_in_aggregate(self):
        result=e.run_experiment(candidate_commit="a"*40)
        serialized=json.dumps(result)
        self.assertNotIn("synthetic-ka02-recording-",serialized)
        self.assertNotIn("synthetic-ka04-family-",serialized)
        self.assertNotIn("l1:u1",serialized)
        with self.assertRaisesRegex(ValueError,"candidate_source_receipt_required"):
            e.run_experiment(candidate_commit="unknown")


if __name__=="__main__":
    unittest.main()
