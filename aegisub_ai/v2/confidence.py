"""Line-level confidence calibration; the CHECK rules remain authoritative."""
from bisect import bisect_left
from collections import defaultdict
from pathlib import Path

import numpy as np

from .units import latin

VERSION="romaji-line-confidence-1"
TARGET="at_least_90_percent_predicted_units_match_text_and_onset_100ms"
DEPLOYED=Path("models/romaji-confidence.json")
FEATURES=("mean_onset","min_onset","q10_onset","weak_fraction","log_units",
          "short_fraction","long_fraction","mean_vad","vad_fraction","asr_flag",
          "reading_flag","drift_flag","recovered","source_extension_cs")


def feature_vector(line, transcript, vad):
    words=line["words"]
    prob=np.array([w["prob"] for w in words],dtype=float)
    durations=np.array([w["end"]-w["start"] for w in words])
    a,b=max(0,line["start"]//2),min(len(vad),(line["end"]+1)//2)
    activity=vad[a:b]
    flags=set(line.get("review_reasons",[]))
    source=transcript[line["source_index"]]
    extension=max(0,source["start"]-line["start"],line["end"]-source["end"])
    return np.array([prob.mean(),prob.min(),np.quantile(prob,.1),(prob<.25).mean(),
                     np.log1p(len(words)),(durations<=8).mean(),(durations>150).mean(),
                     activity.mean() if len(activity) else 0.,
                     (activity>=.5).mean() if len(activity) else 0.,
                     "LOW_ASR_CONFIDENCE" in flags,"UNCERTAIN_READING" in flags,
                     "TIMING_DRIFT" in flags,bool(line.get("recovered")),min(extension,500)/100.],dtype=float)


def matched_predictions(refs, words, tolerance=10):
    """Retrieve one max-cardinality chronological text+onset match per unit."""
    by_unit=defaultdict(list)
    for j,w in enumerate(words):
        by_unit[latin(w["text"])].append((j,w["start"]))
    tails=[];nodes=[];links=[]
    for ref in refs:
        for j,t in reversed(by_unit[latin(ref["label"])]):
            if abs(ref["start_cs"]-t)>tolerance:
                continue
            k=bisect_left(tails,j)
            node=len(links)
            links.append((j,nodes[k-1] if k else -1))
            if k==len(tails):
                tails.append(j);nodes.append(node)
            elif j<tails[k]:
                tails[k]=j;nodes[k]=node
    matched=set()
    node=nodes[-1] if nodes else -1
    while node!=-1:
        j,node=links[node]
        matched.add(j)
    return matched


def examples(result, refs, vad):
    words=[w for l in result["lines"] for w in l["words"]]
    matched=matched_predictions(refs,words)
    X=[];Y=[];offset=0
    for l in result["lines"]:
        n=len(l["words"])
        X.append(feature_vector(l,result["transcript"],vad))
        Y.append(sum(i in matched for i in range(offset,offset+n))/n>=.9)
        offset+=n
    return np.asarray(X),np.asarray(Y,dtype=float)


def sigmoid(z):
    return 1/(1+np.exp(-np.clip(z,-30,30)))


def fit(X,y,ridge=.1):
    """Small regularized logistic model, trained using only validation outcomes."""
    X=np.asarray(X,dtype=float);y=np.asarray(y,dtype=float)
    if X.ndim!=2 or X.shape[1]!=len(FEATURES) or len(X)!=len(y) or len(X)<10 or not np.isfinite(X).all() or len(set(y))!=2:
        raise ValueError("Need finite positive and negative calibration examples")
    center=X.mean(0);scale=X.std(0).clip(.05)
    z=np.c_[np.ones(len(X)),((X-center)/scale).clip(-8,8)]
    coef=np.zeros(z.shape[1])
    reg=np.r_[0.,np.full(X.shape[1],ridge)]
    for _ in range(60):
        p=sigmoid(z@coef)
        gradient=z.T@(p-y)/len(y)+reg*coef
        hess=(z.T*(p*(1-p)))@z/len(y)+np.diag(reg+1e-7)
        step=np.linalg.solve(hess,gradient)
        coef-=step
        if np.max(abs(step))<1e-6:break
    return dict(version=VERSION,target=TARGET,features=list(FEATURES),center=center.tolist(),
                scale=scale.tolist(),coef=coef.tolist(),ridge=ridge)


def predict(model,X):
    if model.get("version")!=VERSION or model.get("target")!=TARGET or model.get("features")!=list(FEATURES):
        raise ValueError("Incompatible calibration")
    center=np.asarray(model["center"],dtype=float)
    scale=np.asarray(model["scale"],dtype=float)
    coef=np.asarray(model["coef"],dtype=float)
    if (center.shape!=(len(FEATURES),) or scale.shape!=center.shape or coef.shape!=(len(FEATURES)+1,)
            or not np.isfinite(center).all() or not np.isfinite(scale).all() or not np.isfinite(coef).all()
            or np.any(scale<=0)):
        raise ValueError("Invalid confidence parameters")
    X=np.asarray(X,dtype=float)
    return sigmoid(coef[0]+((X-center)/scale).clip(-8,8)@coef[1:])


def quality(y,p):
    y=np.asarray(y,dtype=float);p=np.asarray(p,dtype=float)
    bins=[];ece=0.
    for i in range(10):
        mask=(p>=i/10)&(p< (i+1)/10 if i<9 else p<=1)
        n=int(mask.sum())
        if n:
            observed=float(y[mask].mean());estimated=float(p[mask].mean())
            ece+=n/len(y)*abs(observed-estimated)
            bins.append(dict(bin=i,count=n,observed=observed,estimated=estimated))
    return dict(lines=len(y),accurate=int(y.sum()),brier=float(np.mean((y-p)**2)),
                ece=float(ece),bins=bins)


def apply(result, model, vad):
    """Attach advisory calibrated probabilities without changing timings or review."""
    X=np.array([feature_vector(l,result["transcript"],vad) for l in result["lines"]])
    p=predict(model,X)
    lines=[{**line,"confidence":round(float(prob),4)} for line,prob in zip(result["lines"],p,strict=True)]
    return {**result,"lines":lines,"confidence_model":{"status":"applied","target":TARGET}}
