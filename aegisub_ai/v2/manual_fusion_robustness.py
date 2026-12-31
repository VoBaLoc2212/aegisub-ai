"""Frozen-config robustness checks for implicit lyric units and fixed line windows."""
import argparse
import json
from pathlib import Path
import numpy as np
import torch
from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..lyrics.encoder import cache_path
from .align import within_lines
from .features import EXPANDED,MODEL,inventory
from .manual_fusion import align_supplied
from .manual_fusion_eval import ROOT,EXTRA,OUT,CONTROL
from .network import labels,load_model,predict
from .onset import load_detector,evidence
from .onset_eval import matches
from .onset_train import base_cache
from .units import tokenize


def fixed_candidate(scores,edges,rows,windows,duration,prior,config):
    lines=[]
    for i,(row,(a,b)) in enumerate(zip(rows,windows,strict=True)):
        left,stop=a//2,(b+1)//2
        line=align_supplied(scores[left:stop],[row],b,"off",config,prior,edges[left:stop],
                            offset=2*left)["lines"][0]
        line["start"],line["end"]=a,b
        for w in line["words"]:
            w["start"]=max(a,w["start"]);w["segment"]=i
        lines.append(line)
    return lines


def plain_measure(result,truth):
    lines=result["lines"]
    words=[w for l in lines for w in l["words"]]
    refs=[u for l in truth for u in l["units"] if u["kind"]=="text"]
    ps=np.array([max(abs(l["start"]-t["start_cs"]),abs(l["end"]-t["end_cs"])) for l,t in zip(lines,truth,strict=True)])
    return {"ref_units":len(refs),"gen_units":len(words),"hits50":matches(refs,words,5),
            "hits100":matches(refs,words,10),"lines":len(lines),"check":sum(l["review"] for l in lines),
            "short":sum(w["end"]-w["start"]<=8 for w in words),"lines250":int((ps<=25).sum())}


def fixed_measure(lines,truth):
    onset=[];offset=[];short=0;check=0
    for line,ref in zip(lines,truth,strict=True):
        refs=[u for u in ref["units"] if u["kind"]=="text"]
        for j,(w,u) in enumerate(zip(line["words"],refs,strict=True)):
            if j:onset.append(abs(w["start"]-u["start_cs"]))
            if j<len(refs)-1:offset.append(abs(w["end"]-u["end_cs"]))
            short+=w["end"]-w["start"]<=8
        check+=bool(line["review"])
    a=np.array(onset);b=np.array(offset)
    return {"onsets":len(a),"offsets":len(b),"onset50":int((a<=5).sum()),"onset100":int((a<=10).sum()),
            "offset50":int((b<=5).sum()),"offset100":int((b<=10).sum()),"short":short,"check":check}


def add(total,entry):
    for k,v in entry.items():total[k]=total.get(k,0)+v


def run(split,legacy=False):
    validation=json.loads((OUT/"validation.json").read_text())
    config=validation["winner"]
    if config is None or config[3]!=0:raise ValueError("Expected frozen boundary/duration configuration")
    dest=OUT/(("legacy-" if legacy else "")+"robustness-"+split+".json")
    if dest.exists():raise FileExistsError(dest)
    data=EXPANDED if legacy else ROOT
    timing=MODEL if legacy else ROOT/"control.pt"
    onset=Path("models/romaji-onset.pt") if legacy else ROOT/"onset.pt"
    dur=Path("outputs/duration-v1/model.json") if legacy else ROOT/"duration.json"
    model,tm=load_model(timing);detector,dm=load_detector(onset)
    selected,snap=evaluation_split(inventory(data),split,tm)
    if legacy:
        allowed={r["audio"] for r in dm["provenance"]["splits"][split]}
        if not all(r["sha256"] in allowed for r in selected):raise ValueError("Holdout mismatch")
    else:evaluation_split(inventory(data),split,dm)
    prior=json.loads(dur.read_text())
    if prior["provenance"]!=snap:raise ValueError("Prior dataset mismatch")
    report={"split":split,"legacy":legacy,"config":config,"plain":{"baseline":{},"candidate":{},"skipped":[]},
            "fixed":{"baseline":{},"candidate":{},"skipped":[]},"songs":{}}
    torch.set_num_threads(4)
    with ComputeLock():
        for r in selected:
            name=str(r["id"]).zfill(3)
            base=np.load(base_cache(r,EXTRA));hidden=torch.from_numpy(np.load(cache_path(r)))
            scores=predict(model,base);edges=evidence(detector,base,hidden)
            truth=labels(r,label_digest(snap,r))
            rows=[[u["label"] for u in l["units"] if u["kind"]=="text"] for l in truth]
            item={}
            try:
                plain=tokenize("\n".join("".join(row) for row in rows))
                if len(plain)!=len(rows):raise ValueError("Line count mismatch")
                results=[plain_measure(align_supplied(scores,plain,len(scores)*2,"off",x,prior,edges),truth)
                         for x in (CONTROL,config)]
                item["plain"]=results
                for label,v in zip(("baseline","candidate"),results,strict=True):add(report["plain"][label],v)
            except ValueError as e:
                report["plain"]["skipped"].append(name)
            windows=[(l["start_cs"],l["end_cs"]) for l in truth]
            try:
                results=[fixed_measure(within_lines(scores,rows,len(scores)*2,windows,"off")["lines"],truth),
                         fixed_measure(fixed_candidate(scores,edges,rows,windows,len(scores)*2,prior,config),truth)]
                item["fixed"]=results
                for label,v in zip(("baseline","candidate"),results,strict=True):add(report["fixed"][label],v)
            except ValueError:
                report["fixed"]["skipped"].append(name)
            report["songs"][name]=item
            print("robustness",split,"legacy" if legacy else "clean",name,flush=True)
    save_json(report,dest)
    print(json.dumps({k:report[k] for k in ("plain","fixed")}),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--split",choices=("validation","test"),default="validation")
    p.add_argument("--legacy",action="store_true")
    a=p.parse_args();run(a.split,a.legacy)
