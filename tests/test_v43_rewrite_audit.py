"""Synthetic-only tests of diagnostic parity, attribution and split refusal."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from aegisub_ai.lyrics import v43_rewrite_audit as audit
from aegisub_ai.lyrics import v4_decode as dec
from aegisub_ai.lyrics import v4_ranking_benchmark as rb
from aegisub_ai.lyrics.recognition_v2_char_sparse import unit_mapping


LEX={"ka":1,"na":1,"ma":1,"ta":1,"a":1,"aa":1}
CFG=dict(mode="sparse",radius=2,delta=.06,min_delta=.005,prob=.36,edit=.30,flag_only=True)


def line(review=True):
    return dict(start=10,end=70,label="line",text="kana",review=review,
      review_reasons=["LOW_ONSET_STRENGTH"] if review else [],
      words=[dict(text="ka",start=10,end=38,prob=.3,segment=0,plain=False),
             dict(text="na",start=38,end=70,prob=.3,segment=0,plain=False)],source_index=0)


def proposal(units=("ka","ma"),spans=None):
    return dict(units=list(units),delta=.2,min_delta=.1,prob=.9,edit=.25,ratio=1.,flag=True,
                clip=0,spans=spans)


class RewriteAuditTests(unittest.TestCase):
    def test_sparse_mapping_first_reason_and_parity(self):
        for old,new,reason in [
            (["ka"],"kaa","length_overflow"),
            (["ka","na","ma"],"tatara","changed_unit_limit"),
            (["ka"],"ai","invalid_token_or_lexicon"),
            (["a","a"],"a","tied_mapping"),
            (["ka","na"],"","empty_candidate"),
        ]:
            detail={};got=unit_mapping(old,new,LEX,diagnostic=detail)
            self.assertEqual(got,unit_mapping(old,new,LEX))
            self.assertIsNone(got);self.assertEqual(detail["first_rejection"],reason)
        for old,new in [(["ka","na"],"ka"),(["ka","na"],"kama"),(["aa","na"],"ana")]:
            detail={};got=unit_mapping(old,new,LEX,diagnostic=detail)
            self.assertEqual(got,unit_mapping(old,new,LEX))
            self.assertIsNotNone(got);self.assertIsNone(detail["first_rejection"])

    def test_independent_constraint_flags_and_unknown_do_not_invent_acoustic_rejection(self):
        detail={};unit_mapping(["ka","na","ma"],"aieueo",LEX,diagnostic=detail)
        self.assertIn("changed_unit_limit",detail["secondary_flags"])
        self.assertIn("invalid_token_or_lexicon",detail["secondary_flags"])
        self.assertEqual(detail["first_rejection"],"changed_unit_limit")

    def test_new_line_legacy_text_timing_check_and_failure_keys_equal(self):
        original=line();e=proposal();d={};failure={}
        plain=dec.new_line(original,e,"sparse",LEX,0)
        traced=dec.new_line(original,e,"sparse",LEX,0,failure=failure,diagnostic=d)
        self.assertEqual(traced,plain)
        self.assertTrue(traced["review"]);self.assertIn(dec.HARD_CHANGE,traced["review_reasons"])
        self.assertEqual([(w["start"],w["end"]) for w in traced["words"]],[(10,38),(38,70)])
        self.assertEqual(d["first_rejection"],None)
        e=proposal(("ka","maa"));failure={};d={}
        self.assertIsNone(dec.new_line(original,e,"sparse",LEX,0,failure=failure,diagnostic=d))
        self.assertEqual(failure,{"reason":"sparse_mapping"})
        self.assertEqual(d["first_rejection"],"length_overflow")

    def test_aligned_absent_short_clipped_and_overlap_are_distinct(self):
        cfg={**CFG,"mode":"aligned"}
        cases=[
            (None,"aligned_missing_spans"),
            ([(5,6),(6,7),(20,23),(23,25)],"short_ctc_unit"),
            ([(0,2),(2,6),(20,23),(23,25)],"clipped_duration"),
            ([(5,8),(7,9),(20,23),(23,25)],"overlapping_ctc_spans"),
            ([(5,8),(8,9)],"invalid_ctc_span_count"),
            ([(5,8),(8,9),(20,23),(25,23)],"invalid_ctc_span"),
        ]
        for spans,reason in cases:
            e=proposal(spans=spans)
            traced=rb.candidate_audit(line(),[e],cfg,LEX,0,"R0",diagnose=True)[0]
            plain=rb.candidate_audit(line(),[e],cfg,LEX,0,"R0")[0]
            self.assertEqual({k:v for k,v in traced.items() if k!="diagnostic"},plain)
            self.assertFalse(traced["legal"])
            self.assertEqual(traced["diagnostic"]["first_rejection"],reason)

    def test_phrase_and_confidence_flags_separate_from_mapping_error(self):
        e={**proposal(("ka","maa")),"delta":.01,"min_delta":0.,"prob":.1}
        a=rb.candidate_audit(line(False),[e],CFG,LEX,0,"R0",diagnose=True)[0]
        d=a["diagnostic"]
        self.assertEqual(a["eligibility_reason"],"flag_only")
        self.assertEqual(d["first_rejection"],"length_overflow")
        self.assertEqual(d["phrase_gate"],"flag_only")
        self.assertEqual(d["confidence_gate"],"delta_threshold")
        self.assertEqual(d["confidence_flags"],["delta_threshold","min_delta_threshold","prob_threshold"])

    def test_aligned_legal_parity_and_final_invariant(self):
        original=line();e=proposal(spans=[(5,8),(8,16),(20,25),(25,35)])
        cfg={**CFG,"mode":"aligned"}
        got=dec.new_line(original,e,"aligned",LEX,0,diagnostic={})
        self.assertEqual(got,dec.new_line(original,e,"aligned",LEX,0))
        self.assertTrue(rb.candidate_audit(original,[e],cfg,LEX,0,"R0",diagnose=True)[0]["legal"])
        bad=deepcopy(got);bad["words"][1]["start"]=bad["words"][0]["start"]
        with patch.object(dec,"new_line",return_value=bad):
            a=rb.candidate_audit(original,[e],cfg,LEX,0,"R0",diagnose=True)[0]
        self.assertEqual(a["diagnostic"]["first_rejection"],"final_overlap")

    def test_deterministic_best_tie_prefers_incumbent_then_rank(self):
        survivors=[dict(candidate_id="b",rank=2,text="aa"),dict(candidate_id="a",rank=1,text="ai")]
        self.assertEqual(audit.best({"a":1,"b":1},survivors,1,{"a","b"}),(1,None))
        self.assertEqual(audit.best({"a":1,"b":1},survivors,2,{"a","b"}),(1,"a"))

    def test_candidate_and_matched_edit_conservation(self):
        old=line(False);items=[proposal(("ka","maa")),proposal()]
        candidates=[dict(candidate_id=f"c{i}",rank=i+1,text="".join(e["units"]),
            outcome="survived",view_deltas=[.1,.3],**{k:v for k,v in e.items() if k!="flag"})
            for i,e in enumerate(items)]
        phrase=dict(phrase_index=0,phrase_id="p0",start=10,end=70,baseline_text="kana",candidates=candidates)
        previous={}
        score=dict(private=dict(phrases=[dict(phrase_id="p0",reference_id="r0",reference_chars=5,
            incumbent_edits=2,surviving_min_edits=0,applied_edits=2,
            candidates=[dict(candidate_id="c0",edits=0),dict(candidate_id="c1",edits=1)])]))
        for mode,(name,index) in audit.MODES.items():
            cfg=audit.ev.CONFIGS[index]
            trace=dict(phrases=[phrase],design_runs=[dict(phrases=[dict(applied_candidate_id=None)])])
            previous[mode]=dict(trace=trace,score=score,subset_audit=[rb.candidate_audit(old,items,cfg,LEX,0,"R0")])
        result,_=audit.audit_song(dict(lines=[old]),previous,LEX)
        self.assertEqual(result["counts"]["survivors"],2)
        self.assertEqual(result["live"]["union"]["legal"],1)
        self.assertEqual(result["matched"]["sparse"]["mapping_loss"],1)
        self.assertEqual(result["opportunity"]["sparse"],{"length_overflow":1})
        self.assertEqual(result["matched"]["sparse"]["ordering_gap"],0)
        self.assertNotIn("applied_edits",result["matched"]["union"])

    def test_validation_only_guard_rejects_test_before_path_or_cache_access(self):
        rows=[dict(id=i,group=i,split="validation",sha256=str(i),wav=f"fixture{i}.wav") for i in range(12)]
        rows.append(dict(id=999,group=999,split="test",sha256="test",wav="FROZEN-SENTINEL.wav"))
        snapshot=dict(manifest_sha256="x",splits={"validation":[dict(id=i,group=str(i),audio=str(i)) for i in range(12)]})
        path=audit.PROJECT/"outputs"/"synthetic-rewrite"
        original=audit.inside
        def checked(parent,p):
            if "FROZEN-SENTINEL" in str(p):raise AssertionError("test path accessed")
            return original(parent,p)
        with patch.object(audit,"inside",side_effect=checked):
            selected=audit.validation_rows(path,rows,snapshot)
        self.assertEqual(len(selected),12)
        with self.assertRaisesRegex(ValueError,"frozen-test"):
            audit.guard_row(rows[-1],{("999","test")})


if __name__=="__main__":
    unittest.main()
