"""Synthetic expanded candidate train/evaluation context tests (no user media)."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import torch

from aegisub_ai.checkpoints import provenance, sha256
from aegisub_ai.v2.features import inventory
from aegisub_ai.workspace_guard import PROJECT
from aegisub_ai.lyrics import encoder, foreground, v4_context, v4_eval, v4_expanded, v4_train
from test_v4_expanded import Fixture


class LineageTests(unittest.TestCase):
    def setUp(self):
        d=PROJECT/"outputs"
        d.mkdir(exist_ok=True)
        tmp=tempfile.TemporaryDirectory(dir=d)
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        old=Fixture.make(self.base/"legacy",100,legacy=True)
        w=old.weak[0]
        self.parent=self.base/"parent.pt"
        torch.save(dict(provenance=provenance(inventory(old.root/"dataset-timing")),
                        recognition_only=dict(audio=w["sha256"],group=str(w["group"]),
                                              transcript=w["transcript_sha256"])),self.parent)
        self.fx=Fixture.make(self.base/"expanded",108)
        def verify(root,parent):
            return verify_real(root,parent,legacy_root=old.root)
        verify_real=v4_expanded.verify_expanded
        self.rows,self.snapshot,self.weak,self.lineage=verify(self.fx.root,self.parent)
        mixed,fg=self.base/"mix",self.base/"fg"
        mixed.mkdir();fg.mkdir()
        entries=[]
        for row in [*self.rows,*self.weak]:
            if row["split"]=="test":
                continue
            paths=[folder/(row["sha256"]+".npy") for folder in (mixed,fg)]
            for path in paths:
                np.save(path,np.full((5,encoder.DIM),.01,dtype=np.float16))
            entries.append(dict(id=str(row["id"]),audio=row["sha256"],mixed=sha256(paths[0]),
                                foreground=sha256(paths[1])))
        self.index=self.base/"features.json"
        self.index.write_text(json.dumps(entries),encoding="utf8")
        for mod,attr,val in [
            (v4_expanded,"verify_expanded",verify),(v4_context,"verify_expanded",verify),
            (encoder,"CACHE",mixed),(foreground,"CACHE",fg),
            (v4_train,"CACHE",mixed),(v4_train,"FOREGROUND",fg),(v4_train,"PARENT",self.parent)]:
            patcher=patch.object(mod,attr,val)
            patcher.start()
            self.addCleanup(patcher.stop)

    def metadata(self):
        collection,lineage=v4_train.collect_expanded(self.parent,self.fx.root,self.index)
        _,rows,snapshot,weak,identities,*_=collection
        return dict(expanded_context=v4_context.context_receipt(self.fx.root,self.index,lineage,identities),
                    provenance=snapshot,parent_sha256=sha256(self.parent),
                    feature_sha256=identities,recognition_only=weak,
                    used=[r["sha256"] for r in rows if r["split"]!="test"]+[e["audio"] for e in weak.values()],
                    groups=[str(r["group"]) for r in rows if r["split"]!="test"]+[e["group"] for e in weak.values()],
                    fixed_update_budget=dict(A=1,B=1,C=1),actual_optimizer_updates=dict(A=1,B=1,C=1))

    def test_exact_context_and_wrong_receipt(self):
        meta=self.metadata()
        rows,snapshot,receipt=v4_context.verified_context(meta,self.fx.root,self.index,parent=self.parent)
        self.assertEqual(snapshot,self.snapshot)
        self.assertEqual(len([r for r in rows if r["split"]=="validation"]),12)
        self.assertEqual(receipt,meta["expanded_context"])
        with self.assertRaises(ValueError):
            v4_context.verified_context(meta,None,self.index,parent=self.parent)
        other=self.base/"other.json"
        other.write_bytes(self.index.read_bytes())
        with self.assertRaisesRegex(ValueError,"context"):
            v4_context.verified_context(meta,self.fx.root,other,parent=self.parent)
        self.index.write_bytes(self.index.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError,"context"):
            v4_context.verified_context(meta,self.fx.root,self.index,parent=self.parent)

    def test_explicit_context_selects_only_frozen_rows(self):
        meta=self.metadata()
        real=v4_context.verified_context
        with patch.object(v4_context,"verified_context",side_effect=lambda m,r,i:real(m,r,i,parent=self.parent)), \
                patch.object(v4_eval,"inventory",side_effect=AssertionError("legacy fallback")):
            rows,snap,_=v4_eval.evaluation_context(meta,"validation",self.fx.root,self.index)
        self.assertEqual({r["id"] for r in rows},set(range(201,213)))
        self.assertEqual(snap,self.snapshot)

    def test_budget_and_ineligible_test_gate(self):
        items=[v4_train.Clip(None,None,[],0,i+1,0,i+1,str(i)) for i in range(7)]
        def run():
            return [[q.row for q in b] for b in v4_train.budget_batches(items,np.random.default_rng(2),3,5)]
        self.assertEqual(run(),run())
        self.assertEqual([len(b) for b in run()],[3]*5)
        with self.assertRaises(ValueError):v4_train.fixed_budget((1,None,2))
        with self.assertRaises(ValueError):
            v4_train.train(self.base/"bad",device="cpu",expanded_root=self.fx.root,feature_index=self.index,
                           resume=self.parent,updates=(1,1,1))
        out=self.base/"locked";out.mkdir()
        (out/"locked.json").write_text(json.dumps(dict(eligible=False,diagnostic=True,dataset_context={})),encoding="utf8")
        with patch.object(v4_eval,"evaluation_context",side_effect=AssertionError("accessed context")):
            with self.assertRaisesRegex(ValueError,"test blocked"):
                v4_eval.test(out,"cpu",True,self.fx.root,self.index)

    def test_frozen_context_and_baseline_mutation(self):
        meta=self.metadata()
        out=self.base/"locked";out.mkdir()
        torch.save(meta,out/"model.pt")
        context=meta["expanded_context"]
        report=dict(selection={},calibrator={},eligible=True,diagnostic=False,dataset_context=context)
        (out/"validation.json").write_text(json.dumps(report),encoding="utf8")
        hashes={"model":sha256(out/"model.pt"),"baseline_model":"fixed","dataset_context":"fixed"}
        lock=dict(selected_on="validation",eligible=True,diagnostic=False,selection={},model={},
                  hashes=hashes,validation=sha256(out/"validation.json"),dataset_context=context)
        (out/"locked.json").write_text(json.dumps(lock),encoding="utf8")
        real=v4_context.verified_context
        with patch.object(v4_context,"verified_context",side_effect=lambda m,r,i:real(m,r,i,parent=self.parent)), \
                patch.object(v4_eval,"source_hashes",return_value=hashes) as hash_fn:
            self.assertTrue(v4_eval.frozen(out,False,self.fx.root,self.index)["eligible"])
            hash_fn.return_value=dict(hashes,baseline_model="drift")
            with self.assertRaisesRegex(ValueError,"frozen selection changed"):
                v4_eval.frozen(out,False,self.fx.root,self.index)
            hash_fn.return_value=hashes
            self.index.write_bytes(self.index.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"context"):
                v4_eval.frozen(out,False,self.fx.root,self.index)

    def test_actual_three_stage_cpu_training(self):
        out=self.base/"candidate"
        # Random synthetic initial weights; only the verified parent identity
        # and exact collection are real. No pretrained model artifact used.
        with patch.object(v4_train.SingingV4,"initialize",lambda net,path:net):
            v4_train.train(out,device="cpu",batch_size=4,expanded_root=self.fx.root,
                           feature_index=self.index,updates=(1,1,1))
        meta=torch.load(out/"model.pt",map_location="cpu",weights_only=True)
        self.assertEqual(meta["actual_optimizer_updates"],dict(A=1,B=1,C=1))
        v4_context.verified_context(meta,self.fx.root,self.index,parent=self.parent)
        history=json.loads((out/"history.json").read_text())
        self.assertEqual([v["optimizer_updates"] for v in history],[1,1,1])


if __name__=="__main__":
    unittest.main()
