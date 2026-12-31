"""Validation-only selection of a learned soft long-duration penalty."""
import argparse,json,time
from pathlib import Path
import numpy as np
import torch
from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split,label_digest,save_json,sha256
from ..lyrics.encoder import cache_path
from .features import EXPANDED,MODEL,inventory
from .network import load_model,predict,labels
from .onset import load_detector,evidence,fuse
from .onset_train import base_cache
from .manual_fusion import DEPLOYED_CONFIG
from .manual_fusion_eval import ROOT,EXTRA,errors,aggregate,rank
from .align import project
from .duration import Prior
from .duration_tail import TailPrior

OUT=Path("outputs/adamas-audit")
CONTROL=(0,0.)
CONFIGS=[CONTROL]+[(q,w) for q in (95,99) for w in (1.,3.,6.)]

def measure(res,truth):
    e=errors(res,truth)
    e["long"]=sum(w["end"]-w["start"]>150 for l in res["lines"] for w in l["words"])
    e["severe"]=sum(abs(x)>100 for x in e["onset"])
    e["end_severe"]=sum(abs(x)>100 for x in e["ends"])
    return e

def summarize(raw):
    out=aggregate(raw)
    for k in ("long","severe","end_severe"):out[k]=sum(r[k] for r in raw)
    return out

def accepted(r,base):
    a,b=r["total"],base["total"]
    tol=max(2,round(b["units"]*.001))
    flags=[]
    if a["onset_100"]<b["onset_100"]-tol:flags.append("onset100")
    if a["offset_100"]<b["offset_100"]-tol:flags.append("offset100")
    if a["check"]>b["check"]:flags.append("CHECK")
    if a["ends_p90"]>b["ends_p90"]+30:flags.append("end_p90")
    if a["severe"]>b["severe"]+2:flags.append("severe_onset")
    if a["end_severe"]>b["end_severe"]:flags.append("severe_end")
    if not (a["onset_100"]>b["onset_100"] or a["ends_p90"]<=b["ends_p90"]-20
            or a["severe"]<b["severe"] or a["end_severe"]<b["end_severe"]):
        flags.append("no_useful_gain")
    for song,(old,new) in ((k,(base["songs"][k],v)) for k,v in r["songs"].items()):
        if new["onset_100"]<old["onset_100"]-max(3,round(old["units"]*.02)):
            flags.append("song:"+song)
    return flags

def run(split,legacy=False):
    path=OUT/(("legacy-" if legacy else "")+"tail-"+split+".json")
    if path.exists():raise FileExistsError(path)
    ds=EXPANDED if legacy else ROOT
    timing=MODEL if legacy else ROOT/"control.pt"
    onset=Path("models/romaji-onset.pt") if legacy else ROOT/"onset.pt"
    duration=Path("outputs/duration-v1/model.json") if legacy else ROOT/"duration.json"
    tail=OUT/("tail108.json" if legacy else "tail90.json")
    hashes={k:sha256(p) for k,p in (("timing",timing),("onset",onset),("duration",duration),("tail",tail))}
    net,tm=load_model(timing);det,dm=load_detector(onset)
    rows,snap=evaluation_split(inventory(ds),split,tm)
    if legacy:
        allowed={r["audio"] for r in dm["provenance"]["splits"][split]}
        if not all(r["sha256"] in allowed for r in rows):raise ValueError("Holdout mismatch")
    else:evaluation_split(inventory(ds),split,dm)
    d=json.loads(duration.read_text());t=json.loads(tail.read_text())
    if d["provenance"]!=snap or t["provenance"]!=snap:raise ValueError("Profile dataset mismatch")
    if split=="validation" and not legacy:configs=CONFIGS
    else:
        v=json.loads((OUT/"tail-validation.json").read_text())
        if not v["winner"]:raise ValueError("No validation winner")
        if not legacy and v["hashes"]!=hashes:raise ValueError("Candidate changed after selection")
        configs=[CONTROL,tuple(v["winner"])]
    mix,scale,weight,_=DEPLOYED_CONFIG
    runs=[{"config":list(c),"songs":{},"raw":[]} for c in configs]
    torch.set_num_threads(4);start=time.monotonic()
    with ComputeLock():
        for row in rows:
            name=str(row["id"]).zfill(3)
            base=np.load(base_cache(row,EXTRA));hidden=torch.from_numpy(np.load(cache_path(row)))
            scores=fuse(predict(net,base),evidence(det,base,hidden),mix)
            truth=labels(row,label_digest(snap,row))
            lyrics=[[u["label"] for u in l["units"] if u["kind"]=="text"] for l in truth]
            for r,(q,w) in zip(runs,configs,strict=True):
                prior=TailPrior(d,weight,t,q,w) if w else Prior(d,weight)
                res=project(scores,lyrics,len(scores)*2,"off",prior=prior,onset_scale=scale)
                record=measure(res,truth);r["raw"].append(record);r["songs"][name]=summarize([record])
            print(split,"legacy" if legacy else "clean",name,"seconds",round(time.monotonic()-start,1),flush=True)
    for r in runs:r["total"]=summarize(r.pop("raw"))
    for r in runs[1:]:r["gate_failures"]=accepted(r,runs[0])
    good=[r for r in runs[1:] if not r["gate_failures"]]
    winner=max(good,key=lambda r:rank(r)-.2*r["total"]["severe"]-.2*r["total"]["end_severe"])["config"] if good else None
    save_json({"split":split,"legacy":legacy,"hashes":hashes,"runs":runs,"winner":winner},path)
    for r in runs:
        a=r["total"]
        print(r["config"],{k:a[k] for k in ("onset_100","offset_100","ends_p90","check","short","long","severe","end_severe")},r.get("gate_failures"),flush=True)
    print("WINNER",winner,flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--split",choices=("validation","test"),default="validation");p.add_argument("--legacy",action="store_true")
    a=p.parse_args();run(a.split,a.legacy)
