"""Learn an additional long-duration cost from training labels only.

The existing flat tail stays available. This candidate tests an exact
semi-Markov duration update with a learned soft upper tail, never a hard
cap on sustained vowels.
"""
import argparse
import math
from pathlib import Path
import json
import numpy as np

from ..checkpoints import label_digest, provenance, save_json
from .duration import Prior, MIN_FRAMES, PLATEAU
from .features import inventory
from .network import labels

VERSION = "manual-duration-tail-1"


def learn(rows):
    sample={False:[],True:[]}
    snapshot=provenance(rows)
    for r in rows:
        if r["split"]!="train":continue
        for line in labels(r,label_digest(snapshot,r)):
            units=[u for u in line["units"] if u["kind"]=="text"]
            for i,u in enumerate(units):
                sample[i==len(units)-1].append((u["end_cs"]-u["start_cs"])/2)
    profile={}
    for q in (95,99):
        profile[str(q)]={}
        for final,a in sample.items():
            values=np.asarray(a)
            cap=max(PLATEAU,int(math.ceil(np.percentile(values,q))))
            tail=values[values>cap]-cap
            scale=max(8.,float(tail.mean()) if len(tail) else 8.)
            profile[str(q)][str(int(final))]={"cap":cap,"scale":round(scale,4),"count":len(values)}
    return {"version":VERSION,"provenance":snapshot,"tail":profile}


class TailPrior(Prior):
    def __init__(self,model,weight,profile,quantile,strength):
        super().__init__(model,weight)
        if profile["version"]!=VERSION or quantile not in (95,99) or not 0<strength<=8:
            raise ValueError("Invalid long-tail prior")
        self.params={}
        for final in (False,True):
            p=profile["tail"][str(quantile)][str(int(final))]
            cap,scale=p["cap"],p["scale"]
            if type(cap)is not int or cap<PLATEAU or not np.isfinite(scale) or scale<8:
                raise ValueError("Invalid duration tail parameters")
            self.params[final]=(cap,strength/scale)
    def tail(self,text,final):
        return self.params[bool(final)]


def sliding_max(x,width):
    """All fixed-width interval maxima and valid argmax indices in O(n)."""
    if not 1<=width<=len(x):raise ValueError("Invalid max window")
    size=len(x); pad=(-size)%width
    y=np.pad(x,(0,pad),constant_values=-np.inf).reshape(-1,width)
    idx=np.arange(width)[None,:]
    start=np.arange(len(y))[:,None]*width
    prefix=np.maximum.accumulate(y,axis=1)
    pidx=(np.maximum.accumulate(np.where(y==prefix,idx,0),axis=1)+start).ravel()
    rev=y[:,::-1]; revmax=np.maximum.accumulate(rev,axis=1)
    sidx=(width-1-np.maximum.accumulate(np.where(rev==revmax,idx,0),axis=1)[:,::-1]+start).ravel()
    suffix=revmax[:,::-1].ravel();prefix=prefix.ravel()
    a=np.arange(size-width+1);b=a+width-1
    take=prefix[b]>=suffix[a]
    return np.where(take,prefix[b],suffix[a]),np.where(take,pidx[b],sidx[a])


def duration_tail_max(enter,index,penalties,cap,slope):
    """Exact max over all duration spans, with a hinge cost beyond cap."""
    from .align import prefix_max
    n=len(enter)-1
    best=np.full(n+1,-np.inf);ptr=np.zeros(n+1,dtype=index.dtype)
    stop=min(n,cap)
    if stop>=PLATEAU:
        v,p=prefix_max(enter[:stop-PLATEAU+1],index[:stop-PLATEAU+1])
        best[PLATEAU:stop+1],ptr[PLATEAU:stop+1]=v,p
    if n>=cap:
        width=cap-PLATEAU+1
        v,p=sliding_max(enter[:n-PLATEAU+1],width)
        best[cap:],ptr[cap:]=v,p
    if n>cap:
        last=n-cap
        v,p=prefix_max(enter[:last]+slope*index[:last],index[:last])
        v=v-slope*(index[cap+1:]-cap)
        take=v>best[cap+1:]
        np.copyto(best[cap+1:],v,where=take)
        np.copyto(ptr[cap+1:],p,where=take)
    for d,penalty in enumerate(penalties,MIN_FRAMES):
        candidate=enter[:-d]+penalty
        take=candidate>=best[d:]
        np.copyto(best[d:],candidate,where=take)
        np.copyto(ptr[d:],index[:-d],where=take)
    return best[MIN_FRAMES:],ptr[MIN_FRAMES:]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True);p.add_argument("--dest",type=Path,required=True)
    a=p.parse_args()
    result=learn(inventory(a.root));save_json(result,a.dest)
    print(json.dumps(result["tail"],indent=2),flush=True)
