import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import numpy as np

from aegisub_ai.lyrics import v43_endpoint_ablation as ep
from aegisub_ai.lyrics import v4_boundary_predictor as bp
from aegisub_ai.workspace_guard import PROJECT


def line(times,sid,recovered=False):
    words=[dict(start=a,end=b,text="ka",plain=False,prob=.9,dip=0.,segment=sid)
           for a,b in times]
    return dict(start=times[0][0],end=times[-1][1],text="".join(w["text"] for w in words),
                words=words,source_index=sid,source_indices=[sid],review=False,
                review_reasons=[],recovered=recovered)


def result(*lines):
    return dict(duration=1000,lines=list(lines),
                transcript=[dict(rows=[i],japanese="synthetic") for i in range(len(lines))])


def p():
    return np.full((500,2),.4,dtype=np.float64)


class EndpointAblationTests(unittest.TestCase):
    def test_four_modes_and_exact_opposite_input_endpoint(self):
        old=result(line([(100,140),(140,200)],0))
        frozen=deepcopy(old)
        prob=p();prob[45,0]=.95;prob[105,1]=.95
        outputs={}
        for mode,expected in (("B0",(100,200)),("B1",(90,200)),("B2",(100,210)),("B3",(90,210))):
            got,rows=ep.intervene(old,prob if mode!="B0" else None,mode)
            self.assertEqual((got["lines"][0]["start"],got["lines"][0]["end"]),expected)
            self.assertTrue(bp.valid_result(got))
            outputs[mode]=got
            ops=ep.operation_counts(rows)
            self.assertEqual(ops["start_accepted"],int(mode in ("B1","B3")))
            self.assertEqual(ops["end_accepted"],int(mode in ("B2","B3")))
        self.assertEqual(outputs["B3"],bp.intervene(old,prob,"endpoint")[0])
        self.assertEqual(old,frozen)

    def test_random_b3_parity_multiple_lines_and_recovered(self):
        base=result(line([(100,130),(130,160)],0),
                    line([(175,210),(210,245)],1),
                    line([(270,315)],2,True),
                    line([(340,380),(380,440)],3))
        rng=np.random.default_rng(931)
        for _ in range(12):
            probs=rng.random((500,2))
            got,records=ep.intervene(base,probs,"B3")
            self.assertEqual(got,bp.intervene(base,probs,"endpoint")[0])
            self.assertEqual(records[2]["start"]["reason"],"recovered_protected")
            self.assertEqual(records[2]["end"]["reason"],"recovered_protected")

    def test_short_dual_trial_rejected_without_mutating_input(self):
        base=result(line([(100,120)],0))
        prob=p();prob[53,0]=.95;prob[57,1]=.95
        got,records=ep.intervene(base,prob,"B3")
        self.assertIs(got,base)
        self.assertEqual(records[0]["start"]["reason"],"invalid_trial_fallback")
        self.assertEqual(records[0]["end"]["reason"],"invalid_trial_fallback")
        counts=ep.operation_counts(records)
        self.assertEqual(counts["start_proposed"],1)
        self.assertEqual(counts["start_rejected"],1)
        self.assertEqual(counts["end_rejected"],1)

    def test_neighbor_conflict_and_recovered_skip(self):
        base=result(line([(100,120)],0),line([(120,150)],1,True))
        probs=p();probs[70,1]=.99;probs[64,0]=.99
        got,rows=ep.intervene(base,probs,"B2")
        self.assertIs(got,base)
        self.assertEqual(rows[1]["end"]["reason"],"recovered_protected")
        self.assertEqual(rows[0]["start"]["reason"],"disabled")

    def test_prior_accepted_end_limits_next_start_in_b3(self):
        base=result(line([(100,140)],0),line([(150,200)],1))
        probs=p();probs[75,1]=.95;probs[70,0]=.95
        b1,r1=ep.intervene(base,probs,"B1")
        b3,r3=ep.intervene(base,probs,"B3")
        self.assertEqual(b1["lines"][1]["start"],140)
        self.assertEqual(b3["lines"][0]["end"],150)
        self.assertEqual(b3["lines"][1]["start"],150)
        self.assertEqual(r3[1]["start"]["accepted_cs"],150)
        self.assertEqual(b3,bp.intervene(base,probs,"endpoint")[0])

    def test_actual_historical_writer_shape_and_parity_reader(self):
        # Mirror #43 evaluate()/run() structure; no real data or model opens.
        count={"errors":1,"lines":2}
        geom={"endpoint_events":{"start_cs_50ms":{"tp":1}},"assignment":{"matched":1},
              "variants":{"B0":{"counts":{"matched":1}}}}
        row={"counts":count,"boundaries":geom}
        training={"model_sha256":ep.MODEL_SHA}
        historic={"schema_version":1,"split":"validation","validation_songs":12,
                  "e0_parity":True,"test_scored":False,"production_changed":False,
                  "variants":{"baseline":row,"endpoint":row,"split_merge":row},
                  "training":training,
                  "source_aggregate_receipts":{a:{"aggregate_sha256":"a"*64,
                      "private_sha256":"b"*64} for a in ("control","expanded")}}
        proto={"schema_version":1,"seed":931,"test_scored":False,"policy":bp.POLICY,
               "source_hashes":{"synthetic":"a"*64}}
        self.assertTrue(ep.validate_historical_payload(historic,proto,training))
        ep.compare_historical(count,geom,row,"B0")
        with self.assertRaises(ValueError):
            ep.compare_historical(dict(count,errors=2),geom,row,"B3")
        bad=deepcopy(historic);bad["variants"]["endpoint"]={}
        with self.assertRaises(ValueError):
            ep.validate_historical_payload(bad,proto,training)
    def test_invalid_initial_or_missing_scores(self):
        bad=result(line([(100,150)],0),line([(130,180)],1))
        got,rows=ep.intervene(bad,p(),"B1")
        self.assertIs(got,bad)
        self.assertEqual(rows[0]["start"]["reason"],"invalid_incumbent")
        malformed=p();malformed[2,1]=np.nan
        with self.assertRaises(ValueError):
            ep.intervene(bad,malformed,"B2")

    def test_pick_trace_preserves_tie_and_confidence_floor(self):
        probs=p()
        probs[45,0]=.9;probs[55,0]=.9
        r=ep.pick_trace(probs,0,100,80,120)
        self.assertEqual(r["proposal_cs"],90)
        self.assertEqual(r["accepted_cs"],bp._pick(probs,0,100,80,120))
        self.assertEqual(r["proposal_score"],r["second_best_score"])
        probs=p();probs[45,0]=.59
        r=ep.pick_trace(probs,0,100,80,120)
        self.assertEqual(r["reason"],"score_below_floor")
        self.assertEqual(r["accepted_cs"],100)
        self.assertEqual(r["proposal_cs"],90)

    def test_persistent_identity_requires_slot_and_source_lineage(self):
        base=result(line([(100,200)],0),line([(250,350)],1))
        child=deepcopy(base)
        child["lines"][0]["start"]=90
        child["lines"][0]["words"][0]["start"]=90
        child["lines"][1]["source_indices"]=[0]
        rows=ep.persistent_predictions(base,child,base,"B1")
        self.assertEqual(rows[0]["baseline_phrase_id"],"p0")
        self.assertEqual(rows[0]["start_delta_cs"],-10)
        self.assertFalse(rows[1]["trackable"])
        self.assertIsNone(rows[1]["baseline_phrase_id"])
        self.assertTrue(rows[1]["phrase_id"].startswith("untracked-"))

    def test_integer_interaction_not_assumed_additive(self):
        counts={m:{k:v for k in ("errors","check","hit100","hit50","severe_unchecked","unchecked_misses")}
                for m,v in (("B0",100),("B1",90),("B2",95),("B3",80))}
        self.assertEqual(ep.contrast(counts)["errors"],
                         dict(B1_minus_B0=-10,B2_minus_B0=-5,B3_minus_B0=-20,interaction=-5))

    def test_guard_rejects_frozen_test_and_unknown_validation(self):
        allowed={("1","audio")}
        ep.guard({"id":"1","sha256":"audio","split":"validation"},allowed)
        for row in ({"id":"1","sha256":"audio","split":"test"},
                    {"id":"2","sha256":"audio","split":"validation"}):
            with self.assertRaises(ValueError):
                ep.guard(row,allowed)

    def test_metadata_selector_never_resolves_test_path(self):
        rows=[];ident={};snapshot={"manifest_sha256":"synthetic","splits":{"validation":[]}}
        for i in range(12):
            r=dict(id=str(i),group=f"g{i}",sha256=f"audio{i}",split="validation",wav=f"validation/{i}.wav",
                   audio_seconds=1.)
            rows.append(r)
            ident[str(i)]=dict(split="validation",audio=r["sha256"],labels=f"label{i}")
            snapshot["splits"]["validation"].append(dict(id=str(i),group=r["group"],audio=r["sha256"],labels=f"label{i}"))
        rows.append(dict(id="99",split="test",wav="../../outside/test.wav"))
        index=[dict(id=str(i),audio=f"audio{i}") for i in range(12)]
        def read_fixture(path):
            if str(path).endswith("lineage.json"):
                return {"legacy_snapshot":snapshot}
            if str(path).endswith("manifest.json"):
                return rows
            return index
        with patch.object(ep.vp,"metadata_only",return_value=(ident,None,None,None)),patch.object(ep,"read",side_effect=read_fixture):
            selected,snap,_=ep.validation_rows()
            self.assertEqual(len(selected),12)
            self.assertEqual(snap,snapshot)
            self.assertTrue(all(r["split"]=="validation" and r["path"].is_relative_to(PROJECT) for r in selected))


if __name__=="__main__":
    unittest.main()
