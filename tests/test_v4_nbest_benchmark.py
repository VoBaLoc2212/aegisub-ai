"""Synthetic checks for the development-only N-best harness."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from aegisub_ai.lyrics import v4_nbest_benchmark as bench
from aegisub_ai.lyrics import v4_decode as dec
from aegisub_ai.lyrics.v4_oracle import score_trace
from aegisub_ai.lyrics.v4_nbest import SEARCH_POLICIES


def phrase(pid, rid, incumbent, gen, survive):
    return dict(phrase_id=pid, reference_id=rid, reference_chars=4,
                incumbent_edits=incumbent, generated_min_edits=gen,
                surviving_min_edits=survive, generated_candidate_exact_hit=gen==0,
                surviving_candidate_exact_hit=survive==0)


def word(text,a,b):
    return dict(text=text,start=a,end=b,prob=.3,segment=0,plain=False)


def sample():
    base=dict(duration=100,lines=[dict(start=10,end=70,label="line",text="kana",
        words=[word("ka",10,38),word("na",38,70)],review=True,
        review_reasons=["LOW_ONSET_STRENGTH"],source_index=0)],transcript=[dict(rows=[0])])
    p=np.full((50,27),-6.,dtype=np.float32);p[:,dec.BLANK]=0.
    for t,c in zip((6,10,20,25),dec.ids_of("kama")):
        p[t,dec.BLANK]=-6.;p[t,c]=0.
    z=np.zeros((50,3),dtype=np.float32);z[:,2]=14
    z[5,0]=.9;z[20,:2]=.98;z[35,1]=.9
    view=dict(char=p,edges=z,vad=np.full(50,.9))
    return base,view,dict(mode="none",radius=2),{"ka":10,"na":10,"ma":10,"ta":10,"ra":10}


class BenchmarkTests(unittest.TestCase):
    def test_paired_exact_and_partial_losses(self):
        old=[phrase("p0","r0",3,2,2),phrase("p1","r1",2,0,0),
             phrase("p2","r2",2,1,1),phrase("p3","r3",0,0,0)]
        new=[phrase("p0","r0",3,0,0),phrase("p1","r1",2,1,1),
             phrase("p2","r2",2,0,1),phrase("p3","r3",0,0,0)]
        g=bench.paired(old,new,"generated")
        self.assertEqual(g,dict(net_edits_saved=2,improved=2,unchanged=1,worsened=1,
            gross_saved=3,gross_lost=1,newly_exact=2,lost_exact=1))
        s=bench.paired(old,new,"surviving")
        self.assertEqual(s,dict(net_edits_saved=1,improved=1,unchanged=2,worsened=1,
            gross_saved=2,gross_lost=1,newly_exact=1,lost_exact=1))
        summary,private=bench.paired_summary({"private":old},{"private":new},"generated")
        self.assertEqual(summary["counts"],g)
        self.assertNotIn("private",json.dumps(summary))
        self.assertEqual(private["private"],g)

    def test_fixed_match_and_e0_parity_fail_closed(self):
        old=[phrase("p0","r0",3,2,2)]
        for new in ([phrase("p1","r0",3,2,2)], [phrase("p0","r0",4,2,2)],
                    old+old, [{**old[0],"reference_chars":5}]):
            with self.assertRaises(ValueError):
                bench.verify_matches(new,old)
        for arm in bench.PHASE0:
            counts=bench.expected_e0(arm)
            bench.require_counts(counts,bench.expected_e0(arm))
            with self.assertRaises(ValueError):
                bench.require_counts({**counts,"generated_min_edits":376},counts)
        with self.assertRaises(ValueError):
            bench.paired_summary({"one":old},{"two":old},"generated")

    def test_search_stats_and_repeated_workload(self):
        base,view,cfg,lex=sample()
        with patch.object(bench,"sync"):
            for name in bench.RUNS:
                t,a,elapsed=bench.workload(base,view,view,[None],lex,cfg,SEARCH_POLICIES[name])
                tt,b,_=bench.workload(base,view,view,[None],lex,cfg,SEARCH_POLICIES[name])
                self.assertEqual(t,tt);self.assertEqual(a,b)
                stats=bench.search_stats(t)
                self.assertEqual(stats["counts"]["phrases"],1)
                self.assertEqual(stats["counts"]["attempted"],elapsed["beam_attempts"])
                self.assertEqual(stats["counts"]["fallback_phrases"],1)
                self.assertEqual(stats["counts"]["returned"],
                    stats["counts"]["unique_beam_additions"]+stats["counts"]["duplicate_beam_returns"])
                self.assertEqual(a["v4"]["corrected_lines"],0)
                s=score_trace(t,split="validation",matches=[dict(phrase_id="p0",reference_id="r0")],
                    references={"r0":"kama"})
                self.assertEqual(s["aggregate"]["counts"]["incumbent_edits"],1)
                self.assertEqual(s["aggregate"]["counts"]["applied_edits"],1)
                self.assertNotIn("kana",json.dumps(bench.aggregate_search([stats])))
                self.assertNotIn("kama",json.dumps(bench.aggregate_search([stats])))

    def test_e0_full_trace_parity(self):
        base,view,cfg,lex=sample()
        off=dec.DecoderTrace()
        pp=dec.proposals(dec.pre_calibration(base["lines"][0]),view,view,lex,
                         trace=off,phrase_index=0)
        for _ in range(3):
            dec.design(base,view,view,[pp],cfg,lex,trace=off)
        with patch.object(bench,"sync"):
            now,_,_=bench.workload(base,view,view,[None],lex,cfg,SEARCH_POLICIES["E0"])
        bench.verify_e0_trace(now,off.to_dict(),2)
        now["phrases"][0]["start"]+=1
        with self.assertRaises(ValueError):
            bench.verify_e0_trace(now,off.to_dict(),2)

    def test_frozen_evidence_and_distributions(self):
        _,a,_,_=sample()
        e=(a,a,[None])
        bench.freeze_evidence(e)
        with self.assertRaises(ValueError):
            a["char"][0,0]=0.
        b={k:v.copy() for k,v in a.items()}
        self.assertTrue(bench.same_acoustic(e,(b,b,[None])))
        b["char"][0,0]+=1
        self.assertFalse(bench.same_acoustic(e,(b,b,[None])))
        self.assertEqual(bench.distribution([])["p95"],None)
        stats=bench.distribution([1.,2.,3.])
        self.assertEqual(stats["samples"],3)
        self.assertEqual(stats["median"],2.)
        self.assertAlmostEqual(stats["p95"],2.9)

    def test_wrong_arm_and_existing_output(self):
        with self.assertRaises(ValueError):
            bench.output_path("test")
        with tempfile.TemporaryDirectory(dir=bench.PROJECT) as root:
            with patch.object(bench,"OUT",Path(root)):
                path=bench.output_path("control")
                self.assertFalse(path.exists())
                path.mkdir()
                with self.assertRaises(FileExistsError):
                    bench.output_path("control")
        with patch.object(bench,"ComputeLock",side_effect=AssertionError("must not acquire")):
            with self.assertRaises(SystemExit):
                bench.main(["--arm","control","--split","test"])

    def test_bad_provenance_aborts_before_inference(self):
        with patch.object(bench,"output_path",return_value=Path("unused")), \
             patch.object(bench.p0,"verify_history",side_effect=ValueError("changed")), \
             patch.object(bench.ev,"load",side_effect=AssertionError("must not load")):
            with self.assertRaisesRegex(ValueError,"changed"):
                bench.benchmark("control")
        with patch.object(bench.p0,"_require_hash",side_effect=ValueError("changed")):
            with self.assertRaisesRegex(ValueError,"changed"):
                bench.verify_phase0("control",{},{})

    def test_gpu_budget_limits(self):
        with patch.object(bench.torch.cuda,"mem_get_info",return_value=(4*bench.GIB,8*bench.GIB)), \
             patch.object(bench.torch.cuda,"max_memory_allocated",return_value=bench.GPU_LIMIT+1):
            with self.assertRaises(RuntimeError):
                bench.gpu_record()


if __name__=="__main__":
    unittest.main()
