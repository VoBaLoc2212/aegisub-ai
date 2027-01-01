"""Synthetic-only development replay tests; no corpus/model artifacts."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from collections import Counter
from copy import deepcopy

import numpy as np
import torch

from aegisub_ai.lyrics import v4_diagnostics_replay as d
from aegisub_ai.lyrics import v4_eval as ev
from aegisub_ai.workspace_guard import PROJECT
from test_v4_decode import base


class Model(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.anchor=torch.nn.Parameter(torch.zeros(1))
    def forward(self,x):
        z=x[...,0]*0
        logits=z[:,:,None].expand(-1,-1,27).clone()
        return dict(char_logits=logits,onset_logits=z,offset_logits=z,log_duration=z,vad_logits=z)


def fixture():
    old=base();old["skipped"]=0;old["recognition_v2"]={"corrected_lines":0}
    ref=([dict(label="ka",start_cs=10,end_cs=38),
          dict(label="na",start_cs=38,end_cs=70)],[10],[70])
    return old,ref


class ReplayTests(unittest.TestCase):
    def setUp(self):
        root=PROJECT/"outputs"
        root.mkdir(exist_ok=True)
        t=tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(t.cleanup)
        self.path=Path(t.name)

    def test_output_refuses_existing_or_unapproved(self):
        with patch.object(d,"OUT",self.path):
            with self.assertRaises(ValueError): d.output_path("test")
            (self.path/"control").mkdir()
            with self.assertRaises(FileExistsError):d.output_path("control")

    def test_history_hash_guard_before_context_or_inference(self):
        run=self.path/"run";run.mkdir()
        model=run/"model.pt";model.write_bytes(b"changed")
        spec=dict(run=run,root=None,receipt=self.path/"receipt",model_hash="0"*64,
                  lock_hash="1"*64,receipt_hash="2"*64)
        with patch.object(d.ev,"evaluation_context",side_effect=AssertionError("context accessed")), \
                patch.object(d.ev,"load",side_effect=AssertionError("inference accessed")):
            with self.assertRaisesRegex(ValueError,"identity mismatch"):
                d.verify_history(spec)

    def test_valid_history_then_changed_receipt_and_stable_baseline(self):
        run=self.path/"run";run.mkdir()
        parent=self.path/"parent";parent.write_bytes(b"parent")
        receipt=self.path/"receipt";receipt.write_bytes(b"receipt")
        parent_hash=d.sha256(parent)
        torch.save({"parent_sha256":parent_hash},run/"model.pt")
        context={"receipt":"bound"}
        hashes={**d.HISTORICAL_CODE,"baseline_model":"stable","model":d.sha256(run/"model.pt")}
        report=dict(split="validation",evaluated_songs=12,selection={},calibrator={},
                    hashes=hashes,eligible=False,diagnostic=False,baseline=d.EXPECTED_BASE,
                    dataset_context=context,manifest="synthetic")
        (run/"validation.json").write_text(json.dumps(report))
        lock=dict(selected_on="validation",eligible=False,diagnostic=False,selection={},model={},
                  hashes=hashes,validation=d.sha256(run/"validation.json"),dataset_context=context)
        (run/"locked.json").write_text(json.dumps(lock))
        spec=dict(run=run,root=None,receipt=receipt,model_hash=d.sha256(run/"model.pt"),
                  lock_hash=d.sha256(run/"locked.json"),receipt_hash=d.sha256(receipt))
        rows=[dict(id=i,split="validation") for i in range(12)]
        current=dict(hashes,decode="new",evaluator="new")
        with patch.object(d,"PARENT",parent),patch.object(d,"PARENT_HASH",parent_hash), \
                patch.object(ev,"evaluation_context",return_value=(rows,dict(manifest_sha256="synthetic"),context)) as resolve, \
                patch.object(ev,"source_hashes",return_value=current) as source,patch.object(ev,"baseline_lock"):
            got=d.verify_history(spec)
            self.assertEqual(got[1],rows)
            self.assertEqual(resolve.call_args.args[1],"validation")
            source.return_value=dict(current,baseline_model="changed")
            with self.assertRaisesRegex(ValueError,"provenance mismatch"):
                d.verify_history(spec)
            receipt.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError,"identity mismatch"):
                d.verify_history(spec)

    def test_trace_evidence_parity_and_boundary_live_search(self):
        old,_=fixture()
        net=Model();raw=torch.zeros(50,4);fg=torch.zeros_like(raw)
        a,b,p,trace=d.traced_evidence(net,raw,fg,old,{})
        a0,b0,p0=ev.evidence(net,raw,fg,old,{})
        for got,want in ((a,a0),(b,b0)):
            for k in got:np.testing.assert_array_equal(got[k],want[k])
        self.assertEqual(p,p0)
        cfg=ev.CONFIGS[0]
        got,_=d.design(old,a,b,p,cfg,{},trace=trace)
        unchanged,_=d.design(old,a0,b0,p0,cfg,{})
        self.assertEqual(got,unchanged)
        phrase=trace.to_dict()["phrases"][0]
        search=d.boundary_search(net,raw,fg,a,b,old,{})
        self.assertEqual(search("p0",phrase["start"],phrase["end"]),
                         [phrase["baseline_text"]]+[c["text"] for c in phrase["candidates"]])

    def test_reconcile_baseline_and_grid_changes(self):
        counts=dict(d.EXPECTED_BASE)
        row=dict(config_index=0,threshold=.32,config=ev.CONFIGS[0],counts=counts,
                 metrics=ev.metrics(counts),gates={},eligible=False,aspirations={})
        report=dict(baseline=counts,candidates=[row])
        lock=dict(selection=row)
        selected,parity=d.reconcile(report,lock,counts,[dict(row,counts=dict(counts,v4_corrected_lines=0))])
        self.assertEqual(parity["matching"],1)
        with self.assertRaisesRegex(ValueError,"Baseline replay"):
            d.reconcile(report,lock,dict(counts,errors=0),[row])
        with self.assertRaisesRegex(ValueError,"parity failed"):
            d.reconcile(report,lock,counts,[dict(row,counts=dict(counts,errors=0))])

    def test_validation_replay_writes_private_and_aggregate_without_test(self):
        old,ref=fixture();net=Model();raw=torch.zeros(50,4);fg=torch.zeros_like(raw)
        file=self.path/"features.npy";np.save(file,fg.numpy())
        rows=[dict(id=i,split="validation") for i in range(1,13)]
        cfg=ev.CONFIGS[0];threshold=.32
        evidence=ev.evidence(net,raw,fg,old,{})
        records=[(str(i).zfill(3),old,ref,evidence) for i in range(1,13)]
        baseline=Counter()
        for _ in rows:baseline.update(ev.assessment(old,ref))
        def fake_risk(model,x):return np.full(len(x),.4)
        with patch.object(ev,"fit",return_value={}),patch.object(ev,"risk",side_effect=fake_risk):
            candidates,_,_=ev.validation_candidates(records,{},baseline,[cfg],[threshold])
            report=dict(baseline=dict(baseline),candidates=candidates)
            lock=dict(selection=candidates[0])
            verified=(self.path,rows,{},None,lock,report,{"model":"synthetic"})
            with patch.object(d,"OUT",self.path/"diagnostic"),patch.object(d,"EXPECTED_BASE",dict(baseline)), \
                 patch.object(d,"verify_history",return_value=verified), \
                 patch.object(ev,"CONFIGS",[cfg]),patch.object(ev,"THRESHOLDS",[threshold]), \
                 patch.object(ev,"load",return_value=(net,{},{})),patch.object(ev,"load_v3",return_value=(None,None,None)), \
                 patch.object(ev,"baseline_lock",return_value={}), \
                 patch.object(ev,"validation_stream",return_value=[(sid,None,raw,r) for sid,_,r,_ in records]), \
                 patch.object(ev,"make_reference",return_value=ref),patch.object(ev,"v3_apply",return_value=old), \
                 patch.object(ev,"cache_path",return_value=file), \
                 patch.object(d,"reference_windows",return_value=([d.PhraseWindow("r0",10,70)],{"r0":"kana"})), \
                 patch.object(ev,"test",side_effect=AssertionError("test scoring attempted")):
                result=d.replay("control")
                dest=self.path/"diagnostic/control"
                self.assertFalse(result["test_scored"])
                self.assertEqual(result["parity"]["matching"],1)
                self.assertEqual(result["coverage"]["matched"],12)
                self.assertTrue((dest/"private-phrases.csv").is_file())
                self.assertEqual(len(json.loads((dest/"private.json").read_text())),12)
                self.assertNotIn("private",json.loads((dest/"aggregate.json").read_text())["configs"][0]["oracle"])
                with self.assertRaises(FileExistsError):d.replay("control")


if __name__=="__main__":
    unittest.main()
