"""Recalibrate line confidence after the separate phrase-end stage."""
import argparse
import json
from pathlib import Path
import numpy as np

from ..checkpoints import save_json,sha256
from .confidence import DEPLOYED as OLD_CONF,examples,fit,predict,quality
from .phrase_end import DEPLOYED as PHRASE,refine_phrase_ends,VERSION
from .phrase_end_eval import read_cases,binding
from .quality_install import exclusive_copy

ROOT=Path("outputs/priority-v1/phrase-timing")
DEPLOYED=Path("models/romaji-confidence-phrase-end.json")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def cases(split,config):
    result=[]
    for sid,base,refs,_,scores,p in read_cases(split):
        new=refine_phrase_ends(base,scores,p,config)
        x0,y0=examples(base,refs,p)
        x1,y1=examples(new,refs,p)
        if not np.array_equal(y0,y1):
            raise ValueError("Endpoint-only change altered the calibration target")
        result.append((sid,x0,x1,y1))
    return result


def vectors(rows,index):
    return np.concatenate([v[index] for v in rows])


def prepare(root=ROOT):
    profile=read(root/"phrase-end.json")
    if profile["version"]!=VERSION or not profile["validated"] or profile["binding"]!=binding():
        raise ValueError("Incompatible phrase-end profile")
    rows=cases("validation",profile["config"])
    folds=[rows[i::4] for i in range(4)]
    cv=[]
    for ridge in (.001,.01,.03,.1,.3,1.):
        ps=[];ys=[]
        for i,held in enumerate(folds):
            other=[c for j,group in enumerate(folds) if j!=i for c in group]
            net=fit(vectors(other,2),vectors(other,3),ridge)
            ps.append(predict(net,vectors(held,2)))
            ys.append(vectors(held,3))
        cv.append(dict(ridge=ridge,**quality(np.concatenate(ys),np.concatenate(ps))))
    best=min(cv,key=lambda q:q["brier"])
    y=vectors(rows,3)
    model=fit(vectors(rows,2),y,best["ridge"])
    model["validation_prevalence"]=float(y.mean())
    model["validation_songs"]=[r[0] for r in rows]
    model["binding"]={**binding(),"phrase_end":sha256(root/"phrase-end.json")}
    save_json(model,root/"confidence-phrase-end.json")
    save_json({"chosen":best,"trials":cv},root/"confidence-validation.json")
    print("Validation grouped Brier",best["brier"],flush=True)


def evaluate(split,root=ROOT):
    profile=read(root/"phrase-end.json")
    model=read(root/"confidence-phrase-end.json")
    if model["binding"]!={**binding(),"phrase_end":sha256(root/"phrase-end.json")}:
        raise ValueError("Phrase calibration inputs changed")
    rows=cases(split,profile["config"])
    y=vectors(rows,3);x1=vectors(rows,2);x0=vectors(rows,1)
    out={"split":split,"model_sha256":sha256(root/"confidence-phrase-end.json"),
         "calibrated":quality(y,predict(model,x1)),
         "old_calibrated_baseline":quality(y,predict(read(OLD_CONF),x0)),
         "raw_mean_onset":quality(y,x1[:,0]),
         "constant_validation_rate":quality(y,np.full(len(y),model["validation_prevalence"]))}
    save_json(out,root/("confidence-"+split+".json"))
    print(split,{k:v["brier"] for k,v in out.items() if isinstance(v,dict)},flush=True)


def install(root=ROOT):
    if PHRASE.exists() or DEPLOYED.exists():
        raise FileExistsError("Archive current phrase-end files before promotion")
    profile=read(root/"phrase-end.json")
    model=read(root/"confidence-phrase-end.json")
    expected={**binding(),"phrase_end":sha256(root/"phrase-end.json")}
    if (profile.get("version")!=VERSION or not profile.get("validated")
            or profile["binding"]!=binding() or model["binding"]!=expected):
        raise ValueError("Incompatible phrase-end profile or calibration")
    for split in ("validation","test","legacy-test"):
        r=read(root/(split+".json"))
        if r["config"]!=profile["config"] or r["split"]!=split:
            raise ValueError("Phrase setting changed after validation")
        b=r["cohorts"]["matched_phrase_end"]["before"];a=r["cohorts"]["matched_phrase_end"]["after"]
        if not (a["n"]==b["n"] and a["mae_ms"]<b["mae_ms"] and a["p90_abs_ms"]<b["p90_abs_ms"]):
            raise ValueError("Phrase-end gate failed")
        if split!="validation":
            c=read(root/("confidence-"+split+".json"))
            if c["model_sha256"]!=sha256(root/"confidence-phrase-end.json"):
                raise ValueError("Calibration changed after evaluation")
            # Recalibration must improve over uncalibrated and constant baselines.
            if not (c["calibrated"]["brier"]<c["raw_mean_onset"]["brier"]
                    and c["calibrated"]["brier"]<c["constant_validation_rate"]["brier"]
                    and c["calibrated"]["brier"]<=c["old_calibrated_baseline"]["brier"]+.01):
                raise ValueError("Phrase confidence gate failed")
    try:
        exclusive_copy(root/"phrase-end.json",PHRASE)
        try:exclusive_copy(root/"confidence-phrase-end.json",DEPLOYED)
        except BaseException:
            PHRASE.unlink(missing_ok=True);raise
    except BaseException:
        raise
    print("Installed phrase-end and independently recalibrated confidence",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=("fit","test","legacy-test","install"))
    p.add_argument("--root",type=Path,default=ROOT)
    a=p.parse_args()
    if a.stage=="fit":prepare(a.root)
    elif a.stage=="install":install(a.root)
    else:evaluate(a.stage,a.root)
