"""KA06 fixed synthetic mechanics, no actual audio/feature/model access."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from aegisub_ai.ass import render
from aegisub_ai.v2 import ka06_pauses as p, ka09_protocol as k
from aegisub_ai.v2.units import tokenize


class PauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {c["category"]: c for c in p.fixture_cases()}

    def case(self, name):
        return deepcopy(self.cases[name])

    def plan(self, name):
        c = self.case(name)
        return c, p.propose_line(c["baseline"], c["frames"], enabled=True)

    def apply(self, c, plan):
        return p.preview(c["baseline"], c["frames"], plan,
                         [x["id"] for x in plan["suggestions"]], confirmed=True)

    def test_fixed_policy_digest_and_default_off(self):
        self.assertEqual(k.digest(p.thresholds()), "73a4ed57992a082240c681bccc8a5c20a108b9cc6a381219b066d761654ba28e")
        c = self.case("instrumental_break")
        before = deepcopy(c["baseline"])
        result = p.propose_line(c["baseline"], None)
        self.assertEqual(result["status"], "off")
        self.assertEqual(result["suggestions"], [])
        self.assertEqual(result["review_only"], [])
        self.assertEqual(c["baseline"], before)
        result = p.propose_line(c["baseline"], c["frames"], enabled=True, sustain_enabled=True)
        self.assertEqual(result["status"], "abstain")
        self.assertEqual(result["review_only"], [{"code":"sustain_must_be_disabled"}])
        self.assertFalse(result["sustain_enabled"])

    def test_instrumental_gap_only_trims_flexible_left_end(self):
        c, plan = self.plan("instrumental_break")
        before = deepcopy(c["baseline"])
        self.assertEqual(plan["status"], "suggested")
        self.assertEqual(len(plan["suggestions"]), 1)
        q = plan["suggestions"][0]
        self.assertEqual((q["start_cs"],q["end_cs"],q["support_frames"]), (44,70,13))
        self.assertEqual(q["kind"],"detected_implicit_gap")
        after = self.apply(c,plan)
        self.assertEqual(c["baseline"],before)
        self.assertEqual(after,c["reference"])
        self.assertTrue(p.assert_preserved(before,after))
        self.assertEqual(p.rest_inventory(after)["authored"],[])
        self.assertEqual([(g["start_cs"],g["end_cs"]) for g in p.rest_inventory(after)["implicit"]],[(44,70)])
        self.assertEqual(p.preview(before,c["frames"],plan,[],confirmed=True),before)

    def test_existing_check_is_never_cleared(self):
        c=self.case("instrumental_break");c["baseline"]["review"]=True
        plan=p.propose_line(c["baseline"],c["frames"],enabled=True)
        after=self.apply(c,plan)
        self.assertTrue(after["review"])
        self.assertTrue(p.assert_preserved(c["baseline"],after))
        after["review"]=False
        with self.assertRaisesRegex(p.PauseError,"line_changed"):
            p.assert_preserved(c["baseline"],after)

    def test_no_preview_without_confirmation_and_exact_fresh_plan(self):
        c, plan = self.plan("instrumental_break")
        with self.assertRaisesRegex(p.PauseError,"explicit_preview_confirmation_required"):
            p.preview(c["baseline"],c["frames"],plan,["gap-1"])
        altered = deepcopy(plan)
        altered["suggestions"][0]["start_cs"] += 2
        with self.assertRaisesRegex(p.PauseError,"stale_or_changed_plan"):
            p.preview(c["baseline"],c["frames"],altered,["gap-1"],confirmed=True)
        changed=deepcopy(c["baseline"]);changed["review"]=True
        with self.assertRaisesRegex(p.PauseError,"stale_or_changed_plan"):
            p.preview(changed,c["frames"],plan,["gap-1"],confirmed=True)
        changed_frames=deepcopy(c["frames"]);changed_frames[0]["energy_q"]+=1
        with self.assertRaisesRegex(p.PauseError,"stale_or_changed_plan"):
            p.preview(c["baseline"],changed_frames,plan,["gap-1"],confirmed=True)
        for ids in (["gap-1","gap-1"],["not-approved"]):
            with self.assertRaises(p.PauseError):
                p.preview(c["baseline"],c["frames"],plan,ids,confirmed=True)

    def test_authored_and_implicit_are_preserved_without_duplicate(self):
        for name in ("authored_whitespace","existing_gap","ka02_authored_empty_rest","micro_gap"):
            c, plan=self.plan(name)
            with self.subTest(name=name):
                self.assertEqual(plan["suggestions"],[])
                self.assertEqual(plan["review_only"],[])
                after=self.apply(c,plan)
                self.assertEqual(after,c["baseline"])
                self.assertEqual(p.rest_inventory(after),p.rest_inventory(c["baseline"]))
        c, plan=self.plan("overlap_existing_gap")
        self.assertEqual(plan["suggestions"],[])
        self.assertEqual(plan["review_only"][0]["code"],"existing_rest_or_gap_overlap")
        self.assertEqual(self.apply(c,plan),c["baseline"])

    def test_quiet_consonants_breaths_weak_cut_are_review_only(self):
        for name in ("quiet_consonant","breath","weak_cut_true_pause"):
            c, plan=self.plan(name)
            self.assertEqual(plan["status"],"abstain")
            self.assertEqual(plan["suggestions"],[])
            self.assertEqual(plan["review_only"][0]["code"],"insufficient_pause_or_cut_evidence")
            self.assertEqual(self.apply(c,plan),c["baseline"])
            self.assertFalse(self.apply(c,plan)["review"])  # no serving/UI mutation

    def test_missing_overlap_frame_support_and_odd_clock_abstain(self):
        c, plan=self.plan("missing_frame_support")
        self.assertEqual(plan["review_only"],[{"code":"incomplete_or_overlapping_evidence"}])
        self.assertEqual(self.apply(c,plan),c["baseline"])
        valid=self.case("instrumental_break")
        frames=deepcopy(valid["frames"]);frames.insert(1,deepcopy(frames[0]))
        q=p.propose_line(valid["baseline"],frames,enabled=True)
        self.assertEqual(q["review_only"],[{"code":"incomplete_or_overlapping_evidence"}])
        frames=deepcopy(valid["frames"]);frames[-1]["pause_q"]=1001
        self.assertEqual(p.propose_line(valid["baseline"],frames,enabled=True)["review_only"],[{"code":"invalid_evidence"}])
        odd=deepcopy(valid["baseline"]);odd["end_cs"]+=1;odd["locked_end_cs"]+=1
        self.assertEqual(p.propose_line(odd,valid["frames"],enabled=True)["review_only"],[{"code":"incomplete_evidence"}])

    def test_touching_microgap_and_trailing_are_not_new_rest(self):
        for name, reason in (("micro_gap","below_minimum_gap"),("line_end_silence","line_edge_not_internal")):
            c,plan=self.plan(name)
            self.assertEqual(plan["suggestions"],[])
            self.assertEqual(plan["review_only"],[])
            self.assertEqual(plan["ignored"][0]["code"],reason)
            self.assertEqual(self.apply(c,plan),c["baseline"])
        c,plan=self.plan("touching_continuous")
        self.assertEqual(plan["status"],"unchanged")
        self.assertEqual(plan["suggestions"],[])

    def test_lock_and_minimum_spoken_constraints(self):
        for name, reason in (("locked_endpoint","locked_endpoint"),("minimum_spoken","minimum_spoken_duration")):
            c,plan=self.plan(name)
            self.assertEqual(plan["review_only"][0]["code"],reason)
            self.assertEqual(self.apply(c,plan),c["baseline"])
        c=self.case("locked_endpoint")
        c["baseline"]["units"][0]["end_cs"]-=2
        with self.assertRaisesRegex(p.PauseError,"invalid_anchor"):
            p.propose_line(c["baseline"],c["frames"],enabled=True)

    def test_threshold_equal_support_accepted_but_one_quiet_vocal_frame_blocks_run(self):
        # Exactly 12cs support and 8cs spoken remainder, both inclusive.
        line=p._line([(20,40),(40,80)])
        frames=p._evidence(line,[(28,40,"strong")])
        for f in frames:
            if 28 <= f["start_cs"] < 40:
                f.update(energy_q=180,vocal_q=200,pause_q=800,cut_q=800)
        plan=p.propose_line(line,frames,enabled=True)
        self.assertEqual(len(plan["suggestions"]),1)
        self.assertEqual(p.preview(line,frames,plan,["gap-1"],confirmed=True)["units"][0]["end_cs"],28)
        frames[next(i for i,f in enumerate(frames) if f["start_cs"]==34)]["vocal_q"]=201
        q=p.propose_line(line,frames,enabled=True)
        self.assertEqual(q["suggestions"],[])
        self.assertEqual(q["review_only"][0]["code"],"insufficient_pause_or_cut_evidence")

    def test_multiple_disjoint_pauses_preserve_exact_source_and_onsets(self):
        c,plan=self.plan("multiple_internal_pauses")
        self.assertEqual(len(plan["suggestions"]),2)
        after=self.apply(c,plan)
        self.assertEqual(after,c["reference"])
        self.assertTrue(p.assert_preserved(c["baseline"],after))
        self.assertEqual([u["start_cs"] for u in after["units"]],[20,60,100])
        bad=deepcopy(after);bad["units"][1]["start_cs"] += 1
        with self.assertRaises(p.PauseError):
            p.assert_preserved(c["baseline"],bad)

    def test_empty_pipe_grammar_warns_no_implicit_support(self):
        warning=p.inspect_supplied_rest_syntax("ka||na\n0:00:01.00 --> 0:00:02.00 ka| |na\nka|na")
        self.assertFalse(warning["supported_rest_encoding"])
        self.assertFalse(warning["converted"])
        self.assertFalse(warning["lyrics_changed"])
        self.assertEqual([x["line"] for x in warning["warnings"]],[1,2])
        for raw in ("ka||na","ka| |na"):
            with self.assertRaises(ValueError):
                tokenize(raw)  # actual current grammar still rejects
        self.assertTrue(p.inspect_supplied_rest_syntax("ka|na")["supported_rest_encoding"])
        self.assertEqual(tokenize("ka|na"),[["ka","na"]])

    def test_editor_rejects_empty_explicit_rest_or_lossy_escaped_text(self):
        c=self.case("ka02_authored_empty_rest")
        with self.assertRaisesRegex(p.PauseError,"empty_authored_rest_not_editor_roundtrip_supported"):
            p.editor_projection(c["baseline"])
        line=p._line([(20,60),(60,100)],texts=["{ka}","na"])
        with self.assertRaisesRegex(p.PauseError,"lossy_ass_text_encoding_unsupported"):
            p.editor_projection(line)
        line=p._line([(20,60),(60,100)],texts=[" ka","na"])
        with self.assertRaisesRegex(p.PauseError,"lossy_ass_text_encoding_unsupported"):
            p.editor_projection(line)

    def test_actual_backend_render_preserves_supported_gap_and_whitespace_rest(self):
        c,plan=self.plan("instrumental_break")
        gap=p.editor_projection(self.apply(c,plan))
        authored=p.editor_projection(self.case("authored_whitespace")["baseline"])
        for row in (gap,authored):
            for unit in row["words"]:
                unit["plain"]=False
        for tag in ("k","kf"):
            text=render([gap,authored],tag)
            self.assertIn("{\\"+tag+"24}ka{\\k26}{\\"+tag+"50}na",text)
            self.assertIn("{\\"+tag+"30}ka{\\"+tag+"16} {\\"+tag+"34}na",text)
            self.assertIn("0:00:00.20,0:00:01.20",text)

    def test_validation_rejects_overlaps_duplicate_ids_and_text_change(self):
        c=self.case("instrumental_break")
        for alter in ("overlap","id","text","rest"):
            line=deepcopy(c["baseline"])
            if alter=="overlap":line["units"][1]["start_cs"]-=1
            if alter=="id":line["units"][1]["id"]=line["units"][0]["id"]
            if alter=="text":line["text"]="changed text"
            if alter=="rest":line["units"][0]["rest"]=True
            with self.assertRaises(p.PauseError):
                p.propose_line(line,c["frames"],enabled=True)

    def test_locked_synthetic_report_negative_disposition_and_exact_paired_metrics(self):
        r=p.run_experiment()
        golden=Path(__file__).resolve().parents[1]/"examples/feedback/ka06-synthetic-aggregate.json"
        self.assertEqual(r,json.loads(golden.read_text(encoding="utf-8")))
        self.assertEqual(r["evidence"],"synthetic_challenge_only")
        self.assertEqual(r["fixture_receipt"],"5df82e93c678066237e7417813509493422a513cb9f725338e737454cfa72f7c")
        self.assertEqual(r["cases"],16)
        self.assertEqual(r["arms"]["no_new"],r["arms"]["current"])
        self.assertEqual([r["arms"]["current"][key] for key in ("tp","fp","fn","absolute_total_gap_error_cs")],[1,1,8,140])
        self.assertEqual([r["arms"]["pause_only"][key] for key in ("tp","fp","fn","absolute_total_gap_error_cs")],[4,2,5,112])
        self.assertEqual(r["authored_rests_preserved"],2)
        self.assertEqual(r["existing_implicit_gaps_preserved"],3)
        self.assertEqual(r["max_adjacent_onset_drift_cs"],0)
        self.assertEqual(r["additional_review_advice"],7)
        self.assertEqual(r["explicit_new_id_probe"]["extra_predictions"],1)
        self.assertIn("unit_sequence_changed",r["explicit_new_id_probe"]["problems"])
        score=r["ka09_toy_contrast"]
        self.assertEqual(score["status"],"blocked")
        self.assertFalse(score["protocol_pass"])
        self.assertEqual(score["baseline"]["units"]["joint100"],30)
        self.assertEqual(score["candidate"]["units"]["joint100"],32)
        pair=score["paired_families"]["units_joint100"]
        self.assertEqual((pair["better"],pair["same"],pair["worse"]),(2,13,1))
        self.assertEqual(pair["worst_delta_pp"]["value"],-50)
        self.assertFalse(score["gates"]["units_paired_family_joint100"])
        self.assertFalse(score["gates"]["check_rate"])
        self.assertEqual(score["candidate"]["workload"]["review_units"],14)
        self.assertFalse(r["actual_ka01_comparator"])
        self.assertFalse(r["real_data_access"])
        self.assertFalse(r["training"])
        self.assertFalse(r["production_activated"])
        self.assertEqual(r["disposition"],"retain_stable_no_promotion")
        self.assertNotIn('"kana"',json.dumps(r))
