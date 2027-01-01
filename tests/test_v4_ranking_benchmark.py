"""Synthetic-only regression tests for fixed-candidate reranking."""
import io
import math
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from unittest.mock import patch

from aegisub_ai.lyrics import v4_ranking_benchmark as r
from aegisub_ai.lyrics import v4_filter_benchmark as f
from aegisub_ai.lyrics import v4_decode as dec
from aegisub_ai.lyrics import v4_eval as ev
from aegisub_ai.lyrics.v4_nbest import SEARCH_POLICIES
from aegisub_ai.lyrics.v4_oracle import score_trace
from test_v4_filter_benchmark import baseline,view,LEX


def proposal(delta=.10,minimum=.06,prob=.9,edit=.2):
    return dict(delta=delta,min_delta=minimum,prob=prob,edit=edit,
                units=["ka","ma"],spans=[(0,4),(4,8),(8,12),(12,16)],clip=1)


def audited(i,utility,eligible=True,**kw):
    return dict(original_index=i,utility=utility,eligible=eligible,**kw)


class RankingTests(unittest.TestCase):
    def test_fixed_utility_and_keep_score(self):
        e=proposal()
        self.assertAlmostEqual(r.score(e),.60*.06+.40*.10-.03*.2-.02*.1)
        self.assertEqual(r.choose([]),(None,"no_eligible"))
        self.assertEqual(r.choose([audited(0,.019)]),(None,"abstain_min_gain"))
        self.assertEqual(r.choose([audited(0,r.MIN_GAIN)]),(0,None))

    def test_ranking_overrides_original_order(self):
        self.assertEqual(r.choose([audited(0,.04),audited(1,.08)]),(1,None))
        self.assertEqual(r.choose([audited(1,.08),audited(0,.04)]),(1,None))
        # An ineligible high score cannot outrank the valid lower one.
        self.assertEqual(r.choose([audited(0,.50,False),audited(1,.03)]),(1,None))

    def test_exact_tie_near_tie_and_margin(self):
        self.assertEqual(r.choose([audited(0,.08),audited(1,.08)]),(None,"abstain_tie"))
        self.assertEqual(r.choose([audited(0,.08),audited(1,.079)]),(None,"abstain_margin"))
        self.assertEqual(r.choose([audited(0,.08),audited(1,.074)]),(0,None))
        self.assertEqual(r.choose([audited(0,.08)],"flag_only"),(None,"flag_only"))

    def test_missing_and_conflicting_evidence(self):
        e=proposal()
        for bad in [{k:v for k,v in e.items() if k!="min_delta"},
                    {**e,"prob":math.nan},{**e,"edit":math.inf},
                    {**e,"min_delta":.5},{**e,"prob":1.01},
                    {**e,"delta":"0.1"},{**e,"delta":True}]:
            self.assertIsNone(r.score(bad))
        self.assertEqual(r.choose([audited(0,.1),audited(1,None,False)]),
                         (None,"missing_evidence"))
        self.assertEqual(r.choose([audited(0,.1),audited(1,.2,False,
                         timing_failure="missing_timing_evidence")]),(None,"missing_evidence"))
        # Contradictory negative support is never rescued by a high mean.
        cfg=ev.CONFIGS[3]
        for variant in r.VARIANTS:
            self.assertEqual(r.gate_reason(proposal(delta=1.,minimum=-.001),cfg,variant),
                             "min_delta_threshold")

    def test_r2_replaces_only_mean_delta_floor(self):
        cfg=ev.CONFIGS[3]
        e=proposal(delta=.04,minimum=.02)
        self.assertEqual(r.gate_reason(e,cfg,"R0"),"delta_threshold")
        self.assertEqual(r.gate_reason(e,cfg,"R1"),"delta_threshold")
        self.assertIsNone(r.gate_reason(e,cfg,"R2"))
        for override,reason in [({"min_delta":0.},"min_delta_threshold"),
                                ({"prob":.1},"prob_threshold"),({"edit":.5},"edit_threshold")]:
            self.assertEqual(r.gate_reason({**e,**override},cfg,"R2"),reason)
        changed=r.effect_config(cfg,"R2")
        self.assertEqual({k for k in cfg if cfg[k]!=changed[k]},{"delta"})
        self.assertEqual(changed["delta"],0.)
        self.assertEqual(r.effect_config(cfg,"R1"),cfg)

    def test_explicit_timing_and_review_gate(self):
        base=baseline();line=base["lines"][0]
        cfg=ev.CONFIGS[3]
        # Missing lexical/unit evidence is a phrase-level abstention.
        e=proposal();del e["units"]
        a=r.candidate_audit(line,[e],cfg,LEX,0,"R2")
        self.assertFalse(a[0]["legal"])
        self.assertEqual(r.choose(a),(None,"missing_evidence"))
        line={**line,"review":False}
        self.assertEqual(r.phrase_gate(line,cfg),"flag_only")
        self.assertEqual(r.phrase_gate({**line,"recovered":True},cfg),"recovered")

    def test_all_survivors_and_legal_timing_preserved(self):
        for raw,fg in [(view("kama"),view("kama")),
                       (view("kama"),view("kana")),(view("kana"),view("kana"))]:
            base=baseline();line=dec.pre_calibration(base["lines"][0])
            src=dec.DecoderTrace()
            pp=dec.proposals(line,raw,fg,LEX,trace=src,phrase_index=0,
                             search_policy=SEARCH_POLICIES["E2"])
            original=src.to_dict()
            full=[f.materialize(line,original["phrases"][0],raw,fg,None,LEX,0)]
            pp2,t=f.replay_filter(original,full,f.POLICIES["F0"])
            self.assertEqual(pp2,[pp])
            for cfg in [ev.CONFIGS[3],ev.CONFIGS[6]]:
                want,_=dec.design(base,raw,fg,[pp],cfg,LEX,trace=deepcopy(src))
                got,_,trace,audit=r.baseline_design(base,raw,fg,pp2,t,cfg,LEX)
                self.assertEqual(want,got)
                observed=[]
                for variant in r.VARIANTS:
                    if variant=="R0":
                        result,tr,a=got,trace,audit
                    else:
                        result,_,tr,a=r.rerank_design(base,raw,fg,pp2,t,cfg,LEX,variant)
                    dec.verify_result(result,base)
                    self.assertEqual(tr["phrases"],original["phrases"])
                    scored=score_trace(tr,split="validation",
                         matches=[{"phrase_id":"p0","reference_id":"r0"}],
                         references={"r0":"kama"})
                    subset=r.subset_stats(tr,a,scored)
                    m=subset["matched"]
                    self.assertLessEqual(m["surviving_min_edits"],m["legal_min_edits"])
                    self.assertLessEqual(m["legal_min_edits"],m["eligible_min_edits"])
                    self.assertLessEqual(m["eligible_min_edits"],m["applied_edits"])
                    observed.append(m["eligible_min_edits"])
                self.assertEqual(observed[0],observed[1])
                self.assertEqual(t.to_dict(),original)

    def test_no_test_cli_and_exclusive_output(self):
        for args in [["--arm","control","--split","test"],["--arm","test"]]:
            with patch.object(r,"benchmark",side_effect=AssertionError("benchmark called")),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                r.main(args)
        with self.assertRaises(ValueError):
            r.output_path("test")


if __name__=="__main__":
    unittest.main()
