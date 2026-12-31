"""Fit and evaluate confidence from frozen song-level validation examples.

The cached case directory is produced by the local recovery benchmark.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from ..checkpoints import save_json, sha256, provenance, label_digest
from .features import inventory, EXPANDED
from .network import labels
from .confidence import examples, fit, predict, quality
from .duration import Prior, DEPLOYED as DURATION
from .recovery import recover_result


def read_cases(root,stage,onset_root):
    legacy=stage.startswith("legacy-")
    source=root/stage
    split=stage.split("-")[-1]
    rows=inventory(EXPANDED if legacy else onset_root)
    snapshot=provenance(rows)
    selected={str(r["id"]).zfill(3):r for r in rows if r["split"]==split}
    if {p.stem for p in source.glob("*.json")}!=set(selected):
        raise ValueError("Incomplete or incorrect calibration partition")
    cfg=json.loads((root/"selected.json").read_text())["config"]
    prior=Prior(json.loads((DURATION if legacy else onset_root/"duration.json").read_text()),6)
    cases=[]
    for path in sorted(source.glob("*.json")):
        data=json.loads(path.read_text())
        r=selected[path.stem]
        refs=[u for l in labels(r,label_digest(snapshot,r)) for u in l["units"] if u["kind"]=="text"]
        if data["sha256"]!=r["sha256"] or data["refs"]!=refs:
            raise ValueError("Calibration labels or audio identity changed")
        n=np.load(path.with_suffix(".npz"))
        retry=json.loads((root/(stage+"-retry")/path.name).read_text())
        if retry["sha256"]!=data["sha256"]:
            raise ValueError("Incompatible replay caches")
        result=recover_result(data["result"],n["scores"],n["prob"],retry["decoded"],cfg,
                              prior=prior,onset_scale=1.9)
        X,y=examples(result,data["refs"],n["prob"])
        baseX,basey=examples(data["result"],data["refs"],n["prob"])
        cases.append(dict(id=path.stem,X=X,y=y,baseX=baseX,basey=basey,
                          checks=np.array([l["review"] for l in result["lines"]],dtype=bool)))
    if not cases:raise ValueError("Missing cases")
    return cases


def combined(cases,key,base=False):
    return np.concatenate([c[("base" if base else "")+key] for c in cases])


def model_fit(root,onset_root):
    cases=read_cases(root,"validation",onset_root)
    # Form four held-out song folds to select regularization without line leakage.
    folds=[cases[i::4] for i in range(4)]
    trials=[]
    for ridge in (.001,.01,.03,.1,.3,1.):
        outputs=[];labels=[]
        for i,held in enumerate(folds):
            other=[c for j,fold in enumerate(folds) if i!=j for c in fold]
            model=fit(combined(other,"X"),combined(other,"y"),ridge)
            outputs.append(predict(model,combined(held,"X")));labels.append(combined(held,"y"))
        score=quality(np.concatenate(labels),np.concatenate(outputs))
        trials.append(dict(ridge=ridge,**score))
    selected=min(trials,key=lambda t:t["brier"])
    X=combined(cases,"X");y=combined(cases,"y")
    model=fit(X,y,selected["ridge"])
    model["training_stage"]="validation"
    model["validation_songs"]=[c["id"] for c in cases]
    model["validation_prevalence"]=float(y.mean())
    model["config_sha256"]=sha256(root/"selected.json")
    save_json(model,root/"confidence.json")
    save_json({"trials":trials,"chosen":selected},root/"confidence-validation.json")
    print("Validation grouped CV",selected,flush=True)


def evaluate(root,onset_root,stage):
    model=json.loads((root/"confidence.json").read_text())
    if model["config_sha256"]!=sha256(root/"selected.json"):
        raise ValueError("Recovery settings changed after calibration")
    cases=read_cases(root,stage,onset_root)
    results={}
    for base in (True,False):
        X=combined(cases,"X",base);y=combined(cases,"y",base)
        p=predict(model,X)
        report={"calibrated":quality(y,p),"raw_mean_onset":quality(y,X[:,0]),
                "constant_validation_rate":quality(y,np.full(len(y),model["validation_prevalence"])),
                "high_confidence_count":int((p>=.8).sum()),
                "high_confidence_empirical":float(y[p>=.8].mean()) if (p>=.8).any() else None}
        results["baseline" if base else "recovered"]=report
    save_json(results,root/("confidence-"+stage+".json"))
    print(stage,json.dumps(results),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=("fit","test","legacy-test","legacy-validation"))
    p.add_argument("--root",type=Path,default=Path("outputs/recovery-v1"))
    p.add_argument("--onset-root",type=Path,default=Path("outputs/onset-v1"))
    a=p.parse_args()
    if a.stage=="fit":model_fit(a.root,a.onset_root)
    else:evaluate(a.root,a.onset_root,a.stage)
