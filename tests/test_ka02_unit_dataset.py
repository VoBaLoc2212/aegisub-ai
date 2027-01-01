"""Synthetic-only KA02 admission specialization and unit-map tests."""
import builtins
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from aegisub_ai.feedback.contract import canonical_digest
from aegisub_ai.v2 import ka02_unit_dataset as k
from aegisub_ai.v2.ka02_fixtures import fixture_inputs,sha,main


def inputs(data):
    return tuple(data[x] for x in ("submissions","authority","mappings","source_layouts"))


def build(data):
    return k.build_unit_manifest(*inputs(data))


def row(result,data,name):
    return next(r for r in result["manifest"]["entries"] if r["input_id"]==data["cases"][name])


def task(result,data,name,t):
    return row(result,data,name)["tasks"][t]


def submission(data,name):
    return next(s for s in data["submissions"] if s["input_id"]==data["cases"][name])


def rebind_mapping(data,name):
    s=submission(data,name);m=data["mappings"][s["input_id"]]
    data["authority"]["events"][s["event_id"]]["binding"]["unit_alignment_receipt"]=canonical_digest(m)


def replace_record(data,name,record):
    s=submission(data,name);s["record"]=record
    state=data["authority"]["events"][s["event_id"]]
    state["record"]=deepcopy(record);state["body_receipt"]=canonical_digest(record)


class UnitDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=fixture_inputs();cls.result=build(cls.data)

    def test_golden_count_reconciliation_and_deterministic_digest(self):
        r=self.result["report"]
        self.assertEqual((r["inputs"],r["mapped_line_references"],r["mapped_unit_references"],r["known_recording_groups"]),(34,30,58,25))
        self.assertTrue(r["reconciles"]);self.assertFalse(r["training_allowed"])
        expected={"alignment":(8,7,17,[8,2,11,3,5,5]),"duration":(6,5,12,[6,2,11,5,5,5]),
                  "sustain":(3,2,6,[3,1,13,7,5,5]),"pause":(2,2,5,[2,0,11,3,5,13]),
                  "segmentation":(2,2,3,[2,0,11,0,5,16])}
        for t,(examples,families,units,ds) in expected.items():
            report=r["tasks"][t]
            self.assertEqual((report["eligible_examples"],report["eligible_recording_groups"],report["eligible_unit_references"]),(examples,families,units))
            self.assertEqual([report["dispositions"][d] for d in k.DISPOSITIONS],ds)
            self.assertEqual(sum(report["dispositions"].values()),34)
            self.assertEqual(sum(report["line_references_by_disposition"].values()),30)
            self.assertEqual(sum(report["unit_references_by_disposition"].values()),58)
            self.assertEqual(sum(report["family_primary_dispositions"].values()),25)
            self.assertEqual(report["unattributed_input_records"],4)
            self.assertTrue(report["reconciles"])
        self.assertEqual(build(fixture_inputs()),self.result)
        reversed_data=deepcopy(self.data);reversed_data["submissions"].reverse();reversed_data["source_layouts"].reverse()
        reversed_data["mappings"]=dict(reversed(list(reversed_data["mappings"].items())))
        self.assertEqual(build(reversed_data),self.result)
        self.assertEqual(canonical_digest(self.result["manifest"]),self.result["manifest_receipt"])
        # Public report contains aggregate counts only.
        self.assertNotIn(sha(1),json.dumps(r))
        self.assertEqual({t:v["eligible_label_targets"] for t,v in r["tasks"].items()},
                         {"alignment":17,"duration":12,"sustain":3,"pause":2,"segmentation":2})

    def test_task_views_scope_minimized_no_raw_text_or_unpermitted_time(self):
        for t in k.TASKS:
            view=k.read_task(self.result,t,*inputs(self.data))
            self.assertFalse(view["training_allowed"])
            self.assertEqual(view["evidence"],"synthetic_only")
            self.assertEqual(len(view["examples"]),self.result["report"]["tasks"][t]["eligible_examples"])
            for v in view["examples"]:
                self.assertEqual(v["evidence_status"],"synthetic_verified")
                self.assertFalse(v["training_authorized"])
                self.assertNotIn('"text":',json.dumps(v))
                self.assertNotIn("kana",json.dumps(v))
                if t=="segmentation":
                    self.assertEqual(v["scopes"],["text"])
                    self.assertTrue(v["suggestion_only"])
                    for field in ("before_timing","after_timing","source_clock","acoustic_descriptor","locked_line_start_cs"):
                        self.assertNotIn(field,v)
                else:
                    self.assertEqual(v["scopes"][0],"timing")
                    self.assertIn(v["scopes"][1],("features","audio"))
                    self.assertEqual(v["source_clock"]["time_base"],"cs")
                    self.assertEqual(v["source_track"],v["source_clock"]["audio_track"])
                    self.assertEqual(v["source_clock"],v["acoustic_descriptor"]["clock"])
                    self.assertTrue(v["acoustic_descriptor"]["authorized"])
        view=k.read_task(self.result,"alignment",*inputs(self.data))
        view["examples"][0]["before_timing"]["start_cs"]=999
        self.assertNotEqual(view,k.read_task(self.result,"alignment",*inputs(self.data)))

    def test_manual_import_duplicate_and_distinct_repeated_rows(self):
        self.assertEqual(task(self.result,self.data,"held_manual","alignment")["disposition"],"eligible")
        dup=task(self.result,self.data,"held_import_duplicate","alignment")
        self.assertEqual(dup["disposition"],"duplicate");self.assertIsNone(dup["example"])
        a=task(self.result,self.data,"repeated_first","alignment")["example"]
        b=task(self.result,self.data,"repeated_second_distinct_source","alignment")["example"]
        self.assertEqual(a["family"],b["family"]);self.assertNotEqual(a["source_unit_ids"],b["source_unit_ids"])
        self.assertEqual(a["source_unit_ids"],["l1:u1","l1:u2"])
        self.assertEqual(b["source_unit_ids"],["l2:u1","l2:u2"])
        self.assertEqual((a["source_span"],b["source_span"]),([0,2],[2,4]))

    def test_task_specific_gates_and_sustain_annotations(self):
        self.assertEqual(task(self.result,self.data,"line_end_changed","duration")["reason"],"fixed_bounds_or_rest_changed")
        self.assertEqual(task(self.result,self.data,"line_end_changed","alignment")["disposition"],"eligible")
        for name,kind in (("held_manual","held"),("repeated_first","repeated"),("repeated_second_distinct_source","silence")):
            self.assertEqual(task(self.result,self.data,name,"sustain")["example"]["sustain"]["kind"],kind)
        self.assertEqual(task(self.result,self.data,"uncertain_sustain","sustain")["reason"],"explicit_sustain_label_missing")
        for name in ("sustain_conflict_held","sustain_conflict_silent"):
            self.assertEqual(task(self.result,self.data,name,"sustain")["reason"],"conflicting_sustain_annotations")
            self.assertIsNone(task(self.result,self.data,name,"sustain")["example"])
        self.assertEqual(task(self.result,self.data,"sustain_conflict_held","alignment")["disposition"],"eligible")
        self.assertEqual(task(self.result,self.data,"sustain_conflict_silent","alignment")["disposition"],"duplicate")
        self.assertEqual(task(self.result,self.data,"held_import_duplicate","pause")["disposition"],"not_applicable")
        self.assertEqual(task(self.result,self.data,"synthetic_aligned_audio","alignment")["example"]["acoustic_descriptor"]["kind"],"audio")

    def test_explicit_rest_and_cut_suggestion_never_relabel_ka09_ids(self):
        p=task(self.result,self.data,"rest_insert","pause")["example"]
        self.assertTrue(p["suggestion_only"])
        self.assertTrue(p["after_structure"][1]["rest"])
        self.assertEqual(p["after_structure"][1]["span"],[2,2])
        self.assertNotIn(p["after_structure"][1]["id"],p["source_unit_ids"])
        self.assertIsNone(task(self.result,self.data,"rest_insert","alignment")["example"])
        p=task(self.result,self.data,"existing_rest_timing","pause")["example"]
        self.assertFalse(p["suggestion_only"])
        self.assertEqual(task(self.result,self.data,"existing_rest_timing","duration")["reason"],"fixed_bounds_or_rest_changed")
        for name,a,b in (("text_split",[],[2]),("text_merge",[2],[])):
            s=task(self.result,self.data,name,"segmentation")["example"]
            self.assertEqual((s["before_cuts"],s["after_cuts"]),(a,b))
            self.assertTrue(s["suggestion_only"])
        self.assertEqual(task(self.result,self.data,"locked_pipe_merge","segmentation")["reason"],"locked_cut_violation")
        self.assertEqual(task(self.result,self.data,"locked_anchor_shift","alignment")["reason"],"locked_line_anchor_violation")

    def test_f5_fail_closed_negatives_and_conflicts(self):
        negatives={
            "deleted_audio":"acoustic_evidence_missing",
            "feature_clock_mismatch":"feature_clock_incompatible",
            "shifted_reference":"recording_or_clock_mismatch",
            "heldout_collision":"heldout_family_overlap",
            "withdrawn":"withdrawn",
            "profile_only":"profile_only",
            "repeat_ambiguous":"unpaired_or_ambiguous",
            "missing_mapping":"unit_mapping_missing",
            "unpaired":"unpaired_or_ambiguous",
            "missing_producer":"producer_unverified",
            "unmatched":"unresolved_unit_relation",
        }
        for name,reason in negatives.items():
            self.assertIsNone(task(self.result,self.data,name,"alignment")["example"])
            self.assertEqual(task(self.result,self.data,name,"alignment")["reason"],reason)
            self.assertTrue(all(v["example"] is None for v in row(self.result,self.data,name)["tasks"].values()))
        for name in ("conflict_timing_a","conflict_timing_b","conflict_cut_a","conflict_cut_b","omission",
                     "generate_history","unconfirmed_draft","original_ai"):
            self.assertTrue(all(v["example"] is None for v in row(self.result,self.data,name)["tasks"].values()))
        self.assertEqual(row(self.result,self.data,"omission")["relation"],"omission")
        self.assertEqual(row(self.result,self.data,"repeat_ambiguous")["relation"],"repeat_ambiguous")

    def test_real_ka01_positional_ids_numeric_layout_and_locked_window(self):
        from aegisub_ai.v2.with_lyrics_baseline import CASES,_reference
        ref=_reference(next(c for c in CASES if c["id"]=="anchored_gap"))
        ref["recording_id"]="synthetic-ka01-anchored-gap"
        layout=k.source_layout(ref,family=sha(90),decoder_receipt=sha(91),locked_cuts={"l1":[2]})
        line=layout["lines"][0]
        self.assertEqual((line["id"],line["locked_start_cs"],line["locked_end_cs"]),("l1",3,155))
        self.assertEqual([u["id"] for u in line["units"]],["l1:u1","l1:u2"])
        self.assertEqual(line["locked_cuts"],[2])
        self.assertNotIn('"text":',json.dumps(layout));self.assertNotIn("kana",json.dumps(layout))
        ref["lines"][0]["units"][0]["id"]="arbitrary"
        with self.assertRaisesRegex(k.UnitDatasetError,"source_unit_positional_id"):
            k.source_layout(ref,family=sha(90),decoder_receipt=sha(91))

    def test_existing_f1b_local_unpaired_projection_not_promoted(self):
        # Actual checked-in #99 cross-language golden, not a simulated grant.
        path=Path(__file__).resolve().parents[1]/"examples/feedback/v1-diff-projections.json"
        record=deepcopy(json.loads(path.read_text(encoding="utf8"))[0]["record"])
        self.assertEqual(record["provenance"]["pairing"],"unpaired")
        data=fixture_inputs();data["submissions"]=[{"input_id":"000000000000400080000000ffff0001",
            "event_id":record["event_id"],"source":"manual_save","kind":"event",
            "producer_receipt":data["authority"]["producers"]["manual_save"],"record":record}]
        data["authority"]["events"]={record["event_id"]:{"record":record,"body_receipt":canonical_digest(record),
           "state":"confirmed-local","active":True,"superseded_by":None,"moderation":{"decision":"approved","receipt":sha(1)},"binding":None}}
        data["mappings"]={};data["source_layouts"]=[]
        r=build(data)
        self.assertEqual(r["report"]["inputs"],1)
        self.assertTrue(all(not x["eligible_examples"] for x in r["report"]["tasks"].values()))

    def test_mapping_receipt_and_exact_scoped_payload_guard(self):
        data=fixture_inputs()
        m=data["mappings"][data["cases"]["held_manual"]]
        m["after"]["units"][0]["end_cs"]+=1;m["after"]["units"][1]["start_cs"]+=1
        self.assertEqual(task(build(data),data,"held_manual","alignment")["reason"],"unit_mapping_receipt_mismatch")
        # Even a correctly bound synthetic mapping receipt cannot contradict
        # the separately approved exact timing payload.
        rebind_mapping(data,"held_manual")
        self.assertEqual(task(build(data),data,"held_manual","alignment")["reason"],"timing_projection_mismatch")
        data=fixture_inputs();m=data["mappings"][data["cases"]["text_split"]]
        m["after"]["units"][0]["id"]="l1:u1";rebind_mapping(data,"text_split")
        self.assertEqual(task(build(data),data,"text_split","segmentation")["reason"],"changed_unit_reused_source_identity")
        data=fixture_inputs(); name="repeated_first";m=data["mappings"][data["cases"][name]]
        m["after"]["end_cs"]=200;m["after"]["units"][-1]["end_cs"]=200
        r=deepcopy(submission(data,name)["record"]);r["payload"]["timing"]["after"][0]["end_cs"]=200;r["payload"]["timing"]["after"][0]["units"][-1]["end_cs"]=200
        replace_record(data,name,r);rebind_mapping(data,name)
        self.assertEqual(task(build(data),data,name,"alignment")["reason"],"adjacent_source_line_overlap")

    def test_unresolved_line_split_stays_visible(self):
        data=fixture_inputs();name="uncertain_sustain";m=data["mappings"][data["cases"][name]]
        m.update(relation="line_split",after=None,sustain=None)
        record=deepcopy(submission(data,name)["record"]);record["operation"]="split"
        record["payload"]["timing"]["after"]=[{"start_cs":20,"end_cs":70,"units":[{"start_cs":20,"end_cs":70,"rest":False}]},
                                                {"start_cs":70,"end_cs":160,"units":[{"start_cs":70,"end_cs":160,"rest":False}]}]
        replace_record(data,name,record);rebind_mapping(data,name)
        result=build(data)
        self.assertEqual(row(result,data,name)["relation"],"line_split")
        self.assertEqual(task(result,data,name,"alignment")["reason"],"unresolved_unit_relation")
        self.assertIsNone(task(result,data,name,"alignment")["example"])

    def test_revocation_and_manifest_tamper_require_fresh_review(self):
        data=fixture_inputs();s=submission(data,"repeated_first")
        data["authority"]["events"][s["event_id"]].update(state="withdrawn",active=False,record=None,body_receipt=None)
        s["record"]=None
        with self.assertRaisesRegex(k.UnitDatasetError,"changed_rebuild_required"):
            k.read_task(self.result,"alignment",*inputs(data))
        fresh=build(data);self.assertEqual(task(fresh,data,"repeated_first","alignment")["reason"],"withdrawn")
        self.assertEqual(fresh["report"]["tasks"]["alignment"]["eligible_examples"],7)
        tampered=deepcopy(self.result);tampered["manifest"]["training_allowed"]=True
        with self.assertRaisesRegex(k.UnitDatasetError,"unit_manifest_receipt_mismatch"):
            k.read_task(tampered,"duration",*inputs(self.data))
        changed=fixture_inputs();changed["authority"]["research_authorized"]=False
        with self.assertRaisesRegex(k.UnitDatasetError,"changed_rebuild_required"):
            k.read_task(self.result,"segmentation",*inputs(changed))
        self.assertTrue(all(not t["eligible_examples"] for t in build(changed)["report"]["tasks"].values()))

    def test_f5_dependency_absent_and_cli_read_only(self):
        original=builtins.__import__
        def no_f5(name,*args,**kwargs):
            if name=="feedback" and "admission" in (args[2] if len(args)>2 else kwargs.get("fromlist",())):
                raise ImportError("synthetic missing dependency")
            return original(name,*args,**kwargs)
        with patch("builtins.__import__",side_effect=no_f5):
            with self.assertRaisesRegex(k.UnitDatasetError,"f5_admission_unavailable"):
                k._admission()
        with patch("sys.argv",["ka02_fixtures"]),redirect_stdout(io.StringIO()) as out:main()
        value=json.loads(out.getvalue())
        self.assertEqual(value["manifest_receipt"],self.result["manifest_receipt"])
        golden=Path(__file__).resolve().parents[1]/"examples/feedback/ka02-synthetic-aggregate.json"
        self.assertEqual(value,json.loads(golden.read_text(encoding="utf8")))
        with patch("sys.argv",["ka02_fixtures","--view","segmentation"]),redirect_stdout(io.StringIO()) as out:main()
        self.assertEqual(json.loads(out.getvalue()),k.read_task(self.result,"segmentation",*inputs(self.data)))


if __name__=="__main__":
    unittest.main()
