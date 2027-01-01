"""Synthetic-only regressions for bounded V4 CTC search policies."""
import json
import math
import unittest
from collections import defaultdict
from copy import deepcopy
from unittest.mock import patch

import numpy as np

from aegisub_ai.lyrics import v4_decode as dec
from aegisub_ai.lyrics.recognition_v2_char import prefix_beam
from aegisub_ai.lyrics.v4_nbest import (BeamResult, SEARCH_POLICIES, SearchPolicy,
    TOKEN_TOP_K, INSERTION_PENALTY, search_nbest)


def historical_rank1(log_probs, penalty=.25, width=5, top=5):
    """Pinned pre-refactor algorithm; checks compatibility, not self-parity."""
    def add(a,b):
        if a==-math.inf:return b
        if b==-math.inf:return a
        return max(a,b)+math.log1p(math.exp(-abs(a-b)))
    beams={(): (0.,-math.inf)}
    for row in np.asarray(log_probs):
        options=list(np.argsort(row)[:-top-1:-1])
        if dec.BLANK not in options:options.append(dec.BLANK)
        nxt=defaultdict(lambda:(-math.inf,-math.inf))
        def update(key,idx,value):
            pair=list(nxt[key]);pair[idx]=add(pair[idx],value);nxt[key]=tuple(pair)
        for prefix,(pb,pn) in beams.items():
            allp=add(pb,pn)
            update(prefix,0,allp+float(row[dec.BLANK]))
            choices=set(options)
            if prefix:choices.add(prefix[-1])
            for c in choices:
                if c==dec.BLANK:continue
                c=int(c);lp=float(row[c])
                if prefix and c==prefix[-1]:
                    update(prefix,1,pn+lp)
                    update(prefix+(c,),1,pb+lp-penalty)
                else:
                    update(prefix+(c,),1,allp+lp-penalty)
        beams=dict(sorted(nxt.items(),key=lambda kv:add(*kv[1]),reverse=True)[:width])
    return list(max(beams,key=lambda k:add(*beams[k])))


def masked_path(path):
    a=np.full((len(path),27),-np.inf,dtype=np.float32)
    for t,c in enumerate(path):
        a[t,c]=0
    return a


def word(t,a,b,i=0):
    return dict(text=t,start=a,end=b,prob=.3,segment=i,plain=False)


def baseline():
    return dict(duration=100,lines=[dict(start=10,end=70,label="line",text="kana",
                words=[word("ka",10,38),word("na",38,70)],review=True,
                review_reasons=["LOW_ONSET_STRENGTH"],source_index=0)],
                transcript=[dict(rows=[0])])


def view(text="kana",strength=-14.):
    p=np.full((50,27),strength,dtype=np.float32);p[:,dec.BLANK]=0.
    for t,c in zip((6,10,20,25),dec.ids_of(text)):
        p[t,dec.BLANK]=strength;p[t,c]=0.
    z=np.zeros((50,3),dtype=np.float32);z[:,2]=14
    z[5,0]=.9;z[20,:2]=.98;z[35,1]=.9
    return dict(char=p,edges=z,vad=np.full(50,.9))


LEX={"ka":10,"na":10,"ma":10,"ta":10,"ra":10}
CFG=dict(mode="sparse",radius=3,delta=0.,min_delta=-.025,prob=0.,edit=.45,flag_only=True)


def capture(old,raw,fg,policy=None):
    tr=dec.DecoderTrace();timings=[]
    opts={} if policy is None else dict(search_policy=policy,search_observer=timings.append)
    items=dec.proposals(old["lines"][0],raw,fg,LEX,trace=tr,phrase_index=0,**opts)
    return items,tr,timings


class V4NBestTests(unittest.TestCase):
    def test_policy_table_and_limits(self):
        self.assertEqual({k:(p.width,p.n,p.bypass_agreement) for k,p in SEARCH_POLICIES.items()},
            {"E0":(5,1,False),"E1":(5,1,True),"E2":(5,3,False),"E3":(5,5,False),
             "E4a":(10,5,False),"E4b":(10,10,False)})
        self.assertEqual((TOKEN_TOP_K,INSERTION_PENALTY),(5,.25))
        for width,n in [(4,1),(11,1),(5,6),(10,0),(True,1),(5,1.5)]:
            with self.assertRaises(ValueError):
                SearchPolicy("bad",width,n)
        self.assertEqual(SearchPolicy("E5",5,3,True).n,3)

    def test_rank1_historical_parity_random_and_tied_inputs(self):
        rng=np.random.default_rng(150)
        arrays=[np.zeros((n,27),dtype=np.float32) for n in (1,2,7,31)]
        arrays += [rng.normal(size=(n,27)).astype(np.float32) for n in (1,4,15,60) for _ in range(3)]
        arrays += [rng.integers(-2,1,size=(8,27)).astype(np.float32) for _ in range(8)]
        arrays += [masked_path([0,0,dec.BLANK,0]),masked_path([dec.BLANK]*4),np.zeros((0,27))]
        for a in arrays:
            for name in ("E0","E2","E3","E4a","E4b"):
                p=SEARCH_POLICIES[name];want=historical_rank1(a,width=p.width)
                self.assertEqual(prefix_beam(a,.25,width=p.width,top=5),want)
                got=search_nbest(a,p)
                self.assertEqual(list(got.hypotheses[0][0]),want)
                self.assertEqual(got,search_nbest(a,p))
                self.assertLessEqual(len(got.hypotheses),p.n)
                self.assertEqual(len({q for q,s in got.hypotheses}),len(got.hypotheses))
                self.assertEqual([s for q,s in got.hypotheses],sorted((s for q,s in got.hypotheses),reverse=True))

    def test_blank_repeat_and_short_lists(self):
        a=0;b=1;blank=dec.BLANK;p=SEARCH_POLICIES["E4b"]
        for path,expected in [([blank,blank],()),([a,a,a],(a,)),([a,blank,a],(a,a)),([a,b,b,blank,b],(a,b,b))]:
            got=search_nbest(masked_path(path),p)
            self.assertEqual(tuple(q for q,s in got.hypotheses),(expected,))
            self.assertEqual((got.ties,got.returned_ties),(0,0))

    def test_tie_counts_and_list_depth_prefix_consistency(self):
        a=np.zeros((4,27),dtype=np.float64)
        r0=search_nbest(a,SEARCH_POLICIES["E0"])
        r2=search_nbest(a,SEARCH_POLICIES["E2"])
        r3=search_nbest(a,SEARCH_POLICIES["E3"])
        r4a=search_nbest(a,SEARCH_POLICIES["E4a"])
        r4b=search_nbest(a,SEARCH_POLICIES["E4b"])
        self.assertEqual(r0.hypotheses,r2.hypotheses[:1])
        self.assertEqual(r2.hypotheses,r3.hypotheses[:3])
        self.assertEqual(r4a.hypotheses,r4b.hypotheses[:5])
        self.assertGreater(r3.ties,0)
        self.assertEqual(r0.ties,r3.ties)
        self.assertEqual(r0.returned_ties,0)

    def test_e0_exact_legacy_trace_and_decision_parity(self):
        for raw,fg in [(view(),view()),(view("kama"),view("kama")),
                       (view("kama"),view())]:
            old=baseline()
            off,tr,t=capture(old,raw,fg)
            on,tr2,t2=capture(old,raw,fg,SEARCH_POLICIES["E0"])
            self.assertEqual(off,on)
            a,m=dec.design(old,raw,fg,[off],CFG,LEX,trace=tr)
            b,n=dec.design(old,raw,fg,[on],CFG,LEX,trace=tr2)
            self.assertEqual(a,b);np.testing.assert_array_equal(m,n)
            x,y=tr.to_dict(),tr2.to_dict()
            search=y["phrases"][0].pop("search")
            for c in y["phrases"][0]["candidates"]:
                c.pop("beam_rank",None);c.pop("beam_score",None)
            self.assertEqual(x,y)
            self.assertEqual(len(t2),int(search["attempted"]))
            self.assertTrue(all(v>=0 for v in t2))
            self.assertEqual(t,[])

    def test_e1_bypasses_only_all_greedy_agreement(self):
        old=baseline();old["lines"][0]["review"]=False
        for row in [old["lines"][0],{**old["lines"][0],"review":True}]:
            base={**old,"lines":[row]}
            with patch.object(dec,"search_nbest",wraps=search_nbest) as probe:
                _,tr,t=capture(base,view(),view(),SEARCH_POLICIES["E1"])
            self.assertEqual(probe.call_count,1)
            search=tr.to_dict()["phrases"][0]["search"]
            self.assertTrue(search["attempted"])
            self.assertEqual(search["trigger_reason"],"greedy_agreement_bypass")
            self.assertEqual(len(t),1)
        # Raw disagrees but mixed == incumbent, unflagged: preserve other skip.
        with patch.object(dec,"greedy_ids",side_effect=[dec.ids_of(x) for x in ("kama","kana","kana")]), \
             patch.object(dec,"search_nbest",side_effect=AssertionError("beam called")):
            _,tr,t=capture(old,view(),view(),SEARCH_POLICIES["E1"])
        search=tr.to_dict()["phrases"][0]["search"]
        self.assertFalse(search["attempted"])
        self.assertEqual(search["skip_reason"],"mixed_matches_unflagged")
        self.assertEqual(t,[])

    def test_guard_skips_and_incumbent_fallback(self):
        for changes,reason in [({"words":[]},"empty_baseline"),({"recovered":True},"recovered"),
                              ({"start":104,"end":105},"invalid_window")]:
            old=baseline();old["lines"][0].update(changes)
            with patch.object(dec,"search_nbest",side_effect=AssertionError("beam called")):
                items,tr,t=capture(old,view(),view(),SEARCH_POLICIES["E1"])
            self.assertEqual(items,[]);self.assertEqual(t,[])
            search=tr.to_dict()["phrases"][0]["search"]
            self.assertEqual(search["skip_reason"],reason)
            self.assertFalse(search["triggered"]);self.assertFalse(search["attempted"])
        old=baseline();r=f=view()
        pp,tr,_=capture(old,r,f,SEARCH_POLICIES["E0"])
        got,m=dec.design(old,r,f,[pp],CFG,LEX,trace=tr)
        self.assertEqual(got["lines"][0]["text"],old["lines"][0]["text"])
        self.assertEqual(tr.to_dict()["design_runs"][0]["phrases"][0]["fallback_reason"],"no_generated_survivors")

    def test_duplicate_sources_rank_and_short_list_accounting(self):
        old=baseline();r=f=view("kama")
        fake=BeamResult(((tuple(dec.ids_of("kama")),3.),(tuple(dec.ids_of("kata")),3.)),1,1)
        with patch.object(dec,"search_nbest",return_value=fake):
            _,tr,t=capture(old,r,f,SEARCH_POLICIES["E3"])
        p=tr.to_dict()["phrases"][0];s=p["search"]
        self.assertTrue(s["short_list"])
        self.assertEqual((s["returned"],s["duplicates"],s["unique_added"],s["ties"],s["returned_ties"]),(2,1,1,1,1))
        by_text={c["text"]:c for c in p["candidates"]}
        self.assertEqual(by_text["kama"]["sources"],["raw_greedy","foreground_greedy","mixed_greedy","mixed_beam"])
        self.assertEqual(by_text["kata"]["sources"],["mixed_beam"])
        self.assertEqual((by_text["kama"]["beam_rank"],by_text["kata"]["beam_rank"]),(1,2))
        self.assertEqual(s["returned"],s["duplicates"]+s["unique_added"])
        self.assertEqual(len(t),1)
        json.dumps(tr.to_dict(),allow_nan=False)

    def test_opt_in_traces_deterministic_for_all_policies(self):
        old=baseline();r=f=view("kama",strength=-4.)
        for p in SEARCH_POLICIES.values():
            pp,x,_=capture(old,r,f,p)
            qq,y,_=capture(old,r,f,p)
            self.assertEqual(pp,qq);self.assertEqual(x.to_dict(),y.to_dict())
            off=dec.proposals(old["lines"][0],r,f,LEX,search_policy=p)
            self.assertEqual(pp,off)


if __name__=="__main__":
    unittest.main()
